import type {
  AnswerFormat,
  CorpusStats,
  DocumentItem,
  LogEntry,
  QueryResponse,
  User,
} from "./types";

const TOKEN_KEY = "fusionrag_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) message = String(err.detail);
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export const api = {
  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  register: (email: string, name: string, password: string) =>
    apiFetch<{ access_token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, name, password }),
    }),

  demoLogin: () =>
    apiFetch<{ access_token: string; user: User }>("/api/auth/demo", {
      method: "POST",
    }),

  me: () => apiFetch<{ user: User }>("/api/auth/me"),

  health: () =>
    apiFetch<{
      status: string;
      rag_active: boolean;
      stats: CorpusStats;
      llm_provider: string;
      providers_configured: { gemini: boolean; groq: boolean };
    }>("/api/health"),

  listDocuments: () =>
    apiFetch<{ documents: DocumentItem[]; stats: CorpusStats }>("/api/documents"),

  uploadDocument: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<{ document: DocumentItem; stats: CorpusStats }>("/api/documents", {
      method: "POST",
      body: form,
    });
  },

  deleteDocument: (documentId: string) =>
    apiFetch<{ deleted: boolean; stats: CorpusStats }>(`/api/documents/${documentId}`, {
      method: "DELETE",
    }),

  rebuildIndexes: () =>
    apiFetch<{ stats: CorpusStats }>("/api/index/build", { method: "POST" }),

  query: (question: string, answer_format: AnswerFormat) =>
    apiFetch<QueryResponse>("/api/query", {
      method: "POST",
      body: JSON.stringify({ question, answer_format }),
    }),

  listLogs: (limit = 25) => apiFetch<{ logs: LogEntry[] }>(`/api/logs?limit=${limit}`),

  clearLogs: () => apiFetch<{ cleared: number }>("/api/logs", { method: "DELETE" }),

  deleteLog: (logId: number) =>
    apiFetch<{ deleted: boolean }>(`/api/logs/${logId}`, { method: "DELETE" }),

  sendFeedback: (logId: number, feedback: 1 | -1) =>
    apiFetch<{ updated: boolean }>(`/api/logs/${logId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ feedback }),
    }),

  pdfUrl: (documentId: string, pageNumber?: number) =>
    `/api/documents/${documentId}/pdf${pageNumber ? `#page=${pageNumber}` : ""}`,
};
