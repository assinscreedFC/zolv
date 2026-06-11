// ReplyBox — textarea + CTA "Envoyer et clôturer"
// Etats: idle, submitting, success, error
import React, { useState } from "react";
import type { ReplyState } from "../hooks/useConversation";

interface ReplyBoxProps {
  replyState: ReplyState;
  onSubmit: (content: string) => void;
}

export function ReplyBox({
  replyState,
  onSubmit,
}: ReplyBoxProps): React.ReactElement {
  const [text, setText] = useState("");

  const isSubmitting = replyState.phase === "submitting";
  const isSuccess = replyState.phase === "success";
  const isDisabled = isSubmitting || isSuccess || text.trim().length === 0;

  function handleSubmit(): void {
    if (isDisabled) return;
    onSubmit(text.trim());
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>): void {
    // Shift+Enter = retour a la ligne, Enter seul = soumission
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  }

  return (
    <div className="reply-box">
      <textarea
        rows={4}
        placeholder="Rédigez votre réponse…"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={handleKeyDown}
        disabled={isSubmitting || isSuccess}
        aria-label="Votre réponse"
      />
      <div className="reply-box-actions">
        <span className="reply-box-flash">
          {isSuccess && (
            <span className="success">
              Réponse envoyée. Conversation clôturée.
            </span>
          )}
          {replyState.phase === "error" && (
            <span className="error">
              L&apos;envoi a échoué. Vérifiez votre connexion et réessayez.
            </span>
          )}
        </span>
        <button
          type="button"
          className="reply-box-cta"
          disabled={isDisabled}
          onClick={handleSubmit}
        >
          {isSubmitting ? "Envoi…" : "Envoyer et clôturer"}
        </button>
      </div>
    </div>
  );
}
