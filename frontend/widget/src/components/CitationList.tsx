/**
 * CitationList — Liste de sources sous la bulle assistant
 * Masque si aucune citation. Max 3 chips en v0.
 */
import type { Citation } from "../types";
import { CitationChip } from "./CitationChip";

interface CitationListProps {
  citations: Citation[];
}

export function CitationList({ citations }: CitationListProps) {
  if (!citations.length) return null;

  // Max 3 citations en v0 (UI-SPEC)
  const visible = citations.slice(0, 3);

  return (
    <div className="zw-citations">
      <span className="zw-citations__label">{"Sources :"}</span>
      {visible.map((c, i) => (
        <CitationChip key={i} citation={c} />
      ))}
    </div>
  );
}
