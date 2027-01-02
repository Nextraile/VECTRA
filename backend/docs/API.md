# VECTRA Backend API

## Base URL

Local development: `http://localhost:8000`

Docker deployment: `http://localhost:8080` (or `FRONTEND_PORT`) via the
frontend nginx proxy - the backend port is not published on the host and all
`/api/...` and `/health` paths are forwarded unchanged.

## 1. Health Check

**GET** `/health`

Checks whether the backend is running.

### Response

```json
{
  "status": "ok"
}
```

## 2. Speech-to-Text

**POST** `/api/stt`

Converts uploaded speech audio into text using Faster-Whisper.

### Request

Content-Type: `multipart/form-data`

| Field | Type | Description |
|---|---|---|
| audio | File | Audio file to transcribe |

### Response

```json
{
  "language": "id",
  "text": "Di mana perpustakaan?"
}
```

## 3. Generate Answer

**POST** `/api/answer`

Retrieves relevant library information, generates a structured answer using
Gemini, and converts the spoken form of the answer into speech using Supertonic.

### Request

Content-Type: `application/json`

```json
{
  "question": "Di mana ruang podcast?"
}
```

The legacy field `text` is also accepted.

### Response

Content-Type: `application/json`

```json
{
  "confidence": "confident",
  "text_answer": "Ruang podcast berada di Lantai 1.",
  "duration": 1.75,
  "audio_base64": "BASE64_ENCODED_WAV_AUDIO",
  "references": [
    {
      "question": "Di mana ruang podcast?",
      "answer": "Ruang podcast berada di Lantai 1.",
      "source": "qa.csv",
      "image": null,
      "link": []
    }
  ],
  "cached": false
}
```

| Field | Type | Description |
|---|---|---|
| confidence | String | `confident` or `unsure` |
| text_answer | String | Generated answer for display |
| duration | Number | Audio duration in seconds |
| audio_base64 | String | Base64-encoded WAV audio (empty string when TTS fails) |
| references | Array | Knowledge-base entries retrieved for this question; empty when retrieval matched nothing |

Each `references` entry is the retrieved QA pair that was fed to the LLM as
context. References are returned regardless of `confidence`, so clients can
display the supporting data even when the answer is `unsure`.
| cached | Boolean | `true` when the response was served from the in-memory answer cache |

### Confidence Types

- `confident`: The retrieved information answers the question.
- `unsure`: No sufficiently relevant information was retrieved, or Gemini judged
  the retrieved data not to answer the question.

Confidence is decided by Gemini through structured output. When retrieval
returns no documents, the API returns `unsure` without calling the LLM. When
Gemini refuses or returns an invalid structured answer, the API falls back to an
`unsure` text response.

## Implementation Notes

- The API currently uses `POST` for request-body endpoints. Miro specifies
  `QUERY`; this HTTP method mapping is a provisional implementation decision.
- Audio is transported as Base64 inside JSON, rather than raw binary.
- The answer pipeline is retrieval -> LLM structured output -> TTS.
- Retrieved context is built from `document` plus `metadata["answer"]` when the
  knowledge base stores question/answer pairs. The same entries are returned in
  `references`, without the internal distance score.
  knowledge base stores question/answer pairs.
- `/api/answer` uses an in-memory exact-match cache keyed by a normalized
  question (trimmed/casefolded whitespace). A cache hit skips retrieval, Gemini,
  and TTS and returns `cached: true`.
- Cache entries are process-local (not shared across workers/instances), bounded
  by `ANSWER_CACHE_MAXSIZE`, expire after `ANSWER_CACHE_TTL_SECONDS`, and are
  cleared on restart. Rebuild/reset the knowledge base or invalidate a question
  when cached answers may be stale. Identical in-flight misses are coalesced so
  one generation populates the cache for concurrent waiters.
- TTS-fallback responses (`audio_base64=""`, `duration=0.0`) are not cached so
  the next request can retry synthesis.
- Cache invalidation/clear marks in-flight generations as stale so an older
  in-flight response cannot repopulate the cache after a rebuild/reset.
- CORS is enabled for the origins in `CORS_ORIGINS`.
- `/api/answer` is unauthenticated and calls Gemini; keep it on localhost or
  add auth/rate limiting before exposing it publicly.
- `/api/answer/cache/invalidate` is open (no token required).
  `/api/answer/cache/clear` requires an admin/superadmin Bearer JWT.
- If TTS synthesis fails, the endpoint returns `text_answer` with
  `audio_base64=""` and `duration=0.0` instead of dropping the answer.
## 4. Invalidate Answer Cache

**POST** `/api/answer/cache/invalidate`

Removes a cached `/api/answer` response for a specific question (for example,
when a user dislikes a cached answer and wants a fresh response). No token or
authentication is required.

### Request

Content-Type: `application/json`

```json
{
  "question": "Di mana ruang podcast?"
}
```

The legacy field `text` is also accepted.

### Response

```json
{
  "deleted": true
}
```

`deleted` is `false` when no matching cache entry existed.

## 5. Clear Answer Cache

**POST** `/api/answer/cache/clear`

Clears all cached `/api/answer` responses. Admin/superadmin Bearer JWT required
(`Authorization: Bearer <access_token>`). Use this after rebuilding/resetting
the knowledge base so stale answers are not served.

### Response

```json
{
  "deleted": true
}
```

## Loading the Knowledge Base

The ingestion script reads a CSV with these columns:

| Column | Required | Description |
| --- | --- | --- |
| `question` | Yes | Question text, embedded as the Chroma document. |
| `answers` | Yes | Single answer text (the legacy `answer` column is still accepted). |
| `image` | No | Single external image URL or path (at most one image). |
| `link` | No | Additional reference URLs, separated by `|` (or a JSON array string). |

The Chroma collection stores `question`, `answers`, `source`, and optional
`image` and `link` (JSON array string) in metadata. `/api/answer` returns
`image` and `link` on each reference entry.

For bundled images, put files in `backend/data/images/` and put the filename in
the CSV `image` column (e.g. `podcast.jpg`); ingestion stores
`/api/images/podcast.jpg`. Full `http(s)://` URLs and `/api/images/...` paths
are kept as-is.

```bash
cd backend
python -m ingestion.load_qa --csv data/qa.csv --reset
```

The bundled `data/qa.csv` contains Indonesian question/answer pairs. Re-run with
`--reset` whenever the CSV changes. A valid header-only CSV is the intentional
way to clear the existing collection. A headerless or malformed CSV, or a
populated CSV with no complete question/answer rows, aborts before clearing so
the current collection is kept.

The bundled rows are development seed data, not verified library policy. Replace
them with reviewed answers before using retrieval results in production.

If you change `EMBEDDING_MODEL`, rebuild the collection after updating the
setting:

```bash
cd backend
python -m ingestion.load_qa --csv data/qa.csv --reset
```

The backend records the embedding model in the Chroma collection metadata. It
refuses to start when the persisted model differs from `EMBEDDING_MODEL`, or
when a non-empty collection has no recorded model, because vectors from
different models cannot be compared safely.

## Retrieval Evaluation

`evaluation/evaluate_retrieval.py` measures retrieval quality against
`evaluation/retrieval_queries.json`, a manually written set of paraphrased,
multilingual, and off-topic queries. It builds a temporary collection in a
throwaway directory, so it never reads or modifies `data/chroma`:

```bash
cd backend
python -m evaluation.evaluate_retrieval --top-k 5 --verbose
```

The query set contains Indonesian paraphrases, while every corpus answer ends
with `…di Lantai 1.`. Recall@k therefore measures embedding behavior on
near-identical answers. Treat this as a smoke test and regression baseline, not
as evidence that retrieval generalizes.

The report includes recall@k, MRR, the distance distribution of expected
matches, a distance-threshold sweep, a per-category breakdown, and the
per-query status of out-of-scope questions at `RETRIEVAL_MAX_DISTANCE`. Use
`--models` to compare embedding models on the same queries:

```bash
python -m evaluation.evaluate_retrieval --models "sentence-transformers/all-MiniLM-L12-v2,sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
```

`--output report.json` writes the raw results. Each entry lists
`expected_questions` (and optionally `expected_ids`); every expected question
must exist in `qa.csv`, so a typo fails fast instead of scoring as a miss.

Set `expected_behavior` to `answer` or `refuse`; it is inferred when omitted.
An `answer` entry must list expected documents. A `refuse` entry describes a
question outside the library's scope and must not list expected documents. The
report shows whether the `RETRIEVAL_MAX_DISTANCE` cutoff rejects each `refuse`
query: a rejected query returns the fixed unsure message without calling the
language model, while a query that passes the cutoff still relies on the
model's unsure rule.

Baseline on the bundled seed corpus with the multilingual model at `top-k=5`:
43 answerable and 5 off-topic queries, recall@1 `0.884`, recall@5 `0.977`,
MRR `0.930`, mean expected distance `0.116`. At the `0.6` cutoff, 97.7% of
expected matches are kept and 80% of off-topic queries are blocked; `0.5`
blocks all off-topic queries while keeping the same 97.7%. On the same queries,
`all-MiniLM-L12-v2` scores recall@5 `0.860` and MRR `0.742`, and its `0.6`
cutoff blocks only 20% of off-topic queries, so the multilingual model is the
better choice for this corpus. These numbers come from synthetic seed data, so
treat them as a regression baseline rather than a production quality guarantee.

The evaluation is manual: it downloads an embedding model and builds a
collection, so it is not part of `pytest`.

## Docker

From the repository root:

```bash
docker compose up --build
```

Before the first run, create `backend/.env` (from `backend/.env.example`) and
set `GEMINI_API_KEY`, and create `frontend/.env` (from `frontend/.env.example`)
for build-time settings such as `VITE_RANGE_WS_URL`. The compose file mounts `backend/data/` so the Chroma
DB persists across restarts, caches downloaded STT/TTS/embedding models in a
named volume, and installs CPU-only Torch. The first startup downloads those
models; the `/health` healthcheck allows a five-minute start period for it.

The backend runs under Gunicorn with one Uvicorn worker and a 600-second worker
timeout. If a worker stops sending heartbeats, Gunicorn kills and replaces it;
this can recover an event loop that is stuck, while normal STT, retrieval, LLM,
and TTS work runs in Starlette's threadpool and does not block worker heartbeats.
The healthcheck remains available for visibility, but Docker restart policies
do not react to an unhealthy healthcheck. `restart: "on-failure:3"` only restarts
the container if its Gunicorn master exits, and caps those restarts at three.
The worker timeout detects missed heartbeats, not every stalled request (for
example, a saturated threadpool can leave the event loop responsive). There is
no autoheal sidecar or Docker socket mount. The 600-second timeout also applies
while the worker is starting: if a first-run model download takes longer than
ten minutes before heartbeats begin, Gunicorn may repeatedly kill and respawn
the worker without reaching the container restart cap. Keep model caches warm
or raise the timeout to exceed expected first-start downloads.

To load QA data inside the container:

```bash
docker compose run --rm backend python -m ingestion.load_qa --csv data/qa.csv --reset
```

## TypeScript Types

Frontend developers can use these type definitions:

```typescript
// STT Response
interface STTResponse {
  language: string;  // ISO 639-1 language code (e.g., "id", "en")
  text: string;      // Transcribed text from audio
}

// Answer Request
interface AnswerRequest {
  question: string;  // User's question (1-2000 characters)
  // Legacy: "text" field also accepted as alias
}

// Answer Response
interface AnswerResponse {
  confidence: "confident" | "unsure";  // LLM confidence in the answer
  text_answer: string;                 // Answer text for display
  duration: number;                    // Audio duration in seconds
  audio_base64: string;                // Base64-encoded WAV audio (empty if TTS fails)
  references: Reference[];             // Retrieved knowledge-base entries used as context
}

// Retrieved knowledge-base entry
interface Reference {
  question: string;  // Retrieved question / document text
  answer: string;    // Stored answer for that question
  source: string;    // Origin of the entry (e.g. "qa.csv")
}

// Confidence enum
type Confidence = "confident" | "unsure";
```

## Configuration

Copy `.env.example` to `.env` in the backend directory and set `GEMINI_API_KEY`.
Model selection, local Chroma storage, CORS, and retrieval behavior are
configurable through the environment:

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `VECTRA` | FastAPI application title |
| `ENVIRONMENT` | `development` | Deployment label available on `app.state.environment` |
| `DEBUG` | `false` | Enables FastAPI debug mode |
| `GEMINI_API_KEY` | *(required)* | API key used to authenticate with Gemini |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | Gemini model used to generate answers |
| `STT_MODEL` | `small` | Faster-Whisper model |
| `STT_DEVICE` | `auto` | Faster-Whisper device |
| `STT_COMPUTE_TYPE` | `int8` | Faster-Whisper compute type |
| `TTS_VOICE` | `F1` | Supertonic voice |
| `TTS_LANGUAGE` | `id` | Language passed to Supertonic; match the language of your answers (`id` matches the bundled Indonesian corpus) |
| `EMBEDDING_MODEL` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Multilingual sentence-transformer embedding model (supports Indonesian) |
| `CHROMA_PATH` | `data/chroma` | Persistent Chroma database directory, relative to the backend directory unless absolute |
| `RETRIEVAL_TOP_K` | `5` | Maximum documents retrieved per query |
| `ANSWER_CACHE_ENABLED` | `true` | Enable in-memory exact-match cache for `/api/answer` |
| `ANSWER_CACHE_MAXSIZE` | `128` | Maximum cached answer entries (0 disables caching) |
| `ANSWER_CACHE_TTL_SECONDS` | `3600` | Cache entry lifetime in seconds (0 disables caching) |
| `ANSWER_CACHE_MAX_ENTRY_BYTES` | `2000000` | Max size of one cached response (bytes, approx; 0 disables cap). Oversized entries are skipped (logged at debug). |
| `ANSWER_CACHE_MAX_TOTAL_BYTES` | `64000000` | Max total cached response size (bytes, approx; 0 disables cap) |
| `ANSWER_CACHE_INVALIDATE_TOKEN` | *(empty)* | Legacy setting; cache invalidation is open and cache clear uses admin JWT |
| `RETRIEVAL_MAX_DISTANCE` | `0.6` | Maximum cosine distance for a retrieved document; weaker matches are discarded and treated as no match |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated list of allowed browser origins |
| `MAX_AUDIO_SIZE` | `10485760` | Maximum upload size in bytes (10 MB) |
| `MAX_CHUNK_SIZE` | `1048576` | Upload read chunk size in bytes (1 MB) |
| `ADMIN_AUDIT_LOG_PATH` | `data/logs/admin_actions.log` | Single append-only JSON-lines audit log for admin/superadmin actions |

## Admin Authentication and Protected Endpoints

All `/api/admin/*` routes require a Bearer JWT from `POST /api/login` and are
also guarded by the HTTP middleware. `require_admin` allows `admin` and
`superadmin`; user-management routes require `superadmin`.

### Login

**POST** `/api/login`

```json
{"username": "superadmin", "password": "..."}
```

Returns `access_token`, `token_type`, `user_id`, `username`, and `role`.

### Admin users (superadmin only)

- **GET** `/api/admin/users` — list admin accounts
- **POST** `/api/admin/users` — create an admin account (`username`, `email`, `password`, optional `role` = `admin`)
- **DELETE** `/api/admin/users/{user_id}` — delete an admin account; superadmin accounts are protected (403)

### Q&A CRUD (Chroma source of truth)

- **GET** `/api/admin/qa?page=1&page_size=20&search=podcast&sort_by=question&sort_order=asc` — paginated list of entries
  - `search`: optional case-insensitive substring match on question or answer
  - `sort_by`: `question` (default), `answers`, `source`, `created_at`, `updated_at`, `id`
  - `sort_order`: `asc` (default) or `desc`
- **GET** `/api/admin/qa/{id}` — fetch one entry
- **POST** `/api/admin/qa` — create entry (`question`, `answers`, optional `image`, optional `link` array); generates a UUID ID and embeds it
- **PUT** `/api/admin/qa/{id}` — update and re-embed an entry
- **DELETE** `/api/admin/qa/{id}` — delete an entry

- **POST** `/api/admin/qa/image` — upload an image (`multipart/form-data`, field `file`, JPEG/PNG/WEBP/GIF, max 5 MB); returns `{"url":"/api/images/<uuid>.<ext>"}`
- **GET** `/api/images/{filename}` — serve an uploaded/bundled Q&A image (public)

CRUD changes clear the in-memory answer cache. Duplicate questions return 409.
Chroma row IDs are UUIDs. Chroma entries carry `created_at` and `updated_at`
metadata; admin CRUD sets and updates them, ingestion stamps new CSV rows, and
existing rows can be backfilled with `python -m ingestion.backfill_timestamps`.

### Question logs and stats

- **GET** `/api/admin/questions?confidence=unsure&page=1&page_size=20` — paginated question logs; `confidence` filter is optional (`confident` or `unsure`)
- **GET** `/api/public/stats` — public aggregate stats (`confident_count`, `unsure_count`, `total_count`, `updated_at`), no auth
- **GET** `/api/admin/stats` — `confident_count`, `unsure_count`, `total_count`, `updated_at`
- **GET** `/api/admin/activity?page=1&page_size=20` — newest-first admin/superadmin activity log entries

Every successful `/api/answer` response is logged to `question_logs` (exact
duplicate question strings are ignored via a unique constraint) and increments
`answer_stats`; cached responses also count.
