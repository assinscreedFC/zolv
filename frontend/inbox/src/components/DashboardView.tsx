// DashboardView — vue tableau de bord principal
// UI-SPEC Phase 6: header + PeriodSelector + StatCards + ConversationsTable
import React from "react";
import "../styles/dashboard.css";
import { useDashboard } from "../hooks/useDashboard";
import { StatCard } from "./StatCard";
import { PeriodSelector } from "./PeriodSelector";
import { ConversationsTable } from "./ConversationsTable";

interface DashboardViewProps {
  adminKey: string;
}

export function DashboardView({ adminKey }: DashboardViewProps): React.ReactElement {
  const {
    period,
    setPeriod,
    statusFilter,
    setStatusFilter,
    page,
    setPage,
    stats,
    statsLoading,
    statsError,
    conversations,
    convsLoading,
    convsError,
  } = useDashboard(adminKey);

  const totalPages = conversations?.total_pages ?? 1;

  return (
    <div className="dashboard-view">
      {/* Header : titre + sélecteur de période */}
      <div className="dashboard-header">
        <h1 className="dashboard-title">Dashboard</h1>
        <PeriodSelector value={period} onChange={setPeriod} />
      </div>

      {/* StatCards */}
      <div className="stat-cards-row">
        <StatCard
          value={stats ? `${stats.resolution_rate}%` : "—"}
          label="Taux de résolution"
          loading={statsLoading}
          error={statsError}
          showBar={true}
          barPercent={stats?.resolution_rate ?? 0}
        />
        <StatCard
          value={stats?.escalated_count ?? "—"}
          label="Escalades"
          loading={statsLoading}
          error={statsError}
        />
      </div>

      {/* Section conversations */}
      <div className="dashboard-conversations-section">
        <h2 className="dashboard-section-heading">Conversations</h2>
        <ConversationsTable
          conversations={conversations?.items ?? null}
          loading={convsLoading}
          error={convsError}
          statusFilter={statusFilter}
          onStatusFilter={setStatusFilter}
          page={page}
          totalPages={totalPages}
          onPage={setPage}
        />
      </div>
    </div>
  );
}
