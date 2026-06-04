"""Runtime configuration, loaded from environment / .env.

A single :class:`Settings` instance (``get_settings()``) is shared across the
API, the job worker and the digitization pipeline so behaviour is consistent.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Service-wide settings. Every field maps to an ``ECG_*`` env var."""

    model_config = SettingsConfigDict(env_prefix="ECG_", env_file=".env", extra="ignore")

    # HTTP server
    host: str = "0.0.0.0"
    port: int = 8800

    # Storage
    data_dir: Path = Path("./data")

    # Worker
    worker_concurrency: int = 1
    max_upload_mb: float = 25.0

    # Digitization defaults
    default_layout: str = "auto"
    default_sweep_mm_s: float = 25.0
    default_gain_mm_mv: float = 10.0
    target_sampling_rate_hz: int = 500
    autoaccept_confidence: float = 0.85

    # OCR
    ocr_enabled: bool = False

    # Auth (comma-separated API keys; empty => auth disabled)
    api_keys: str = ""

    # Webhook
    webhook_timeout_s: float = 10.0
    webhook_max_retries: int = 3
    public_base_url: str = ""

    # ---- derived paths -------------------------------------------------
    @property
    def originals_dir(self) -> Path:
        return self.data_dir / "originals"

    @property
    def results_dir(self) -> Path:
        return self.data_dir / "results"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jobs.sqlite3"

    @property
    def api_key_set(self) -> set[str]:
        return {k.strip() for k in self.api_keys.split(",") if k.strip()}

    @property
    def auth_enabled(self) -> bool:
        return bool(self.api_key_set)

    def public_base(self) -> str:
        if self.public_base_url:
            return self.public_base_url.rstrip("/")
        return f"http://{self.host}:{self.port}"

    def ensure_dirs(self) -> None:
        """Create the runtime directories. Safe to call repeatedly."""
        for d in (self.data_dir, self.originals_dir, self.results_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    # Allow tests to redirect storage with ECG_DATA_DIR without import-order pain.
    override = os.environ.get("ECG_DATA_DIR")
    if override:
        s.data_dir = Path(override)
    return s
