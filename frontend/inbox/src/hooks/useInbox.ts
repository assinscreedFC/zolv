// useInbox — fetch la liste des conversations escaladées
// Cle admin gardee en memoire React (jamais localStorage — T-05-21)
import { useCallback, useEffect, useState } from "react";
import type { ConversationSummary } from "../types";

export type InboxState =
  | { phase: "auth" }
  | { phase: "loading"; adminKey: string }
  | { phase: "empty"; adminKey: string; reload: () => void }
  | {
      phase: "loaded";
      adminKey: string;
      conversations: ConversationSummary[];
      reload: () => void;
      removeConversation: (id: string) => void;
    }
  | { phase: "error"; adminKey: string; message: string; reload: () => void };

export function useInbox(): {
  state: InboxState;
  setAdminKey: (key: string) => void;
} {
  // Cle admin en state React — jamais persistee (T-05-21)
  const [adminKey, setAdminKeyState] = useState<string | null>(null);
  const [conversations, setConversations] = useState<
    ConversationSummary[] | null
  >(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const reload = useCallback(() => setTick((t) => t + 1), []);

  const removeConversation = useCallback((id: string) => {
    setConversations((prev) => prev?.filter((c) => c.id !== id) ?? null);
  }, []);

  useEffect(() => {
    if (!adminKey) return;

    setLoading(true);
    setError(null);

    fetch("/admin/inbox", {
      headers: { "X-Admin-Key": adminKey },
    })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json() as Promise<ConversationSummary[]>;
      })
      .then((data) => {
        setConversations(data);
        setLoading(false);
      })
      .catch((err: unknown) => {
        const msg =
          err instanceof Error ? err.message : "Erreur réseau inconnue";
        setError(msg);
        setLoading(false);
      });
  }, [adminKey, tick]);

  const setAdminKey = useCallback((key: string) => {
    setAdminKeyState(key);
    setConversations(null);
  }, []);

  if (!adminKey) {
    return { state: { phase: "auth" }, setAdminKey };
  }

  if (loading || conversations === null) {
    return { state: { phase: "loading", adminKey }, setAdminKey };
  }

  if (error) {
    return {
      state: { phase: "error", adminKey, message: error, reload },
      setAdminKey,
    };
  }

  if (conversations.length === 0) {
    return { state: { phase: "empty", adminKey, reload }, setAdminKey };
  }

  return {
    state: {
      phase: "loaded",
      adminKey,
      conversations,
      reload,
      removeConversation,
    },
    setAdminKey,
  };
}
