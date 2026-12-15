"""
HTTP API routes for speech transcription and library answer generation.

This module validates uploads and request bodies, runs blocking ML work in
thread pools, formats retrieved context, and converts TTS audio to Base64.
"""

import base64
import logging
import os
import tempfile
from contextlib import suppress
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from common.config import settings
from service.llm import AssistantResponse
from service.messages import UNSURE_NO_DOCUMENTS
from service.schemas import (
    AnswerRequest,
    AnswerResponse,
    Reference,
    STTResponse,
)
from service.stt import AudioValidationError

router = APIRouter()
logger = logging.getLogger(__name__)


def format_context(results: list[dict]) -> str:
    """
    Format retrieved documents and optional answers into prompt context.
    """
    parts = []

    for result in results:
        metadata = result.get("metadata") or {}

        if "answer" in metadata:
            parts.append(
                f"Pertanyaan: {result['document']}\nJawaban: {metadata['answer']}"
            )
        else:
            parts.append(result["document"])

    return "\n\n".join(parts)


def build_references(results: list[dict]) -> list[Reference]:
    """
    Convert retrieved documents into the reference entries returned to clients.
    """
    references = []

    for result in results:
        metadata = result.get("metadata") or {}
        references.append(
            Reference(
                question=result.get("document", ""),
                answer=metadata.get("answer", ""),
                source=metadata.get("source", ""),
            )
        )

    return references


@router.post("/api/stt", response_model=STTResponse)
async def speech_to_text(
    request: Request,
    audio: Annotated[UploadFile, File()],
):
    """
    Accept an audio upload, transcribe it, and return text plus detected language.
    """
    stt_service = request.app.state.stt_service

    suffix = os.path.splitext(audio.filename or "")[1] or ".wav"

    if not audio.content_type or not audio.content_type.startswith("audio/"):
        raise HTTPException(
            status_code=415,
            detail="Tipe berkas tidak didukung. Silakan unggah berkas audio.",
        )

    audio_bytes = bytearray()

    while chunk := await audio.read(settings.MAX_CHUNK_SIZE):
        audio_bytes.extend(chunk)

        if len(audio_bytes) > settings.MAX_AUDIO_SIZE:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Berkas audio terlalu besar. Ukuran maksimum adalah "
                    f"{settings.MAX_AUDIO_SIZE / (1024 * 1024):.0f} MB."
                ),
            )

    if not audio_bytes:
        raise HTTPException(
            status_code=400,
            detail="Berkas audio yang diunggah kosong.",
        )

    with tempfile.NamedTemporaryFile(
        suffix=suffix,
        delete=False,
    ) as temp_audio:
        temp_audio.write(audio_bytes)
        temp_path = temp_audio.name

    try:
        await run_in_threadpool(
            stt_service.validate_audio,
            temp_path,
        )

        text, language = await run_in_threadpool(
            stt_service.transcribe,
            temp_path,
        )
        return STTResponse(language=language, text=text)

    except AudioValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception("STT transcription failed")
        raise HTTPException(
            status_code=500,
            detail="Transkripsi suara gagal.",
        ) from exc

    finally:
        with suppress(OSError):
            os.remove(temp_path)


@router.post("/api/answer", response_model=AnswerResponse)
async def generate_answer(
    payload: AnswerRequest,
    request: Request,
):
    """
    Retrieve library context, generate a structured answer, and synthesize speech.
    """
    retriever = request.app.state.retriever_service
    llm = request.app.state.llm_service
    tts = request.app.state.tts_service

    try:
        results = await run_in_threadpool(
            retriever.search,
            payload.question,
        )

    except Exception as exc:
        logger.exception("Document retrieval failed")
        raise HTTPException(
            status_code=500,
            detail="Pengambilan dokumen gagal.",
        ) from exc

    if not results:
        assistant_response = AssistantResponse(
            confidence="unsure",
            text_answer=UNSURE_NO_DOCUMENTS,
            text_tts=UNSURE_NO_DOCUMENTS,
        )
    else:
        context = format_context(results)

        try:
            assistant_response = await run_in_threadpool(
                llm.generate_answer,
                payload.question,
                context,
            )

        except Exception as exc:
            logger.exception("Answer generation failed")
            raise HTTPException(
                status_code=500,
                detail="Pembuatan jawaban gagal.",
            ) from exc

    try:
        # Synthesize the answer to audio.
        audio_bytes, duration = await run_in_threadpool(
            tts.synthesize,
            assistant_response.text_tts,
        )
        audio_base64 = base64.b64encode(audio_bytes).decode("utf-8")

    except Exception:
        # Preserve the text answer even if speech synthesis fails; the client
        # can still display the response.
        logger.exception("TTS synthesis failed; returning text-only answer")
        duration = 0.0
        audio_base64 = ""

    return AnswerResponse(
        confidence=assistant_response.confidence,
        text_answer=assistant_response.text_answer,
        duration=duration,
        audio_base64=audio_base64,
        references=build_references(results),
    )
