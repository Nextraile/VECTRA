"""
Tests for Gemini answer generation and structured-output fallbacks.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from google.genai.errors import APIError

from service.llm import AssistantResponse, LLMService


@patch("service.llm.genai.Client")
def test_generate_answer_uses_structured_output(mock_client):
    """
    Pass the configured model and Pydantic output schema to Gemini.
    """
    client = MagicMock()
    parsed = AssistantResponse(
        confidence="confident",
        text_answer="Library answer.",
        text_tts="Library answer.",
    )
    client.models.generate_content.return_value.parsed = parsed
    mock_client.return_value = client

    with patch(
        "service.llm.settings",
        SimpleNamespace(
            GEMINI_API_KEY="test-key",
            GEMINI_MODEL="configured-gemini-model",
        ),
    ):
        service = LLMService()
        answer = service.generate_answer("Question?", "Library context.")

    assert answer == parsed

    call = client.models.generate_content.call_args
    assert call.kwargs["model"] == "configured-gemini-model"

    config = call.kwargs["config"]
    assert config.temperature == 0.0
    assert config.response_mime_type == "application/json"
    assert config.response_schema is AssistantResponse


@patch("service.llm.genai.Client")
def test_generate_answer_returns_unsure_on_invalid_response(mock_client):
    """
    Return a safe unsure response when Gemini provides no parsed answer.
    """
    client = MagicMock()
    response = MagicMock()
    response.parsed = None
    response.candidates = []
    client.models.generate_content.return_value = response
    mock_client.return_value = client

    with patch(
        "service.llm.settings",
        SimpleNamespace(
            GEMINI_API_KEY="test-key",
            GEMINI_MODEL="configured-gemini-model",
        ),
    ):
        service = LLMService()
        answer = service.generate_answer(
            "Where is the library?",
            "The library is on the first floor.",
        )

    assert isinstance(answer, AssistantResponse)
    assert answer.confidence == "unsure"
    assert "belum bisa menjawab" in answer.text_answer


@patch("service.llm.time.sleep")
@patch("service.llm.genai.Client")
def test_generate_answer_retries_on_rate_limit_then_succeeds(
    mock_client, mock_sleep
):
    """
    Retry transient rate limit errors and return the eventual answer.
    """
    client = MagicMock()
    parsed = AssistantResponse(
        confidence="confident",
        text_answer="Library answer.",
        text_tts="Library answer.",
    )
    success = MagicMock()
    success.parsed = parsed
    client.models.generate_content.side_effect = [
        APIError(429, {"error": {"message": "rate limited"}}),
        APIError(429, {"error": {"message": "rate limited"}}),
        success,
    ]
    mock_client.return_value = client

    with patch(
        "service.llm.settings",
        SimpleNamespace(
            GEMINI_API_KEY="test-key",
            GEMINI_MODEL="configured-gemini-model",
        ),
    ):
        service = LLMService()
        answer = service.generate_answer("Question?", "Library context.")

    assert answer == parsed
    assert client.models.generate_content.call_count == 3
    assert mock_sleep.call_count == 2


@patch("service.llm.time.sleep")
@patch("service.llm.genai.Client")
def test_generate_answer_does_not_retry_client_error(mock_client, mock_sleep):
    """
    Re-raise non-retryable client errors immediately.
    """
    client = MagicMock()
    client.models.generate_content.side_effect = APIError(
        400, {"error": {"message": "bad request"}}
    )
    mock_client.return_value = client

    with patch(
        "service.llm.settings",
        SimpleNamespace(
            GEMINI_API_KEY="test-key",
            GEMINI_MODEL="configured-gemini-model",
        ),
    ):
        service = LLMService()
        with pytest.raises(APIError):
            service.generate_answer("Question?", "Library context.")

    assert client.models.generate_content.call_count == 1
    mock_sleep.assert_not_called()


@patch("service.llm.time.sleep")
@patch("service.llm.genai.Client")
def test_generate_answer_raises_after_exhausting_retries(
    mock_client, mock_sleep
):
    """
    Re-raise the last error when every attempt is rate limited.
    """
    client = MagicMock()
    client.models.generate_content.side_effect = APIError(
        429, {"error": {"message": "rate limited"}}
    )
    mock_client.return_value = client

    with patch(
        "service.llm.settings",
        SimpleNamespace(
            GEMINI_API_KEY="test-key",
            GEMINI_MODEL="configured-gemini-model",
        ),
    ):
        service = LLMService()
        with pytest.raises(APIError):
            service.generate_answer("Question?", "Library context.")

    assert client.models.generate_content.call_count == 4
    assert mock_sleep.call_count == 3
