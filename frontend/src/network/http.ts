const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

export function setAuthToken(token: string | null): void {
  if (token) {
    localStorage.setItem("vectra_admin_token", token);
  } else {
    localStorage.removeItem("vectra_admin_token");
  }
}

export function getAuthToken(): string | null {
  return localStorage.getItem("vectra_admin_token");
}

export function withAuth(init: RequestInit = {}): RequestInit {
  const token = getAuthToken();
  if (!token) return init;

  return {
    ...init,
    headers: {
      ...(init.headers as Record<string, string> | undefined),
      Authorization: `Bearer ${token}`,
    },
  };
}

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, detail: unknown, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getDetail(data: unknown): unknown {
  return isRecord(data) && "detail" in data ? data.detail : null;
}

// Backend errors are `{"detail": string}` normally, or a list of
// `{msg, ...}` objects for 422 validation errors.
function detailMessage(detail: unknown): string | null {
  if (typeof detail === "string" && detail) return detail;

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) =>
        isRecord(item) && typeof item.msg === "string" ? item.msg : null
      )
      .filter((msg): msg is string => msg !== null);
    if (messages.length > 0) return messages.join(" ");
  }

  return null;
}

export async function requestJson<T>(
  path: string,
  init: RequestInit | undefined,
  parse: (data: unknown) => T
): Promise<T> {
  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}${path}`, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(0, null, "Could not reach the server.");
  }

  const data: unknown = await response.json().catch(() => null);

  if (!response.ok) {
    const detail = getDetail(data);
    throw new ApiError(
      response.status,
      detail,
      detailMessage(detail) ?? `Request failed (${response.status}).`
    );
  }

  return parse(data);
}
