// StatCard — carte KPI numéro + label + barre CSS optionnelle
// UI-SPEC Phase 6: padding --z-md, bg --z-surface, border --z-border, radius 8px
import React from "react";

interface StatCardProps {
  value: string | number;
  label: string;
  loading: boolean;
  error: boolean;
  showBar?: boolean;
  barPercent?: number;
}

export function StatCard({
  value,
  label,
  loading,
  error,
  showBar = false,
  barPercent = 0,
}: StatCardProps): React.ReactElement {
  return (
    <div className="stat-card">
      {loading ? (
        <div
          className="stat-card-skeleton"
          aria-busy="true"
          aria-label="Chargement…"
        />
      ) : (
        <div
          className="stat-card-number"
          style={error ? { color: "var(--z-destructive)" } : undefined}
        >
          {error ? "—" : value}
        </div>
      )}
      <div
        className="stat-card-label"
        style={error ? { color: "var(--z-destructive)" } : undefined}
      >
        {label}
      </div>
      {showBar && !loading && !error && (
        <div className="stat-card-bar">
          <div
            className="stat-card-bar-fill"
            style={{ width: `${Math.min(100, Math.max(0, barPercent))}%` }}
          />
        </div>
      )}
    </div>
  );
}
