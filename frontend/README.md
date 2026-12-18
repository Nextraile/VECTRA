# VECTRA

Voice-based library assistant for Universitas Diponegoro.

Pipeline: speech-to-text (Faster-Whisper) → retrieval (Chroma) → structured
answer generation (Gemini) → text-to-speech (Supertonic).

## Backend

### Prerequisites

- Python 3.12+
- A Gemini API key

### Setup

Linux/macOS:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
# Set GEMINI_API_KEY in backend/.env
```

Windows (PowerShell):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
Copy-Item .env.example .env
# Set GEMINI_API_KEY in backend\.env
```

### Load the knowledge base

```bash
cd backend
python -m ingestion.load_qa --csv data/qa.csv --reset
```

The bundled `data/qa.csv` contains Indonesian question/answer pairs. With
`--reset`, a valid header-only CSV intentionally clears the collection; a
malformed CSV or one containing data rows but no usable pairs fails before
resetting, preserving the existing collection.

### Run the API

```bash
cd backend
uvicorn service.main:app --reload
```

### Run the tests

```bash
cd backend
python -m pytest
```

### Evaluate retrieval quality

```bash
cd backend
python -m evaluation.evaluate_retrieval --top-k 5 --verbose
```

This scores the retriever against a manually written query set and reports
recall@k, MRR, and distance-threshold behavior. It uses a temporary collection,
so it never touches `backend/data/chroma`. See
[`backend/docs/API.md`](backend/docs/API.md#retrieval-evaluation) for details.

### Run with Docker

From the repository root:

Linux/macOS:

```bash
cp backend/.env.example backend/.env
# Set GEMINI_API_KEY in backend/.env
docker compose up --build
```

Windows (PowerShell):

```powershell
Copy-Item backend\.env.example backend\.env
# Set GEMINI_API_KEY in backend\.env
docker compose up --build
```

This starts the backend on `http://localhost:8000` and the frontend on
`http://localhost:8080`. nginx serves the built SPA and proxies `/api` and
`/health` to the backend service inside the compose network, so no CORS
configuration is needed. The compose file persists the Chroma DB under
`backend/data/`, caches downloaded models in a named volume, and installs
CPU-only Torch to keep the image small. The first startup downloads the
Whisper, Supertonic, and embedding models; the healthcheck allows up to five
minutes for that.

```bash
# Load QA data inside the container (first run or after CSV changes)
docker compose run --rm backend python -m ingestion.load_qa --csv data/qa.csv --reset
```

### Endpoints

- `GET /health`
- `POST /api/stt` — multipart upload, returns `{language, text}`
- `POST /api/answer` — `{question}` (or legacy `{text}`), returns
  `{confidence, text_answer, duration, audio_base64}`

See [`backend/docs/API.md`](backend/docs/API.md) for the full contract and
configuration table.
