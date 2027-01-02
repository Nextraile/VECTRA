"""
HTTP API routes for speech transcription and library answer generation.

This module validates uploads and request bodies, runs blocking ML work in
thread pools, formats retrieved context, and converts TTS audio to Base64.
"""

import base64
import logging
import os
import secrets
import tempfile
from contextlib import suppress
from typing import Annotated

from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from common.config import settings
from service.auth import (
    create_access_token,
    hash_password,
    require_superadmin,
    verify_password,
)
from service.llm import AssistantResponse
from service.messages import UNSURE_NO_DOCUMENTS
from service.qa_schema import QARecord
from service.schemas import (
    AdminCreateRequest,
    AdminUserResponse,
    AnswerRequest,
    AnswerResponse,
    CacheInvalidateResponse,
    LoginRequest,
    LoginResponse,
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
        record = QARecord.from_chroma_metadata(
            result.get("document", ""),
            result.get("metadata"),
        )

        if record.answers:
            parts.append(
                f"Pertanyaan: {record.question}\nJawaban: {record.answers}"
            )
        else:
            parts.append(record.question)

    return "\n\n".join(parts)


def build_references(results: list[dict]) -> list[Reference]:
    """
    Convert retrieved documents into the reference entries returned to clients.
    """
    references = []

    for result in results:
        record = QARecord.from_chroma_metadata(
            result.get("document", ""),
            result.get("metadata"),
        )
        references.append(
            Reference(
                question=record.question,
                answer=record.answers,
                source=record.source or "",
                image=record.image,
                link=record.link,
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
    answer_cache = getattr(request.app.state, "answer_cache", None)

    owner_token = object()  # sentinel: this request owns no inflight slot
    if answer_cache is not None:
        cached, owner_token = answer_cache.begin(payload.question)
        if cached is not None:
            return cached.model_copy(update={"cached": True})
        if owner_token is None:
            waited = await answer_cache.wait(payload.question)
            if waited is not None:
                return waited.model_copy(update={"cached": True})
            cached, owner_token = answer_cache.begin(payload.question)
            if cached is not None:
                return cached.model_copy(update={"cached": True})
            # Fail open: generate without claiming the inflight slot so we do
            # not release (or block) the real owner's slot.

    try:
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

        response = AnswerResponse(
            confidence=assistant_response.confidence,
            text_answer=assistant_response.text_answer,
            duration=duration,
            audio_base64=audio_base64,
            references=build_references(results),
            cached=False,
        )

        if answer_cache is not None:
            answer_cache.set(payload.question, response, owner_token=owner_token)

        return response
    finally:
        if answer_cache is not None and owner_token is not None:
            answer_cache.finish(payload.question, owner_token=owner_token)


def _require_cache_invalidate_token(
    provided: str | None,
) -> None:
    """
    Enforce the configured cache invalidation token when one is set.
    """
    expected = settings.ANSWER_CACHE_INVALIDATE_TOKEN
    if not expected:
        if settings.ENVIRONMENT.strip().lower() in {"production", "prod"}:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Endpoint cache management dinonaktifkan di production. "
                    "Set ANSWER_CACHE_INVALIDATE_TOKEN."
                ),
            )
        return

    if provided is None:
        raise HTTPException(
            status_code=401,
            detail="Token invalidasi cache tidak valid.",
        )

    try:
        matches = secrets.compare_digest(
            provided.encode("utf-8"),
            expected.encode("utf-8"),
        )
    except UnicodeEncodeError:
        matches = False

    if not matches:
        raise HTTPException(
            status_code=401,
            detail="Token invalidasi cache tidak valid.",
        )


@router.post(
    "/api/answer/cache/invalidate",
    response_model=CacheInvalidateResponse,
)
async def invalidate_answer_cache(
    payload: AnswerRequest,
    request: Request,
    x_cache_invalidate_token: Annotated[str | None, Header()] = None,
):
    """
    Remove a cached answer for a question so the next request is regenerated.
    """
    _require_cache_invalidate_token(x_cache_invalidate_token)
    answer_cache = getattr(request.app.state, "answer_cache", None)

    if answer_cache is None:
        return CacheInvalidateResponse(deleted=False)

    return CacheInvalidateResponse(
        deleted=answer_cache.delete(payload.question)
    )


@router.post(
    "/api/answer/cache/clear",
    response_model=CacheInvalidateResponse,
)
async def clear_answer_cache(
    request: Request,
    x_cache_invalidate_token: Annotated[str | None, Header()] = None,
):
    """
    Remove all cached answers (use after knowledge-base rebuild/reset).
    """
    _require_cache_invalidate_token(x_cache_invalidate_token)
    answer_cache = getattr(request.app.state, "answer_cache", None)

    if answer_cache is None:
        return CacheInvalidateResponse(deleted=False)

    answer_cache.clear()
    return CacheInvalidateResponse(deleted=True)


# ==================== Admin authentication ====================

@router.post("/api/login", response_model=LoginResponse)
async def admin_login(payload: LoginRequest, request: Request):
    """
    Authenticate an administrator and issue a JWT access token.
    """
    users = request.app.state.users_service
    user = users.get_by_username(payload.username)

    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(
            status_code=401,
            detail="Username atau kata sandi salah.",
        )

    return LoginResponse(
        access_token=create_access_token(user["id"], user["role"]),
        user_id=user["id"],
        username=user["username"],
        role=user["role"],
    )


@router.get("/api/admin/users", response_model=list[AdminUserResponse])
async def admin_list_users(
    request: Request,
    _user: Annotated[dict, Depends(require_superadmin)],
):
    """
    List administrator accounts (superadmin only).
    """
    return [
        AdminUserResponse(
            id=row["id"],
            username=row["username"],
            email=row["email"],
            role=row["role"],
        )
        for row in request.app.state.users_service.list_users()
    ]


@router.post(
    "/api/admin/users",
    status_code=201,
    response_model=AdminUserResponse,
)
async def admin_create_user(
    payload: AdminCreateRequest,
    request: Request,
    _user: Annotated[dict, Depends(require_superadmin)],
):
    """
    Create another administrator account (superadmin only).
    """
    users = request.app.state.users_service

    if users.get_by_username(payload.username) or users.get_by_email(payload.email):
        raise HTTPException(
            status_code=409,
            detail="Username atau email sudah terdaftar.",
        )

    row = users.create_admin(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    return AdminUserResponse(
        id=row["id"],
        username=row["username"],
        email=row["email"],
        role=row["role"],
    )
