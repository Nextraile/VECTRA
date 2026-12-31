import { requestJson, setAuthToken, withAuth } from "./http";
import type {
  AnswerRequest,
  AnswerResponse,
  Confidence,
  HealthResponse,
  Reference,
  SttResponse,
} from "@/types/api";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseHealth(data: unknown): HealthResponse {
  if (!isRecord(data) || typeof data.status !== "string") {
    throw new Error("Invalid health response from server.");
  }
  return { status: data.status };
}

function parseStt(data: unknown): SttResponse {
  if (
    !isRecord(data) ||
    typeof data.language !== "string" ||
    typeof data.text !== "string"
  ) {
    throw new Error("Invalid speech-to-text response from server.");
  }
  return { language: data.language, text: data.text };
}

function parseConfidence(value: unknown): Confidence {
  if (value === "confident" || value === "unsure") return value;
  throw new Error("Invalid confidence value from server.");
}

function parseReference(value: unknown): Reference {
  if (
    !isRecord(value) ||
    typeof value.question !== "string" ||
    typeof value.answer !== "string" ||
    typeof value.source !== "string"
  ) {
    throw new Error("Invalid reference in answer response from server.");
  }
  return {
    question: value.question,
    answer: value.answer,
    source: value.source,
  };
}

function parseReferences(value: unknown): Reference[] {
  // Older deployments may not send `references` yet.
  if (value === undefined) return [];
  if (!Array.isArray(value)) {
    throw new Error("Invalid references in answer response from server.");
  }
  return value.map(parseReference);
}

function parseAnswer(data: unknown): AnswerResponse {
  if (
    !isRecord(data) ||
    typeof data.text_answer !== "string" ||
    typeof data.duration !== "number" ||
    typeof data.audio_base64 !== "string"
  ) {
    throw new Error("Invalid answer response from server.");
  }
  return {
    confidence: parseConfidence(data.confidence),
    text_answer: data.text_answer,
    duration: data.duration,
    audio_base64: data.audio_base64,
    references: parseReferences(data.references),
  };
}

export function checkHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson("/health", { signal }, parseHealth);
}

export function transcribeAudio(
  audio: Blob,
  filename = "audio.webm",
  signal?: AbortSignal
): Promise<SttResponse> {
  const formData = new FormData();
  formData.append("audio", audio, filename);

  return requestJson("/api/stt", { method: "POST", body: formData, signal }, parseStt);
}

export function getAnswer(
  question: string,
  signal?: AbortSignal
): Promise<AnswerResponse> {
  const payload: AnswerRequest = { question };

  return requestJson(
    "/api/answer",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    },
    parseAnswer
  );
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  user_id: number;
  username: string;
  role: "admin" | "superadmin";
}

export interface AdminUser {
  id: number;
  username: string;
  email: string;
  role: "admin" | "superadmin";
}

function parseLogin(data: unknown): LoginResponse {
  if (
    !isRecord(data) ||
    typeof data.access_token !== "string" ||
    typeof data.user_id !== "number" ||
    typeof data.username !== "string" ||
    (data.role !== "admin" && data.role !== "superadmin")
  ) {
    throw new Error("Invalid login response from server.");
  }
  return {
    access_token: data.access_token,
    token_type: "bearer",
    user_id: data.user_id,
    username: data.username,
    role: data.role,
  };
}

function parseAdminUsers(data: unknown): AdminUser[] {
  if (!Array.isArray(data)) {
    throw new Error("Invalid admin users response from server.");
  }
  return data.map((item) => {
    if (
      !isRecord(item) ||
      typeof item.id !== "number" ||
      typeof item.username !== "string" ||
      typeof item.email !== "string" ||
      (item.role !== "admin" && item.role !== "superadmin")
    ) {
      throw new Error("Invalid admin user in response from server.");
    }
    return {
      id: item.id,
      username: item.username,
      email: item.email,
      role: item.role,
    };
  });
}

export function login(payload: LoginRequest): Promise<LoginResponse> {
  return requestJson(
    "/api/login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
    (data) => {
      const result = parseLogin(data);
      setAuthToken(result.access_token);
      return result;
    }
  );
}

export function logout(): void {
  setAuthToken(null);
}

export function listAdminUsers(): Promise<AdminUser[]> {
  return requestJson("/api/admin/users", withAuth(), parseAdminUsers);
}
