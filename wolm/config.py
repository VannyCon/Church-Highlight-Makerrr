"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DOWNLOADS_DIR = DATA_DIR / "downloads"
TRIMS_DIR = DATA_DIR / "trims"
TRANSCRIPTS_DIR = DATA_DIR / "transcripts"
HIGHLIGHTS_DIR = DATA_DIR / "highlights"
MODELS_DIR = DATA_DIR / "models"

load_dotenv(PROJECT_ROOT / ".env")


def ensure_data_dirs() -> None:
    for path in (
        DOWNLOADS_DIR,
        TRIMS_DIR,
        TRANSCRIPTS_DIR,
        HIGHLIGHTS_DIR,
        MODELS_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)


@dataclass
class AppConfig:
    openai_api_key: str
    google_api_key: str
    default_ai_backend: str
    default_whisper_model: str
    default_cloud_provider: str
    openai_model: str
    gemini_model: str

    @classmethod
    def from_env(cls) -> "AppConfig":
        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            google_api_key=os.getenv("GOOGLE_API_KEY", ""),
            default_ai_backend=os.getenv("DEFAULT_AI_BACKEND", "gemini"),
            default_whisper_model=os.getenv("DEFAULT_WHISPER_MODEL", "base"),
            default_cloud_provider=os.getenv("DEFAULT_CLOUD_PROVIDER", "openai"),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-flash-latest"),
        )


LANGUAGE_OPTIONS = {
    "Hiligaynon": "tl",
    "Tagalog": "tl",
    "English": "en",
}

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3"]
