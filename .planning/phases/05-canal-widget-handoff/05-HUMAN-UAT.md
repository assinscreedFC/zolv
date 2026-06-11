---
status: partial
phase: 05-canal-widget-handoff
source: [05-VERIFICATION.md]
started: 2026-06-11
updated: 2026-06-11
---

## Current Test

[awaiting human testing — checkpoint Plan 05 Task 4 différé par l'utilisateur]

## Tests

### 1. Streaming token-par-token visible dans le navigateur
expected: ouvrir le widget, poser une question couverte par la KB → les tokens de la réponse arrivent progressivement (pas d'un bloc), puis les sources s'affichent.
result: [pending]

### 2. Isolation Shadow DOM sur page hôte tierce
expected: injecter `<script src=".../widget.js" data-api="...">` dans une page HTML avec ses propres styles → le widget s'affiche sans clash CSS (bulle 56px bas-droite, accent #2563EB).
result: [pending]

### 3. Reprise localStorage après rechargement
expected: après un échange, recharger la page → la conversation reprend (conversation_id `zolv_conv_id` en localStorage).
result: [pending]

### 4. Boucle handoff complète end-to-end
expected: question hors-KB → widget affiche « Un humain va vous répondre… » ; la conversation apparaît escaladée dans `/admin-inbox/` ; détail montre historique + brouillon agent + confiance + sources ; « Envoyer et clôturer » → status=resolved, quitte la liste.
result: [pending]

### 5. Copy française + accessibilité clavier
expected: 100% FR (widget + inbox), Tab navigue avec focus visible (outline accent), Shift+Enter = nouvelle ligne, Enter = soumission.
result: [pending]

### 6. Inbox SPA navigable dans un navigateur réel
expected: `/admin-inbox/` se charge, saisie clé admin, liste + détail fonctionnels.
result: [pending]

## Summary

total: 6
passed: 0
issues: 0
pending: 6
skipped: 0
blocked: 0

## Gaps
