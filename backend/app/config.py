"""
EchoScan Edge – Configuration
Centralised settings loaded from environment variables or .env file.
All tuneable parameters live here so no magic numbers are scattered
across the codebase.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ── Application ──────────────────────────────────────────────────────────
    APP_NAME: str = "EchoScan Edge API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # ── Server ───────────────────────────────────────────────────────────────
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # ── CORS ─────────────────────────────────────────────────────────────────
    # Comma-separated list of allowed origins.  "*" for open dev access.
    CORS_ORIGINS: str = "*"

    # ── File Storage ─────────────────────────────────────────────────────────
    UPLOAD_DIR: Path = Path("uploads")
    MAX_UPLOAD_SIZE_MB: int = 10          # Reject files larger than this
    ALLOWED_AUDIO_EXTENSIONS: set = {".wav"}

    # ── Audio Preprocessing ───────────────────────────────────────────────────
    TARGET_SAMPLE_RATE: int = 16_000      # Hz – target after resampling
    TOP_DB: float = 30.0                  # dB threshold for silence trimming

    # ── Feature Extraction ───────────────────────────────────────────────────
    N_MFCC: int = 13                      # Number of MFCC coefficients
    N_FFT: int = 2048                     # FFT window size
    HOP_LENGTH: int = 512                 # Hop length for STFT
    N_MELS: int = 128                     # Mel filterbank bands

    # ── Model ────────────────────────────────────────────────────────────────
    # Set to "mock" for the placeholder classifier.
    # Set to "tensorflow" once the real model is trained.
    MODEL_BACKEND: str = "mock"
    TF_MODEL_PATH: Path = Path("app/ml/saved_model")

    # ── Session ──────────────────────────────────────────────────────────────
    SESSION_TTL_SECONDS: int = 3600       # Inspection sessions expire after 1 h

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    @property
    def cors_origins_list(self) -> list[str]:
        """Return CORS_ORIGINS as a proper Python list."""
        return [o.strip() for o in self.CORS_ORIGINS.split(",")]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached Settings singleton.
    Use FastAPI's Depends(get_settings) for dependency injection.
    """
    return Settings()
