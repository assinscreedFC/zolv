// Types de données inbox — UI-SPEC Surface 2
// Conform aux shapes /admin/inbox (Plan 03)

export interface ConversationSummary {
  id: string;
  status: "escalated" | "open" | "resolved";
  created_at: string;
}

// === Types Dashboard (Phase 6 Plan 03) ===

export interface StatsData {
  total: number;
  resolution_rate: number;
  escalated_count: number;
  period: string;
}

export interface ConversationRow {
  id: string;
  status: "open" | "auto_sent" | "escalated" | "resolved";
  created_at: string;
  preview: string | null;
}

export interface ConvsData {
  items: ConversationRow[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type Period = "7d" | "30d" | "all";
export type StatusFilter = "all" | "open" | "auto_sent" | "escalated" | "resolved";

export interface Citation {
  title: string;
  url?: string;
}

export interface Message {
  role: "user" | "assistant" | "human";
  content: string;
  created_at: string;
}

export interface ConversationDetail {
  id: string;
  status: "escalated" | "open" | "resolved";
  draft: string | null;
  confidence?: number | null;
  messages: Message[];
  sources?: Citation[];
}
