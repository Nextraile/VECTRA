"""
Tests for Faster-Whisper transcription and unloaded-model validation.
"""

import io
import wave
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from service.stt import AudioValidationError, STTService


def _make_wav_bytes() -> bytes:
    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\x00\x00" * 1600)

    return buffer.getvalue()


def test_transcribe_returns_text_and_language():
    """
    Join segment text and return the detected language.
    """
    service = STTService()

    segment_1 = MagicMock()
    segment_1.text = "Hello"

    segment_2 = MagicMock()
    segment_2.text = "VECTRA"

    service.model = MagicMock()
    service.model.transcribe.return_value = (
        [segment_1, segment_2],
        SimpleNamespace(language="en"),
    )

    text, language = service.transcribe("sample.wav")

    assert text == "Hello VECTRA"
    assert language == "en"
    service.model.transcribe.assert_called_once_with(
        "sample.wav",
        beam_size=5,
        multilingual=True,
    )


def test_transcribe_fails_when_model_is_not_loaded():
    """
    Raise a clear runtime error before model loading.
    """
    service = STTService()

    try:
        service.transcribe("sample.wav")
        assert False, "Expected RuntimeError"
    except RuntimeError as error:
        assert str(error) == "Model STT belum dimuat"


def test_validate_audio_accepts_valid_wav(tmp_path):
    """
    Accept a well-formed WAV file with usable audio frames.
    """
    audio_path = tmp_path / "valid.wav"
    audio_path.write_bytes(_make_wav_bytes())

    service = STTService()
    service.validate_audio(str(audio_path))


def test_validate_audio_stops_after_first_usable_frame(monkeypatch):
    """
    Stop decoding as soon as one non-empty frame is found.
    """

    class FakeContainer:
        streams = SimpleNamespace(audio=[object()])

        def __enter__(self):
            return self

        def __exit__(self, *_exc_info):
            return False

        def decode(self, _stream):
            yield SimpleNamespace(samples=1)
            raise AssertionError("decoded beyond the first usable frame")

    monkeypatch.setattr(
        "service.stt.av.open",
        lambda *_args, **_kwargs: FakeContainer(),
    )

    STTService().validate_audio("ignored.wav")


def test_validate_audio_rejects_invalid_audio(tmp_path):
    """
    Reject bytes that cannot be decoded as an audio stream.
    """
    audio_path = tmp_path / "invalid.wav"
    audio_path.write_bytes(b"this is not a valid audio file")

    service = STTService()

    with pytest.raises(
        AudioValidationError,
        match="Berkas audio tidak valid atau tidak didukung",
    ):
        service.validate_audio(str(audio_path))
