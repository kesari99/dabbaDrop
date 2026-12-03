# Tasks: Read-only billing investigation (Phase 1)

## 1. Data
- [x] 1.1 Customers, orders and payments models; Alembic migration `3c0fc4389521`
- [x] 1.2 Seed the starter records (`python -m app.database.seed`)
- [x] 1.3 Single-charge variant (P2 removed): `--variant single_charge` / `POST /api/dev/reset`
- [x] 1.4 Payment-outage switch: `POST /api/dev/faults {"payment_lookup_unavailable": true}`
- [ ] 1.5 Load only Harry, order 4471 and its two charges for the first run (all starter records
      are loaded instead; does not change the 4471 results)

## 2. Agent
- [x] 2.1 `get_order_details` and `get_payment_details` with `success` / `not_found` / `unavailable`
- [x] 2.2 Ownership check inside both lookups
- [x] 2.3 Billing Agent with instruction, tools and `output_schema=BillingFinding`
- [x] 2.4 Bounded loop (`AGENT_MAX_LLM_CALLS`)
- [x] 2.5 Server-side verification of the finding and evidence references
- [x] 2.6 Trace (tool, args, status, result) and stopping reason
- [ ] 2.7 Bind the customer identity to the session for the read tools (customer comes from the
      request instead; see `changes/harden-refund-intent-and-session-binding`)

## 3. API and UI
- [x] 3.1 `POST /api/chat` returning reply, finding, trace, stopping reason, error
- [x] 3.2 Read-only routes: `/api/customers`, `/api/orders/{id}`, `/api/orders/{id}/payments`,
      `/api/payments/{id}`, `/api/health`
- [x] 3.3 Web chat (dark theme) showing the finding, evidence, tool calls and stopping reason
- [x] 3.4 Demo controls: reset 2 charges / 1 charge, payment lookup on/off

## 4. Verification (live Gemini, 2026-12-02)
- [x] 4.1 Seeded 4471 as Harry → `duplicate_charge`, ₹340 extra, `completed`
- [x] 4.2 Single charge → `no_duplicate`, ₹0 extra
- [x] 4.3 Payment data unavailable → `inconclusive`, amount null, `lookup_failed`
- [x] 4.4 Harry asks about Foxy's 4490 → `not_found`, nothing disclosed
- [ ] 4.5 Automated, replayable tests in the repository (testing was manual through the UI and
      Postman by choice; replayable evaluation is planned for Phase 5)

## Post-archive note (2026-12-03)
After Phase 2 added the refund tool, a live re-run showed regressions in 4.1–4.3: a plain
question triggered a refund, and the outage case retried until `llm_call_limit`. They are
tracked in `changes/harden-refund-intent-and-session-binding`.
