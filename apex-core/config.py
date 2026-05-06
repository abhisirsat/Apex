"""
Apex Core — Centralized Configuration
All secrets loaded from environment variables.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=["../.env", ".env"], env_file_encoding="utf-8", extra="ignore")

    # ── Database ──────────────────────────────────────────────
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "apexdb"
    db_user: str = "apex"
    db_password: str = "changeme"

    @property
    def db_dsn(self) -> str:
        return (
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def asyncpg_dsn(self) -> str:
        return self.db_dsn

    # ── API Security ──────────────────────────────────────────
    api_bearer_token: str = "changeme-bearer-token"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # ── OSINT API Keys ─────────────────────────────────────────
    shodan_api_key: str = ""
    censys_api_id: str = ""
    censys_api_secret: str = ""

    # ── Module B: Watchman ────────────────────────────────────
    motion_threshold: float = 0.05          # 5% pixel change
    max_watchman_loops: int = 5             # asyncio semaphore
    capture_dir: str = "data/captures"
    capture_retention_hours: int = 24

    # ── Module C: Analyst (Intel Core Ultra NPU Optimized) ────
    yolo_model: str = "yolov8n_openvino_model/" # OpenVINO exported model for NPU
    yolo_confidence: float = 0.6
    ocr_gpu: bool = False                   # CPU/NPU bound

    # ── Heartbeat ─────────────────────────────────────────────
    heartbeat_interval_secs: int = 10

    # ── Mapbox (passed to UI env) ──────────────────────────────
    mapbox_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
