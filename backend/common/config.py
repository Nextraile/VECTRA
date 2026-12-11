import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BACKEND_DIR / ".env")

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def _read_bool(name: str, default: bool) -> bool:
    value = os.getenv(name, str(default)).strip().lower()
    if value in ("true", "1", "t", "yes", "on"):
        return True
    if value in ("false", "0", "f", "no", "off"):
        return False
    raise ValueError(f"{name} must be a boolean value")


def _read_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def _read_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name)
    if raw is None:
        return list(default)

    values = [item.strip() for item in raw.split(",") if item.strip()]
    return values or list(default)


def _read_path(name: str, default: str) -> Path:
    path = Path(os.getenv(name, default)).expanduser()
    return path if path.is_absolute() else BACKEND_DIR / path


@dataclass(frozen=True)
class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "VECTRA")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = _read_bool("DEBUG", True)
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
    CHROMA_PATH: Path = _read_path("CHROMA_PATH", "data/chroma")
    RETRIEVAL_TOP_K: int = _read_int("RETRIEVAL_TOP_K", 5)
    CORS_ORIGINS: list[str] = field(
        default_factory=lambda: _read_list("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    )
    MAX_AUDIO_SIZE: int = _read_int("MAX_AUDIO_SIZE", 10 * 1024 * 1024)  # 10 MB
    MAX_CHUNK_SIZE: int = _read_int("MAX_CHUNK_SIZE", 1 * 1024 * 1024)  # 1 MB

    def validate(self) -> None:
        if not self.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is not configured")
        if self.RETRIEVAL_TOP_K < 1:
            raise ValueError("RETRIEVAL_TOP_K must be greater than zero")
        if self.MAX_AUDIO_SIZE <= 0:
            raise ValueError("MAX_AUDIO_SIZE must be greater than 0")
        if self.MAX_CHUNK_SIZE <= 0:
            raise ValueError("MAX_CHUNK_SIZE must be greater than 0")


settings = Settings()
