import type { ChatStatus, Conversation, Doc, LibrarySummary, Message, User } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

type Listener = () => void;
let onUnauthorized: Listener = () => {};
export const setUnauthorizedHandler = (fn: Listener) => { onUnauthorized = fn; };

async function request<T>(path: string, init: RequestInit = {}, opts: { silent401?: boolean } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { credentials: "same-origin", ...init });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && !opts.silent401) onUnauthorized();
    const detail = body?.detail;
    const msg = typeof detail === "string" ? detail : Array.isArray(detail) ? friendlyValidation(detail) : "Something went wrong. Try again.";
    throw new ApiError(res.status, msg);
  }
  return body as T;
}

function friendlyValidation(items: { loc?: (string | number)[]; msg?: string }[]): string {
  const f = items[0];
  const field = f?.loc?.[f.loc.length - 1];
  if (field === "email") return "Enter a valid email address.";
  return f?.msg ?? "Check the form and try again.";
}

const json = (method: string, data?: unknown): RequestInit => ({
  method, headers: { "Content-Type": "application/json" }, body: data === undefined ? undefined : JSON.stringify(data),
});

export const api = {
  me: () => request<User>("/auth/me", {}, { silent401: true }),
  login: (email: string, password: string) => request<User>("/auth/login", json("POST", { email, password }), { silent401: true }),
  register: (email: string, password: string, name: string) => request<User>("/auth/register", json("POST", { email, password, name }), { silent401: true }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),

  documents: () => request<Doc[]>("/documents"),
  upload: (file: File, model: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("model", model);
    return request<Doc>("/documents", { method: "POST", body: fd });
  },
  patchDoc: (id: number, data: { model?: string; title?: string }) => request<Doc>(`/documents/${id}`, json("PATCH", data)),
  deleteDoc: (id: number) => request<void>(`/documents/${id}`, { method: "DELETE" }),
  reprocess: (id: number) => request<Doc>(`/documents/${id}/reprocess`, { method: "POST" }),
  library: () => request<LibrarySummary>("/library"),

  status: () => request<ChatStatus>("/chat/status"),
  conversations: () => request<Conversation[]>("/conversations"),
  createConversation: () => request<Conversation>("/conversations", { method: "POST" }),
  conversation: (id: number) => request<Conversation & { messages: Message[] }>(`/conversations/${id}`),
  deleteConversation: (id: number) => request<void>(`/conversations/${id}`, { method: "DELETE" }),
  ask: (id: number, content: string) =>
    request<{ conversation: Conversation; user_message: Message; assistant_message: Message }>(
      `/conversations/${id}/messages`, json("POST", { content }),
    ),
};

export const pdfUrl = (docId: number, page?: number) => `/api/documents/${docId}/file${page ? `#page=${page}` : ""}`;
