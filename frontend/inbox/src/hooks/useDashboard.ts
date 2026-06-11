// useDashboard — fetch /admin/stats + /admin/conversations avec X-Admin-Key
// Pattern miroir de useInbox (jamais localStorage — T-05-21)
import { useState, useEffect } from "react";
import type { StatsData, ConvsData, Period, StatusFilter } from "../types";

export function useDashboard(adminKey: string): {
  period: Period;
  setPeriod: (v: Period) => void;
  statusFilter: StatusFilter;
  setStatusFilter: (v: StatusFilter) => void;
  page: number;
  setPage: (v: number) => void;
  stats: StatsData | null;
  statsLoading: boolean;
  statsError: boolean;
  conversations: ConvsData | null;
  convsLoading: boolean;
  convsError: boolean;
} {
  const [period, setPeriod] = useState<Period>("7d");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [page, setPage] = useState(1);
  const [stats, setStats] = useState<StatsData | null>(null);
  const [conversations, setConversations] = useState<ConvsData | null>(null);
  const [statsLoading, setStatsLoading] = useState(false);
  const [convsLoading, setConvsLoading] = useState(false);
  const [statsError, setStatsError] = useState(false);
  const [convsError, setConvsError] = useState(false);

  // Reset page quand le filtre ou la période change
  useEffect(() => {
    setPage(1);
  }, [statusFilter, period]);

  // Fetch stats
  useEffect(() => {
    setStatsLoading(true);
    setStatsError(false);
    fetch(`/admin/stats?period=${period}`, {
      headers: { "X-Admin-Key": adminKey },
    })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<StatsData>;
      })
      .then((d) => {
        setStats(d);
        setStatsLoading(false);
      })
      .catch(() => {
        setStatsError(true);
        setStatsLoading(false);
      });
  }, [adminKey, period]);

  // Fetch conversations
  useEffect(() => {
    setConvsLoading(true);
    setConvsError(false);
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (statusFilter !== "all") params.set("status", statusFilter);
    fetch(`/admin/conversations?${params.toString()}`, {
      headers: { "X-Admin-Key": adminKey },
    })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<ConvsData>;
      })
      .then((d) => {
        setConversations(d);
        setConvsLoading(false);
      })
      .catch(() => {
        setConvsError(true);
        setConvsLoading(false);
      });
  }, [adminKey, period, statusFilter, page]);

  return {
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
  };
}
