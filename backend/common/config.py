"""
Application configuration loaded from environment variables.

This module establishes backend paths, .env loading, typed environment readers,
default settings, and startup validation for all VECTRA services.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Define the backend directory based on the location of this config file
BACKEND_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from the .env file located in the backend directory
load_dotenv(BACKEND_DIR / ".env")

# Default CORS origins for development purposes
DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
MAX_RETRIEVAL_DISTANCE = 2.0

# Read a boolean environment variable and reject values outside the accepted set.
def _read_bool(name: str, default: bool) -> bool:
    """
    Parse a truthy/falsy environment string or return a typed default.
    """
    value = os.getenv(name, str(default)).strip().lower()
    if value in ("true", "1", "t", "yes", "on"):
        return True
    if value in ("false", "0", "f", "no", "off"):
        return False
    raise ValueError(f"Nilai {name} harus berupa boolean.")

# Read and validate an integer environment variable.
def _read_int(name: str, default: int) -> int:
    """
    Convert an environment value to an integer and report the setting name on failure.
    """
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"Nilai {name} harus berupa bilangan bulat.") from exc

# Read and validate a floating-point environment variable.
def _read_float(name: str, default: float) -> float:
    """
    Convert an environment value to a float and report the setting name on failure.
    """
    try:
        return float(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"Nilai {name} harus berupa angka.") from exc

# Read a comma-separated environment variable as a list.
def _read_list(name: str, default: list[str]) -> list[str]:
    """
    Split a comma-separated environment value into trimmed, non-empty entries.
    """
    raw = os.getenv(name)
    if raw is None:
        return list(default)

    values = [item.strip() for item in raw.split(",") if item.strip()]
    return values or list(default)

# Resolve a relative path from the backend directory and expand user directories.
def _read_path(name: str, default: str) -> Path:
    """
    Convert a configured path to an absolute Path under BACKEND_DIR when needed.
    """
    path = Path(os.getenv(name, default)).expanduser()
    return path if path.is_absolute() else BACKEND_DIR / path


# Resolve once at import time, like every other setting in this module.
_DEFAULT_CHROMA_PATH = _read_path("CHROMA_PATH", "data/chroma")
_DEFAULT_ADMIN_AUDIT_LOG_PATH = _read_path(
    "ADMIN_AUDIT_LOG_PATH",
    "data/logs/admin_actions.log",
)
_DEFAULT_IMAGE_UPLOAD_DIR = _read_path("IMAGE_UPLOAD_DIR", "data/images")


@dataclass(frozen=True)
class Settings:
    """
    Typed, immutable application settings populated at module import time.
    """
    APP_NAME: str = os.getenv("APP_NAME", "VECTRA")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = _read_bool("DEBUG", False)
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    STT_MODEL: str = os.getenv("STT_MODEL", "small")
    STT_DEVICE: str = os.getenv("STT_DEVICE", "auto")
    STT_COMPUTE_TYPE: str = os.getenv("STT_COMPUTE_TYPE", "int8")
    TTS_VOICE: str = os.getenv("TTS_VOICE", "F1")
    TTS_LANGUAGE: str = os.getenv("TTS_LANGUAGE", "id")
    EMBEDDING_MODEL: str = os.getenv(
        "EMBEDDING_MODEL",
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )
    CHROMA_PATH: Path = _DEFAULT_CHROMA_PATH
    RETRIEVAL_TOP_K: int = _read_int("RETRIEVAL_TOP_K", 5)
    RETRIEVAL_MAX_DISTANCE: float = _read_float(
        "RETRIEVAL_MAX_DISTANCE",
        0.6,
    )
    ANSWER_CACHE_ENABLED: bool = _read_bool("ANSWER_CACHE_ENABLED", True)
    ANSWER_CACHE_MAXSIZE: int = _read_int("ANSWER_CACHE_MAXSIZE", 128)
    ANSWER_CACHE_TTL_SECONDS: int = _read_int("ANSWER_CACHE_TTL_SECONDS", 3600)
    ANSWER_CACHE_MAX_ENTRY_BYTES: int = _read_int(
        "ANSWER_CACHE_MAX_ENTRY_BYTES",
        2_000_000,
    )
    ANSWER_CACHE_MAX_TOTAL_BYTES: int = _read_int(
        "ANSWER_CACHE_MAX_TOTAL_BYTES",
        64_000_000,
    )
    ANSWER_CACHE_INVALIDATE_TOKEN: str = os.getenv(
        "ANSWER_CACHE_INVALIDATE_TOKEN",
        "",
    )
    CORS_ORIGINS: list[str] = field(
        default_factory=lambda: _read_list("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    )
    MAX_AUDIO_SIZE: int = _read_int("MAX_AUDIO_SIZE", 10 * 1024 * 1024)  # 10 MB
    MAX_CHUNK_SIZE: int = _read_int("MAX_CHUNK_SIZE", 1 * 1024 * 1024)  # 1 MB
    DATABASE_HOST: str = os.getenv("DATABASE_HOST", "postgres")
    DATABASE_PORT: int = _read_int("DATABASE_PORT", 5432)
    DATABASE_NAME: str = os.getenv("DATABASE_NAME", "vectra")
    DATABASE_USER: str = os.getenv("DATABASE_USER", "vectra")
    DATABASE_PASSWORD: str = os.getenv("DATABASE_PASSWORD", "")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "")
    JWT_TTL_SECONDS: int = _read_int("JWT_TTL_SECONDS", 3600)
    ADMIN_AUDIT_LOG_PATH: Path = _DEFAULT_ADMIN_AUDIT_LOG_PATH
    IMAGE_UPLOAD_DIR: Path = _DEFAULT_IMAGE_UPLOAD_DIR
    MAX_IMAGE_SIZE: int = _read_int("MAX_IMAGE_SIZE", 5 * 1024 * 1024)

    def validate(self) -> None:
        """
        Check settings that are required for safe application startup.
        """
        if not self.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY belum dikonfigurasi.")
        if self.RETRIEVAL_TOP_K < 1:
            raise ValueError("RETRIEVAL_TOP_K harus lebih besar dari nol.")
        if not 0.0 <= self.RETRIEVAL_MAX_DISTANCE <= MAX_RETRIEVAL_DISTANCE:
            raise ValueError(
                "RETRIEVAL_MAX_DISTANCE harus bernilai antara "
                f"0 dan {MAX_RETRIEVAL_DISTANCE:g}."
            )
        if self.ANSWER_CACHE_MAXSIZE < 0:
            raise ValueError("ANSWER_CACHE_MAXSIZE tidak boleh negatif.")
        if self.ANSWER_CACHE_TTL_SECONDS < 0:
            raise ValueError("ANSWER_CACHE_TTL_SECONDS tidak boleh negatif.")
        if self.ANSWER_CACHE_MAX_ENTRY_BYTES < 0:
            raise ValueError("ANSWER_CACHE_MAX_ENTRY_BYTES tidak boleh negatif.")
        if self.ANSWER_CACHE_MAX_TOTAL_BYTES < 0:
            raise ValueError("ANSWER_CACHE_MAX_TOTAL_BYTES tidak boleh negatif.")
        if self.MAX_AUDIO_SIZE <= 0:
            raise ValueError("MAX_AUDIO_SIZE harus lebih besar dari nol.")
        if self.MAX_CHUNK_SIZE <= 0:
            raise ValueError("MAX_CHUNK_SIZE harus lebih besar dari nol.")
        if self.JWT_TTL_SECONDS <= 0:
            raise ValueError("JWT_TTL_SECONDS harus lebih besar dari nol.")
        if self.MAX_IMAGE_SIZE <= 0:
            raise ValueError("MAX_IMAGE_SIZE harus lebih besar dari nol.")


settings = Settings()
