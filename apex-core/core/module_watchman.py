"""
Apex — Module B: The Watchman
Motion-triggered frame capture using OpenCV MOG2.
Strict policy: no continuous streaming — only activates on motion.
"""

import asyncio
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Callable
import cv2
import numpy as np
from loguru import logger

from config import get_settings

settings = get_settings()

# Ensure capture directory exists
os.makedirs(settings.capture_dir, exist_ok=True)


@dataclass
class WatchmanResult:
    cam_id: str
    rtsp_url: str
    pixel_delta: float
    frame_path: str
    triggered_at: datetime = field(default_factory=datetime.utcnow)


class WatchmanLoop:
    """
    Single Watchman loop for one RTSP camera.
    Uses MOG2 background subtraction to detect motion.
    Fires callback when pixel change exceeds threshold.
    """

    def __init__(
        self,
        cam_id: str,
        rtsp_url: str,
        on_trigger: Optional[Callable[[WatchmanResult], None]] = None,
        motion_threshold: float = None,
    ):
        self.cam_id = cam_id
        self.rtsp_url = rtsp_url
        self.on_trigger = on_trigger
        self.threshold = motion_threshold or settings.motion_threshold
        self._running = False
        self._subtractor = cv2.createBackgroundSubtractorMOG2(
            history=200,
            varThreshold=40,
            detectShadows=False,
        )

    def _compute_pixel_delta(self, frame: np.ndarray) -> tuple[float, np.ndarray]:
        """Apply MOG2 and return (fraction_changed, mask)."""
        mask = self._subtractor.apply(frame)
        changed = np.count_nonzero(mask)
        total = mask.size
        return changed / total, mask

    def _save_frame(self, frame: np.ndarray) -> str:
        """Save high-resolution capture to disk. Returns file path."""
        filename = f"{self.cam_id}_{uuid.uuid4().hex[:8]}_{int(time.time())}.jpg"
        path = os.path.join(settings.capture_dir, filename)
        cv2.imwrite(path, frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
        return path

    async def run(self, stop_event: asyncio.Event):
        """
        Non-blocking loop. Opens RTSP → samples frames → sleeps between checks.
        Only captures when motion threshold is crossed.
        """
        self._running = True
        loop = asyncio.get_event_loop()
        logger.info(f"👁️  Watchman started → {self.rtsp_url}")

        cap: Optional[cv2.VideoCapture] = None
        reconnect_delay = 5  # seconds

        while not stop_event.is_set():
            try:
                # Open stream
                if cap is None or not cap.isOpened():
                    logger.debug(f"  Connecting to {self.rtsp_url}...")
                    cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # minimal buffering
                    if not cap.isOpened():
                        logger.warning(f"  ❌ Cannot open stream, retrying in {reconnect_delay}s")
                        await asyncio.sleep(reconnect_delay)
                        cap = None
                        continue

                # Read a frame (blocking — offload to thread)
                ret, frame = await loop.run_in_executor(None, cap.read)

                if not ret or frame is None:
                    logger.warning(f"  Frame read failed for {self.cam_id}, reconnecting...")
                    cap.release()
                    cap = None
                    await asyncio.sleep(reconnect_delay)
                    continue

                # Compute motion
                delta, mask = await loop.run_in_executor(
                    None, self._compute_pixel_delta, frame
                )

                if delta >= self.threshold:
                    frame_path = await loop.run_in_executor(
                        None, self._save_frame, frame
                    )
                    result = WatchmanResult(
                        cam_id=self.cam_id,
                        rtsp_url=self.rtsp_url,
                        pixel_delta=delta,
                        frame_path=frame_path,
                    )
                    logger.info(
                        f"🚨 Motion [{self.cam_id}] Δpixel={delta:.2%} → {frame_path}"
                    )

                    if self.on_trigger:
                        # Fire callback (non-blocking)
                        asyncio.create_task(
                            asyncio.coroutine(self.on_trigger)(result)
                            if asyncio.iscoroutinefunction(self.on_trigger)
                            else asyncio.sleep(0)
                        )
                        if asyncio.iscoroutinefunction(self.on_trigger):
                            await self.on_trigger(result)
                        else:
                            loop.run_in_executor(None, self.on_trigger, result)

                # Sleep between frame samples (reduce CPU load)
                await asyncio.sleep(1.0)

            except Exception as e:
                logger.error(f"  Watchman error [{self.cam_id}]: {e}")
                if cap:
                    cap.release()
                    cap = None
                await asyncio.sleep(reconnect_delay)

        if cap:
            cap.release()
        self._running = False
        logger.info(f"👁️  Watchman stopped → {self.cam_id}")


class WatchmanManager:
    """
    Manages up to N concurrent Watchman loops.
    Enforces the asyncio semaphore concurrency limit.
    """

    def __init__(self):
        self._semaphore = asyncio.Semaphore(settings.max_watchman_loops)
        self._loops: dict[str, asyncio.Event] = {}   # cam_id → stop_event
        self._tasks: dict[str, asyncio.Task] = {}

    async def start_watchman(
        self,
        cam_id: str,
        rtsp_url: str,
        on_trigger: Optional[Callable] = None,
    ) -> bool:
        """
        Start a Watchman loop for the given camera.
        Returns False if concurrency limit is reached.
        """
        if cam_id in self._loops:
            logger.warning(f"Watchman already running for {cam_id}")
            return True

        if not self._semaphore._value > 0:
            logger.warning("⚠️  Max Watchman concurrency reached (limit: %d)", settings.max_watchman_loops)
            return False

        stop_event = asyncio.Event()
        wl = WatchmanLoop(cam_id, rtsp_url, on_trigger)

        async def _guarded():
            async with self._semaphore:
                await wl.run(stop_event)

        task = asyncio.create_task(_guarded())
        self._loops[cam_id] = stop_event
        self._tasks[cam_id] = task
        logger.info(f"✅ Watchman queued for {cam_id} ({len(self._loops)}/{settings.max_watchman_loops} active)")
        return True

    async def stop_watchman(self, cam_id: str):
        """Gracefully stop a running Watchman."""
        if cam_id in self._loops:
            self._loops[cam_id].set()
            await asyncio.sleep(0)
            del self._loops[cam_id]
            self._tasks.pop(cam_id, None)
            logger.info(f"🛑 Watchman stopped for {cam_id}")

    async def stop_all(self):
        """Stop all running Watchman loops."""
        for cam_id in list(self._loops.keys()):
            await self.stop_watchman(cam_id)

    @property
    def active_count(self) -> int:
        return len(self._loops)

    def status(self) -> dict:
        return {
            "active": self.active_count,
            "limit": settings.max_watchman_loops,
            "cameras": list(self._loops.keys()),
        }


# Singleton for use by FastAPI
watchman_manager = WatchmanManager()
