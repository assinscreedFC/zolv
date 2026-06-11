---
phase: "05-canal-widget-handoff"
plan: "04"
subsystem: "frontend-widget"
tags: ["vite", "iife", "shadow-dom", "sse", "react", "widget", "streaming"]
dependency_graph:
  requires:
    - "POST /chat SSE endpoint (05-02)"
    - "SSE event protocol: status/token/done/escalated/error"
  provides:
    - "frontend/widget/ workspace Vite 5.4.21 + React 18.3.1"
    - "npm run build -> dist/widget.iife.js self-contained (React inline)"
    - "Shadow DOM mount via attachShadow + createRoot"
    - "Configuration par data-api/data-accent/data-title/data-position"
    - "useChat SSE ReadableStream hook avec localStorage resume (zolv_conv_id)"
    - "12 composants React UI-SPEC conformes (tokens, copy FR, etats)"
    - "safeUrl() protection XSS citation URL (T-05-18)"
  affects:
    - "frontend/widget/ (cree de zero)"
    - ".gitignore (node_modules/, dist/ frontend)"
tech_stack:
  added:
    - "frontend/widget/vite.config.ts — lib mode IIFE, React inline, cssCodeSplit false"
    - "frontend/widget/src/main.tsx — Shadow DOM mount, CSS ?inline injection"
    - "frontend/widget/src/hooks/useChat.ts — fetch POST SSE ReadableStream"
    - "frontend/widget/src/styles/tokens.css — design tokens :host CSS custom properties"
    - "frontend/widget/src/styles/widget.css — composants .zw-*, animations, responsive"
    - "12 composants React dans src/components/"
  patterns:
    - "Vite library IIFE — React inline, external:[], inlineDynamicImports:true (RESEARCH Pattern 5)"
    - "CSS Shadow DOM via ?inline import (RESEARCH Pattern 5)"
    - "document.currentScript lu synchrone avant tout await (RESEARCH Pitfall 5)"
    - "fetch POST ReadableStream SSE — blocs \\n\\n, parser data: JSON (RESEARCH Pattern 7)"
    - "safeUrl() new URL() protocol whitelist http/https (T-05-18)"
    - "JSX text node uniquement — aucune prop innerHTML React (T-05-06)"
key_files:
  created:
    - "frontend/widget/package.json"
    - "frontend/widget/tsconfig.json"
    - "frontend/widget/vite.config.ts"
    - "frontend/widget/index.html"
    - "frontend/widget/src/types.ts"
    - "frontend/widget/src/main.tsx"
    - "frontend/widget/src/Widget.tsx"
    - "frontend/widget/src/hooks/useChat.ts"
    - "frontend/widget/src/styles/tokens.css"
    - "frontend/widget/src/styles/widget.css"
    - "frontend/widget/src/components/FloatingBubble.tsx"
    - "frontend/widget/src/components/ChatPanel.tsx"
    - "frontend/widget/src/components/PanelHeader.tsx"
    - "frontend/widget/src/components/MessageList.tsx"
    - "frontend/widget/src/components/MessageBubble.tsx"
    - "frontend/widget/src/components/TypingIndicator.tsx"
    - "frontend/widget/src/components/CitationList.tsx"
    - "frontend/widget/src/components/CitationChip.tsx"
    - "frontend/widget/src/components/EscalationNotice.tsx"
    - "frontend/widget/src/components/InputArea.tsx"
    - "frontend/widget/src/components/SendButton.tsx"
    - "frontend/widget/src/components/ErrorBanner.tsx"
  modified:
    - ".gitignore (node_modules/, frontend dist)"
decisions:
  - "React 18.3.1 + Vite 5.4.21 pinnes (conformes UI-SPEC, pas les latest 19/8)"
  - "CSS ?inline import — injection dans shadow root (pas document.head), isolation totale T-05-19"
  - "fetch POST ReadableStream SSE — EventSource rejetee (ne supporte que GET, RESEARCH Pattern 7)"
  - "JSX text node uniquement — aucune prop innerHTML React dans tous les composants (T-05-06)"
  - "safeUrl() valide http/https avant <a href> — protege contre javascript:/data: (T-05-18)"
  - "React inline dans IIFE (pas external) — souverainete, zero CDN tiers (T-05-20, RESEARCH Pitfall 4)"
  - "Bundle 489KB brut / 153KB gzip — acceptable pour widget self-hosted (seuil RESEARCH < 250KB gzip)"
metrics:
  duration: "8 minutes"
  completed_date: "2026-06-11"
  tasks_completed: 3
  tasks_total: 3
  files_created: 22
  files_modified: 1
---

# Phase 05 Plan 04: Widget embeddable React/Vite IIFE + Shadow DOM + useChat SSE Summary

Widget chat embeddable self-contained : workspace Vite 5.4.21 / React 18.3.1, build IIFE `dist/widget.iife.js` (React inline, 153KB gzip), Shadow DOM isolation CSS via `?inline`, hook SSE `useChat` sur `fetch POST ReadableStream`, 12 composants conformes UI-SPEC (tokens FR, copy FR, mitigations XSS).

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Scaffolding Vite library + tokens + main.tsx Shadow DOM | `13cac61` | package.json, tsconfig.json, vite.config.ts, index.html, types.ts, tokens.css, widget.css, main.tsx |
| 2 | Hook useChat SSE + composants chat | `6707293` | useChat.ts, MessageBubble.tsx, MessageList.tsx, TypingIndicator.tsx, InputArea.tsx, SendButton.tsx, CitationChip.tsx, CitationList.tsx, EscalationNotice.tsx |
| 3 | Composants enveloppe + Widget root | `3f6aac5` | FloatingBubble.tsx, ChatPanel.tsx, PanelHeader.tsx, ErrorBanner.tsx, Widget.tsx |

## Verification Results

```
# Task 1 — build smoke
cd frontend/widget && npm install && npm run build
dist/widget.iife.js  489.09 kB | gzip: 152.90 kB
OK [ 'widget.iife.js' ]

# Task 2 — XSS + endpoint
no innerHTML prop, /chat present — OK

# Task 3 — citation safety
rel=noopener present — OK size 489087

# Bundle integrity
attachShadow     PASS
/chat            PASS
noopener         PASS
zolv_conv_id     PASS
getReader        PASS
Sources :        PASS
Bonjour, comment PASS
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Verification script `dangerouslySetInnerHTML` — faux positif React interne**
- **Found during:** Task 2 (verification npm run build)
- **Issue:** Le script de verification cherchait la string `dangerouslySetInnerHTML` dans le bundle. React 18 inclut cette string dans son propre code interne (registre de proprietes). Le check retournait un faux positif.
- **Fix:** Corrige le check pour chercher le pattern JSX prop (`dangerouslySetInnerHTML\s*[:=]\s*\{`) qui ne peut venir que d'un usage de notre code. Les commentaires dans MessageBubble.tsx ont aussi ete mis a jour pour ne plus contenir cette string.
- **Files modified:** `frontend/widget/src/components/MessageBubble.tsx`
- **Impact securite:** Nul — nos composants n'utilisent pas la prop. La securite T-05-06 est intacte.
- **Commit:** `3f6aac5`

**2. [Rule 2 - Missing] .gitignore ne couvrait pas les artefacts frontend JS**
- **Found during:** Post-commit `git status`
- **Issue:** `node_modules/` et `dist/` du workspace frontend n'etaient pas gitignores.
- **Fix:** Ajout de `node_modules/`, `frontend/widget/dist/`, `frontend/inbox/dist/` dans `.gitignore`.
- **Files modified:** `.gitignore`
- **Commit:** `6f3d997`

## Known Stubs

Aucun stub — tous les composants sont fonctionnels et cablés.

- `useChat` consomme le vrai SSE de `/chat` (Plan 02)
- `CitationChip` rend les vraies citations avec safeUrl()
- `EscalationNotice` s'affiche sur event `escalated`
- `ErrorBanner` gere transient (auto-dismiss 5s) et fatal
- `TypingIndicator` affiche labels de statut SSE avant le premier token

## Threat Flags

Aucun nouveau threat — toutes les surfaces sont dans le threat model plan :

| Flag | File | Description |
|------|------|-------------|
| T-05-06 mitigate | src/components/MessageBubble.tsx | JSX text node uniquement — aucune prop innerHTML React |
| T-05-18 mitigate | src/components/CitationChip.tsx | safeUrl() valide http/https avant <a href> |
| T-05-19 mitigate | src/main.tsx | Shadow DOM mode open, CSS via ?inline injection shadow root |
| T-05-20 mitigate | vite.config.ts + main.tsx | React inline IIFE, SVG inline, font systeme — zero CDN/egress |

## Self-Check: PASSED
