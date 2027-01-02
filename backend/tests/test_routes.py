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
from service.stt import AudioValidationError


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
        patch("service.main.AnalyticsService"),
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
            "metadata": {
                "question": "Where is the podcast room?",
                "answer": "The podcast room is on Floor 1.",
                "source": "qa.csv",
            },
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
    ) as (_, fake_tts), TestClient(app) as client:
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
    assert data["references"] == [
        {
            "question": "Where is the podcast room?",
            "answer": "The podcast room is on Floor 1.",
            "source": "qa.csv",
            "image": None,
            "link": [],
        }
    ]

    fake_llm.generate_answer.assert_called_once()
    assert fake_llm.generate_answer.call_args.args[0] == (
        "Where is the podcast room?"
    )

    context = fake_llm.generate_answer.call_args.args[1]
    assert "Jawaban: The podcast room is on Floor 1." in context

    fake_tts.synthesize.assert_called_once_with(
        "The podcast room is on floor one."
    )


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
    assert data["references"] == []
    fake_llm.generate_answer.assert_not_called()
    assert mock_tts.synthesize.call_args.args[0] == data["text_answer"]


def test_answer_returns_references_even_when_unsure():
    """
    Include retrieved references even when Gemini returns an unsure answer.
    """
    fake_retriever = MagicMock()
    fake_retriever.search.return_value = [
        {
            "document": "Where is the server room?",
            "metadata": {
                "answer": "The server room is on Floor 1.",
                "source": "qa.csv",
            },
            "distance": 0.55,
        }
    ]

    fake_llm = MagicMock()
    fake_llm.generate_answer.return_value = AssistantResponse(
        confidence="unsure",
        text_answer="Maaf, saya tidak yakin.",
        text_tts="Maaf, saya tidak yakin.",
    )

    with _patched_pipeline(fake_retriever, fake_llm), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": "Where is the server room?"},
        )

    data = response.json()
    assert data["confidence"] == "unsure"
    assert data["references"] == [
        {
            "question": "Where is the server room?",
            "answer": "The server room is on Floor 1.",
            "source": "qa.csv",
            "image": None,
            "link": [],
        }
    ]
    assert "distance" not in data["references"][0]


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
    """
    Return 400 when uploaded bytes are not a valid audio stream.
    """
    with _patched_pipeline() as (mock_stt, _):
        mock_stt.validate_audio.side_effect = AudioValidationError(
            "Berkas audio tidak valid atau tidak didukung"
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
    assert response.json()["detail"] == "Berkas audio tidak valid atau tidak didukung"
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
    assert response.json()["detail"][0]["msg"] == "Teks tidak boleh kosong."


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
    assert response.json()["detail"][0]["msg"] == (
        "Pertanyaan tidak boleh kosong."
    )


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
    assert response.json()["detail"][0]["msg"] == (
        "Teks terlalu panjang. Maksimum 2000 karakter."
    )


def test_answer_rejects_missing_question():
    """
    Localize the validation error for a missing question field.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={},
        )

    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == "Kolom ini wajib diisi."


def test_answer_rejects_non_string_question():
    """
    Localize the validation error for a non-string question field.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": 123},
        )

    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == "Input harus berupa teks."


def test_unknown_route_returns_localized_not_found():
    """
    Localize the framework's default 404 response.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.get("/route-yang-tidak-ada")

    assert response.status_code == 404
    assert response.json() == {"detail": "Endpoint tidak ditemukan."}


def test_wrong_method_returns_localized_method_not_allowed():
    """
    Localize the framework's default 405 response.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post("/health")

    assert response.status_code == 405
    assert response.json() == {"detail": "Metode HTTP tidak diizinkan."}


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
        "Tipe berkas tidak didukung. Silakan unggah berkas audio."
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
        "Berkas audio yang diunggah kosong."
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
        "Berkas audio terlalu besar. Ukuran maksimum adalah 10 MB."
    )


def test_stt_returns_500_when_transcription_fails():
    """
    Return a localized 500 when transcription raises an unexpected error.
    """
    with _patched_pipeline() as (mock_stt, _):
        mock_stt.transcribe.side_effect = ValueError("decoder exploded")

        with TestClient(app) as client:
            response = client.post(
                "/api/stt",
                files={
                    "audio": (
                        "valid.wav",
                        _make_wav_bytes(),
                        "audio/wav",
                    )
                },
            )

    assert response.status_code == 500
    assert response.json()["detail"] == "Transkripsi suara gagal."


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


def test_answer_handles_retriever_failure():
    """
    Return an HTTP 500 when retrieval fails.
    """
    fake_retriever = MagicMock()
    fake_retriever.search.side_effect = RuntimeError(
        "ChromaDB connection failed"
    )

    with _patched_pipeline(fake_retriever) as (_, mock_tts), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": "Where is the podcast room?"},
        )

    assert response.status_code == 500
    mock_tts.synthesize.assert_not_called()


def test_answer_uses_cache_for_identical_question():
    """
    Serve the second identical request from cache without rerunning the pipeline.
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
    ) as (_, fake_tts), TestClient(app) as client:
        first = client.post(
            "/api/answer",
            json={"question": "Where is the podcast room?"},
        )
        second = client.post(
            "/api/answer",
            json={"question": "Where is the podcast room?"},
        )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["cached"] is False
    assert second.json()["cached"] is True
    assert second.json()["text_answer"] == first.json()["text_answer"]
    assert fake_retriever.search.call_count == 1
    assert fake_llm.generate_answer.call_count == 1
    assert fake_tts.synthesize.call_count == 1


def test_answer_cache_normalizes_question():
    """
    Treat case/whitespace variants as the same cached question.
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

    with _patched_pipeline(fake_retriever, fake_llm), TestClient(app) as client:
        first = client.post(
            "/api/answer",
            json={"question": "  Di Mana   Podcast?  "},
        )
        second = client.post(
            "/api/answer",
            json={"question": "di mana podcast?"},
        )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert fake_retriever.search.call_count == 1
    assert fake_llm.generate_answer.call_count == 1


def test_answer_does_not_cache_tts_fallback():
    """
    Re-run the pipeline when the previous response had no synthesized audio.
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

    calls = {"count": 0}

    def _sometimes_boom(_text: str):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("tts exploded")
        return (b"fake-wav-data", 1.0)

    with _patched_pipeline(fake_retriever, fake_llm, _sometimes_boom), TestClient(app) as client:
        first = client.post("/api/answer", json={"question": "Where is the podcast room?"})
        second = client.post("/api/answer", json={"question": "Where is the podcast room?"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["audio_base64"] == ""
    assert first.json()["cached"] is False
    assert second.json()["audio_base64"] != ""
    assert second.json()["cached"] is False
    assert fake_retriever.search.call_count == 2
    assert fake_llm.generate_answer.call_count == 2


def test_answer_cache_can_be_invalidated():
    """
    Remove a cached answer so the next request regenerates a fresh response.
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

    with _patched_pipeline(fake_retriever, fake_llm), TestClient(app) as client:
        first = client.post("/api/answer", json={"question": "Where is the podcast room?"})
        invalidation = client.post(
            "/api/answer/cache/invalidate",
            json={"question": "Where is the podcast room?"},
        )
        third = client.post("/api/answer", json={"question": "Where is the podcast room?"})

    assert first.json()["cached"] is False
    assert invalidation.status_code == 200
    assert invalidation.json() == {"deleted": True}
    assert third.json()["cached"] is False
    assert fake_retriever.search.call_count == 2
    assert fake_llm.generate_answer.call_count == 2


def test_answer_cache_invalidate_returns_false_for_missing_entry():
    """
    Report when no cache entry existed for the requested question.
    """
    with _patched_pipeline(), TestClient(app) as client:
        response = client.post(
            "/api/answer/cache/invalidate",
            json={"question": "Unknown question"},
        )

    assert response.status_code == 200
    assert response.json() == {"deleted": False}


def test_answer_cache_invalidate_requires_token_when_configured():
    """
    Reject invalidation requests without the configured token.
    """
    original = settings.ANSWER_CACHE_INVALIDATE_TOKEN
    settings.__dict__["ANSWER_CACHE_INVALIDATE_TOKEN"] = "secret"
    try:
        with _patched_pipeline(), TestClient(app) as client:
            missing = client.post(
                "/api/answer/cache/invalidate",
                json={"question": "Where is the podcast room?"},
            )
            wrong = client.post(
                "/api/answer/cache/invalidate",
                json={"question": "Where is the podcast room?"},
                headers={"X-Cache-Invalidate-Token": "wrong"},
            )
            ok = client.post(
                "/api/answer/cache/invalidate",
                json={"question": "Where is the podcast room?"},
                headers={"X-Cache-Invalidate-Token": "secret"},
            )

        # Non-ASCII header values can't be sent via httpx/TestClient, but the
        # server-side check must not 500 if such a value is received.
        import pytest as _pytest
        from fastapi import HTTPException

        from service.routes import _require_cache_invalidate_token

        with _pytest.raises(HTTPException) as exc:
            _require_cache_invalidate_token("s\u00e9cret")
        assert exc.value.status_code == 401
    finally:
        settings.__dict__["ANSWER_CACHE_INVALIDATE_TOKEN"] = original

    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert ok.status_code == 200
    assert ok.json() == {"deleted": False}


def test_answer_cache_clear_endpoint_clears_entries():
    """
    Clear all cached answers when requested.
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

    with _patched_pipeline(fake_retriever, fake_llm), TestClient(app) as client:
        first = client.post("/api/answer", json={"question": "Where is the podcast room?"})
        cleared = client.post("/api/answer/cache/clear")
        second = client.post("/api/answer", json={"question": "Where is the podcast room?"})

    assert first.json()["cached"] is False
    assert cleared.status_code == 200
    assert cleared.json() == {"deleted": True}
    assert second.json()["cached"] is False
    assert fake_retriever.search.call_count == 2


def test_answer_handles_llm_failure():
    """
    Return an HTTP 500 when answer generation fails.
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
    fake_llm.generate_answer.side_effect = RuntimeError(
        "Gemini API failed"
    )

    with _patched_pipeline(
        fake_retriever,
        fake_llm,
    ) as (_, mock_tts), TestClient(app) as client:
        response = client.post(
            "/api/answer",
            json={"question": "Where is the podcast room?"},
        )

    assert response.status_code == 500
    mock_tts.synthesize.assert_not_called()
