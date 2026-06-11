// useConversation — fetch detail + submitReply
// T-05-22 : pas de dangerouslySetInnerHTML — rendu JSX text node uniquement
import { useCallback, useEffect, useState } from "react";
import type { ConversationDetail } from "../types";

export type ConversationState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "loaded"; detail: ConversationDetail }
  | { phase: "error"; message: string };

export type ReplyState =
  | { phase: "idle" }
  | { phase: "submitting" }
  | { phase: "success" }
  | { phase: "error"; message: string };

export function useConversation(
  conversationId: string | null,
  adminKey: string
): {
  convState: ConversationState;
  replyState: ReplyState;
  submitReply: (content: string) => Promise<boolean>;
} {
  const [convState, setConvState] = useState<ConversationState>({
    phase: "idle",
  });
  const [replyState, setReplyState] = useState<ReplyState>({ phase: "idle" });

  useEffect(() => {
    if (!conversationId) {
      setConvState({ phase: "idle" });
      setReplyState({ phase: "idle" });
      return;
    }

    setConvState({ phase: "loading" });
    setReplyState({ phase: "idle" });

    fetch(`/admin/inbox/${conversationId}`, {
      headers: { "X-Admin-Key": adminKey },
    })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json() as Promise<ConversationDetail>;
      })
      .then((detail) => {
        setConvState({ phase: "loaded", detail });
      })
      .catch((err: unknown) => {
        const msg =
          err instanceof Error ? err.message : "Erreur réseau inconnue";
        setConvState({ phase: "error", message: msg });
      });
  }, [conversationId, adminKey]);

  const submitReply = useCallback(
    async (content: string): Promise<boolean> => {
      if (!conversationId) return false;

      setReplyState({ phase: "submitting" });

      try {
        const res = await fetch(`/admin/inbox/${conversationId}/reply`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Admin-Key": adminKey,
          },
          body: JSON.stringify({ content }),
        });

        if (!res.ok) throw new Error(`HTTP ${res.status}`);

        setReplyState({ phase: "success" });
        return true;
      } catch (err: unknown) {
        const msg =
          err instanceof Error ? err.message : "Erreur réseau inconnue";
        setReplyState({ phase: "error", message: msg });
        return false;
      }
    },
    [conversationId, adminKey]
  );

  return { convState, replyState, submitReply };
}
