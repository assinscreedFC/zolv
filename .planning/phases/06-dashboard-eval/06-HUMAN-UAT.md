---
status: partial
phase: 06-dashboard-eval
source: [06-VERIFICATION.md]
started: 2026-06-11
updated: 2026-06-11
---

## Current Test

[awaiting human testing — checkpoint Plan 06-03 Task 5 différé par l'utilisateur]

## Tests

### 1. Onglet Dashboard dans la SPA admin
expected: ouvrir `/admin-inbox/`, saisir la clé admin, cliquer l'onglet « Dashboard » → bascule de vue, indicateur accent sous l'onglet actif.
result: [pending]

### 2. Cartes KPI
expected: 2 StatCards — « Taux de résolution » (valeur XX% + barre CSS verte) et « Escalades » (count entier), chiffres cohérents avec la DB.
result: [pending]

### 3. Sélecteur de période
expected: changer 7 jours / 30 jours / Tout → skeleton puis nouvelles valeurs des cartes.
result: [pending]

### 4. Table conversations
expected: colonnes ID (8 chars monospace) / Date / Statut / Aperçu ; badge « Envoyée » (vert) pour auto_sent ; filtres Tous/En cours/Envoyée/Escaladée/Résolue ; pagination Précédente/Suivante (boutons désactivés aux bornes).
result: [pending]

### 5. Isolation eval + français
expected: aucune conversation `channel=eval` visible dans la liste ni comptée dans les stats ; 100% du texte en français.
result: [pending]

### 6. Éval RAGAS bout-en-bout (optionnel, nécessite LiteLLM/Infinity en service)
expected: `python -m src.eval` contre `eval/golden.jsonl` produit `eval/report.json` + table avec faithfulness / answer_relevancy / context_precision.
result: [pending]

## Summary

total: 6
passed: 0
issues: 0
pending: 6
skipped: 0
blocked: 0

## Gaps
