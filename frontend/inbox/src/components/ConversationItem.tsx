// ConversationItem — UI-SPEC Surface 2
// Excerpt tronque 1 ligne + badge + bordure accent active
import React from "react";
import type { ConversationSummary } from "../types";
import { StatusBadge } from "./StatusBadge";

interface ConversationItemProps {
  conversation: ConversationSummary;
  isActive: boolean;
  onClick: () => void;
}

function formatTime(isoStr: string): string {
  const d = new Date(isoStr);
  return d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

export function ConversationItem({
  conversation,
  isActive,
  onClick,
}: ConversationItemProps): React.ReactElement {
  const shortId = conversation.id.slice(0, 8);

  return (
    <div
      role="button"
      tabIndex={0}
      className={`conv-item${isActive ? " active" : ""}`}
      onClick={onClick}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onClick();
        }
      }}
      aria-pressed={isActive}
    >
      <div className="conv-item-row">
        <span className="conv-item-excerpt">#{shortId}…</span>
        <span className="conv-item-time">
          {formatTime(conversation.created_at)}
        </span>
      </div>
      <StatusBadge status={conversation.status} />
    </div>
  );
}
