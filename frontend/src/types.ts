export interface User { id: number; email: string; name: string }

export interface Doc {
  id: number; filename: string; title: string; model: string; size_bytes: number; pages: number; chunk_count: number;
  status: "queued" | "processing" | "ready" | "failed"; stage: string; progress: number; error: string | null;
  variants: string[]; uploaded_at: string;
}

export interface Source {
  id: string; doc_id: number; doc_title: string; model: string; page: number; section: string; kind: string; snippet: string;
}

export interface TraceStep {
  step: string; query?: string; model?: string | null; found?: number; coverage?: number;
  intent?: string; provider?: string; models?: string[]; aspects?: string[]; reason?: string; carried_context?: boolean; documents?: number;
}

export interface Message {
  id: number; role: "user" | "assistant"; content: string; sources: Source[]; trace: TraceStep[];
  support: "full" | "partial" | "none" | ""; mode: "llm" | "extractive" | ""; created_at: string;
}

export interface Conversation { id: number; title: string; updated_at: string }
export interface LibrarySummary { models: { model: string; documents: number; passages: number }[]; ready_documents: number }
export interface ChatStatus { llm: boolean; provider?: "gemini" | "claude" | "none"; model?: string | null; embedder: string }
