"""Application configuration loaded from environment / .env file."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

load_dotenv(BACKEND_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str
    token_expire_minutes: int
    media_root: Path
    max_upload_mb: int
    cors_origins: tuple[str, ...]
    app_name: str
    max_video_upload_mb: int = 200
    max_video_duration_seconds: int = 600


def _build_database_url() -> str:
    url = URL.create(
        drivername="mysql+pymysql",
        username=os.getenv("DB_USER", "photoalbum_app"),
        password=os.getenv("DB_PASSWORD", ""),
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=_int("DB_PORT", 3306),
        database=os.getenv("DB_NAME", "photoalbum"),
        query={"charset": "utf8mb4"},
    )
    return url.render_as_string(hide_password=False)


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        media_root = Path(os.getenv("MEDIA_ROOT", str(BACKEND_DIR / "media")))
        if not media_root.is_absolute():
            media_root = (BACKEND_DIR / media_root).resolve()
        origins = tuple(
            o.strip()
            for o in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
            ).split(",")
            if o.strip()
        )
        _settings = Settings(
            database_url=_build_database_url(),
            secret_key=os.getenv("SECRET_KEY", "change-me-in-production"),
            token_expire_minutes=_int("TOKEN_EXPIRE_MINUTES", 60 * 24 * 7),
            media_root=media_root,
            max_upload_mb=_int("MAX_UPLOAD_MB", 30),
            cors_origins=origins,
            app_name=os.getenv("APP_NAME", "MeMenTos"),
            max_video_upload_mb=max(1, _int("MAX_VIDEO_UPLOAD_MB", 200)),
            max_video_duration_seconds=max(1, _int("MAX_VIDEO_DURATION_SECONDS", 600)),
        )
    return _settings


settings = get_settings()
