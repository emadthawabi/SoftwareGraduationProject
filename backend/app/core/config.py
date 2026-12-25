from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE)

    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    lockout_attempts: int = 5
    lockout_minutes: int = 15
    cookie_secure: bool = True
    office_timezone: str = "Asia/Hebron"
    storage_dir: Path = BACKEND_DIR / "storage"
    frontend_dir: Path = BACKEND_DIR.parent / "frontend"
    max_upload_mb: int = 20


settings = Settings()