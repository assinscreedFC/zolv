// PeriodSelector — sélecteur de période 7 jours / 30 jours / Tout
// UI-SPEC Phase 6: role=group, aria-label, boutons partagent bordures, actif --z-accent
import React from "react";
import type { Period } from "../types";

interface PeriodSelectorProps {
  value: Period;
  onChange: (v: Period) => void;
}

const PERIODS: { value: Period; label: string; pos: "left" | "mid" | "right" }[] = [
  { value: "7d", label: "7 jours", pos: "left" },
  { value: "30d", label: "30 jours", pos: "mid" },
  { value: "all", label: "Tout", pos: "right" },
];

export function PeriodSelector({
  value,
  onChange,
}: PeriodSelectorProps): React.ReactElement {
  return (
    <div
      className="period-selector"
      role="group"
      aria-label="Sélectionner la période"
    >
      {PERIODS.map((p) => (
        <button
          key={p.value}
          type="button"
          className={`period-btn period-btn-${p.pos}${value === p.value ? " active" : ""}`}
          onClick={() => onChange(p.value)}
          aria-pressed={value === p.value}
        >
          {p.label}
        </button>
      ))}
    </div>
  );
}
