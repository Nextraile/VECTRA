"""
Faster-Whisper speech-to-text service.

The model is lazy-loaded during application startup and transcribes temporary
audio files into text plus a detected-language code.
"""

import av

from common.config import settings


class AudioValidationError(ValueError):
    """
    Raised when an uploaded file cannot be validated as an audio stream.
    """


class STTService:
    """
    Load and run a Faster-Whisper model for audio transcription.
    """
    def __init__(self):
        """
        Create an unloaded service instance.
        """
        self.model = None

    def load_model(self):
        """
        Load Faster-Whisper using configured model, device, and precision.
        """
        from faster_whisper import WhisperModel

        self.model = WhisperModel(
            settings.STT_MODEL,
            device=settings.STT_DEVICE,
            compute_type=settings.STT_COMPUTE_TYPE,
        )

    def transcribe(self, audio_path: str) -> tuple[str, str]:
        """
        Transcribe an audio file and join recognized segments into one text.
        """
        if self.model is None:
            raise RuntimeError("Model STT belum dimuat")

        segments, info = self.model.transcribe(
            audio_path,
            beam_size=5,
            multilingual=True,
        )

        text = " ".join(segment.text.strip() for segment in segments)

        return text, info.language

    def validate_audio(self, audio_path: str) -> None:
        """
        Decode until the first usable frame and reject files without audio.
        """
        try:
            with av.open(audio_path, mode="r") as container:
                audio_streams = container.streams.audio

                if not audio_streams:
                    raise AudioValidationError("Aliran audio tidak ditemukan")

                has_audio = False

                # Stop after the first usable frame; transcription decodes the
                # file again, so decoding the whole stream here doubles the cost.
                for frame in container.decode(audio_streams[0]):
                    if frame.samples > 0:
                        has_audio = True
                        break

                if not has_audio:
                    raise AudioValidationError("Frame audio tidak ditemukan")

        except (av.error.FFmpegError, OSError) as exc:
            raise AudioValidationError(
                "Berkas audio tidak valid atau tidak didukung"
            ) from exc
