// ConfidenceBar — barre de confiance 4px fill accent + label "Confiance : N%"
import React from "react";

interface ConfidenceBarProps {
  confidence: number; // 0..1
}

export function ConfidenceBar({
  confidence,
}: ConfidenceBarProps): React.ReactElement {
  const pct = Math.round(Math.min(1, Math.max(0, confidence)) * 100);

  return (
    <div className="confidence-bar-wrapper">
      <span className="confidence-bar-label">Confiance : {pct}%</span>
      <div className="confidence-bar-track" aria-hidden="true">
        <div
          className="confidence-bar-fill"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
