"""Central configuration loaded from environment / .env."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo layout: backend/app/core/config.py -> repo root is three levels up.
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Core ---
    secret_key: str = "dev-secret-key-change-me"
    access_token_expire_minutes: int = 4320
    database_url: str = "sqlite+aiosqlite:///" + str(
        REPO_ROOT / "storage" / "app.db"
    )
    cors_origins: str = "http://localhost:3000"
    encryption_master_key: str = ""

    # --- Files ---
    upload_dir: Path = REPO_ROOT / "storage" / "uploads"
    report_dir: Path = REPO_ROOT / "storage" / "reports"
    checkpoint_dir: Path = REPO_ROOT / "storage" / "checkpoints"
    max_upload_mb: int = 50

    # --- Execution ---
    agent_timeout_seconds: int = 300
    max_parallel_agent_steps: int = 4
    sandbox_timeout_seconds: int = 60
    max_plan_steps: int = 8

    # --- Rate limits ---
    rate_limit: int = 120

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
