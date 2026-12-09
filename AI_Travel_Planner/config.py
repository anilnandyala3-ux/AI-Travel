"""Application configuration for the AI Travel Planner."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Centralized configuration loaded from environment variables."""

    APP_NAME = "VoyageAI — Multi-Agent Travel Planner"
    APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
    DEBUG = _env_bool("FLASK_DEBUG")
    DATA_ENCRYPTION_KEY = os.getenv("DATA_ENCRYPTION_KEY", "").strip()
    ADMIN_EMAILS = frozenset(
        email.strip().lower()
        for email in os.getenv("ADMIN_EMAILS", "").split(",")
        if email.strip()
    )
    SESSION_TTL_SECONDS = max(300, int(os.getenv("SESSION_TTL_SECONDS", "28800")))
    SECURE_COOKIES = _env_bool(
        "SECURE_COOKIES",
        default=APP_ENV == "production",
    )
    FORCE_HTTPS = _env_bool(
        "FORCE_HTTPS",
        default=APP_ENV == "production",
    )
    CORS_ORIGINS = tuple(
        origin.strip().rstrip("/")
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:4173,http://127.0.0.1:4173",
        ).split(",")
        if origin.strip()
    )

    # Database configuration
    _raw_db_path = os.getenv("DATABASE_PATH", "instance/travel.db")
    DATABASE_PATH = (
        Path(_raw_db_path)
        if Path(_raw_db_path).is_absolute()
        else BASE_DIR / _raw_db_path
    )

    # LLM configuration
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto").strip().lower()
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
    LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
    LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))

    # Map & Geocoding configuration
    GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    NOMINATIM_USER_AGENT = os.getenv(
        "NOMINATIM_USER_AGENT", "AI_Travel_Planner/1.0 (educational-multi-agent-app)"
    )

    @classmethod
    def get_active_llm_provider(cls) -> str | None:
        """Return the configured active LLM provider ('groq' or 'openai'), or None."""
        pref = cls.LLM_PROVIDER
        if pref == "groq":
            return "groq" if cls._is_valid_key(cls.GROQ_API_KEY) else None
        if pref == "openai":
            return "openai" if cls._is_valid_key(cls.OPENAI_API_KEY) else None
        # 'auto' mode: prefer Groq first, then OpenAI
        if cls._is_valid_key(cls.GROQ_API_KEY):
            return "groq"
        if cls._is_valid_key(cls.OPENAI_API_KEY):
            return "openai"
        return None

    @staticmethod
    def _is_valid_key(value: str) -> bool:
        """Check whether an API key looks populated (not empty or placeholder)."""
        if not value:
            return False
        lowered = value.lower()
        return not (
            lowered.startswith("your_")
            or lowered.endswith("_here")
            or lowered in {"none", "null", "changeme"}
        )

    @classmethod
    def get_provider_status(cls) -> dict:
        """Return safe status metadata without exposing secret key values."""
        active = cls.get_active_llm_provider()
        return {
            "configured": active is not None,
            "active_provider": active,
            "active_model": (
                cls.GROQ_MODEL
                if active == "groq"
                else (cls.OPENAI_MODEL if active == "openai" else None)
            ),
            "groq_configured": cls._is_valid_key(cls.GROQ_API_KEY),
            "openai_configured": cls._is_valid_key(cls.OPENAI_API_KEY),
            "map_provider": "google_maps" if cls.GOOGLE_MAPS_API_KEY else "openstreetmap",
        }
