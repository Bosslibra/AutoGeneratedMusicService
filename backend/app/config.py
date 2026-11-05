"""Application configuration, read from environment variables / .env (prefix AGMS_)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGMS_", env_file=".env", extra="ignore")

    data_dir: Path = Field(default=Path("./data"), description="Root for the SQLite DB and media")
    static_dir: Path = Field(default=Path("./static"), description="Built frontend (served by the API)")
    log_level: str = "INFO"

    # --- background worker ---
    worker_enabled: bool = True
    worker_concurrency: int = 1  # parallel track pipelines; keep 1 for a single local GPU
    worker_poll_seconds: float = 1.0
    max_attempts: int = 3
    retry_backoff_seconds: int = 30

    # --- providers ---
    default_provider: str = "demo"
    acestep_url: str = "http://host.docker.internal:8001"
    acestep_api_key: str = ""
    acestep_timeout_seconds: int = 3600  # per track; a GTX 1070 may be slow
    demo_provider_enabled: bool = True

    # --- quality-control thresholds ---
    qc_min_duration_s: float = 30.0
    qc_max_duration_s: float = 600.0
    qc_max_clipping_ratio: float = 0.001  # fraction of samples at full scale
    qc_max_silence_ratio: float = 0.25
    qc_max_internal_silence_s: float = 6.0
    qc_min_lufs: float = -45.0
    qc_max_clicks: int = 8
    qc_similarity_warn: float = 0.93
    qc_similarity_reject: float = 0.985

    # --- release rules ---
    artwork_min_px: int = 1000  # hard floor: below this the image is too blurry to enlarge
    artwork_target_px: int = 3000  # exported cover is always at least this size (smaller ones are enlarged)
    single_max_tracks: int = 1
    ep_max_tracks: int = 6

    @property
    def db_path(self) -> Path:
        return self.data_dir / "db" / "agms.sqlite3"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path.as_posix()}"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"


@lru_cache
def get_settings() -> Settings:
    return Settings()
