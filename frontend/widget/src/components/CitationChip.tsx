/**
 * CitationChip — Pill source citation
 *
 * SECURITE T-05-18 : safeUrl() valide que l'URL est http/https avant
 * de rendre un <a href>. Protege contre javascript: et data: XSS.
 */
import type { Citation } from "../types";

interface CitationChipProps {
  citation: Citation;
}

/** Valide l'URL — retourne undefined si non http/https (T-05-18) */
function safeUrl(url: string | undefined): string | undefined {
  if (!url) return undefined;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? url : undefined;
  } catch {
    return undefined;
  }
}

export function CitationChip({ citation }: CitationChipProps) {
  const href = safeUrl(citation.url);

  if (href) {
    return (
      <a
        href={href}
        className="zw-chip"
        target="_blank"
        rel="noopener noreferrer"
        title={citation.title}
      >
        {citation.title}
      </a>
    );
  }

  return (
    <span className="zw-chip" title={citation.title}>
      {citation.title}
    </span>
  );
}
