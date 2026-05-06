"""
Apex FastAPI — /cameras router
CRUD + geospatial queries for discovered cameras.
"""

import asyncio
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Depends
from loguru import logger

from api.models import CameraIn, CameraOut, WatchmanStartIn
from api.deps import require_auth
from db.connection import get_conn
from db.spatial_queries import (
    cameras_within_bbox,
    cameras_within_radius,
    upsert_camera,
    get_all_cameras_geojson,
)
from core.module_watchman import watchman_manager
from core.module_analyst import handle_motion_trigger

router = APIRouter(prefix="/cameras", tags=["Cameras"])


@router.get("", response_model=list[CameraOut])
async def list_cameras(
    bbox: Optional[str] = Query(
        None,
        description="Bounding box: lon_min,lat_min,lon_max,lat_max",
        example="-0.15,51.49,-0.08,51.53",
    ),
    radius: Optional[float] = Query(None, description="Radius in meters"),
    lon: Optional[float] = Query(None),
    lat: Optional[float] = Query(None),
):
    """
    List cameras. Supports:
    - `?bbox=lon_min,lat_min,lon_max,lat_max` — viewport query
    - `?lon=X&lat=Y&radius=2000` — radius query
    - No params — return all cameras
    """
    if bbox:
        try:
            parts = [float(x) for x in bbox.split(",")]
            rows = await cameras_within_bbox(*parts)
        except (ValueError, TypeError):
            raise HTTPException(400, "Invalid bbox format")
    elif radius and lon is not None and lat is not None:
        rows = await cameras_within_radius(lon, lat, radius)
    else:
        async with get_conn() as conn:
            raw = await conn.fetch(
                """
                SELECT cam_id, ip_address::TEXT, port, rtsp_url, status, source,
                       last_seen, metadata,
                       ST_X(geom) AS longitude, ST_Y(geom) AS latitude
                FROM cameras ORDER BY last_seen DESC LIMIT 500
                """
            )
        rows = [dict(r) for r in raw]

    return [CameraOut(**r) for r in rows]


@router.get("/geojson")
async def cameras_geojson():
    """Return a GeoJSON FeatureCollection of all cameras (for Mapbox)."""
    return await get_all_cameras_geojson()


@router.post("", response_model=dict, status_code=201)
async def ingest_camera(body: CameraIn, _=Depends(require_auth)):
    """Ingest a discovered camera into PostGIS."""
    cam_id = await upsert_camera(
        ip=body.ip_address,
        port=body.port,
        lon=body.longitude,
        lat=body.latitude,
        rtsp_url=body.rtsp_url,
        source=body.source,
        metadata=body.metadata,
    )
    return {"cam_id": cam_id}


@router.post("/{cam_id}/watch", status_code=202)
async def start_watchman(cam_id: str, body: WatchmanStartIn, _=Depends(require_auth)):
    """Activate a Watchman loop for the given camera."""
    success = await watchman_manager.start_watchman(
        cam_id=cam_id,
        rtsp_url=body.rtsp_url,
        on_trigger=handle_motion_trigger,
    )
    if not success:
        raise HTTPException(
            status_code=429,
            detail=f"Concurrency limit reached ({watchman_manager.active_count}/5)",
        )
    return {"cam_id": cam_id, "status": "watchman_started"}


@router.delete("/{cam_id}/watch", status_code=200)
async def stop_watchman(cam_id: str, _=Depends(require_auth)):
    """Stop the Watchman loop for a camera."""
    await watchman_manager.stop_watchman(cam_id)
    return {"cam_id": cam_id, "status": "watchman_stopped"}


@router.get("/watchman/status")
async def watchman_status():
    """Return current Watchman concurrency status."""
    return watchman_manager.status()
