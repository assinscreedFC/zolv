// Types de données inbox — UI-SPEC Surface 2
// Conform aux shapes /admin/inbox (Plan 03)

export interface ConversationSummary {
  id: string;
  status: "escalated" | "open" | "resolved";
  created_at: string;
}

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
