-- ═══════════════════════════════════════════════════════════
-- Apex Platform — PostGIS Schema
-- Execute as superuser, then grant to 'apex' role
-- ═══════════════════════════════════════════════════════════

-- Extensions
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS "pgcrypto";  -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS "pg_trgm";   -- trigram index for plate search

-- ── Table: cameras ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS cameras (
    cam_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ip_address  INET NOT NULL,
    port        INTEGER NOT NULL DEFAULT 554,
    rtsp_url    TEXT,
    -- PostGIS Point (WGS84)
    geom        GEOMETRY(Point, 4326),
    status      TEXT CHECK (status IN ('active', 'inactive', 'unknown')) DEFAULT 'unknown',
    source      TEXT CHECK (source IN ('shodan', 'censys', 'manual')) DEFAULT 'manual',
    last_seen   TIMESTAMPTZ DEFAULT NOW(),
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    metadata    JSONB DEFAULT '{}'::jsonb,
    UNIQUE (ip_address, port)
);

-- Spatial index for radius queries (ST_DWithin)
CREATE INDEX IF NOT EXISTS idx_cameras_geom ON cameras USING GIST(geom);
CREATE INDEX IF NOT EXISTS idx_cameras_status ON cameras(status);
CREATE INDEX IF NOT EXISTS idx_cameras_last_seen ON cameras(last_seen DESC);

-- ── Table: detections (ALPR results) ─────────────────────────
CREATE TABLE IF NOT EXISTS detections (
    det_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cam_id          UUID REFERENCES cameras(cam_id) ON DELETE SET NULL,
    plate_number    TEXT NOT NULL,
    confidence      FLOAT CHECK (confidence BETWEEN 0.0 AND 1.0),
    frame_path      TEXT,
    crop_path       TEXT,
    detected_at     TIMESTAMPTZ DEFAULT NOW(),
    metadata        JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_detections_cam_id ON detections(cam_id);
CREATE INDEX IF NOT EXISTS idx_detections_time ON detections(detected_at DESC);
-- Trigram index for fuzzy plate search
CREATE INDEX IF NOT EXISTS idx_detections_plate_trgm ON detections USING GIN(plate_number gin_trgm_ops);

-- ── Table: motion_events (Watchman triggers) ──────────────────
CREATE TABLE IF NOT EXISTS motion_events (
    event_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cam_id          UUID REFERENCES cameras(cam_id) ON DELETE SET NULL,
    pixel_delta     FLOAT NOT NULL,     -- fraction (0.0–1.0)
    frame_path      TEXT,
    triggered_at    TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_motion_cam_id ON motion_events(cam_id);
CREATE INDEX IF NOT EXISTS idx_motion_time ON motion_events(triggered_at DESC);

-- ── Table: worker_heartbeats ──────────────────────────────────
CREATE TABLE IF NOT EXISTS worker_heartbeats (
    id          SERIAL PRIMARY KEY,
    node_id     TEXT NOT NULL DEFAULT 'worker-01',
    status      TEXT DEFAULT 'ok',
    pinged_at   TIMESTAMPTZ DEFAULT NOW()
);

-- ── Helper View: cameras_geojson ──────────────────────────────
CREATE OR REPLACE VIEW cameras_geojson AS
SELECT
    cam_id,
    ip_address::TEXT,
    port,
    rtsp_url,
    status,
    source,
    last_seen,
    ST_AsGeoJSON(geom)::jsonb AS geojson,
    ST_X(geom) AS longitude,
    ST_Y(geom) AS latitude,
    metadata
FROM cameras
WHERE geom IS NOT NULL;

-- ── Function: cameras within radius ───────────────────────────
CREATE OR REPLACE FUNCTION cameras_within_radius(
    center_lon FLOAT,
    center_lat FLOAT,
    radius_meters FLOAT DEFAULT 2000
)
RETURNS SETOF cameras AS $$
    SELECT *
    FROM cameras
    WHERE ST_DWithin(
        geom::geography,
        ST_MakePoint(center_lon, center_lat)::geography,
        radius_meters
    )
$$ LANGUAGE sql STABLE;
