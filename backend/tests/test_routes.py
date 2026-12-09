"""
Integration-style FastAPI route tests for the answer and STT pipelines.

The tests patch application services and use TestClient to verify HTTP status,
payload shape, validation, graceful fallbacks, and shutdown cleanup.
"""

import base64
import io
import wave
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from common.config import settings
from service.llm import AssistantResponse
from service.main import app


@contextmanager
def _patched_pipeline(
    retriever: MagicMock | None = None,
    llm: MagicMock | None = None,
    synthesize=None,
):
    """
    Install mocked application services for one route-test context.
    """
    retriever = retriever or MagicMock()
    llm = llm or MagicMock()
    synthesize = synthesize or (lambda _text: (b"fake-wav-data", 1.0))

    with (
        patch("service.main.stt_service") as mock_stt,
        patch("service.main.tts_service") as mock_tts,
        patch("service.main.RetrieverService") as mock_retriever_class,
        patch("service.main.LLMService") as mock_llm_class,
    ):
        mock_tts.synthesize.side_effect = synthesize
        mock_retriever_class.return_value = retriever
        mock_llm_class.return_value = llm
        yield mock_stt, mock_tts

def _make_wav_bytes() -> bytes:
    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\x00\x00" * 1600)

    return buffer.getvalue()

def test_answer_returns_structured_payload():
    """
    Return confidence, display text, duration, and Base64 audio.
    """
    fake_retriever = MagicMock()
    fake_retriever.search.return_value = [
        {
            "document": "Where is the podcast room?",
            "metadata": {"answer": "The podcast room is on Floor 1."},
            "distance": 0.2,
        }
    ]

    fake_llm = MagicMock()
    fake_llm.generate_answer.return_value = AssistantResponse(
        confidence="confident",
        text_answer="The podcast room is on Floor 1.",
        text_tts="The podcast room is on floor one.",
    )

    with _patched_pipeline(
        fake_retriever,
        fake_llm,
        lambda _text: (b"fake-wav-data", 1.25),
    ), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": "Where is the podcast room?"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["confidence"] == "confident"
    assert data["text_answer"] == "The podcast room is on Floor 1."
    assert data["duration"] == 1.25
    assert base64.b64decode(data["audio_base64"]) == b"fake-wav-data"

    fake_llm.generate_answer.assert_called_once()
    context = fake_llm.generate_answer.call_args.args[1]
    assert "A: The podcast room is on Floor 1." in context


def test_answer_accepts_legacy_text_field():
    """
    Accept the legacy text request alias for question.
    """
    fake_retriever = MagicMock()
    fake_retriever.search.return_value = []

    with _patched_pipeline(fake_retriever), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"text": "Hello?"},
        )

    assert response.status_code == 200
    assert response.json()["confidence"] == "unsure"


def test_answer_returns_unsure_when_no_documents_found():
    """
    Return an unsure text answer without invoking Gemini on empty retrieval.
    """
    fake_retriever = MagicMock()
    fake_retriever.search.return_value = []

    fake_llm = MagicMock()

    with _patched_pipeline(
        fake_retriever,
        fake_llm,
        lambda _text: (b"fake-wav-data", 0.5),
    ) as (_, mock_tts), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": "Who won the football World Cup?"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["confidence"] == "unsure"
    assert "tidak menemukan" in data["text_answer"]
    assert data["duration"] == 0.5
    fake_llm.generate_answer.assert_not_called()
    assert mock_tts.synthesize.call_args.args[0] == data["text_answer"]


def test_stt_returns_transcribed_text_and_language():
    """
    Return language and text from a mocked STT service.
    """
    with _patched_pipeline() as (mock_stt, _):
        mock_stt.transcribe.return_value = ("Halo, selamat datang.", "id")

        with TestClient(app) as client:
            response = client.post(
                "/api/stt",
                files={
                    "audio": ("test.wav", _make_wav_bytes(), "audio/wav"),
                },
            )

    assert response.status_code == 200
    assert response.json() == {
        "language": "id",
        "text": "Halo, selamat datang.",
    }

    mock_stt.transcribe.assert_called_once()


def test_stt_rejects_invalid_audio_data():
    with _patched_pipeline() as (mock_stt, _):
        mock_stt.validate_audio.side_effect = ValueError(
            "Invalid or unsupported audio file"
        )

        with TestClient(app) as client:
            response = client.post(
                "/api/stt",
                files={
                    "audio": (
                        "corrupt.wav",
                        b"this is not a valid audio file",
                        "audio/wav",
                    )
                },
            )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or unsupported audio file"
    mock_stt.validate_audio.assert_called_once()
    mock_stt.transcribe.assert_not_called()

def test_answer_rejects_empty_question():
    """
    Reject an empty question with a 422 response.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": ""},
        )

    assert response.status_code == 422


def test_answer_rejects_whitespace_question():
    """
    Reject whitespace-only question text.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": "   "},
        )

    assert response.status_code == 422


def test_answer_rejects_overlong_question():
    """
    Enforce the 2,000-character question maximum.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": "a" * 2001},
        )

    assert response.status_code == 422


def test_stt_rejects_non_audio_file():
    """
    Reject uploads whose content type is not audio.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/stt",
            files={
                "audio": (
                    "document.txt",
                    b"This is not audio.",
                    "text/plain",
                )
            },
        )

    assert response.status_code == 415
    assert response.json()["detail"] == (
        "Unsupported file type. Please upload an audio file."
    )


def test_stt_rejects_empty_audio_file():
    """
    Reject zero-byte audio uploads.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/stt",
            files={
                "audio": (
                    "empty.wav",
                    b"",
                    "audio/wav",
                )
            },
        )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Uploaded audio file is empty."
    )


def test_stt_rejects_oversized_audio_file():
    """
    Reject uploads beyond the configured byte limit.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/stt",
            files={
                "audio": (
                    "large.wav",
                    b"a" * (settings.MAX_AUDIO_SIZE + 1),
                    "audio/wav",
                )
            },
        )

    assert response.status_code == 413
    assert response.json()["detail"] == (
        "Audio file is too large. Maximum size is 10 MB."
    )


def test_answer_returns_text_when_tts_fails():
    """
    Preserve the text answer when speech synthesis raises an exception.
    """
    fake_retriever = MagicMock()
    fake_retriever.search.return_value = [
        {
            "document": "Where is the podcast room?",
            "metadata": {"answer": "The podcast room is on Floor 1."},
            "distance": 0.2,
        }
    ]

    fake_llm = MagicMock()
    fake_llm.generate_answer.return_value = AssistantResponse(
        confidence="confident",
        text_answer="The podcast room is on Floor 1.",
        text_tts="The podcast room is on floor one.",
    )

    def _boom(_text: str):
        raise RuntimeError("tts exploded")

    with _patched_pipeline(fake_retriever, fake_llm, _boom), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": "Where is the podcast room?"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["confidence"] == "confident"
    assert data["text_answer"] == "The podcast room is on Floor 1."
    assert data["duration"] == 0.0
    assert data["audio_base64"] == ""


def test_lifespan_cleans_up_services():
    """
    Release model and client references after the application lifespan exits.
    """
    fake_retriever = MagicMock()
    fake_llm = MagicMock()
    fake_llm.client = MagicMock()

    with (
        patch("service.main.stt_service") as mock_stt,
        patch("service.main.tts_service") as mock_tts,
        patch("service.main.RetrieverService", return_value=fake_retriever),
        patch("service.main.LLMService", return_value=fake_llm),
    ):
        with TestClient(app):
            pass

        assert mock_stt.model is None
        assert mock_tts.tts is None
        assert mock_tts.voice_style is None
        assert fake_llm.client is None
        assert fake_retriever.client is None
        assert fake_retriever.collection is None
