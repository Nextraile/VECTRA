/**
 * Environment-backed configuration for the person-range sensor WebSocket.
 *
 * Vite inlines `import.meta.env.*` at build time, so every export here is a
 * plain string or number constant. Defaults keep `npm run dev` working even
 * when no `.env` file exists.
 */

function readEnv(value: string | undefined, fallback: string): string {
  const trimmed = value?.trim();
  return trimmed ? trimmed : fallback;
}

function readPositiveNumber(value: string | undefined, fallback: number): number {
  const parsed = Number(value?.trim());
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

function toSocketUrl(httpUrl: string): string {
  return httpUrl.replace(/^http/i, "ws");
}

function readPath(value: string | undefined, fallback: string): string {
  const path = readEnv(value, fallback);
  return path.startsWith("/") ? path : `/${path}`;
}

/** Path of the range sensor endpoint, e.g. `wss://host` + `/distance`. */
const RANGE_SOCKET_PATH = readPath(import.meta.env.VITE_RANGE_WS_PATH, "/distance");

/**
 * Fallback host, used only when `VITE_RANGE_WS_URL` is empty. Mirrors the base
 * URL `src/network/http.ts` uses, so a local dev server needs no extra config.
 */
const API_BASE_URL = readEnv(
  import.meta.env.VITE_API_BASE_URL,
  "http://localhost:8000"
).replace(/\/+$/, "");

/**
 * Resolve the range sensor URL.
 *
 * - No `VITE_RANGE_WS_URL`: derive it from `API_BASE_URL` (`http` → `ws`, so
 *   TLS becomes `wss`) plus `VITE_RANGE_WS_PATH`.
 * - `VITE_RANGE_WS_URL` with a path (`wss://host/distance`): used verbatim.
 * - `VITE_RANGE_WS_URL` without a path (`wss://host`): the configured path is
 *   appended, so the two variables stay composable.
 */
function resolveRangeSocketUrl(baseUrl: string, path: string): string {
  const override = import.meta.env.VITE_RANGE_WS_URL?.trim();

  if (!override) return `${toSocketUrl(baseUrl)}${path}`;

  try {
    const url = new URL(override);

    if (url.pathname === "/" || url.pathname === "") url.pathname = path;

    return url.toString();
  } catch {
    return override;
  }
}

export const RANGE_SOCKET_URL = resolveRangeSocketUrl(API_BASE_URL, RANGE_SOCKET_PATH);

/** Set `VITE_RANGE_SOCKET_ENABLED=false` to disable the sensor without code changes. */
export const RANGE_SOCKET_ENABLED =
  readEnv(import.meta.env.VITE_RANGE_SOCKET_ENABLED, "true").toLowerCase() !== "false";

/** First reconnect delay; doubles per failed attempt. */
export const RANGE_RECONNECT_MS = readPositiveNumber(
  import.meta.env.VITE_RANGE_RECONNECT_MS,
  2000
);

/** Upper bound for the reconnect backoff. */
export const RANGE_RECONNECT_MAX_MS = readPositiveNumber(
  import.meta.env.VITE_RANGE_RECONNECT_MAX_MS,
  30000
);
