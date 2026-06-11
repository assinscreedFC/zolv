// App — root composant inbox
// Gere l'etat auth + selection de conversation + navigation dashboard
import React, { useState } from "react";
import { useInbox } from "./hooks/useInbox";
import { useConversation } from "./hooks/useConversation";
import { InboxLayout } from "./components/InboxLayout";
import { ConversationList } from "./components/ConversationList";
import { ConversationDetail } from "./components/ConversationDetail";
import { EmptySelection } from "./components/EmptySelection";
import { DashboardLayout } from "./components/DashboardLayout";
import { DashboardView } from "./components/DashboardView";

function AuthPrompt({
  onConfirm,
}: {
  onConfirm: (key: string) => void;
}): React.ReactElement {
  const [inputKey, setInputKey] = useState("");

  function handleSubmit(e: React.FormEvent): void {
    e.preventDefault();
    if (inputKey.trim()) onConfirm(inputKey.trim());
  }

  return (
    <div className="auth-prompt">
      <h2>Connexion à la boîte de réception</h2>
      <form onSubmit={handleSubmit}>
        <input
          type="password"
          placeholder="Clé d'administration"
          value={inputKey}
          onChange={(e) => setInputKey(e.target.value)}
          aria-label="Clé d'administration"
          autoFocus
        />
        <button type="submit" disabled={!inputKey.trim()}>
          Accéder
        </button>
      </form>
    </div>
  );
}

export function App(): React.ReactElement {
  const { state: inboxState, setAdminKey } = useInbox();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<"inbox" | "dashboard">("inbox");

  const adminKey =
    inboxState.phase !== "auth" ? inboxState.adminKey : "";

  const { convState, replyState, submitReply } = useConversation(
    selectedId,
    adminKey
  );

  if (inboxState.phase === "auth") {
    return <AuthPrompt onConfirm={setAdminKey} />;
  }

  const conversations =
    inboxState.phase === "loaded" ? inboxState.conversations : null;

  const isLoading =
    inboxState.phase === "loading";

  function handleSelect(id: string): void {
    setSelectedId(id);
  }

  async function handleSubmitReply(content: string): Promise<void> {
    const ok = await submitReply(content);
    if (ok) {
      // La suppression de la liste se fait apres le flash success (dans ConversationDetail)
    }
  }

  function handleReplySent(): void {
    if (inboxState.phase === "loaded") {
      inboxState.removeConversation(selectedId ?? "");
    }
    setSelectedId(null);
  }

  const detail =
    convState.phase === "loaded" ? convState.detail : null;
  const detailLoading = convState.phase === "loading";

  if (view === "dashboard") {
    return (
      <DashboardLayout view={view} onView={setView}>
        <DashboardView adminKey={adminKey} />
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout view={view} onView={setView}>
      <InboxLayout
        listPanel={
          <ConversationList
            conversations={conversations}
            loading={isLoading}
            selectedId={selectedId}
            onSelect={handleSelect}
          />
        }
        detailPanel={
          selectedId ? (
            <ConversationDetail
              detail={detail}
              loading={detailLoading}
              replyState={replyState}
              onSubmitReply={handleSubmitReply}
              onReplySent={handleReplySent}
            />
          ) : (
            <EmptySelection />
          )
        }
      />
    </DashboardLayout>
  );
}
