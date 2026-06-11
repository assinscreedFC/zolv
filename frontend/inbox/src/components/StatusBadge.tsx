// StatusBadge — UI-SPEC Surface 2
// Badges : escalated "Escaladée" (--z-warn), resolved "Résolue" (--z-success), open "En cours" (border)
import React from "react";

interface StatusBadgeProps {
  status: "escalated" | "open" | "resolved";
}

const LABELS: Record<StatusBadgeProps["status"], string> = {
  escalated: "Escaladée",
  resolved: "Résolue",
  open: "En cours",
};

export function StatusBadge({ status }: StatusBadgeProps): React.ReactElement {
  return (
    <span className={`status-badge ${status}`}>{LABELS[status]}</span>
  );
}
