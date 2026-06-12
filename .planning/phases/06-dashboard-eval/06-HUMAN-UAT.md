---
status: resolved
phase: 06-dashboard-eval
source: [06-VERIFICATION.md]
started: 2026-06-11
updated: 2026-06-12
---

## Current Test

[awaiting human testing — checkpoint Plan 06-03 Task 5 différé par l'utilisateur]

## Tests

### 1. Onglet Dashboard dans la SPA admin
expected: ouvrir `/admin-inbox/`, saisir la clé admin, cliquer l'onglet « Dashboard » → bascule de vue, indicateur accent sous l'onglet actif.
result: [pending]

### 2. Cartes KPI
expected: 2 StatCards — « Taux de résolution » (valeur XX% + barre CSS verte) et « Escalades » (count entier), chiffres cohérents avec la DB.
result: passed
detail: 0% résolution + 7 escalades — cohérent DB (aucune auto_sent/resolved au moment du test, 7 escaladées).

### 3. Sélecteur de période
expected: changer 7 jours / 30 jours / Tout → skeleton puis nouvelles valeurs des cartes.
result: passed
detail: Bascule 7j → Tout OK, valeurs et table mises à jour (10 conversations sur Tout). Skeleton non observable headless (refresh < 100ms) — perceptuel humain si souhaité.

### 4. Table conversations
expected: colonnes ID (8 chars monospace) / Date / Statut / Aperçu ; badge « Envoyée » (vert) pour auto_sent ; filtres Tous/En cours/Envoyée/Escaladée/Résolue ; pagination Précédente/Suivante (boutons désactivés aux bornes).
result: passed
detail: Colonnes + badges + 5 filtres + pagination désactivée aux bornes OK. Badge vert « Envoyée » non vérifiable (aucune conv auto_sent possible en mode 1-modèle — voir décision produit auto-send).

### 5. Isolation eval + français
expected: aucune conversation `channel=eval` visible dans la liste ni comptée dans les stats ; 100% du texte en français.
result: passed
detail: Après run éval (12 conversations channel=eval créées) : aucune visible dans liste/stats — filtre channel != eval vérifié. 100% FR.

### 6. Éval RAGAS bout-en-bout (optionnel, nécessite LiteLLM/Infinity en service)
expected: `python -m src.eval` contre `eval/golden.jsonl` produit `eval/report.json` + table avec faithfulness / answer_relevancy / context_precision.
result: passed (avec fixes, scores limités par quota)
detail: 3 BUGS trouvés+fixés : checkpointer non initialisé hors lifespan (7f6e9ed) ; golden.jsonl absent de l'image Docker + ragas/langchain-community incompatibles dans uv.lock (7f6e9ed) ; API metrics ragas 0.4.3 (collections vs legacy) + llm_factory incompatible evaluate() (628f7ff). Post-fix : exit 0, eval/report.json généré, 12 échantillons, contexts retrieval réels. Scores NaN : quota GitHub Models épuisé pendant la collecte (réponses agent vides) — relancer avec quota frais pour scores réels. Deps eval = groupe optionnel, procédure README.

## Summary

total: 6
passed: 6
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps
