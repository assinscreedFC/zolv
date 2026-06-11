// ConversationDetail — panneau droit: header + MessageHistory + AgentDraft + ConfidenceBar + SourceList + ReplyBox
import React, { useEffect } from "react";
import type { ConversationDetail as ConvDetail } from "../types";
import type { ReplyState } from "../hooks/useConversation";
import { StatusBadge } from "./StatusBadge";
import { MessageHistory } from "./MessageHistory";
import { AgentDraft } from "./AgentDraft";
import { ConfidenceBar } from "./ConfidenceBar";
import { SourceList } from "./SourceList";
import { ReplyBox } from "./ReplyBox";
import { EmptySelection } from "./EmptySelection";

interface ConversationDetailProps {
  detail: ConvDetail | null;
  loading: boolean;
  replyState: ReplyState;
  onSubmitReply: (content: string) => void;
  onReplySent: () => void;
}

export function ConversationDetail({
  detail,
  loading,
  replyState,
  onSubmitReply,
  onReplySent,
}: ConversationDetailProps): React.ReactElement {
  // Apres succes, retirer la conv de la liste (appel parent)
  useEffect(() => {
    if (replyState.phase === "success") {
      const timer = setTimeout(() => {
        onReplySent();
      }, 1200);
      return () => clearTimeout(timer);
    }
  }, [replyState.phase, onReplySent]);

  if (loading) {
    return (
      <div className="conv-detail-loaded">
        <div className="conv-detail-body">
          <div
            className="conv-list-skeleton-row"
            style={{ height: "120px" }}
            aria-busy="true"
          />
        </div>
      </div>
    );
  }

  if (!detail) {
    return <EmptySelection />;
  }

  const showDraft = detail.status === "escalated" && detail.draft;

  return (
    <div className="conv-detail-loaded">
      <div className="conv-detail-header">
        <span className="conv-detail-id">{detail.id}</span>
        <StatusBadge status={detail.status} />
      </div>

      <div className="conv-detail-body">
        <MessageHistory messages={detail.messages} />

        {showDraft && <AgentDraft draft={detail.draft as string} />}

        {detail.confidence != null && detail.confidence > 0 && (
          <ConfidenceBar confidence={detail.confidence} />
        )}

        {detail.sources && detail.sources.length > 0 && (
          <SourceList sources={detail.sources} />
        )}
      </div>

      {detail.status === "escalated" && (
        <ReplyBox replyState={replyState} onSubmit={onSubmitReply} />
      )}
    </div>
  );
}
