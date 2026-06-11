// DashboardLayout — nav tabs inbox/dashboard + content wrapper
// UI-SPEC Phase 6: nav pleine largeur 44px, 2 onglets, state React (zéro router)
import React from "react";

interface DashboardLayoutProps {
  view: "inbox" | "dashboard";
  onView: (v: "inbox" | "dashboard") => void;
  children: React.ReactElement;
}

export function DashboardLayout({
  view,
  onView,
  children,
}: DashboardLayoutProps): React.ReactElement {
  return (
    <div className="dashboard-shell">
      <nav className="dashboard-nav" aria-label="Navigation principale">
        <button
          className={`nav-tab${view === "inbox" ? " active" : ""}`}
          onClick={() => onView("inbox")}
          aria-current={view === "inbox" ? "page" : undefined}
          type="button"
        >
          Boîte de réception
        </button>
        <button
          className={`nav-tab${view === "dashboard" ? " active" : ""}`}
          onClick={() => onView("dashboard")}
          aria-current={view === "dashboard" ? "page" : undefined}
          type="button"
        >
          Dashboard
        </button>
      </nav>
      <div className="dashboard-content">{children}</div>
    </div>
  );
}
