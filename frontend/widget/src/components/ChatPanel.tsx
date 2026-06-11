/**
 * ChatPanel — Panel principal du widget
 * 360x520 desktop, 100vw/100dvh mobile (<= 480px)
 * Contient : PanelHeader + ErrorBanner + MessageList + InputArea
 */
import { PanelHeader } from "./PanelHeader";
import { MessageList } from "./MessageList";
import { InputArea } from "./InputArea";
import { ErrorBanner } from "./ErrorBanner";
import type { ChatMessage, ChatStatus, Citation } from "../types";

interface ChatPanelProps {
  open: boolean;
  position: "bottom-right" | "bottom-left";
  title: string;
  messages: ChatMessage[];
  status: ChatStatus;
  streamingLabel: string;
  citations: Citation[];
  onClose: () => void;
  onSend: (text: string) => void;
}

export function ChatPanel({
  open,
  position,
  title,
  messages,
  status,
  streamingLabel,
  citations,
  onClose,
  onSend,
}: ChatPanelProps) {
  const positionClass = position === "bottom-left" ? " zw-panel--left" : "";
  const hiddenClass = open ? "" : " zw-panel--hidden";
  const className = `zw-panel${positionClass}${hiddenClass}`;

  return (
    <div className={className} role="dialog" aria-label={title}>
      {status === "error" && <ErrorBanner />}
      <PanelHeader title={title} onClose={onClose} />
      <MessageList
        messages={messages}
        status={status}
        streamingLabel={streamingLabel}
        citations={citations}
      />
      <InputArea status={status} onSend={onSend} />
    </div>
  );
}
