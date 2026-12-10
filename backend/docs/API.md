# VECTRA Backend API

## Base URL

`http://localhost:8000`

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
  "language": "en",
  "text": "Where is the library?"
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
  "question": "Where is the podcast room?"
}
```

The legacy field `text` is also accepted.

### Response

Content-Type: `application/json`

```json
{
  "confidence": "confident",
  "text_answer": "The podcast room is on Floor 1.",
  "duration": 1.75,
  "audio_base64": "BASE64_ENCODED_WAV_AUDIO"
}
```

| Field | Type | Description |
|---|---|---|
| confidence | String | `confident` or `unsure` |
| text_answer | String | Generated answer for display |
| duration | Number | Audio duration in seconds |
| audio_base64 | String | Base64-encoded WAV audio (empty string when TTS fails) |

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
- The answer pipeline is retrieval → LLM structured output → TTS.
- Retrieved context is built from `document` plus `metadata["answer"]` when the
  knowledge base stores question/answer pairs.
- CORS is enabled for the origins in `CORS_ORIGINS`.
- The endpoint is unauthenticated and calls Gemini; keep it on localhost or add
  auth/rate limiting before exposing it publicly.
- If TTS synthesis fails, the endpoint returns `text_answer` with
  `audio_base64=""` and `duration=0.0` instead of dropping the answer.

## Loading the Knowledge Base

The ingestion script reads a CSV with `question` and `answer` columns:

```powershell
cd backend
python -m ingestion.load_qa --csv data/qa.csv --reset
```

The bundled `data/qa.csv` contains English question/answer pairs. Re-run with
`--reset` whenever the CSV changes.

## Docker

From `backend/`:

```powershell
docker compose -f docker/docker-compose.yml up --build
```

Before the first run, create `backend/.env` (or `backend/.env.example` copy)
and set `GEMINI_API_KEY`. The compose file mounts `backend/data/` so the Chroma
DB persists across restarts, caches downloaded STT/TTS/embedding models in a
named volume, and installs CPU-only Torch. The first startup downloads those
models; the `/health` healthcheck allows a five-minute start period for it.

To load QA data inside the container:

```powershell
docker compose -f docker/docker-compose.yml run --rm backend python -m ingestion.load_qa --csv data/qa.csv --reset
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
| `DEBUG` | `true` | Enables FastAPI debug mode |
| `GEMINI_API_KEY` | *(required)* | API key used to authenticate with Gemini |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | Gemini model used to generate answers |
| `STT_MODEL` | `small` | Faster-Whisper model |
| `STT_DEVICE` | `auto` | Faster-Whisper device |
| `STT_COMPUTE_TYPE` | `int8` | Faster-Whisper compute type |
| `TTS_VOICE` | `F1` | Supertonic voice |
| `TTS_LANGUAGE` | `id` | Language passed to Supertonic; match the language of your answers (`en` for the bundled English corpus) |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L12-v2` | Sentence-transformer embedding model |
| `CHROMA_PATH` | `data/chroma` | Persistent Chroma database directory, relative to the backend directory unless absolute |
| `RETRIEVAL_TOP_K` | `5` | Maximum documents retrieved per query |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated list of allowed browser origins |
| `MAX_AUDIO_SIZE` | `10485760` | Maximum upload size in bytes (10 MB) |
| `MAX_CHUNK_SIZE` | `1048576` | Upload read chunk size in bytes (1 MB) |
