"""
FastAPI application entry point and service lifecycle.

The lifespan hook loads local ML models and external clients once, while the
remaining module creates HTTP middleware, routes, and the health endpoint.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from common.config import settings
from service.analytics import AnalyticsService
from service.audit import write_admin_audit
from service.auth import decode_access_token
from service.cache import AnswerCache
from service.database import database
from service.llm import LLMService
from service.retriever import RetrieverService
from service.routes import router
from service.stt import STTService
from service.tts import TTSService
from service.users import UsersService

stt_service = STTService()
tts_service = TTSService()
retriever_service = None
llm_service = None
answer_cache = None
users_service = None
analytics_service = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Initialize application services at startup and release references at shutdown.
    """
    global retriever_service, llm_service, answer_cache, users_service, analytics_service

    try:
        settings.validate()

        stt_service.load_model()
        tts_service.load_model()
        retriever_service = RetrieverService()
        llm_service = LLMService()
        answer_cache = AnswerCache(
            maxsize=settings.ANSWER_CACHE_MAXSIZE,
            ttl_seconds=settings.ANSWER_CACHE_TTL_SECONDS,
            max_entry_bytes=settings.ANSWER_CACHE_MAX_ENTRY_BYTES,
            max_total_bytes=settings.ANSWER_CACHE_MAX_TOTAL_BYTES,
        )
        if not settings.ANSWER_CACHE_ENABLED:
            answer_cache.clear()
            answer_cache.maxsize = 0

        app.state.stt_service = stt_service
        app.state.tts_service = tts_service
        app.state.retriever_service = retriever_service
        app.state.llm_service = llm_service
        app.state.answer_cache = answer_cache

        users_service = UsersService()
        app.state.users_service = users_service
        analytics_service = AnalyticsService()
        app.state.analytics_service = analytics_service

        yield
    finally:
        # Best-effort cleanup. These libraries don't expose uniform close APIs,
        # so we drop references to release model/client resources at shutdown.
        stt_service.model = None
        tts_service.tts = None
        tts_service.voice_style = None
        if llm_service is not None:
            llm_service.client = None
        if retriever_service is not None:
            retriever_service.collection = None
            retriever_service.client = None
        if answer_cache is not None:
            answer_cache.clear()
        database.close()
        answer_cache = None
        users_service = None
        analytics_service = None
        llm_service = None
        retriever_service = None

app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan,
)
app.state.environment = settings.ENVIRONMENT

if settings.DEBUG:
    # Gunicorn/uvicorn configure their own loggers only; application loggers
    # (service.*) would otherwise stay at the root WARNING level and swallow
    # logger.debug/info calls. Attach one stderr handler and lower the root
    # level so DEBUG=true actually surfaces application logs.
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(levelname)s:     %(name)s - %(message)s",
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    _request: Request,
    exc: StarletteHTTPException,
):
    """
    Localize FastAPI's default not-found and method-not-allowed responses.
    """
    detail = exc.detail

    if exc.status_code == 404 and detail == "Not Found":
        detail = "Endpoint tidak ditemukan."
    elif exc.status_code == 405 and detail == "Method Not Allowed":
        detail = "Metode HTTP tidak diizinkan."

    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": jsonable_encoder(detail)},
        headers=exc.headers,
    )


def _localized_validation_message(error: dict) -> str:
    """
    Translate a Pydantic validation error into Indonesian user-facing text.
    """
    error_type = error.get("type")

    if error_type == "missing":
        return "Kolom ini wajib diisi."

    if error_type == "string_too_short":
        return "Teks tidak boleh kosong."

    if error_type == "string_too_long":
        max_length = (error.get("ctx") or {}).get("max_length")
        return f"Teks terlalu panjang. Maksimum {max_length} karakter."

    if error_type == "string_type":
        return "Input harus berupa teks."

    if error_type == "json_invalid":
        return "Format JSON tidak valid."

    message = str(error.get("msg") or "")
    prefix = "Value error, "

    if message.startswith(prefix):
        return message[len(prefix):]

    return "Data permintaan tidak valid."


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
):
    """
    Keep FastAPI's 422 payload shape while localizing its messages.
    """
    errors = [
        {**error, "msg": _localized_validation_message(error)}
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(errors)},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _request_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@app.middleware("http")
async def admin_auth_and_audit_middleware(request: Request, call_next):
    """Protect every /api/admin route and log admin actions to one file."""
    path = request.url.path
    if not path.startswith("/api/admin") or request.method == "OPTIONS":
        return await call_next(request)

    ip = _request_ip(request)
    detail = request.url.query or None
    auth_header = request.headers.get("authorization", "")
    payload = None

    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = decode_access_token(token)
        except HTTPException as exc:
            write_admin_audit(
                action=f"{request.method} {path}",
                status=exc.status_code,
                actor="anonymous",
                role=None,
                ip=ip,
                detail=detail,
            )
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
            )

    if payload is None:
        write_admin_audit(
            action=f"{request.method} {path}",
            status=401,
            actor="anonymous",
            role=None,
            ip=ip,
            detail=detail,
        )
        return JSONResponse(
            status_code=401,
            content={"detail": "Autentikasi diperlukan."},
        )

    request.state.admin_user = payload
    try:
        response = await call_next(request)
    except Exception:
        write_admin_audit(
            action=f"{request.method} {path}",
            status=500,
            actor=payload.get("username") or payload.get("sub"),
            role=payload.get("role"),
            ip=ip,
            detail=detail,
        )
        raise

    write_admin_audit(
        action=f"{request.method} {path}",
        status=response.status_code,
        actor=payload.get("username") or payload.get("sub"),
        role=payload.get("role"),
        ip=ip,
        detail=detail,
    )
    return response


app.include_router(router)

@app.get("/health")
def health_check():
    """
    Report whether the FastAPI process is ready to serve requests.
    """
    return {"status": "ok"}