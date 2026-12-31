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

### Authentication bootstrap (PostgreSQL + JWT)

Auth uses the `postgres` service from the root compose file; Q&A content stays
in ChromaDB. Fill the auth variables in `backend/.env` first:
`POSTGRES_PASSWORD` and `DATABASE_PASSWORD` (same value), `JWT_SECRET` (long
random string), and `SUPERADMIN_PASSWORD`.

With Docker Compose running:

```bash
docker compose exec backend python db/seed_superadmin.py
```

This creates one superadmin (`SUPERADMIN_USERNAME` / `SUPERADMIN_EMAIL`) with a
bcrypt-hashed password. It is safe to re-run; it does not overwrite an existing
user. The superadmin can then create additional admins through
`POST /api/admin/users`, and sign in at `/admin/login`.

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
cp frontend/.env.example frontend/.env
# Set GEMINI_API_KEY and the auth variables in backend/.env:
# POSTGRES_PASSWORD, DATABASE_PASSWORD, JWT_SECRET, SUPERADMIN_PASSWORD
docker compose up --build
```

Windows (PowerShell):

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
# Set GEMINI_API_KEY and the auth variables in backend\.env:
# POSTGRES_PASSWORD, DATABASE_PASSWORD, JWT_SECRET, SUPERADMIN_PASSWORD
docker compose up --build
```

This starts the frontend on `http://localhost:8080` (admin login at
`http://localhost:8080/admin/login`; set `FRONTEND_PORT` in
the repository-root `.env` to change it). The backend is not published on the
host; nginx serves the built SPA and proxies `/api` and `/health` to the
backend service inside the compose network, so no CORS configuration is
needed. The frontend build reads `frontend/.env` (e.g. `VITE_RANGE_WS_URL` for
the person-range sensor socket) at build time and forces `VITE_API_BASE_URL`
to be empty so the SPA talks to its own origin. The compose file persists the Chroma DB under
`backend/data/`, caches downloaded models in a named volume, and installs
CPU-only Torch to keep the image small. The first startup downloads the
Whisper, Supertonic, and embedding models; the healthcheck allows up to five
minutes for that.

```bash
# Load QA data inside the container (first run or after CSV changes)
docker compose run --rm backend python -m ingestion.load_qa --csv data/qa.csv --reset
```

After rebuilding/resetting QA data on a running API server, clear stale cached
answers (or restart the backend):

```bash
curl -X POST http://localhost:8000/api/answer/cache/clear
# If ANSWER_CACHE_INVALIDATE_TOKEN is set (required in production):
# curl -X POST http://localhost:8000/api/answer/cache/clear -H "X-Cache-Invalidate-Token: <token>"
```

### Endpoints

- `GET /health`
- `POST /api/stt` - multipart upload, returns `{language, text}`
- `POST /api/answer` - `{question}` (or legacy `{text}`), returns
  `{confidence, text_answer, duration, audio_base64, cached}`
- `POST /api/answer/cache/invalidate` - `{question}` (or legacy `{text}`), removes a cached answer (optional `X-Cache-Invalidate-Token`)
- `POST /api/answer/cache/clear` - clears all cached answers (optional `X-Cache-Invalidate-Token`)
- `POST /api/login` - `{username, password}`, returns
  `{access_token, token_type, user_id, username, role}`
- `GET /api/admin/users` - list admin users (Bearer token required)
- `POST /api/admin/users` - create an admin account (superadmin Bearer token required)

The `/api/login` route only exists on a backend built from a commit that
includes the auth changes. A server still running the older `main` build
returns `404 {"detail":"Endpoint tidak ditemukan."}` for `/api/login`; rebuild
and redeploy the backend before seeding the superadmin.

See [`backend/docs/API.md`](backend/docs/API.md) for the full contract and
configuration table.
