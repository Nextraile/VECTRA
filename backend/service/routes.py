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
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from starlette.concurrency import run_in_threadpool

from common.config import settings
from service.audit import write_admin_audit
from service.auth import (
    create_access_token,
    hash_password,
    require_admin,
    require_superadmin,
    verify_password,
)
from service.llm import AssistantResponse
from service.messages import UNSURE_NO_DOCUMENTS
from service.qa_schema import QARecord
from service.schemas import (
    AdminCreateRequest,
    AdminUserDeleteResponse,
    AdminUserResponse,
    AnswerRequest,
    AnswerResponse,
    AnswerStatsResponse,
    CacheInvalidateResponse,
    LoginRequest,
    LoginResponse,
    QADeleteResponse,
    QAEntryResponse,
    QAListResponse,
    QuestionLogListResponse,
    QuestionLogResponse,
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


def _qa_response(row: dict) -> QAEntryResponse:
    """Convert a raw Chroma row into the admin API representation."""
    record = QARecord.from_chroma_metadata(
        row.get("document", ""),
        row.get("metadata"),
    )
    return QAEntryResponse(
        id=str(row.get("id", "")),
        question=record.question,
        answers=record.answers,
        image=record.image,
        link=record.link,
        source=record.source,
    )


def _clear_answer_cache(request: Request) -> None:
    answer_cache = getattr(request.app.state, "answer_cache", None)
    if answer_cache is not None:
        answer_cache.clear()


async def _record_answer(request: Request, question: str, confidence: str) -> None:
    """Record analytics without letting a DB problem break the answer."""
    analytics = getattr(request.app.state, "analytics_service", None)
    if analytics is None:
        return
    try:
        await run_in_threadpool(analytics.log_answer, question, confidence)
    except Exception:
        logger.exception("Failed to record answer analytics")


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
            cached_response = cached.model_copy(update={"cached": True})
            await _record_answer(
                request,
                payload.question,
                cached_response.confidence,
            )
            return cached_response
        if owner_token is None:
            waited = await answer_cache.wait(payload.question)
            if waited is not None:
                waited_response = waited.model_copy(update={"cached": True})
                await _record_answer(
                    request,
                    payload.question,
                    waited_response.confidence,
                )
                return waited_response
            cached, owner_token = answer_cache.begin(payload.question)
            if cached is not None:
                cached_response = cached.model_copy(update={"cached": True})
                await _record_answer(
                    request,
                    payload.question,
                    cached_response.confidence,
                )
                return cached_response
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

        await _record_answer(request, payload.question, response.confidence)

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
    ip = request.client.host if request.client else None

    if user is None or not verify_password(payload.password, user["password_hash"]):
        write_admin_audit(
            action="POST /api/login",
            status=401,
            actor=payload.username,
            role=None,
            ip=ip,
            detail="login failed",
        )
        raise HTTPException(
            status_code=401,
            detail="Username atau kata sandi salah.",
        )

    write_admin_audit(
        action="POST /api/login",
        status=200,
        actor=user["username"],
        role=user["role"],
        ip=ip,
        detail="login success",
    )
    return LoginResponse(
        access_token=create_access_token(
            user["id"],
            user["role"],
            user["username"],
        ),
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
    if row is None:
        raise HTTPException(
            status_code=409,
            detail="Username atau email sudah terdaftar.",
        )
    return AdminUserResponse(
        id=row["id"],
        username=row["username"],
        email=row["email"],
        role=row["role"],
    )


@router.delete(
    "/api/admin/users/{user_id}",
    response_model=AdminUserDeleteResponse,
)
async def admin_delete_user(
    user_id: int,
    request: Request,
    _user: Annotated[dict, Depends(require_superadmin)],
):
    """
    Delete an admin account (superadmin only; superadmin accounts are protected).
    """
    users = request.app.state.users_service
    target = users.get_by_id(user_id)

    if target is None:
        raise HTTPException(
            status_code=404,
            detail="Akun admin tidak ditemukan.",
        )
    if target["role"] != "admin":
        raise HTTPException(
            status_code=403,
            detail="Akun superadmin tidak dapat dihapus.",
        )

    deleted = users.delete_admin(user_id)
    if deleted is None:
        raise HTTPException(
            status_code=404,
            detail="Akun admin tidak ditemukan.",
        )
    return AdminUserDeleteResponse(deleted=True, id=user_id)


# ==================== Admin Q&A CRUD (Chroma) ====================

@router.get("/api/admin/qa", response_model=QAListResponse)
async def admin_list_qa(
    request: Request,
    _user: Annotated[dict, Depends(require_admin)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """List knowledge-base entries with pagination."""
    retriever = request.app.state.retriever_service
    try:
        rows, total = await run_in_threadpool(
            retriever.list_documents,
            page_size,
            (page - 1) * page_size,
        )
    except Exception as exc:
        logger.exception("Failed to list QA entries")
        raise HTTPException(
            status_code=500,
            detail="Gagal mengambil data QA.",
        ) from exc

    return QAListResponse(
        items=[_qa_response(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/api/admin/qa/{qa_id}", response_model=QAEntryResponse)
async def admin_get_qa(
    qa_id: str,
    request: Request,
    _user: Annotated[dict, Depends(require_admin)],
):
    """Fetch one knowledge-base entry by ID."""
    retriever = request.app.state.retriever_service
    try:
        row = await run_in_threadpool(retriever.get_document, qa_id)
    except Exception as exc:
        logger.exception("Failed to fetch QA entry")
        raise HTTPException(
            status_code=500,
            detail="Gagal mengambil data QA.",
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Entri QA tidak ditemukan.",
        )
    return _qa_response(row)


@router.post(
    "/api/admin/qa",
    status_code=201,
    response_model=QAEntryResponse,
)
async def admin_create_qa(
    payload: QARecord,
    request: Request,
    _user: Annotated[dict, Depends(require_admin)],
):
    """Create a knowledge-base entry and embed it in Chroma."""
    retriever = request.app.state.retriever_service
    record = payload.model_copy(update={"source": payload.source or "admin"})

    try:
        matches = await run_in_threadpool(
            retriever.find_by_question,
            record.question,
        )
        if matches:
            raise HTTPException(
                status_code=409,
                detail="Pertanyaan yang sama sudah ada.",
            )

        qa_id = str(uuid4())
        await run_in_threadpool(retriever.upsert_document, qa_id, record)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to create QA entry")
        raise HTTPException(
            status_code=500,
            detail="Gagal menambahkan entri QA.",
        ) from exc

    _clear_answer_cache(request)
    return _qa_response(
        {
            "id": qa_id,
            "document": record.question,
            "metadata": record.to_chroma_metadata(),
        }
    )


@router.put("/api/admin/qa/{qa_id}", response_model=QAEntryResponse)
async def admin_update_qa(
    qa_id: str,
    payload: QARecord,
    request: Request,
    _user: Annotated[dict, Depends(require_admin)],
):
    """Update a knowledge-base entry and re-embed it in Chroma."""
    retriever = request.app.state.retriever_service

    try:
        existing = await run_in_threadpool(retriever.get_document, qa_id)
        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Entri QA tidak ditemukan.",
            )

        existing_record = QARecord.from_chroma_metadata(
            existing.get("document", ""),
            existing.get("metadata"),
        )
        record = payload.model_copy(
            update={
                "source": (
                    payload.source
                    if payload.source is not None
                    else existing_record.source
                )
            }
        )

        matches = await run_in_threadpool(
            retriever.find_by_question,
            record.question,
        )
        if any(str(match["id"]) != qa_id for match in matches):
            raise HTTPException(
                status_code=409,
                detail="Pertanyaan yang sama sudah ada.",
            )

        await run_in_threadpool(retriever.update_document, qa_id, record)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to update QA entry")
        raise HTTPException(
            status_code=500,
            detail="Gagal memperbarui entri QA.",
        ) from exc

    _clear_answer_cache(request)
    return _qa_response(
        {
            "id": qa_id,
            "document": record.question,
            "metadata": record.to_chroma_metadata(),
        }
    )


@router.delete("/api/admin/qa/{qa_id}", response_model=QADeleteResponse)
async def admin_delete_qa(
    qa_id: str,
    request: Request,
    _user: Annotated[dict, Depends(require_admin)],
):
    """Delete a knowledge-base entry from Chroma."""
    retriever = request.app.state.retriever_service
    try:
        deleted = await run_in_threadpool(retriever.delete_document, qa_id)
    except Exception as exc:
        logger.exception("Failed to delete QA entry")
        raise HTTPException(
            status_code=500,
            detail="Gagal menghapus entri QA.",
        ) from exc

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Entri QA tidak ditemukan.",
        )

    _clear_answer_cache(request)
    return QADeleteResponse(deleted=True, id=qa_id)


# ==================== Admin question logs & stats ====================

@router.get("/api/admin/questions", response_model=QuestionLogListResponse)
async def admin_list_questions(
    request: Request,
    _user: Annotated[dict, Depends(require_admin)],
    confidence: Literal["confident", "unsure"] | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """List logged user questions, optionally filtered by confidence."""
    analytics = request.app.state.analytics_service
    try:
        rows, total = await run_in_threadpool(
            analytics.list_questions,
            confidence,
            page,
            page_size,
        )
    except Exception as exc:
        logger.exception("Failed to list question logs")
        raise HTTPException(
            status_code=500,
            detail="Gagal mengambil daftar pertanyaan.",
        ) from exc

    return QuestionLogListResponse(
        items=[QuestionLogResponse(**row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/api/admin/stats", response_model=AnswerStatsResponse)
async def admin_stats(
    request: Request,
    _user: Annotated[dict, Depends(require_admin)],
):
    """Return aggregate answer counters."""
    analytics = request.app.state.analytics_service
    try:
        stats = await run_in_threadpool(analytics.get_stats)
    except Exception as exc:
        logger.exception("Failed to fetch answer stats")
        raise HTTPException(
            status_code=500,
            detail="Gagal mengambil statistik.",
        ) from exc
    return AnswerStatsResponse(**stats)
