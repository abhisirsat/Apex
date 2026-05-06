# Apex Platform — Implementation Plan

> **Architect:** Antigravity (Apex Architect mode)
> **Date:** 2026-04-26
> **Status:** Phase 0 — Foundation Scaffolding

---

## 1. Node Topology

```
┌─────────────────────────────────────┐      Tailscale / SSH
│         COMMAND NODE                │◄────────────────────►  WORKER NODE
│   Asus Vivobook S16 (Intel Ultra)   │                        Old Asus Laptop
│                                     │
│  ┌─────────────┐  ┌──────────────┐  │      ┌─────────────────────────────┐
│  │  apex-ui    │  │  Antigravity │  │      │  apex-core (Python)         │
│  │  React +    │  │  Manager     │  │      │  ├─ module_scavenger.py      │
│  │  Mapbox GL  │  │  Orchestrator│  │      │  ├─ module_watchman.py       │
│  └─────────────┘  └──────────────┘  │      │  └─ module_analyst.py        │
│                                     │      │                              │
│  Port 3000 (UI)                     │      │  apex-api (FastAPI)          │
│  Connects to Worker :8000           │      │  Port 8000                   │
└─────────────────────────────────────┘      │  PostgreSQL/PostGIS :5432    │
                                             └─────────────────────────────┘
```

---

## 2. Directory Layout

```
F:\PROJECTS\Apex\
├── apex-ui/                  ← Command Node frontend
│   ├── src/
│   │   ├── components/
│   │   │   ├── MapDashboard.jsx
│   │   │   ├── CameraFeed.jsx
│   │   │   ├── AlertPanel.jsx
│   │   │   ├── WorkerStatus.jsx
│   │   │   └── PlateLog.jsx
│   │   ├── hooks/
│   │   │   ├── useWorkerHeartbeat.js
│   │   │   └── useSSE.js
│   │   ├── services/
│   │   │   └── apexApi.js
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── .env
│   └── package.json
│
└── apex-core/                ← Worker Node backend (deployed via SSH)
    ├── api/
    │   ├── main.py           ← FastAPI app
    │   ├── routers/
    │   │   ├── cameras.py
    │   │   ├── plates.py
    │   │   └── health.py
    │   └── models.py         ← Pydantic schemas
    ├── core/
    │   ├── module_scavenger.py
    │   ├── module_watchman.py
    │   └── module_analyst.py
    ├── db/
    │   ├── connection.py
    │   ├── schema.sql
    │   └── spatial_queries.py
    ├── config.py
    ├── requirements.txt
    └── deploy.sh             ← Bootstrap script for Worker Node
```

---

## 3. Build Phases

### Phase 1 — Worker Node Infrastructure
- [x] `apex-core/` directory skeleton
- [ ] `requirements.txt` with pinned deps
- [ ] `db/schema.sql` — PostGIS schema with spatial index
- [ ] `config.py` — env-driven configuration
- [ ] `deploy.sh` — one-shot Worker Node bootstrap

### Phase 2 — FastAPI Bridge (`apex-api`)
- [ ] `api/main.py` — app factory + CORS + SSE event bus
- [ ] `routers/cameras.py` — GET /cameras, POST /cameras
- [ ] `routers/plates.py` — POST /detections, GET /detections
- [ ] `routers/health.py` — GET /health (heartbeat endpoint)
- [ ] WebSocket / SSE stream for real-time push to UI

### Phase 3 — Module A: The Scavenger
- [ ] Shodan + Censys API integration
- [ ] Geospatial bounding box query
- [ ] RTSP stream health-check (3-stream validation)
- [ ] Upsert discovered cameras into PostGIS

### Phase 4 — Module B: The Watchman
- [ ] OpenCV MOG2 background subtractor
- [ ] Motion threshold gate (>5% pixel delta)
- [ ] Async frame capture → `/tmp/apex_captures/`
- [ ] Trigger queue feeding Module C
- [ ] Max 5 concurrent Watchman loops (asyncio semaphore)

### Phase 5 — Module C: The Analyst
- [ ] YOLOv8-tiny plate localization
- [ ] EasyOCR character recognition on crop
- [ ] Async POST to `/detections` endpoint
- [ ] Confidence threshold filter (>0.6)

### Phase 6 — Module D: The Glass (UI)
- [ ] Mapbox dark-mode map base
- [ ] Real-time camera pings via SSE
- [ ] Lazy-load video feed on click/hover
- [ ] Worker heartbeat indicator (ONLINE/OFFLINE)
- [ ] ALPR result log panel (sliding drawer)
- [ ] Alert panel for new plate detections

---

## 4. Database Schema

```sql
-- PostGIS extension
CREATE EXTENSION IF NOT EXISTS postgis;

-- Discovered cameras
CREATE TABLE cameras (
    cam_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ip_address  INET NOT NULL,
    port        INTEGER NOT NULL DEFAULT 554,
    rtsp_url    TEXT,
    geom        GEOMETRY(Point, 4326),
    status      TEXT CHECK (status IN ('active','inactive','unknown')) DEFAULT 'unknown',
    last_seen   TIMESTAMPTZ DEFAULT NOW(),
    metadata    JSONB
);
CREATE INDEX idx_cameras_geom ON cameras USING GIST(geom);
CREATE INDEX idx_cameras_status ON cameras(status);

-- ALPR detections
CREATE TABLE detections (
    det_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cam_id          UUID REFERENCES cameras(cam_id),
    plate_number    TEXT NOT NULL,
    confidence      FLOAT CHECK (confidence BETWEEN 0 AND 1),
    frame_path      TEXT,
    detected_at     TIMESTAMPTZ DEFAULT NOW(),
    metadata        JSONB
);
CREATE INDEX idx_detections_cam_id ON detections(cam_id);
CREATE INDEX idx_detections_plate ON detections(plate_number);
CREATE INDEX idx_detections_time ON detections(detected_at DESC);

-- Motion events (Watchman triggers)
CREATE TABLE motion_events (
    event_id    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cam_id      UUID REFERENCES cameras(cam_id),
    pixel_delta FLOAT NOT NULL,
    frame_path  TEXT,
    triggered_at TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 5. FastAPI Endpoint Map

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Heartbeat — returns `{"status":"ok","timestamp":"..."}` |
| GET | `/cameras` | List all cameras (supports `?bbox=lon1,lat1,lon2,lat2`) |
| POST | `/cameras` | Ingest a discovered camera |
| GET | `/cameras/{cam_id}/stream` | Lazy RTSP proxy URL (on-demand) |
| POST | `/detections` | Ingest ALPR result from Analyst |
| GET | `/detections` | Get recent detections (paginated) |
| GET | `/events/stream` | SSE stream for real-time UI updates |
| POST | `/motion` | Log motion event from Watchman |

---

## 6. Latency Budget (2s Goal)

```
Motion trigger detected     →  0ms
MOG2 pixel delta computed   →  +15ms
Frame captured to disk      →  +50ms
YOLOv8 inference (tiny)     →  +200ms  (CPU) / +40ms (GPU)
EasyOCR crop                →  +300ms
FastAPI POST /detections    →  +20ms
SSE push to UI              →  +5ms
Mapbox pin render           →  +10ms
─────────────────────────────────────
TOTAL                          ~600ms (CPU) / ~140ms (GPU)
```
Both paths comfortably within 2s budget.

---

## 7. Security & Privacy Controls

- All RTSP targets filtered to **public-facing IPs only** (RFC 1918 blocked at scraper level)
- Shodan API key stored in `.env`, never committed
- PostGIS instance bound to `localhost` on Worker Node (no external exposure)
- FastAPI protected with static Bearer token (configurable in `config.py`)
- SSH tunnel as primary transport (no raw port exposure)
- Capture frames auto-purged after 24h via cron job

---

## 8. Resilience

- `useWorkerHeartbeat` hook polls `/health` every 10s
- On timeout (>30s): UI displays `WORKER OFFLINE` banner
- Last-known camera positions cached in `localStorage` (geospatial continuity)
- Watchman loops protected by `asyncio.Semaphore(5)`
- PostgreSQL connection pooling via `asyncpg`

