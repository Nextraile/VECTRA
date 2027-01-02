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
    image: typeof value.image === "string" ? value.image : null,
    link: Array.isArray(value.link)
      ? value.link.filter((item): item is string => typeof item === "string")
      : [],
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

export interface QAEntry {
  id: string;
  question: string;
  answers: string;
  image: string | null;
  link: string[];
  source: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface QAList {
  items: QAEntry[];
  total: number;
  page: number;
  page_size: number;
}

export interface QAPayload {
  question: string;
  answers: string;
  image?: string | null;
  link?: string[];
  source?: string | null;
}

export interface QuestionLog {
  id: number;
  question: string;
  confidence: Confidence;
  created_at: string;
}

export interface QuestionLogList {
  items: QuestionLog[];
  total: number;
  page: number;
  page_size: number;
}

export interface AnswerStats {
  confident_count: number;
  unsure_count: number;
  total_count: number;
  updated_at: string | null;
}

export interface ActivityLog {
  timestamp: string;
  actor: string;
  role: string | null;
  action: string;
  status: number;
  ip: string | null;
  detail: string | null;
}

export interface ActivityLogList {
  items: ActivityLog[];
  total: number;
  page: number;
  page_size: number;
}

function parseQAEntry(value: unknown): QAEntry {
  if (
    !isRecord(value) ||
    typeof value.id !== "string" ||
    typeof value.question !== "string" ||
    typeof value.answers !== "string"
  ) {
    throw new Error("Invalid QA entry from server.");
  }
  return {
    id: value.id,
    question: value.question,
    answers: value.answers,
    image: typeof value.image === "string" ? value.image : null,
    link: Array.isArray(value.link)
      ? value.link.filter((item): item is string => typeof item === "string")
      : [],
    source: typeof value.source === "string" ? value.source : null,
    created_at: typeof value.created_at === "string" ? value.created_at : null,
    updated_at: typeof value.updated_at === "string" ? value.updated_at : null,
  };
}

function parseQAList(data: unknown): QAList {
  if (
    !isRecord(data) ||
    !Array.isArray(data.items) ||
    typeof data.total !== "number" ||
    typeof data.page !== "number" ||
    typeof data.page_size !== "number"
  ) {
    throw new Error("Invalid QA list from server.");
  }
  return {
    items: data.items.map(parseQAEntry),
    total: data.total,
    page: data.page,
    page_size: data.page_size,
  };
}

function parseQuestionLogList(data: unknown): QuestionLogList {
  if (
    !isRecord(data) ||
    !Array.isArray(data.items) ||
    typeof data.total !== "number" ||
    typeof data.page !== "number" ||
    typeof data.page_size !== "number"
  ) {
    throw new Error("Invalid question log list from server.");
  }
  return {
    items: data.items.map((item) => {
      if (
        !isRecord(item) ||
        typeof item.id !== "number" ||
        typeof item.question !== "string" ||
        typeof item.created_at !== "string"
      ) {
        throw new Error("Invalid question log entry from server.");
      }
      return {
        id: item.id,
        question: item.question,
        confidence: parseConfidence(item.confidence),
        created_at: item.created_at,
      };
    }),
    total: data.total,
    page: data.page,
    page_size: data.page_size,
  };
}

function parseAnswerStats(data: unknown): AnswerStats {
  if (
    !isRecord(data) ||
    typeof data.confident_count !== "number" ||
    typeof data.unsure_count !== "number" ||
    typeof data.total_count !== "number"
  ) {
    throw new Error("Invalid answer stats from server.");
  }
  return {
    confident_count: data.confident_count,
    unsure_count: data.unsure_count,
    total_count: data.total_count,
    updated_at: typeof data.updated_at === "string" ? data.updated_at : null,
  };
}

function parseAdminUser(data: unknown): AdminUser {
  if (
    !isRecord(data) ||
    typeof data.id !== "number" ||
    typeof data.username !== "string" ||
    typeof data.email !== "string" ||
    (data.role !== "admin" && data.role !== "superadmin")
  ) {
    throw new Error("Invalid admin user from server.");
  }
  return {
    id: data.id,
    username: data.username,
    email: data.email,
    role: data.role,
  };
}

export function listQA(
  page = 1,
  pageSize = 20,
  search = "",
  sortBy = "question",
  sortOrder = "asc"
): Promise<QAList> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
    sort_by: sortBy,
    sort_order: sortOrder,
  });
  if (search.trim()) params.set("search", search.trim());
  return requestJson(
    `/api/admin/qa?${params.toString()}`,
    withAuth(),
    parseQAList
  );
}

export function createQA(payload: QAPayload): Promise<QAEntry> {
  return requestJson(
    "/api/admin/qa",
    withAuth({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
    parseQAEntry
  );
}

export function updateQA(id: string, payload: QAPayload): Promise<QAEntry> {
  return requestJson(
    `/api/admin/qa/${encodeURIComponent(id)}`,
    withAuth({
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
    parseQAEntry
  );
}

export function deleteQA(id: string): Promise<{ deleted: boolean; id: string }> {
  return requestJson(
    `/api/admin/qa/${encodeURIComponent(id)}`,
    withAuth({ method: "DELETE" }),
    (data) => {
      if (
        !isRecord(data) ||
        typeof data.deleted !== "boolean" ||
        typeof data.id !== "string"
      ) {
        throw new Error("Invalid QA delete response from server.");
      }
      return { deleted: data.deleted, id: data.id };
    }
  );
}

export function listQuestions(
  confidence: "" | Confidence = "",
  page = 1,
  pageSize = 20
): Promise<QuestionLogList> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (confidence) params.set("confidence", confidence);
  return requestJson(
    `/api/admin/questions?${params.toString()}`,
    withAuth(),
    parseQuestionLogList
  );
}

export function getAnswerStats(): Promise<AnswerStats> {
  return requestJson("/api/admin/stats", withAuth(), parseAnswerStats);
}

export function getPublicStats(): Promise<AnswerStats> {
  return requestJson("/api/public/stats", undefined, parseAnswerStats);
}

function parseActivityLogList(data: unknown): ActivityLogList {
  if (
    !isRecord(data) ||
    !Array.isArray(data.items) ||
    typeof data.total !== "number" ||
    typeof data.page !== "number" ||
    typeof data.page_size !== "number"
  ) {
    throw new Error("Invalid admin activity log from server.");
  }
  return {
    items: data.items.map((item) => {
      if (
        !isRecord(item) ||
        typeof item.timestamp !== "string" ||
        typeof item.actor !== "string" ||
        typeof item.action !== "string" ||
        typeof item.status !== "number"
      ) {
        throw new Error("Invalid admin activity entry from server.");
      }
      return {
        timestamp: item.timestamp,
        actor: item.actor,
        role: typeof item.role === "string" ? item.role : null,
        action: item.action,
        status: item.status,
        ip: typeof item.ip === "string" ? item.ip : null,
        detail: typeof item.detail === "string" ? item.detail : null,
      };
    }),
    total: data.total,
    page: data.page,
    page_size: data.page_size,
  };
}

export function listActivityLogs(
  page = 1,
  pageSize = 20
): Promise<ActivityLogList> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return requestJson(
    `/api/admin/activity?${params.toString()}`,
    withAuth(),
    parseActivityLogList
  );
}

export function createAdminUser(payload: {
  username: string;
  email: string;
  password: string;
}): Promise<AdminUser> {
  return requestJson(
    "/api/admin/users",
    withAuth({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
    parseAdminUser
  );
}

export function deleteAdminUser(userId: number): Promise<{ deleted: boolean; id: number }> {
  return requestJson(
    `/api/admin/users/${userId}`,
    withAuth({ method: "DELETE" }),
    (data) => {
      if (
        !isRecord(data) ||
        typeof data.deleted !== "boolean" ||
        typeof data.id !== "number"
      ) {
        throw new Error("Invalid admin delete response from server.");
      }
      return { deleted: data.deleted, id: data.id };
    }
  );
}

export function clearAnswerCache(): Promise<{ deleted: boolean }> {
  return requestJson(
    "/api/answer/cache/clear",
    withAuth({ method: "POST" }),
    (data) => {
      if (!isRecord(data) || typeof data.deleted !== "boolean") {
        throw new Error("Invalid cache clear response from server.");
      }
      return { deleted: data.deleted };
    }
  );
}

export function uploadQAImage(file: File): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson(
    "/api/admin/qa/image",
    withAuth({ method: "POST", body: formData }),
    (data) => {
      if (!isRecord(data) || typeof data.url !== "string") {
        throw new Error("Invalid image upload response from server.");
      }
      return { url: data.url };
    }
  );
}
