/**
 * MessageBubble — Rendu texte d'un message
 *
 * SECURITE T-05-06 : le contenu est rendu via JSX text node uniquement.
 * Interdit d'utiliser la prop innerHTML de React — protection XSS (reponses LLM).
 */
import type { ChatMessage } from "../types";

interface MessageBubbleProps {
  message: ChatMessage;
}

export function MessageBubble({ message }: MessageBubbleProps) {
  const { role, content } = message;

  return (
    <div className={`zw-msg zw-msg--${role}`}>
      <div className="zw-msg__bubble">
        {role === "human" && (
          <span>{"Un agent vous répond : "}</span>
        )}
        {/* Rendu texte pur uniquement — aucune injection HTML (T-05-06) */}
        {content}
      </div>
    </div>
  );
}
