"""
Pydantic request and response models for VECTRA API endpoints.

These models provide validation, aliases, and the JSON response contract shared
by the FastAPI routes and tests.
"""

from typing import Literal

from pydantic import AliasChoices, BaseModel, Field, field_validator


class STTResponse(BaseModel):
    """
    Transcription result containing detected language and recognized text.
    """
    language: str
    text: str


class AnswerRequest(BaseModel):
    """
    Validated answer request accepting question or legacy text input.
    """
    question: str = Field(
        min_length=1,
        max_length=2000,
        validation_alias=AliasChoices("question", "text"),
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        """
        Trim the question and reject empty or whitespace-only values.
        """
        value = value.strip()

        if not value:
            raise ValueError("Pertanyaan tidak boleh kosong.")

        return value


class Reference(BaseModel):
    """
    A knowledge-base entry retrieved as context for the generated answer.
    """
    question: str
    answer: str
    source: str
    image: str | None = None
    link: list[str] = Field(default_factory=list)


class AnswerResponse(BaseModel):
    """
    Answer payload containing confidence, text, duration, optional Base64 WAV,
    and the retrieved references the answer was based on.
    """
    confidence: Literal["confident", "unsure"]
    text_answer: str
    duration: float
    audio_base64: str
    references: list[Reference] = Field(default_factory=list)
    cached: bool = False


class CacheInvalidateResponse(BaseModel):
    """
    Result of a cache invalidation request.
    """
    deleted: bool


class LoginRequest(BaseModel):
    """
    Credentials for administrator login.
    """
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class LoginResponse(BaseModel):
    """
    JWT access token issued after a successful login.
    """
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user_id: int
    username: str
    role: Literal["admin", "superadmin"]


class AdminCreateRequest(BaseModel):
    """
    Payload for creating another administrator account.
    """
    username: str = Field(min_length=1, max_length=50)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["admin"] = "admin"


class AdminUserResponse(BaseModel):
    """
    Administrator account details returned by the user management endpoints.
    """
    id: int
    username: str
    email: str
    role: Literal["admin", "superadmin"]
