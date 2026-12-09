"""
Tests for environment-backed settings validation and CORS overrides.
"""

import pytest

from common.config import Settings


def test_validate_requires_gemini_api_key():
    """
    Reject configuration that omits the required Gemini credential.
    """
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Settings(GEMINI_API_KEY="").validate()


@pytest.mark.parametrize("top_k", [0, -1])
def test_validate_requires_positive_retrieval_top_k(top_k):
    """
    Require RETRIEVAL_TOP_K to be a positive integer.
    """
    with pytest.raises(ValueError, match="RETRIEVAL_TOP_K"):
        Settings(GEMINI_API_KEY="test-key", RETRIEVAL_TOP_K=top_k).validate()


@pytest.mark.parametrize(
    "field_name",
    ["MAX_AUDIO_SIZE", "MAX_CHUNK_SIZE"],
)
def test_validate_requires_positive_size_limits(field_name):
    """
    Reject non-positive audio upload size limits.
    """
    with pytest.raises(ValueError, match=field_name):
        Settings(
            GEMINI_API_KEY="test-key",
            **{field_name: 0},
        ).validate()


def test_cors_origins_can_be_overridden():
    """
    Preserve an explicitly configured CORS origin list.
    """
    settings = Settings(
        GEMINI_API_KEY="test-key",
        CORS_ORIGINS=["http://localhost:5173"],
    )

    assert settings.CORS_ORIGINS == ["http://localhost:5173"]
