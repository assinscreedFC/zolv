// AgentDraft — brouillon de l'agent (visible si status=escalated)
// T-05-22 : rendu JSX text node uniquement
import React from "react";

interface AgentDraftProps {
  draft: string;
}

export function AgentDraft({ draft }: AgentDraftProps): React.ReactElement {
  return (
    <div className="agent-draft">
      <h3 className="agent-draft-heading">Brouillon de l&apos;agent</h3>
      <p className="agent-draft-text">{draft}</p>
    </div>
  );
}
