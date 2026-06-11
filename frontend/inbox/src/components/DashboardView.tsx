// DashboardView — vue tableau de bord (stub Task 1, complété Task 2b)
import React from "react";

interface DashboardViewProps {
  adminKey: string;
}

export function DashboardView({ adminKey: _adminKey }: DashboardViewProps): React.ReactElement {
  return <div className="dashboard-view-placeholder" />;
}
