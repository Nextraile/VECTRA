"""
Supertonic text-to-speech synthesis service.

The service loads a configured voice style and writes synthesized audio to a
temporary WAV file before returning WAV bytes and duration.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from supertonic import TTS

from common.config import settings


class TTSService:
    """
    Load Supertonic and synthesize speech with a configured voice and language.
    """
    def __init__(self):
        """
        Create an unloaded service instance.
        """
        self.tts = None
        self.voice_style = None

    def load_model(self):
        """
        Download/load the engine and resolve the configured voice style.
        """
        self.tts = TTS(auto_download=True)
        self.voice_style = self.tts.get_voice_style(
            voice_name=settings.TTS_VOICE
        )

    def synthesize(self, text: str) -> tuple[bytes, float]:
        """
        Synthesize text and return WAV bytes plus the total duration in seconds.
        """
        if self.tts is None or self.voice_style is None:
            raise RuntimeError("Model TTS belum dimuat")

        wav, duration = self.tts.synthesize(
            text,
            voice_style=self.voice_style,
            lang=settings.TTS_LANGUAGE,
        )

        # Supertonic may return a scalar duration or a per-chunk array.
        duration_array = np.atleast_1d(
            np.asarray(duration, dtype=np.float32)
        ).reshape(-1)
        duration_seconds = (
            float(duration_array.sum()) if duration_array.size else 0.0
        )

        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "speech.wav"

            self.tts.save_audio(wav, str(output_path))

            return output_path.read_bytes(), duration_seconds
