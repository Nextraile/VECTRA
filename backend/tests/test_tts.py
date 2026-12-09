"""
Tests for Supertonic model loading and WAV synthesis durations.
"""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from service.tts import TTSService


def test_synthesize_fails_when_model_is_not_loaded():
    """
    Reject synthesis before the TTS engine is loaded.
    """
    service = TTSService()

    with pytest.raises(RuntimeError, match="TTS model has not been loaded"):
        service.synthesize("Halo, selamat datang.")


@patch("service.tts.TTS")
def test_load_model(mock_tts):
    """
    Initialize the engine and configured voice style.
    """
    mock_engine = MagicMock()
    mock_tts.return_value = mock_engine

    service = TTSService()
    service.load_model()

    mock_tts.assert_called_once_with(auto_download=True)
    mock_engine.get_voice_style.assert_called_once_with(voice_name="F1")
    assert service.tts is mock_engine


@patch("service.tts.TTS")
def test_synthesize_returns_wav_bytes_and_duration(mock_tts):
    """
    Return saved WAV bytes and a scalar synthesis duration.
    """
    mock_engine = MagicMock()
    mock_tts.return_value = mock_engine
    mock_engine.get_voice_style.return_value = MagicMock()

    # Simulate Supertonic's audio output.
    mock_engine.synthesize.return_value = (
        np.zeros((1, 1, 100), dtype=np.float32),
        1.75,
    )

    def fake_save_audio(wav, output_path):
        with open(output_path, "wb") as audio_file:
            audio_file.write(b"fake-wav-data")

    mock_engine.save_audio.side_effect = fake_save_audio

    service = TTSService()
    service.load_model()

    audio_bytes, duration = service.synthesize("Halo.")

    assert audio_bytes == b"fake-wav-data"
    assert duration == 1.75


@patch("service.tts.TTS")
def test_synthesize_sums_multi_chunk_durations(mock_tts):
    """
    Sum per-chunk duration values from Supertonic.
    """
    mock_engine = MagicMock()
    mock_tts.return_value = mock_engine
    mock_engine.get_voice_style.return_value = MagicMock()

    mock_engine.synthesize.return_value = (
        np.zeros((1, 1, 100), dtype=np.float32),
        np.array([0.5, 1.25]),
    )

    def fake_save_audio(wav, output_path):
        with open(output_path, "wb") as audio_file:
            audio_file.write(b"fake-wav-data")

    mock_engine.save_audio.side_effect = fake_save_audio

    service = TTSService()
    service.load_model()

    _, duration = service.synthesize("Halo.")

    assert duration == pytest.approx(1.75)
