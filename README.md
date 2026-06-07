# Zolv

> Nom provisoire. Agent de support client **autonome, open source, self hostable, souverain (RGPD)**.

L'agent de support autonome que vous hébergez chez vous: vos données ne quittent pas votre infra, pas de facturation a la résolution, chaque décision auditable. Le créneau "agent de support autonome OSS self host" est libre, les leaders (Intercom Fin, Sierra, Decagon, Ada) sont propriétaires et cloud US, et le plus proche OSS (Chatwoot) garde son IA payante.

## Documents

- **[CAHIER-DES-CHARGES.md](CAHIER-DES-CHARGES.md)** — cadrage produit complet (vision, personas, flows, intégrations, architecture, liste exhaustive des fonctionnalités par phase, directions alternatives, recommandation). Tout sourcé.
- **[docs/RESEARCH-APPENDIX.md](docs/RESEARCH-APPENDIX.md)** — rapports de recherche bruts sourcés (marché, slot OSS, archi, directions, viralité/noms).

## Statut

Phase de cadrage (pré-implémentation). Aucun code encore. Décisions ouvertes en section 18 du cahier des charges.

## Stack pressenti

FastAPI + LangGraph + pgvector + RAGAS/DeepEval + NeMo Guardrails + Langfuse/Laminar + Arq + LiteLLM + React. Self host Docker Compose, BYO clé LLM. Licence pressentie: Apache 2.0 (IA comprise).
