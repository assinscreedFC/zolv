// MessageHistory — liste des messages d'une conversation
// T-05-22 : rendu JSX text node uniquement, jamais dangerouslySetInnerHTML
import React from "react";
import type { Message } from "../types";

interface MessageHistoryProps {
  messages: Message[];
}

function formatTime(isoStr: string): string {
  const d = new Date(isoStr);
  return d.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function MessageWrapper({
  message,
}: {
  message: Message;
}): React.ReactElement {
  const prefix =
    message.role === "human" ? "Un agent vous répond : " : undefined;

  return (
    <div className={`message-wrapper ${message.role}`}>
      <div className={`message-bubble ${message.role}`}>
        {prefix && <span>{prefix}</span>}
        {message.content}
      </div>
      <span className="message-meta">{formatTime(message.created_at)}</span>
    </div>
  );
}

export function MessageHistory({
  messages,
}: MessageHistoryProps): React.ReactElement {
  return (
    <div
      className="message-history"
      aria-live="polite"
      aria-label="Historique de la conversation"
    >
      {messages.map((msg, i) => (
        <MessageWrapper key={`${msg.role}-${i}`} message={msg} />
      ))}
    </div>
  );
}
