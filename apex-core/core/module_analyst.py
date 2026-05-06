"""
Apex — Module C: The Analyst
ALPR engine: YOLOv8-tiny plate localization + EasyOCR character recognition.
Async results pushed to FastAPI /detections endpoint.
"""

import asyncio
import os
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional
import cv2
import numpy as np
from loguru import logger
from ultralytics import YOLO
import easyocr
import httpx

from config import get_settings
from core.module_watchman import WatchmanResult

settings = get_settings()

# Crops directory
CROPS_DIR = os.path.join(settings.capture_dir, "crops")
os.makedirs(CROPS_DIR, exist_ok=True)


@dataclass
class ALPRResult:
    det_id: str
    cam_id: str
    plate_number: str
    confidence: float
    frame_path: str
    crop_path: Optional[str]
    detected_at: datetime


class PlateAnalyst:
    """
    YOLOv8 + EasyOCR ALPR pipeline.
    Accepts a WatchmanResult and produces ALPRResult(s).
    """

    def __init__(self):
        logger.info(f"🧠 Loading YOLO model: {settings.yolo_model}")
        self._model = YOLO(settings.yolo_model, task='detect')
        logger.info(f"📖 Initializing EasyOCR (gpu={settings.ocr_gpu})")
        self._reader = easyocr.Reader(
            ["en"],
            gpu=settings.ocr_gpu,
            verbose=False,
        )
        self._confidence = settings.yolo_confidence

    def _detect_plates(self, frame: np.ndarray) -> list[dict]:
        """Run YOLO inference. Returns list of {bbox, conf, class_id}."""
        results = self._model.predict(
            source=frame,
            conf=self._confidence,
            imgsz=640,
            verbose=False,
        )
        plates = []
        for r in results:
            for box in r.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                conf = float(box.conf[0])
                plates.append({"bbox": (x1, y1, x2, y2), "conf": conf})
        return plates

    def _ocr_crop(self, crop: np.ndarray) -> tuple[str, float]:
        """Run EasyOCR on a plate crop. Returns (text, confidence)."""
        results = self._reader.readtext(
            crop,
            allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
            paragraph=False,
        )
        if not results:
            return "", 0.0

        # Take the highest-confidence result
        best = max(results, key=lambda r: r[2])
        text = best[1].upper().replace(" ", "")
        conf = float(best[2])
        return text, conf

    def _save_crop(self, crop: np.ndarray, cam_id: str) -> str:
        filename = f"crop_{cam_id}_{uuid.uuid4().hex[:8]}.jpg"
        path = os.path.join(CROPS_DIR, filename)
        cv2.imwrite(path, crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
        return path

    async def analyze(self, trigger: WatchmanResult) -> list[ALPRResult]:
        """
        Full ALPR pipeline for a single motion-triggered frame.
        1. Load frame from disk
        2. Detect plates with YOLO
        3. OCR each crop
        4. Return ALPRResult list
        """
        loop = asyncio.get_event_loop()

        # Load frame
        frame = await loop.run_in_executor(None, cv2.imread, trigger.frame_path)
        if frame is None:
            logger.error(f"Cannot read frame: {trigger.frame_path}")
            return []

        # Detect plates
        plate_detections = await loop.run_in_executor(None, self._detect_plates, frame)

        if not plate_detections:
            logger.debug(f"No plates detected in {trigger.frame_path}")
            return []

        logger.info(f"🔍 {len(plate_detections)} plate(s) detected in frame")

        alpr_results = []
        for det in plate_detections:
            x1, y1, x2, y2 = det["bbox"]
            crop = frame[y1:y2, x1:x2]

            if crop.size == 0:
                continue

            # OCR
            text, ocr_conf = await loop.run_in_executor(None, self._ocr_crop, crop)

            if not text or ocr_conf < 0.3:
                logger.debug(f"  OCR low confidence: '{text}' ({ocr_conf:.2f})")
                continue

            crop_path = await loop.run_in_executor(None, self._save_crop, crop, trigger.cam_id)

            result = ALPRResult(
                det_id=str(uuid.uuid4()),
                cam_id=trigger.cam_id,
                plate_number=text,
                confidence=min(det["conf"], ocr_conf),
                frame_path=trigger.frame_path,
                crop_path=crop_path,
                detected_at=datetime.utcnow(),
            )
            logger.success(f"  🚗 Plate: [{text}]  conf={result.confidence:.2f}")
            alpr_results.append(result)

        return alpr_results


# ── Async Push to FastAPI ─────────────────────────────────────────
async def push_detection(result: ALPRResult, api_base: str = "http://localhost:8000"):
    """POST ALPR result to the Apex FastAPI /detections endpoint."""
    payload = {
        "cam_id": result.cam_id,
        "plate_number": result.plate_number,
        "confidence": result.confidence,
        "frame_path": result.frame_path,
        "crop_path": result.crop_path,
        "detected_at": result.detected_at.isoformat(),
        "metadata": {},
    }

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{api_base}/detections",
                json=payload,
                headers={"Authorization": f"Bearer {settings.api_bearer_token}"},
            )
            resp.raise_for_status()
            logger.info(f"📤 Detection pushed: [{result.plate_number}] → {resp.status_code}")
    except Exception as e:
        logger.error(f"Failed to push detection: {e}")


# ── Pipeline Entry Point ──────────────────────────────────────────
# Singleton analyst
_analyst: Optional[PlateAnalyst] = None


def get_analyst() -> PlateAnalyst:
    global _analyst
    if _analyst is None:
        _analyst = PlateAnalyst()
    return _analyst


async def handle_motion_trigger(trigger: WatchmanResult):
    """
    Callback for WatchmanManager — runs full ALPR pipeline
    and pushes results to the FastAPI bridge.
    """
    analyst = get_analyst()
    results = await analyst.analyze(trigger)

    for r in results:
        await push_detection(r)
