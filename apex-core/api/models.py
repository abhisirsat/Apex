"""
Apex FastAPI — Pydantic Models / Response Schemas
"""

from datetime import datetime
from typing import Optional, Any
from uuid import UUID
from pydantic import BaseModel, Field


# ── Camera ────────────────────────────────────────────────────────
class CameraIn(BaseModel):
    ip_address: str
    port: int = 554
    rtsp_url: Optional[str] = None
    longitude: float
    latitude: float
    source: str = "manual"
    metadata: dict[str, Any] = Field(default_factory=dict)


class CameraOut(BaseModel):
    cam_id: UUID
    ip_address: str
    port: int
    rtsp_url: Optional[str]
    status: str
    source: str
    last_seen: Optional[datetime]
    longitude: Optional[float]
    latitude: Optional[float]
    metadata: dict[str, Any] = {}

    class Config:
        from_attributes = True


# ── Detection ─────────────────────────────────────────────────────
class DetectionIn(BaseModel):
    cam_id: Optional[str] = None
    plate_number: str
    confidence: float = Field(ge=0.0, le=1.0)
    frame_path: Optional[str] = None
    crop_path: Optional[str] = None
    detected_at: Optional[datetime] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DetectionOut(BaseModel):
    det_id: UUID
    cam_id: Optional[UUID]
    plate_number: str
    confidence: float
    frame_path: Optional[str]
    crop_path: Optional[str]
    detected_at: datetime
    metadata: dict[str, Any] = {}


# ── Motion Event ──────────────────────────────────────────────────
class MotionEventIn(BaseModel):
    cam_id: str
    pixel_delta: float
    frame_path: Optional[str] = None


class MotionEventOut(BaseModel):
    event_id: UUID
    cam_id: Optional[UUID]
    pixel_delta: float
    frame_path: Optional[str]
    triggered_at: datetime


# ── Watchman Control ──────────────────────────────────────────────
class WatchmanStartIn(BaseModel):
    cam_id: str
    rtsp_url: str


# ── Scavenger Control ─────────────────────────────────────────────
class ScavengerBBoxIn(BaseModel):
    lon_min: float
    lat_min: float
    lon_max: float
    lat_max: float
    limit: int = 100
    health_check: bool = True


# ── Health ────────────────────────────────────────────────────────
class HealthOut(BaseModel):
    status: str
    node_id: str
    timestamp: datetime
    version: str = "1.0.0"
    watchman_active: int
    watchman_limit: int
