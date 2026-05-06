"""
Apex FastAPI — /health router
Heartbeat endpoint for Command Node monitoring.
"""

from datetime import datetime
from fastapi import APIRouter
from api.models import HealthOut
from core.module_watchman import watchman_manager
from db.connection import get_conn

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("", response_model=HealthOut)
async def health_check():
    """
    Heartbeat endpoint.
    Command Node polls this every 10s to detect Worker offline state.
    """
    # Log to DB (non-blocking)
    try:
        async with get_conn() as conn:
            await conn.execute(
                "INSERT INTO worker_heartbeats (node_id, status) VALUES ($1, $2)",
                "worker-01", "ok",
            )
    except Exception:
        pass  # DB failure should not block the health response

    return HealthOut(
        status="ok",
        node_id="worker-01",
        timestamp=datetime.utcnow(),
        watchman_active=watchman_manager.active_count,
        watchman_limit=5,
    )
