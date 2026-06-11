/**
 * useChat — Hook SSE via fetch ReadableStream
 *
 * Utilise fetch POST (pas EventSource qui ne supporte que GET).
 * Parse le format SSE : blocs separes par "\n\n", lignes "data: {json}".
 * Persist le conversation_id en localStorage pour reprendre apres rechargement.
 *
 * Source: RESEARCH Pattern 7
 */
import { useState, useRef, useCallback } from "react";
import type { ChatMessage, ChatStatus, Citation } from "../types";

const STORAGE_KEY = "zolv_conv_id";

interface UseChatReturn {
  messages: ChatMessage[];
  status: ChatStatus;
  streamingLabel: string;
  citations: Citation[];
  sendMessage: (text: string) => Promise<void>;
}

export function useChat(apiBase: string): UseChatReturn {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [status, setStatus] = useState<ChatStatus>("idle");
  const [streamingLabel, setStreamingLabel] = useState<string>("");
  const [citations, setCitations] = useState<Citation[]>([]);

  // Ref pour le conversation_id (evite les re-renders)
  const convIdRef = useRef<string>(
    typeof localStorage !== "undefined"
      ? (localStorage.getItem(STORAGE_KEY) ?? "")
      : ""
  );

  const sendMessage = useCallback(
    async (text: string): Promise<void> => {
      if (!text.trim()) return;

      // Ajouter le message utilisateur immediatement
      setMessages((prev) => [...prev, { role: "user", content: text }]);
      setStatus("streaming");
      setStreamingLabel("");
      setCitations([]);

      let res: Response;
      try {
        res = await fetch(`${apiBase}/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: text,
            conversation_id: convIdRef.current || undefined,
          }),
        });
      } catch {
        // Erreur reseau (offline, DNS, CORS)
        setStatus("error");
        return;
      }

      if (!res.ok || !res.body) {
        setStatus("error");
        return;
      }

      // Lecture SSE via ReadableStream (POST SSE — EventSource ne supporte pas POST)
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      // Accumulateur pour reconstruire le contenu de la bulle assistant token par token
      let assistantContent = "";
      let assistantCreated = false;

      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });

          // Les blocs SSE sont separes par "\n\n"
          const blocks = buffer.split("\n\n");
          // Le dernier element peut etre incomplet — le garder dans le buffer
          buffer = blocks.pop() ?? "";

          for (const block of blocks) {
            if (!block.trim()) continue;

            // Chercher la ligne "data: ..."
            const dataLine = block
              .split("\n")
              .find((l) => l.startsWith("data:"));
            if (!dataLine) continue;

            let event: Record<string, unknown>;
            try {
              event = JSON.parse(dataLine.slice(5).trim()) as Record<
                string,
                unknown
              >;
            } catch {
              continue; // ligne malformee — ignorer
            }

            if (event.type === "status") {
              // Label de statut intermediaire (classify / retrieve / guardrail)
              setStreamingLabel((event.label as string) ?? "");
            } else if (event.type === "token") {
              // Accumuler le token dans la bulle assistant
              assistantContent += (event.delta as string) ?? "";
              const content = assistantContent;

              setMessages((prev) => {
                if (assistantCreated) {
                  // Mettre a jour la derniere bulle assistant
                  return [
                    ...prev.slice(0, -1),
                    { role: "assistant", content },
                  ];
                } else {
                  // Creer la bulle assistant
                  return [...prev, { role: "assistant", content }];
                }
              });

              if (!assistantCreated) {
                assistantCreated = true;
                setStreamingLabel(""); // effacer le label de statut
              }
            } else if (event.type === "done") {
              // Persister le conversation_id pour reprise
              const convId =
                (event.conversation_id as string | undefined) ??
                convIdRef.current;
              if (convId) {
                convIdRef.current = convId;
                if (typeof localStorage !== "undefined") {
                  localStorage.setItem(STORAGE_KEY, convId);
                }
              }

              // Stocker les citations (max 3 en v0 — la limite est dans CitationList)
              const rawCitations = (event.citations as Citation[] | undefined) ?? [];
              setCitations(rawCitations);
              setStatus("idle");
              setStreamingLabel("");
            } else if (event.type === "escalated") {
              // Persister le conversation_id sur escalated aussi (BUG-2 fix)
              const escalatedConvId =
                (event.conversation_id as string | undefined) ??
                convIdRef.current;
              if (escalatedConvId) {
                convIdRef.current = escalatedConvId;
                if (typeof localStorage !== "undefined") {
                  localStorage.setItem(STORAGE_KEY, escalatedConvId);
                }
              }
              setStatus("escalated");
              setStreamingLabel("");
            } else if (event.type === "error") {
              setStatus("error");
              setStreamingLabel("");
            }
          }
        }
      } catch {
        // Erreur de lecture du stream (connexion coupee, etc.)
        setStatus("error");
      } finally {
        reader.releaseLock();
      }
    },
    [apiBase]
  );

  return { messages, status, streamingLabel, citations, sendMessage };
}
