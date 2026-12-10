"""
Gemini-backed answer generation with structured Pydantic output.

The service sends retrieved library context and a user question to Gemini,
enforcing a confident/unsure response shape and a fallback for invalid output.
"""

import logging
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel

from common.config import settings
from service.messages import UNSURE_LLM_FAILURE

logger = logging.getLogger(__name__)


class AssistantResponse(BaseModel):
    """
    Structured Gemini answer containing display text, TTS text, and confidence.
    """
    confidence: Literal["confident", "unsure"]
    text_answer: str
    text_tts: str


SYSTEM_INSTRUCTION = """
Kamu adalah VECTRA, asisten perpustakaan Universitas Diponegoro berbasis suara.

ATURAN:
1. Jawablah pertanyaan hanya dengan menggunakan data perpustakaan yang disediakan.
2. Jangan gunakan pengetahuan dari luar untuk melengkapi informasi yang kurang.
3. Isi "confidence" dengan "confident" jika data benar-benar menjawab pertanyaan,
   atau "unsure" jika data tidak relevan atau tidak memadai.
4. Isi "text_answer" dengan jawaban yang akan ditampilkan di layar pengguna.
5. Isi "text_tts" dengan isi yang sama seperti "text_answer", tetapi tuliskan angka,
   simbol, dan singkatan dalam bentuk kata agar terdengar natural saat diucapkan.
6. Jangan pernah mengarang informasi mengenai perpustakaan.
7. Berikan jawaban yang ringkas dan SELALU jawab dalam Bahasa Indonesia, apa pun
   bahasa pertanyaan pengguna.
"""


class LLMService:
    """
    Create and use a Google Gemini client for library answers.
    """
    def __init__(self):
        """
        Validate configuration and initialize the Gemini client.
        """
        if not settings.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY belum dikonfigurasi.")

        self.client = genai.Client(
            api_key=settings.GEMINI_API_KEY
        )

    def generate_answer(self, question: str, context: str) -> AssistantResponse:
        """
        Generate a structured answer from the question and retrieved context.
        """
        prompt = f"""DATA PERPUSTAKAAN:
{context}

PERTANYAAN PENGGUNA:
{question}
"""

        response = self.client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=AssistantResponse,
                temperature=0.0,
                system_instruction=SYSTEM_INSTRUCTION,
            ),
        )

        parsed = response.parsed

        if isinstance(parsed, AssistantResponse):
            return parsed

        # Safety blocks or malformed structured output should not surface as a
        # server fault. Fall back to an unsure answer so the caller can still
        # respond gracefully.
        logger.warning(
            "Gemini returned no structured answer (parsed=%r, finish_reason=%s)",
            parsed,
            getattr(response.candidates[0], "finish_reason", None)
            if response.candidates
            else None,
        )
        return AssistantResponse(
            confidence="unsure",
            text_answer=UNSURE_LLM_FAILURE,
            text_tts=UNSURE_LLM_FAILURE,
        )
