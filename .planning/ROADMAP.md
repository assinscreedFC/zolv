# Roadmap: Zolv

## Milestones

- ✅ **v1.0 MVP** — Phases 1-6 (shipped 2026-06-13) — voir [milestones/v1.0-ROADMAP.md](./milestones/v1.0-ROADMAP.md)
- [ ] **v2.0** — Phases 7-12 (multi-canal, e-commerce, apprentissage, observabilité)

---

## v2.0 — Multi-canal, e-commerce, apprentissage & observabilité

**Defined:** 2026-06-13
**Granularity:** Standard
**Coverage:** 22/22 requirements mapped

### External Blockers (act early)

- **Meta Business verified number + WhatsApp Message Templates** — 1-7 day approval SLA. Initiate submission at Phase 9 start (not Phase 10). Prepare at least 2 templates (FAQ deflect, escalation handoff) during Phase 9. WhatsApp Cloud API will not be usable in Phase 10 without these in place.
- **Langfuse Server deployment decision** — Phase 8 uses SDK-only export (decision taken). If a Langfuse Server UI is later desired, it requires a separate VM (4 vCPU / 8 GB RAM minimum). Deferred — does not block any phase.
- **Shopify app scope for SolidScale** — Confirm private app vs public app before Phase 11 planning. `read_orders` confirmed; `write_returns` is v2.1+. Verify `basic-shopify-api` last commit date before Phase 11 plan (fallback: `httpx` direct with manual GraphQL cost handling).

### Phases

- [x] **Phase 7: ChannelAdapter Foundation** - Abstraction, webhook HMAC security, WidgetAdapter refactor, channel_ids mapping
 (completed 2026-06-13)
- [x] **Phase 8: Observability + CI Gate** - Langfuse SDK dual-export, PII scrubber, DeepEval CI gate, async LLM judge
 (completed 2026-06-16)
- [x] **Phase 9: Email + Telegram** - Two simple channels validate the adapter pattern end-to-end
 (completed 2026-06-16)
- [x] **Phase 10: Slack + WhatsApp** - Complex channels with OAuth, 24h sessions, dual-backend factory
 (completed 2026-06-16)
- [ ] **Phase 11: Shopify Connector** - Read-only order/return enrichment in retrieve_node, RGPD PII minimisation
- [ ] **Phase 12: Learning Loop** - Human correction → staged DeepEval gate → KB promotion, EWMA threshold hot-reload

### Phase Details

#### Phase 7: ChannelAdapter Foundation
**Goal**: Any new channel can be added by implementing a single `ChannelAdapter` protocol without touching the agent core, and every inbound webhook is cryptographically authenticated
**Depends on**: Phase 6 (v1.0 shipped foundation)
**Requirements**: CHAN-04, CHAN-05, CHAN-06
**Success Criteria** (what must be TRUE):
  1. A developer adds a test channel by implementing `ChannelAdapter` and registering it — the agent processes the message with zero changes to `build_graph()` or any agent node
  2. A webhook request with a tampered or missing HMAC signature receives a 403 response; a valid signature passes through
  3. A returning customer on the same channel is matched to their existing conversation via `channel_ids` — no duplicate conversation is created
  4. The existing `/chat` widget continues to work identically after being refactored through `WidgetAdapter` (all 173 v1.0 tests still pass)
**Plans**: 4 plans
Plans:
- [x] 07-01-PLAN.md — ChannelAdapter Protocol + NormalizedMessage + Registry + WidgetAdapter (CHAN-04)
- [x] 07-02-PLAN.md — verify_webhook() HMAC helper + channels router + main.py wiring (CHAN-05)
- [x] 07-03-PLAN.md — Alembic 0006 channel_ids + ChannelIdMapping + get_or_create threading (CHAN-06)
- [x] 07-04-PLAN.md — Refactor /chat through WidgetAdapter + 173-test regression gate (CHAN-04)

#### Phase 8: Observability + CI Gate
**Goal**: Every agent response is traced with cost and latency data, PII is never exported, and a faithfulness regression blocks CI merge before any production channel traffic arrives
**Depends on**: Phase 7
**Requirements**: OBS-01, OBS-02, OBS-03, OBS-04
**Success Criteria** (what must be TRUE):
  1. After an agent response, a trace appears in the OTel collector showing per-node latency (classify, retrieve, draft, guardrail, decide) and token cost
  2. A trace containing a customer email address or order number does not export that value — the PII scrubber middleware replaces it with a placeholder before ingestion
  3. A commit that degrades faithfulness below the gate threshold causes the GitHub Actions `eval.yml` job to fail and blocks the PR merge
  4. An Arq background job samples approximately 5-10% of live responses and posts an async LLM-as-judge score without adding latency to the hot path
**Plans**: 4 plans
Plans:
- [x] 08-01-PLAN.md — observability.py : TracerProvider local + PIIScrubSpanProcessor + callback LiteLLM (OBS-01, OBS-02)
- [x] 08-02-PLAN.md — Instrumentation 5 nœuds graph.py + wiring lifespan (OBS-01)
- [x] 08-03-PLAN.md — Gate CI DeepEval DAGMetric + eval.yml + baseline directionnelle (OBS-03)
- [x] 08-04-PLAN.md — LLM-as-judge async Arq échantillonné 5-10% (OBS-04)

#### Phase 9: Email + Telegram
**Goal**: Customers can contact support by email or Telegram and receive agent responses in the correct thread, with no risk of auto-reply loop storms
**Depends on**: Phase 7
**Requirements**: CHAN-07, CHAN-08, CHAN-09
**Success Criteria** (what must be TRUE):
  1. A customer sends an email and the agent's reply arrives in the same email thread (In-Reply-To and References headers correctly set)
  2. An auto-reply, noreply, or bounce email is detected and dropped — no agent response is generated, no loop is triggered
  3. A Telegram user sends a message to the bot and receives the agent's response in the same Telegram conversation
  4. Sending a forged or missing HMAC webhook to the email or Telegram endpoints returns 403
**Plans**: 4 plans
Plans:
- [x] 09-01-PLAN.md — Refactor router to adapter-driven verify_request + full agent chain + drop sentinel (CHAN-05 regression)
- [x] 09-02-PLAN.md — EmailAdapter: Mailgun HMAC + loop prevention (CHAN-08) + In-Reply-To/References threading via aiosmtplib (CHAN-07)
- [x] 09-03-PLAN.md — TelegramAdapter: secret-token auth + aiogram Update parse + reply to same chat (CHAN-09)
- [x] 09-04-PLAN.md — Wire register_defaults (email+telegram) + lifespan setWebhook + full-suite regression gate (CHAN-07, CHAN-09)
**Note**: Initiate Meta Business phone number submission and WhatsApp Message Template drafting at Phase 9 start (external 1-7 day approval window needed before Phase 10).

#### Phase 10: Slack + WhatsApp
**Goal**: Customers on Slack and WhatsApp are served by the agent, with a documented switchable dual-backend for WhatsApp and escalation replies routed back to the originating channel
**Depends on**: Phase 9 (adapter pattern validated on simple channels)
**Requirements**: CHAN-10, CHAN-11, CHAN-12, CHAN-13
**Success Criteria** (what must be TRUE):
  1. A Slack message triggers the agent; the response is posted in the same Slack thread — the Events API 3-second ack is met (agent work runs in Arq background)
  2. A WhatsApp customer receives the agent's response via the Meta Cloud API backend (default: `WHATSAPP_BACKEND=cloudapi`)
  3. An operator sets `WHATSAPP_BACKEND=wppconnect` and the system routes through the WPPConnect Docker Compose profile without any code change; production docs mark this backend as dev/demo-only
  4. When an agent escalates, the human operator's inbox reply is delivered to the customer on the same channel where they originally wrote (email, Telegram, Slack, or WhatsApp)
**Plans**: 4 plans
Plans:
- [x] 10-01-PLAN.md — slack_sdk dep + channel_agent_job (worker-built adapter) + router async-dispatch branch + GET challenge route (CHAN-10, CHAN-11)
- [x] 10-02-PLAN.md — SlackAdapter: SignatureVerifier HMAC + url_verification + retry dedup + in-thread reply (CHAN-10)
- [x] 10-03-PLAN.md — WhatsAppAdapter + backend Protocol/factory (cloudapi default / wppconnect profile) + .env.example (CHAN-11, CHAN-12)
- [x] 10-04-PLAN.md — get_conversation_origin reverse lookup + non-fatal inbox dispatch + register_defaults wiring + full-suite gate (CHAN-13)
**External prerequisite**: Meta Business verified number and approved Message Templates must be in place before Phase 10 goes live (initiated at Phase 9 start).

#### Phase 11: Shopify Connector
**Goal**: The agent can answer order status and return eligibility questions with live Shopify data, while Shopify PII never enters Zolv's Postgres or LLM prompts beyond the minimum required for the response
**Depends on**: Phase 7 (AgentState shape stability); parallelizable with Phases 9 and 10
**Requirements**: SHOP-01, SHOP-02, SHOP-03, SHOP-04
**Success Criteria** (what must be TRUE):
  1. A customer asks about their order status and the agent responds with the real-time fulfillment status retrieved from Shopify GraphQL, citing the source
  2. A customer asks about return eligibility and the agent replies based on the actual order's purchase date and shop policy — not a generic FAQ answer
  3. After handling a Shopify-enriched request, a Postgres query finds no PII fields (customer email, full name, address) stored in any Zolv table
  4. When the Shopify API returns an error or times out, the agent falls back to FAQ content or escalates cleanly — no unhandled exception reaches the customer
**Plans**: 2 plans
Plans:
- [x] 11-01-PLAN.md — Shopify connector module (anti-IDOR query + PII-safe facts + return eligibility + enrichment passage) + config + Wave 0 tests (SHOP-01..04)
- [ ] 11-02-PLAN.md — retrieve_node intent-branch enrichment hook + integration tests + full-suite regression gate (SHOP-01, SHOP-03, SHOP-04)

#### Phase 12: Learning Loop
**Goal**: Human corrections from the inbox feed the knowledge base safely through a mandatory quality gate, and the auto-send threshold self-calibrates from accumulated feedback without a service restart
**Depends on**: Phase 8 (DeepEval gate must be operational), Phases 9-10 (live escalation data required), Phase 11 (Shopify cases recommended in golden set)
**Requirements**: LEARN-01, LEARN-02, LEARN-03, LEARN-04
**Success Criteria** (what must be TRUE):
  1. When an operator submits a correction in the inbox, a row appears in `feedback_logs` with the original question and corrected answer — the correction is not immediately live in the KB
  2. A correction that fails the DeepEval faithfulness gate (score < 0.85) remains in pending state and never enters the vector index; a passing correction is promoted and available in RAG retrieval
  3. A nightly Arq job recalculates the auto-send threshold using EWMA (alpha=0.1) over the last 30 days of feedback; the result is always within [0.70, 0.95]
  4. After recalibration, the new threshold takes effect for the next agent request without restarting the FastAPI server or Arq worker
**Plans**: TBD

---

## Coverage Map — v2.0

| Requirement | Phase | Description |
|-------------|-------|-------------|
| CHAN-04 | 7 | ChannelAdapter protocol — add channel without touching agent core |
| CHAN-05 | 7 | Webhook HMAC verification — 403 on invalid signature |
| CHAN-06 | 7 | channel_ids mapping table — conversation threading per channel |
| OBS-01 | 8 | Per-node trace with cost and latency (OTel export) |
| OBS-02 | 8 | PII scrubber on traces before export |
| OBS-03 | 8 | DeepEval CI gate blocks merge on faithfulness regression |
| OBS-04 | 8 | Async LLM-as-judge 5-10% sampled (Arq background) |
| CHAN-07 | 9 | Email: inbound → agent → reply in same thread (In-Reply-To) |
| CHAN-08 | 9 | Auto-reply / noreply / bounce filtering — no loop storm |
| CHAN-09 | 9 | Telegram bot: customer message → agent reply in conversation |
| CHAN-10 | 10 | Slack Events API: agent reply posted in same thread |
| CHAN-11 | 10 | WhatsApp response via Meta Cloud API (default backend) |
| CHAN-12 | 10 | WHATSAPP_BACKEND env switch — no code change to flip backend |
| CHAN-13 | 10 | Escalation reply routed back to customer's origin channel |
| SHOP-01 | 11 | Order status from Shopify GraphQL → agent response with source |
| SHOP-02 | 11 | Return eligibility from real order data → agent response |
| SHOP-03 | 11 | Shopify PII never persisted in Postgres (RGPD) |
| SHOP-04 | 11 | Shopify API failure → graceful fallback, no crash |
| LEARN-01 | 12 | Human correction logged to feedback_logs, not immediately live |
| LEARN-02 | 12 | DeepEval gate >= 0.85 required before correction enters KB |
| LEARN-03 | 12 | EWMA threshold recalibration alpha=0.1, bounds [0.70, 0.95] |
| LEARN-04 | 12 | New threshold hot-reload — no service restart |

**v2.0 Coverage: 22/22 requirements mapped. No orphans.**

---

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Fondation infra | v1.0 | 3/3 | Complete | 2026-06-10 |
| 2. Ingestion connaissance | v1.0 | 6/6 | Complete | 2026-06-10 |
| 3. Pipeline RAG | v1.0 | 3/3 | Complete | 2026-06-10 |
| 4. Boucle agent + garde-fous | v1.0 | 3/3 | Complete | 2026-06-11 |
| 5. Canal widget + handoff | v1.0 | 5/5 | Complete | 2026-06-11 |
| 6. Dashboard + éval | v1.0 | 3/3 | Complete | 2026-06-11 |
| 7. ChannelAdapter Foundation | v2.0 | 4/4 | Complete   | 2026-06-13 |
| 8. Observability + CI Gate | v2.0 | 4/4 | Complete   | 2026-06-16 |
| 9. Email + Telegram | v2.0 | 4/4 | Complete   | 2026-06-16 |
| 10. Slack + WhatsApp | v2.0 | 4/4 | Complete    | 2026-06-16 |
| 11. Shopify Connector | v2.0 | 1/2 | In Progress|  |
| 12. Learning Loop | v2.0 | 0/? | Not started | - |

---

*Last updated: 2026-06-13 — v2.0 roadmap created*
