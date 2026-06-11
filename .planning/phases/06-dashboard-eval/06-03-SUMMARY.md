---
phase: 06-dashboard-eval
plan: 03
subsystem: frontend-dashboard
tags: [dashboard, react, spa, statcard, periodselector, conversationstable, tokens, tdd]
dependency_graph:
  requires: [06-01]
  provides: [DASH-01, DASH-02]
  affects:
    - frontend/inbox/src/App.tsx
    - frontend/inbox/src/components/StatusBadge.tsx
    - frontend/inbox/src/types.ts
    - frontend/inbox/src/hooks/useDashboard.ts
    - frontend/inbox/src/components/StatCard.tsx
    - frontend/inbox/src/components/PeriodSelector.tsx
    - frontend/inbox/src/components/ConversationsTable.tsx
    - frontend/inbox/src/components/DashboardLayout.tsx
    - frontend/inbox/src/components/DashboardView.tsx
    - frontend/inbox/src/styles/dashboard.css
tech_stack:
  added: []
  patterns:
    - React state-based routing (zero new deps)
    - CSS custom properties via inherited tokens.css
    - Skeleton pulse pattern (miroir Phase 5 ConversationList)
    - useDashboard hook (miroir useInbox)
key_files:
  created:
    - frontend/inbox/src/components/DashboardLayout.tsx
    - frontend/inbox/src/components/DashboardView.tsx
    - frontend/inbox/src/components/StatCard.tsx
    - frontend/inbox/src/components/PeriodSelector.tsx
    - frontend/inbox/src/components/ConversationsTable.tsx
    - frontend/inbox/src/hooks/useDashboard.ts
    - frontend/inbox/src/styles/dashboard.css
  modified:
    - frontend/inbox/src/App.tsx
    - frontend/inbox/src/components/StatusBadge.tsx
    - frontend/inbox/src/types.ts
decisions:
  - "DashboardView créé en stub dès Task 1 pour permettre tsc clean avant la complétion Task 2b — évite les imports cassants"
  - "dashboard.css importé dans DashboardView.tsx (même pattern que inbox.css dans main.tsx via import statique Vite)"
  - "InboxLayout wrappé dans DashboardLayout pour partager la nav sur les deux vues sans dupliquer"
metrics:
  duration: 5m
  completed: 2026-06-11
  tasks_completed: 4
  files_created: 7
  files_modified: 3
requirements: [DASH-01, DASH-02]
---

# Phase 06 Plan 03: Dashboard SPA Summary

**One-liner:** Vue Dashboard complète dans la SPA admin — nav state React, StatCards KPI (résolution + escalades) avec barre CSS, sélecteur de période 7j/30j/Tout, table conversations filtrée/paginée avec badges statut — zéro nouvelle dépendance, tokens Phase 5 hérités.

## What Was Built

Vue Dashboard ajoutée comme 2e route dans `frontend/inbox/` via React state (`view: "inbox" | "dashboard"`), sans aucune nouvelle dépendance npm.

**Composants créés :**
- `DashboardLayout` — nav tabs "Boîte de réception" / "Dashboard" (44px, aria-current, bottom-border accent)
- `StatCard` — carte KPI avec skeleton loading, état error ("—"), barre CSS optionnelle (--z-success)
- `PeriodSelector` — toggle 7j/30j/Tout (role=group, aria-pressed, bordures partagées, actif --z-accent)
- `ConversationsTable` — filtres statut, table sémantique thead/tbody, pagination FR, états loading/empty/error
- `DashboardView` — assemble useDashboard → StatCards + PeriodSelector + ConversationsTable

**Hook créé :**
- `useDashboard` — fetch `/admin/stats?period=` + `/admin/conversations?status=&page=&page_size=20` avec header `X-Admin-Key`, state period/filter/page, reset page sur changement filtre/période

**Modifiés :**
- `StatusBadge` — union étendue à `auto_sent`, label "Envoyée"
- `types.ts` — StatsData, ConversationRow, ConvsData, Period, StatusFilter
- `App.tsx` — state `view`, DashboardLayout wrapper sur toutes les vues

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | StatusBadge + types + DashboardLayout + App nav | 90cfd85 | StatusBadge.tsx, types.ts, DashboardLayout.tsx, DashboardView.tsx (stub), App.tsx |
| 2a | useDashboard + StatCard + PeriodSelector | 5e7c206 | useDashboard.ts, StatCard.tsx, PeriodSelector.tsx |
| 2b | ConversationsTable + DashboardView (complet) | 2a5c625 | ConversationsTable.tsx, DashboardView.tsx, dashboard.css (stub) |
| 4 | dashboard.css complet + build smoke | 0aa840c | dashboard.css |

## Decisions Made

1. **DashboardView stub dès Task 1** — App.tsx importe DashboardView avant sa création complète (Task 2b). Créer un stub minimal évite les erreurs tsc entre tasks et respecte l'ordre d'exécution.

2. **dashboard.css importé dans DashboardView.tsx** — Vite bundle les CSS importés dans les composants. Même résultat qu'un import dans main.tsx, mais cohérent avec l'encapsulation du composant.

3. **InboxLayout wrappé dans DashboardLayout** — Les deux vues partagent la nav. Wrapper InboxLayout dans DashboardLayout (au lieu de dupliquer la nav) garde un seul point de vérité pour les onglets.

## Deviations from Plan

None — plan exécuté exactement comme écrit. Seul ajout mineur : stub DashboardView créé en Task 1 (non prévu dans le plan mais nécessaire pour tsc clean entre tasks — Rule 3 auto-fix).

## Verification Results

```
tsc --noEmit: 0 erreurs (après chaque task)
npm run build: ✓ built in 3.11s — dist/ produit (157.84 kB JS, 14.79 kB CSS)
grep /admin/stats dans useDashboard.ts: ✓
grep /admin/conversations dans useDashboard.ts: ✓
grep auto_sent dans StatusBadge.tsx: ✓
grep :root dans dashboard.css: 0 (aucune re-déclaration de token)
```

## Known Stubs

None — tous les composants sont câblés à useDashboard qui consomme les endpoints réels de Plan 06-01.

## Threat Mitigations Applied

| Threat | Mitigation | Status |
|--------|-----------|--------|
| T-06-13 Info Disclosure clé admin | adminKey passé en prop depuis useInbox state — jamais localStorage (pattern T-05-21) | ✓ |
| T-06-14 Tampering params frontend | Backend valide period/status par regex (Plan 01) — le frontend n'ajoute pas de contournement | ✓ |
| T-06-15 Info Disclosure preview/IDs | Affiché uniquement après auth réussie (gate AuthPrompt) | accepté |
| T-06-16 Supply chain | Zéro nouvelle dépendance npm ajoutée | ✓ |

## Threat Flags

None — pas de nouvelle surface réseau au-delà de ce que le plan prévoyait.

## Self-Check: PASSED

- `frontend/inbox/src/hooks/useDashboard.ts` ✓ exists
- `frontend/inbox/src/components/StatCard.tsx` ✓ exists
- `frontend/inbox/src/components/PeriodSelector.tsx` ✓ exists
- `frontend/inbox/src/components/ConversationsTable.tsx` ✓ exists
- `frontend/inbox/src/components/DashboardLayout.tsx` ✓ exists
- `frontend/inbox/src/components/DashboardView.tsx` ✓ exists
- `frontend/inbox/src/styles/dashboard.css` ✓ exists (≥30 lignes: 390 lignes)
- Commit 90cfd85 ✓ (Task 1)
- Commit 5e7c206 ✓ (Task 2a)
- Commit 2a5c625 ✓ (Task 2b)
- Commit 0aa840c ✓ (Task 4)
- tsc --noEmit clean ✓
- npm run build ✓ dist/ produit
