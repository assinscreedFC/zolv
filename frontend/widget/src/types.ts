/** Role d'un message dans la conversation. */
export type Role = "user" | "assistant" | "human";

/** Message de la conversation affiché dans le widget. */
export interface ChatMessage {
  role: Role;
  content: string;
}

/** Citation source retournee par l'agent dans l'event done. */
export interface Citation {
  title: string;
  url?: string;
}

/** Etat global du stream SSE / de la conversation. */
export type ChatStatus = "idle" | "streaming" | "escalated" | "error";

/** Configuration du widget lue depuis les data-attributes du script tag. */
export interface WidgetConfig {
  apiBase: string;
  title: string;
  position: "bottom-right" | "bottom-left";
  accent: string;
  accentFg: string;
}
