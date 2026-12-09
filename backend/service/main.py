"""
FastAPI application entry point and service lifecycle.

The lifespan hook loads local ML models and external clients once, while the
remaining module creates HTTP middleware, routes, and the health endpoint.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from common.config import settings
from service.llm import LLMService
from service.retriever import RetrieverService
from service.routes import router
from service.stt import STTService
from service.tts import TTSService

stt_service = STTService()
tts_service = TTSService()
retriever_service = None
llm_service = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Initialize application services at startup and release references at shutdown.
    """
    global retriever_service, llm_service

    try:
        settings.validate()

        stt_service.load_model()
        tts_service.load_model()
        retriever_service = RetrieverService()
        llm_service = LLMService()

        app.state.stt_service = stt_service
        app.state.tts_service = tts_service
        app.state.retriever_service = retriever_service
        app.state.llm_service = llm_service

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
        llm_service = None
        retriever_service = None

app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan,
)
app.state.environment = settings.ENVIRONMENT

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

@app.get("/health")
def health_check():
    """
    Report whether the FastAPI process is ready to serve requests.
    """
    return {"status": "ok"}