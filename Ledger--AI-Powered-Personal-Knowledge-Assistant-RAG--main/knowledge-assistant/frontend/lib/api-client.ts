/**
 * Typed API client for the backend.
 *
 * Access tokens live in memory (module-level variable) rather than
 * localStorage, to reduce XSS token-theft surface; refresh tokens are kept
 * in localStorage since they're only used against /auth/refresh and we
 * accept that tradeoff for a portfolio project (production would use an
 * httpOnly cookie set by the backend instead).
 */
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

let accessToken: string | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function getAccessToken() {
  return accessToken;
}

export function setRefreshToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem("refresh_token", token);
  else localStorage.removeItem("refresh_token");
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("refresh_token");
}

class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function refreshAccessToken(): Promise<boolean> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return false;

  const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!resp.ok) return false;

  const data = await resp.json();
  setAccessToken(data.access_token);
  setRefreshToken(data.refresh_token);
  return true;
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  isFormData?: boolean;
  skipAuth?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}, _retried = false): Promise<T> {
  const { method = "GET", body, isFormData = false, skipAuth = false } = options;

  const headers: Record<string, string> = {};
  if (!isFormData) headers["Content-Type"] = "application/json";
  if (!skipAuth && accessToken) headers["Authorization"] = `Bearer ${accessToken}`;

  const resp = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body ? (isFormData ? (body as FormData) : JSON.stringify(body)) : undefined,
  });

  if (resp.status === 401 && !skipAuth && !_retried) {
    const refreshed = await refreshAccessToken();
    if (refreshed) return request<T>(path, options, true);
  }

  if (!resp.ok) {
    let message = resp.statusText;
    try {
      const errBody = await resp.json();
      message = errBody.error || errBody.detail || message;
    } catch {
      /* response wasn't JSON */
    }
    throw new ApiError(message, resp.status);
  }

  if (resp.status === 204) return undefined as T;
  return resp.json();
}

// ---- Types mirroring backend Pydantic schemas ----

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface Citation {
  chunk_id: string;
  document_id: string;
  document_title: string;
  source_url: string | null;
  snippet: string;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface Source {
  id: string;
  source_type: "gmail" | "google_drive" | "notion" | "pdf_upload" | "markdown" | "text_file";
  display_name: string;
  is_active: boolean;
  last_synced_at: string | null;
  created_at: string;
}

export interface DocumentListItem {
  id: string;
  title: string;
  mime_type: string;
  is_indexed: boolean;
  created_at: string;
}

export interface IngestionJob {
  id: string;
  job_type: string;
  status: "pending" | "running" | "success" | "failed" | "retrying";
  documents_processed: number;
  documents_failed: number;
  retry_count: number;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface AnalyticsSummary {
  documents_total: number;
  documents_indexed: number;
  conversations_total: number;
  assistant_messages_total: number;
  feedback_up: number;
  feedback_down: number;
}

// ---- API surface ----

export const api = {
  auth: {
    register: (email: string, password: string, full_name?: string) =>
      request<User>("/auth/register", { method: "POST", body: { email, password, full_name }, skipAuth: true }),
    login: async (email: string, password: string) => {
      const tokens = await request<{ access_token: string; refresh_token: string; expires_in: number }>(
        "/auth/login",
        { method: "POST", body: { email, password }, skipAuth: true }
      );
      setAccessToken(tokens.access_token);
      setRefreshToken(tokens.refresh_token);
      return tokens;
    },
    logout: async () => {
      const refreshToken = getRefreshToken();
      if (refreshToken) {
        await request("/auth/logout", { method: "POST", body: { refresh_token: refreshToken } }).catch(() => {});
      }
      setAccessToken(null);
      setRefreshToken(null);
    },
    me: () => request<User>("/auth/me"),
  },

  sources: {
    list: () => request<Source[]>("/sources"),
    delete: (id: string) => request<void>(`/sources/${id}`, { method: "DELETE" }),
    googleAuthorize: () => request<{ authorization_url: string; state: string }>("/sources/google/authorize"),
    notionAuthorize: () => request<{ authorization_url: string; state: string }>("/sources/notion/authorize"),
  },

  ingestion: {
    trigger: (source_id: string) => request<IngestionJob>("/ingest", { method: "POST", body: { source_id } }),
    listJobs: () => request<IngestionJob[]>("/jobs"),
    getJob: (id: string) => request<IngestionJob>(`/jobs/${id}`),
  },

  documents: {
    list: (limit = 50, offset = 0) => request<DocumentListItem[]>(`/documents?limit=${limit}&offset=${offset}`),
    delete: (id: string) => request<void>(`/documents/${id}`, { method: "DELETE" }),
    upload: (file: File) => {
      const formData = new FormData();
      formData.append("file", file);
      return request<DocumentListItem>("/documents/upload", { method: "POST", body: formData, isFormData: true });
    },
  },

  chat: {
    send: (message: string, conversation_id?: string) =>
      request<{ conversation_id: string; message_id: string; content: string; citations: Citation[]; latency_ms: number }>(
        "/chat",
        { method: "POST", body: { message, conversation_id } }
      ),
    history: () => request<Conversation[]>("/history"),
    getConversation: (id: string) => request<ConversationDetail>(`/history/${id}`),
  },

  feedback: {
    submit: (message_id: string, rating: "up" | "down", comment?: string) =>
      request("/feedback", { method: "POST", body: { message_id, rating, comment } }),
  },

  analytics: {
    get: () => request<AnalyticsSummary>("/analytics"),
  },
};

export { ApiError };
