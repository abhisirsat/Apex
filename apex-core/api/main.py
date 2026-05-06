"""
Apex FastAPI — Application Factory
Worker Node API bridge between apex-core modules and apex-ui.
"""

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from config import get_settings
from db.connection import init_async_pool, close_async_pool
from api.routers import health, cameras, plates

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("🚀 Apex API starting up...")
    await init_async_pool()
    logger.info("✅ Database pool ready")
    yield
    logger.info("🛑 Apex API shutting down...")
    # Stop all active Watchman loops
    from core.module_watchman import watchman_manager
    await watchman_manager.stop_all()
    await close_async_pool()


app = FastAPI(
    title="Apex OSINT Platform — Worker API",
    description=(
        "Unified data bridge for the Apex Command & Worker architecture. "
        "Exposes camera discovery, ALPR detections, motion events, and "
        "a real-time SSE stream for the Command Node UI."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS — allow Command Node origin (Localhost Only) ────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────
app.include_router(health.router)
app.include_router(cameras.router)
app.include_router(plates.router)


@app.get("/")
async def root():
    return {
        "service": "Apex Worker API",
        "version": "1.0.0",
        "docs": "/docs",
    }
