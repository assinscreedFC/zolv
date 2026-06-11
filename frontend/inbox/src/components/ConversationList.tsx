// ConversationList — UI-SPEC Surface 2
// Etats: empty, loading (skeleton), populated
import React from "react";
import type { ConversationSummary } from "../types";
import { ConversationItem } from "./ConversationItem";

interface ConversationListProps {
  conversations: ConversationSummary[] | null;
  loading: boolean;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function ConversationList({
  conversations,
  loading,
  selectedId,
  onSelect,
}: ConversationListProps): React.ReactElement {
  if (loading) {
    return (
      <div className="conv-list-skeleton" aria-busy="true">
        <div className="conv-list-skeleton-row" />
        <div className="conv-list-skeleton-row" />
        <div className="conv-list-skeleton-row" />
      </div>
    );
  }

  if (!conversations || conversations.length === 0) {
    return (
      <div className="conv-list-empty">
        <p className="conv-list-empty-heading">
          Aucune conversation en attente
        </p>
        <p className="conv-list-empty-body">
          Les conversations escaladées apparaissent ici.
        </p>
      </div>
    );
  }

  return (
    <div role="list">
      {conversations.map((conv) => (
        <ConversationItem
          key={conv.id}
          conversation={conv}
          isActive={conv.id === selectedId}
          onClick={() => onSelect(conv.id)}
        />
      ))}
    </div>
  );
}
