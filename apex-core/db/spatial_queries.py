"""
Apex Core — Spatial Query Helpers
Pre-built PostGIS queries for geospatial operations.
"""

from typing import List, Optional, Tuple
from loguru import logger
from db.connection import get_conn


async def cameras_within_radius(
    lon: float, lat: float, radius_m: float = 2000
) -> List[dict]:
    """Return all cameras within `radius_m` meters of a point."""
    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT cam_id, ip_address::TEXT, port, rtsp_url, status, source,
                   last_seen, metadata,
                   ST_X(geom) AS longitude, ST_Y(geom) AS latitude,
                   ST_Distance(geom::geography, ST_MakePoint($1,$2)::geography) AS distance_m
            FROM cameras
            WHERE geom IS NOT NULL
              AND ST_DWithin(geom::geography, ST_MakePoint($1,$2)::geography, $3)
            ORDER BY distance_m ASC
            """,
            lon, lat, radius_m,
        )
    return [dict(r) for r in rows]


async def cameras_within_bbox(
    lon_min: float, lat_min: float, lon_max: float, lat_max: float
) -> List[dict]:
    """Return cameras within a bounding box (for map viewport queries)."""
    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT cam_id, ip_address::TEXT, port, rtsp_url, status, source,
                   last_seen, metadata,
                   ST_X(geom) AS longitude, ST_Y(geom) AS latitude
            FROM cameras
            WHERE geom IS NOT NULL
              AND geom && ST_MakeEnvelope($1, $2, $3, $4, 4326)
            ORDER BY last_seen DESC
            """,
            lon_min, lat_min, lon_max, lat_max,
        )
    return [dict(r) for r in rows]


async def upsert_camera(
    ip: str,
    port: int,
    lon: float,
    lat: float,
    rtsp_url: Optional[str] = None,
    source: str = "shodan",
    metadata: Optional[dict] = None,
) -> str:
    """Insert or update a camera record. Returns cam_id."""
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO cameras (ip_address, port, rtsp_url, geom, source, metadata)
            VALUES ($1::inet, $2, $3, ST_MakePoint($4, $5), $6, $7::jsonb)
            ON CONFLICT (ip_address, port) DO UPDATE
                SET rtsp_url  = EXCLUDED.rtsp_url,
                    geom      = EXCLUDED.geom,
                    source    = EXCLUDED.source,
                    last_seen = NOW(),
                    metadata  = EXCLUDED.metadata
            RETURNING cam_id
            """,
            ip, port, rtsp_url,
            lon, lat,
            source,
            str(metadata or {}),
        )
    return str(row["cam_id"])


async def get_all_cameras_geojson() -> dict:
    """Return GeoJSON FeatureCollection of all known cameras."""
    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT cam_id, ip_address::TEXT, port, rtsp_url, status, source,
                   last_seen,
                   ST_X(geom) AS longitude, ST_Y(geom) AS latitude
            FROM cameras WHERE geom IS NOT NULL
            """
        )

    features = []
    for r in rows:
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [r["longitude"], r["latitude"]],
            },
            "properties": {
                "cam_id":     str(r["cam_id"]),
                "ip":         r["ip_address"],
                "port":       r["port"],
                "rtsp_url":   r["rtsp_url"],
                "status":     r["status"],
                "source":     r["source"],
                "last_seen":  r["last_seen"].isoformat() if r["last_seen"] else None,
            },
        })

    return {"type": "FeatureCollection", "features": features}
