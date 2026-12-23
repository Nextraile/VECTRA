# VECTRA Frontend

React + Vite single-page app for the VECTRA voice library assistant. See the
[root README](../README.md) for the full project (backend, knowledge-base
ingestion, Docker deployment).

## Development

```bash
cd frontend
npm install
cp .env.example .env   # configure the range sensor WebSocket
npm run dev
```

With `VITE_API_BASE_URL` unset the app calls the backend on
`http://localhost:8000`. For a deployed frontend, set `VITE_API_BASE_URL` to
the backend origin in `.env`.

## Environment variables (`frontend/.env`)

All values are baked into the bundle at build time (Vite `import.meta.env`).

- `VITE_API_BASE_URL` - backend base URL. Empty/unset falls back to
  `http://localhost:8000` in dev; the Docker build forces it empty so the SPA
  calls its own origin (nginx proxies `/api` and `/health`).
- `VITE_RANGE_WS_URL` - person-range sensor WebSocket. A full endpoint
  (`wss://host/distance`) is used as-is; a bare host gets `VITE_RANGE_WS_PATH`
  appended. When unset it is derived from `VITE_API_BASE_URL`.
- `VITE_RANGE_WS_PATH` - sensor path, default `/distance`.
- `VITE_RANGE_SOCKET_ENABLED` - set `false` to disable the sensor socket.
- `VITE_RANGE_RECONNECT_MS` / `VITE_RANGE_RECONNECT_MAX_MS` - reconnect
  backoff bounds in milliseconds (default `2000` / `30000`).

## Docker

The root `docker-compose.yml` builds this app (`frontend/Dockerfile`:
Node build -> nginx) and serves it on `http://localhost:8080` by default,
proxying `/api` and `/health` to the backend service. `frontend/.env` is
included in the Docker build context, so create it from `.env.example` before
`docker compose up --build`.

```bash
docker compose up --build frontend
```
