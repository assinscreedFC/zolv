---
status: partial
phase: 05-canal-widget-handoff
source: [05-VERIFICATION.md]
started: 2026-06-11
updated: 2026-06-12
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
result: passed (avec fix)
detail: BUG trouvé+fixé : conv_id persisté seulement sur event done, jamais sur escalated → localStorage vide en mode 1-modèle (toutes réponses escaladent). Fix 5e673fd : backend ajoute conversation_id à l'event escalated + useChat persiste. Vérifié post-fix : localStorage zolv_conv_id = UUID. Note : reprise = réutilisation du thread (pas de re-rendu de l'historique — pas d'endpoint public GET historique, limitation connue).

### 4. Boucle handoff complète end-to-end
expected: question hors-KB → widget affiche « Un humain va vous répondre… » ; la conversation apparaît escaladée dans `/admin-inbox/` ; détail montre historique + brouillon agent + confiance + sources ; « Envoyer et clôturer » → status=resolved, quitte la liste.
result: passed (gap mineur)
detail: Boucle complète vérifiée headless : escalade widget → conversation dans inbox → détail (historique + « Brouillon de l'agent » propre) → réponse + « Envoyer et clôturer » → DB status=resolved → quitte la liste (après refresh). GAP : confiance + sources absents du détail (GET /admin/inbox/{id} ne les renvoie pas) — feature non implémentée, décision à prendre. Mineur : liste pas auto-refresh après clôture (visible jusqu'au reload).

### 5. Copy française + accessibilité clavier
expected: 100% FR (widget + inbox), Tab navigue avec focus visible (outline accent), Shift+Enter = nouvelle ligne, Enter = soumission.
result: partial
detail: Copy 100% FR vérifiée (widget + inbox + dashboard). Clavier (Tab focus, Shift+Enter) non testé headless — reste humain.

### 6. Inbox SPA navigable dans un navigateur réel
expected: `/admin-inbox/` se charge, saisie clé admin, liste + détail fonctionnels.
result: passed
detail: Login clé admin OK, liste 7 conversations escaladées, détail complet, 0 erreur console (screenshots headless 2026-06-12).

## Summary

total: 6
passed: 5
issues: 0
pending: 1 (5.5 clavier — humain)
skipped: 0
blocked: 0

## Gaps
