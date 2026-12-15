# syntax=docker/dockerfile:1

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/backend/.cache/huggingface \
    SUPERTONIC_CACHE_DIR=/app/backend/.cache/supertonic

WORKDIR /app/backend

# System deps used by audio/ML packages (soundfile/onnxruntime).
RUN apt-get update && apt-get install -y --no-install-recommends \
    libsndfile1 \
    libgomp1 \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Keep the serving image CPU-only by default. A query embeds one short string,
# so CUDA wheels would add gigabytes for no practical benefit. Override with
# `--build-arg CUDA_TAG=cu126` only if you intentionally need a CUDA build.
ARG CUDA_TAG=cpu

COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install --no-cache-dir torch \
        --index-url https://download.pytorch.org/whl/${CUDA_TAG} \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

# Runtime directories expected by the app.
RUN mkdir -p /app/backend/data/chroma /app/backend/.cache

EXPOSE 8000

# Bind to 0.0.0.0 inside the container. A single worker avoids loading a
# separate copy of the large STT/TTS/embedding models in multiple processes.
# Gunicorn replaces a worker that stops heartbeating for ten minutes.
CMD ["gunicorn", "service.main:app", "--worker-class", "uvicorn_worker.UvicornWorker", "--workers", "1", "--bind", "0.0.0.0:8000", "--timeout", "600", "--worker-tmp-dir", "/dev/shm", "--access-logfile", "-"]
