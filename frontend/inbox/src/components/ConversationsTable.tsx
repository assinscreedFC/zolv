// ConversationsTable — liste des conversations avec filtre statut + pagination
// UI-SPEC Phase 6: table sémantique, StatusBadge, états loading/empty/error, copy FR
import React from "react";
import type { ConversationRow, StatusFilter } from "../types";
import { StatusBadge } from "./StatusBadge";

interface ConversationsTableProps {
  conversations: ConversationRow[] | null;
  loading: boolean;
  error: boolean;
  statusFilter: StatusFilter;
  onStatusFilter: (s: StatusFilter) => void;
  page: number;
  totalPages: number;
  onPage: (p: number) => void;
}

const STATUS_FILTERS: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "Tous" },
  { value: "open", label: "En cours" },
  { value: "auto_sent", label: "Envoyée" },
  { value: "escalated", label: "Escaladée" },
  { value: "resolved", label: "Résolue" },
];

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString("fr-FR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  } catch {
    return iso;
  }
}

export function ConversationsTable({
  conversations,
  loading,
  error,
  statusFilter,
  onStatusFilter,
  page,
  totalPages,
  onPage,
}: ConversationsTableProps): React.ReactElement {
  return (
    <div className="conversations-table-wrapper">
      {/* Filtres statut */}
      <div
        className="table-filters"
        role="group"
        aria-label="Filtrer par statut"
      >
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.value}
            type="button"
            className={`filter-btn${statusFilter === f.value ? " active" : ""}`}
            onClick={() => onStatusFilter(f.value)}
            aria-pressed={statusFilter === f.value}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* Table */}
      <div
        className="conversations-table-scroll"
        aria-busy={loading}
        aria-label={loading ? "Chargement des conversations…" : undefined}
      >
        {error ? (
          <p className="table-error">
            Impossible de charger les conversations. Vérifiez votre connexion et rechargez la page.
          </p>
        ) : (
          <table className="conversations-table">
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col">Date</th>
                <th scope="col">Statut</th>
                <th scope="col">Aperçu</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i} aria-busy="true">
                    <td colSpan={4}>
                      <div className="table-skeleton-row" aria-label="Chargement…" />
                    </td>
                  </tr>
                ))
              ) : !conversations || conversations.length === 0 ? (
                <tr>
                  <td colSpan={4} className="table-empty">
                    {statusFilter === "all" ? (
                      <>
                        <p className="table-empty-heading">Aucune conversation</p>
                        <p className="table-empty-body">
                          Les conversations apparaissent ici une fois que des clients ont interagi avec l&apos;agent.
                        </p>
                      </>
                    ) : (
                      <>
                        <p className="table-empty-heading">Aucun résultat</p>
                        <p className="table-empty-body">
                          Aucune conversation ne correspond au filtre sélectionné.
                        </p>
                      </>
                    )}
                  </td>
                </tr>
              ) : (
                conversations.map((conv) => (
                  <tr key={conv.id} className="table-row">
                    <td className="id-cell">{conv.id.slice(0, 8)}</td>
                    <td>{formatDate(conv.created_at)}</td>
                    <td>
                      <StatusBadge status={conv.status} />
                    </td>
                    <td className="preview-cell">
                      {conv.preview ?? "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        )}
      </div>

      {/* Pagination */}
      {!error && (
        <div className="pagination">
          <button
            type="button"
            className="pagination-btn"
            onClick={() => onPage(page - 1)}
            disabled={page <= 1}
            aria-disabled={page <= 1}
          >
            ← Précédente
          </button>
          <span className="pagination-label">
            Page {page} sur {totalPages}
          </span>
          <button
            type="button"
            className="pagination-btn"
            onClick={() => onPage(page + 1)}
            disabled={page >= totalPages}
            aria-disabled={page >= totalPages}
          >
            Suivante →
          </button>
        </div>
      )}
    </div>
  );
}
