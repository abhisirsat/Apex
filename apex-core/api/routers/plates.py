"""
Apex FastAPI — /detections and /motion routers
ALPR result ingestion + SSE event stream.
"""

import asyncio
import json
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from loguru import logger

from api.models import DetectionIn, DetectionOut, MotionEventIn, MotionEventOut
from api.deps import require_auth
from db.connection import get_conn

router = APIRouter(tags=["Detections & Events"])

# ── In-memory SSE broadcast queue ────────────────────────────────
_sse_subscribers: list[asyncio.Queue] = []


async def _broadcast(event_type: str, data: dict):
    """Push an event to all active SSE subscribers."""
    payload = json.dumps({"type": event_type, "data": data, "ts": datetime.utcnow().isoformat()})
    dead = []
    for q in _sse_subscribers:
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            dead.append(q)
    for q in dead:
        _sse_subscribers.remove(q)


# ── SSE Stream ────────────────────────────────────────────────────
@router.get("/events/stream")
async def event_stream():
    """
    Server-Sent Events stream.
    Command Node subscribes here for real-time camera pings,
    motion alerts, and ALPR detections.
    """
    q: asyncio.Queue = asyncio.Queue(maxsize=50)
    _sse_subscribers.append(q)

    async def generator():
        try:
            yield "retry: 3000\n\n"  # reconnect delay hint
            while True:
                try:
                    payload = await asyncio.wait_for(q.get(), timeout=25.0)
                    yield f"data: {payload}\n\n"
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"  # keep-alive ping
        except asyncio.CancelledError:
            pass
        finally:
            if q in _sse_subscribers:
                _sse_subscribers.remove(q)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ── ALPR Detections ───────────────────────────────────────────────
@router.post("/detections", response_model=DetectionOut, status_code=201)
async def ingest_detection(body: DetectionIn, _=Depends(require_auth)):
    """Receive ALPR result from the Analyst module and store in DB."""
    detected_at = body.detected_at or datetime.utcnow()

    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO detections (cam_id, plate_number, confidence, frame_path, crop_path, detected_at, metadata)
            VALUES ($1::uuid, $2, $3, $4, $5, $6, $7::jsonb)
            RETURNING det_id, cam_id, plate_number, confidence, frame_path, crop_path, detected_at, metadata
            """,
            body.cam_id, body.plate_number, body.confidence,
            body.frame_path, body.crop_path, detected_at,
            json.dumps(body.metadata),
        )

    result = DetectionOut(**dict(row))

    # Broadcast to SSE subscribers
    await _broadcast("detection", {
        "det_id":       str(result.det_id),
        "cam_id":       str(result.cam_id) if result.cam_id else None,
        "plate_number": result.plate_number,
        "confidence":   result.confidence,
        "detected_at":  result.detected_at.isoformat(),
    })

    logger.success(f"🚗 Detection stored: [{result.plate_number}] cam={result.cam_id}")
    return result


@router.get("/detections", response_model=list[DetectionOut])
async def list_detections(
    cam_id: Optional[str] = Query(None),
    plate: Optional[str] = Query(None, description="Fuzzy plate search"),
    limit: int = Query(50, le=500),
    offset: int = Query(0),
):
    """List recent ALPR detections with optional filters."""
    filters, args = [], []

    if cam_id:
        args.append(cam_id)
        filters.append(f"cam_id = ${len(args)}::uuid")

    if plate:
        args.append(f"%{plate}%")
        filters.append(f"plate_number ILIKE ${len(args)}")

    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    args += [limit, offset]

    async with get_conn() as conn:
        rows = await conn.fetch(
            f"""
            SELECT det_id, cam_id, plate_number, confidence,
                   frame_path, crop_path, detected_at, metadata
            FROM detections {where}
            ORDER BY detected_at DESC
            LIMIT ${len(args)-1} OFFSET ${len(args)}
            """,
            *args,
        )
    return [DetectionOut(**dict(r)) for r in rows]


# ── Motion Events ─────────────────────────────────────────────────
@router.post("/motion", response_model=MotionEventOut, status_code=201)
async def log_motion(body: MotionEventIn, _=Depends(require_auth)):
    """Log a Watchman motion trigger event."""
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO motion_events (cam_id, pixel_delta, frame_path)
            VALUES ($1::uuid, $2, $3)
            RETURNING event_id, cam_id, pixel_delta, frame_path, triggered_at
            """,
            body.cam_id, body.pixel_delta, body.frame_path,
        )

    result = MotionEventOut(**dict(row))

    # Broadcast motion alert to SSE
    await _broadcast("motion", {
        "event_id":    str(result.event_id),
        "cam_id":      str(result.cam_id) if result.cam_id else None,
        "pixel_delta": result.pixel_delta,
        "triggered_at": result.triggered_at.isoformat(),
    })

    return result
