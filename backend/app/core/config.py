from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE)

    database_url: str  # the owner: migrations and the command line
    platform_database_url: str | None = None  # the owner pages, the same way
    app_database_url: str | None = None  # the web app, with few rights: python -m app.cli setup-app-user
    jwt_secret: str = Field(min_length=32)  # random, for example: secrets.token_urlsafe(48)
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    refresh_grace_seconds: int = 10  # two tabs may send the same refresh token at the same moment
    owner_session_hours: int = 8
    trial_requests_per_ip: int = 5   # in 5 minutes
    session_max_days: int = 30       # after this a new login is needed, even with daily use
    login_failures_per_ip: int = 30  # failed logins from one address in 5 minutes, then 429
    password_checks_at_once: int = 4  # each check uses 64 MB of memory
    lockout_attempts: int = 5
    lockout_minutes: int = 15
    cookie_secure: bool = True
    office_timezone: str = "Asia/Hebron"
    storage_dir: Path = BACKEND_DIR / "storage"
    frontend_dir: Path = BACKEND_DIR.parent / "frontend"
    max_upload_mb: int = 20
    max_json_kb: int = 1024          # any request that is not a file upload
    office_storage_mb: int = 5120    # all files of one office, deleted ones included
    min_free_disk_mb: int = 1024     # uploads stop before the disk is full
    slow_request_seconds: float = 2  # slower requests are written to the log
    docs_enabled: bool = False       # /docs and /openapi.json: only while developing


settings = Settings()