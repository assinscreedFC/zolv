/**
 * MessageList — Liste scrollable des messages
 * aria-live="polite" pour NVDA/VoiceOver
 * Auto-scroll bas sur nouveau message
 */
import { useEffect, useRef } from "react";
import { MessageBubble } from "./MessageBubble";
import { TypingIndicator } from "./TypingIndicator";
import { CitationList } from "./CitationList";
import { EscalationNotice } from "./EscalationNotice";
import type { ChatMessage, ChatStatus, Citation } from "../types";

interface MessageListProps {
  messages: ChatMessage[];
  status: ChatStatus;
  streamingLabel: string;
  citations: Citation[];
}

export function MessageList({
  messages,
  status,
  streamingLabel,
  citations,
}: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // Auto-scroll vers le bas a chaque nouveau message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, status]);

  const isEmpty = messages.length === 0;
  const isStreaming = status === "streaming";
  const isEscalated = status === "escalated";

  // Determiner si on affiche l'indicateur de frappe
  // On l'affiche pendant streaming SAUF si la derniere bulle est assistant (tokens recus)
  const lastMessage = messages[messages.length - 1];
  const showTyping =
    isStreaming && (!lastMessage || lastMessage.role !== "assistant");

  return (
    <div className="zw-messages" aria-live="polite" aria-relevant="additions">
      {isEmpty ? (
        <div className="zw-empty">
          <h2 className="zw-empty__heading">
            {"Bonjour, comment puis-je vous aider ?"}
          </h2>
          <p className="zw-empty__body">
            {"Posez votre question, je vous réponds en quelques secondes."}
          </p>
        </div>
      ) : (
        messages.map((msg, i) => {
          const isLastAssistant =
            msg.role === "assistant" && i === messages.length - 1;
          return (
            <div key={i}>
              <MessageBubble message={msg} />
              {/* Citations sous la derniere bulle assistant (quand done) */}
              {isLastAssistant && status === "idle" && citations.length > 0 && (
                <CitationList citations={citations} />
              )}
            </div>
          );
        })
      )}

      {/* Indicateur de frappe pendant streaming (avant premier token) */}
      {showTyping && <TypingIndicator label={streamingLabel} />}

      {/* Notice d'escalade */}
      {isEscalated && <EscalationNotice />}

      {/* Sentinel pour auto-scroll */}
      <div ref={bottomRef} />
    </div>
  );
}
