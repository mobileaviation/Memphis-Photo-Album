"""Application configuration loaded from environment / .env file."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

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


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _public_base_url() -> str:
    return os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")


def _mail_domain(public_base_url: str) -> str:
    host = urlparse(public_base_url).hostname if public_base_url else ""
    return host or "localhost"


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str
    token_expire_minutes: int
    media_root: Path
    face_model_dir: Path
    face_match_threshold: float
    max_upload_mb: int
    cors_origins: tuple[str, ...]
    app_name: str
    max_video_upload_mb: int = 200
    max_video_duration_seconds: int = 600
    public_base_url: str = ""
    mail_from: str = ""
    mail_reply_to: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: str = "starttls"
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_timeout_seconds: int = 15
    face_auto_confirm_threshold: float = 0.70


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
        face_model_dir = Path(os.getenv("FACE_MODEL_DIR", str(BACKEND_DIR / "models")))
        if not face_model_dir.is_absolute():
            face_model_dir = (BACKEND_DIR / face_model_dir).resolve()
        origins = tuple(
            o.strip()
            for o in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
            ).split(",")
            if o.strip()
        )
        public_base_url = _public_base_url()
        mail_domain = _mail_domain(public_base_url)
        match_threshold = min(0.99, max(0.0, _float("FACE_MATCH_THRESHOLD", 0.363)))
        # Automatic labels are only safe for clearly stronger matches. Keep the
        # auto-confirm threshold at or above the suggestion threshold.
        auto_confirm_threshold = min(0.99, max(match_threshold, _float("FACE_AUTO_CONFIRM_THRESHOLD", 0.70)))
        _settings = Settings(
            database_url=_build_database_url(),
            secret_key=os.getenv("SECRET_KEY", "change-me-in-production"),
            token_expire_minutes=_int("TOKEN_EXPIRE_MINUTES", 60 * 24 * 7),
            media_root=media_root,
            face_model_dir=face_model_dir,
            face_match_threshold=match_threshold,
            face_auto_confirm_threshold=auto_confirm_threshold,
            max_upload_mb=_int("MAX_UPLOAD_MB", 30),
            cors_origins=origins,
            app_name=os.getenv("APP_NAME", "MeMenTos"),
            max_video_upload_mb=max(1, _int("MAX_VIDEO_UPLOAD_MB", 200)),
            max_video_duration_seconds=max(1, _int("MAX_VIDEO_DURATION_SECONDS", 600)),
            public_base_url=public_base_url,
            mail_from=os.getenv("MAIL_FROM", f"MeMenTos <mementos@{mail_domain}>").strip(),
            mail_reply_to=os.getenv("MAIL_REPLY_TO", f"mementos@{mail_domain}").strip(),
            smtp_host=os.getenv("SMTP_HOST", "").strip(),
            smtp_port=max(1, _int("SMTP_PORT", 587)),
            smtp_security=os.getenv("SMTP_SECURITY", "starttls").strip().lower() or "starttls",
            smtp_username=os.getenv("SMTP_USERNAME", "").strip(),
            smtp_password=os.getenv("SMTP_PASSWORD", ""),
            smtp_timeout_seconds=max(3, _int("SMTP_TIMEOUT_SECONDS", 15)),
        )
    return _settings


settings = get_settings()
