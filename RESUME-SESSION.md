# Reprise de session — Zolv (2026-06-11)

## TL;DR
v0 MVP **code complet** (6 phases), stack Docker **tourne sur D:**, LLM via **GitHub Models gratuit**.
Cœur prouvé bout-en-bout (widget → /chat → escalade → inbox). **Seul blocage restant : ingestion docling cassée** (import transformers).

---

## Ce qui MARCHE (vérifié)
- **Docker sur D:** — disque WSL déplacé C:→D: via jonction `C:\Users\anish\AppData\Local\Docker\wsl → D:\DockerData\wsl`. WSL plafonné 11 Go (`%USERPROFILE%\.wslconfig`).
- **Stack** : `docker compose up -d` → postgres, redis, infinity (bge-m3), litellm, api, worker.
- **LLM gratuit** : GitHub Models (`models.github.ai`) routé via LiteLLM. Clé = token `gh` dans `.env` (`GITHUB_MODELS_KEY`).
- **Widget** : http://localhost:8000/widget/widget.iife.js — démo `widget-demo.html` (bulle bas-droite, vérifié headless).
- **Inbox/Dashboard** : http://localhost:8000/admin-inbox/ — clé admin `ADMIN_API_KEY` dans `.env` (ex. `c26509f2be2ad2661b9a6de74a521ae86c0fc25776451630`).
- **/chat** : bout-en-bout (classify GitHub Models → retrieve bge-m3 → guardrail → decide). KB vide → escalade → conversation `status=escalated` dans l'inbox avec historique (HAND-01/02 OK).
- **Tests** : 160 passed, 86% cov (Postgres réel).

## Ce qui NE MARCHE PAS encore
- **Ingestion docling** (`/admin/ingest/upload`, `/crawl`) : worker plante à l'import.
  - Erreur worker : `ModuleNotFoundError: Could not import module 'AutoProcessor'` (docling 2.101 → `docling/models/stages/chart_extraction/granite_vision.py` → `from transformers import AutoModelForImageTextToText, AutoProcessor`).
  - Cause : docling 2.101 tire des modèles vision incompatibles avec `transformers>=4.40` épinglé.
  - Conséquence : doc jamais chunké/embeddé → KB reste vide → `/chat` escalade toujours (pas de vraie réponse sourcée).
  - `/admin/documents` renvoie 500 (lié, à confirmer — possiblement sérialisation d'un doc en échec).
- **Vérifs visuelles HUMAN-UAT** différées (phases 2/5/6) : `*-HUMAN-UAT.md`.

---

## REPRENDRE ICI — fixer l'ingestion (2 options)

### Option 1 — Fix docling (propre)
1. Upgrade transformers : dans `pyproject.toml` passer `transformers>=4.40.0` → version compatible docling 2.101 (tester `transformers>=4.45` ou aligner sur ce que docling 2.101 exige). OU désactiver le pipeline vision de docling (config `DocumentConverter` sans OCR/vision : `PdfPipelineOptions(do_ocr=False)` + ne pas charger granite_vision).
2. Investiguer : `docker compose exec worker python -c "import docling"` pour reproduire l'import.
3. `uv lock` (rappel : torch CPU déjà forcé via `[tool.uv.sources]`), `docker compose build worker api`, `docker compose up -d`.
4. Re-upload `test-kb.md`, vérifier `status=indexed`, tester `/chat` → vraie réponse + sources.

### Option 2 — Bypass démo (rapide, sans docling)
Injecter 1 document + chunks embeddés directement en DB (bge-m3 marche déjà) pour voir une vraie réponse :
- embed les paragraphes de `test-kb.md` via `POST localhost:4000/v1/embeddings` (model `bge-m3`, `encoding_format:"float"`),
- INSERT `documents` (status=indexed) + `chunks` (text, vector, search_vector auto), puis `/chat` répond.

---

## Fixes de déploiement déjà commités (cette session)
| Commit | Fix |
|--------|-----|
| `75dea5f` | uv.lock régénéré (deps phases 3-6) + LiteLLM → GitHub Models |
| `0458a44` | torch CPU (drop CUDA nvidia/triton) via `[tool.uv.sources]` |
| `265275c` | widget : imports React statiques (IIFE pas de code-split) |
| `69633d7` | widget : `define process.env.NODE_ENV` (Vite lib mode) |
| `d19a443` | Infinity `command: v2` + torch + BetterTransformer off + 1 modèle ; embed `encoding_format='float'` ; `run_agent_stream` commit (escalade persiste) ; rerank fallback RRF (`RERANK_ENABLED=false`) |

## Gotchas notés (pour ne pas régresser)
- **Infinity 0.0.77** exige `command: ["v2"]` ; `INFINITY_BETTERTRANSFORMER=false` (sinon boot bloque CPU) ; moteur `torch` (optimum ONNX OOM) ; 2 modèles OOM sur 8-11 Go → **1 modèle bge-m3** + rerank désactivé.
- **Vite lib IIFE** : pas d'`import()` dynamique (pas de code-split) + `define process.env.NODE_ENV` obligatoire sinon `process is not defined`.
- **Volume `/tmp/uploads`** root-owned, app en `appuser` → `chown -R appuser /tmp/uploads` requis (à mettre dans le Dockerfile pour permanence — actuellement fait à la main `docker compose exec -u root api chown -R appuser:appuser /tmp/uploads`).
- **Code baké dans l'image** (pas de mount) → un edit nécessite `docker compose build api` OU `docker compose cp <file> api:/app/<file>` (uvicorn --reload).
- **.env** gitignored : contient secrets générés (POSTGRES_PASSWORD, LITELLM_MASTER_KEY, ADMIN_API_KEY, GITHUB_MODELS_KEY=token gh, RERANK_ENABLED=false).

## Commandes utiles
```bash
docker compose ps
docker compose logs worker --tail 20        # debug ingestion
ADMIN=$(grep ^ADMIN_API_KEY= .env | cut -d= -f2)
curl -s localhost:8000/admin/inbox -H "X-Admin-Key: $ADMIN"
curl -X POST localhost:8000/admin/ingest/upload -H "X-Admin-Key: $ADMIN" -F "file=@test-kb.md"
```

## Reste milestone (rappel)
- `/admin/search` gate sécurité jamais formalisé (`/gsd-secure-phase 3`).
- Régulariser cases ROADMAP phases 1-2 (`/gsd-audit-milestone`).
- Archiver le milestone (`/gsd-complete-milestone v1.0`) après vérifs visuelles + ingestion OK.
