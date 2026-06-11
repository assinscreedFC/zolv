// SourceList — liste des sources citees (chips)
// T-05-23 : safeUrl() valide http/https + rel=noopener
import React from "react";
import type { Citation } from "../types";

interface SourceListProps {
  sources: Citation[];
}

function safeUrl(url: string | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return url;
    }
    return null;
  } catch {
    return null;
  }
}

export function SourceList({ sources }: SourceListProps): React.ReactElement {
  if (sources.length === 0) return <></>;

  return (
    <div className="source-list">
      <h3 className="source-list-heading">Sources citées</h3>
      <div className="source-chips">
        {sources.map((src, i) => {
          const href = safeUrl(src.url);
          if (href) {
            return (
              <a
                key={i}
                href={href}
                className="source-chip"
                target="_blank"
                rel="noopener noreferrer"
              >
                {src.title}
              </a>
            );
          }
          return (
            <span key={i} className="source-chip">
              {src.title}
            </span>
          );
        })}
      </div>
    </div>
  );
}
