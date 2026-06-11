/**
 * InputArea — Textarea + SendButton
 * auto-expand 1-4 rows, Enter=submit, Shift+Enter=newline
 * disabled pendant streaming/escalated
 */
import { useState, useRef, useCallback } from "react";
import { SendButton } from "./SendButton";
import type { ChatStatus } from "../types";

interface InputAreaProps {
  status: ChatStatus;
  onSend: (text: string) => void;
}

export function InputArea({ status, onSend }: InputAreaProps) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const isDisabled = status === "streaming" || status === "escalated";
  const isLoading = status === "streaming";

  const handleSubmit = useCallback(() => {
    const text = value.trim();
    if (!text || isDisabled) return;
    setValue("");
    // Remettre la hauteur a auto apres envoi
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
    onSend(text);
  }, [value, isDisabled, onSend]);

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  }

  function handleChange(e: React.ChangeEvent<HTMLTextAreaElement>) {
    setValue(e.target.value);
    // Auto-expand textarea (max 4 lignes)
    const el = e.target;
    el.style.height = "auto";
    const lineHeight = 14 * 1.5; // font-size * line-height
    const maxRows = 4;
    const maxHeight = lineHeight * maxRows + 16; // + padding
    el.style.height = Math.min(el.scrollHeight, maxHeight) + "px";
  }

  return (
    <div className="zw-input-area">
      <textarea
        ref={textareaRef}
        className="zw-textarea"
        rows={1}
        value={value}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        placeholder={"Posez votre question…"}
        aria-label="Votre message"
        disabled={isDisabled}
      />
      <SendButton
        disabled={isDisabled || !value.trim()}
        loading={isLoading}
        onClick={handleSubmit}
      />
    </div>
  );
}
