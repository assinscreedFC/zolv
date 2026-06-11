import { useState, useEffect, useCallback } from "react";
import { useChat } from "./hooks/useChat";
import { FloatingBubble } from "./components/FloatingBubble";
import { ChatPanel } from "./components/ChatPanel";

interface WidgetProps {
  apiBase: string;
  title: string;
  position: "bottom-right" | "bottom-left";
}

export function Widget({ apiBase, title, position }: WidgetProps) {
  const [open, setOpen] = useState(false);
  const [hasNewMessage, setHasNewMessage] = useState(false);

  const {
    messages,
    status,
    streamingLabel,
    citations,
    sendMessage,
  } = useChat(apiBase);

  const prevMsgCount = messages.length;

  // Declencher pulse quand nouveau message et panel ferme
  useEffect(() => {
    if (!open && messages.length > prevMsgCount) {
      setHasNewMessage(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages.length]);

  const handleOpen = useCallback(() => {
    setOpen(true);
    setHasNewMessage(false);
  }, []);

  const handleClose = useCallback(() => {
    setOpen(false);
  }, []);

  // Echap ferme le panel
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && open) {
        handleClose();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, handleClose]);

  return (
    <>
      <FloatingBubble
        open={open}
        position={position}
        pulse={hasNewMessage && !open}
        onOpen={handleOpen}
        onClose={handleClose}
      />
      <ChatPanel
        open={open}
        position={position}
        title={title}
        messages={messages}
        status={status}
        streamingLabel={streamingLabel}
        citations={citations}
        onClose={handleClose}
        onSend={sendMessage}
      />
    </>
  );
}
