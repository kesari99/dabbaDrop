# Change: Issue a refund under policy (Phase 2)

**Status:** implemented 2026-12-03; not archived. A live run found open issues (see
`tasks.md` §6 and `changes/harden-refund-intent-and-session-binding`).

## Why
Phase 1 can tell Harry he was charged twice but cannot fix it. Phase 2 adds exactly one
permitted action: a refund in the local ledger. The model may choose how to investigate, but
once it asks for a refund, fixed code must run the same checks every time, so a wrong or
manipulated model decision can never move the wrong money.

## What Changes
- **New tables** `refund_requests` (one decision per ticket) and `refunds` (the ledger; a row
  exists only if money moved). Alembic `cd1baae3174b`.
- **Refund workflow** (`refund_service`): ownership → remedy (R1, R2, cap, replays) → ₹500
  ticket limit → 3-per-day limit → one-transaction write with transaction references.
- **Agent tool** `submit_refund_request(order_id, rules, customer_reported_cold)`; customer and
  request key come from backend session state.
- **Human approval API**: `GET /api/refund-requests`, `GET /api/refund-requests/pending`,
  `POST /api/refund-requests/{id}/decision`, and the ledger at `GET /api/refunds`.
- **Guardrails in the investigation service**: the reply comes from the workflow's result; a
  model reply that claims money moved without a transaction is replaced; messages that try to
  override policy are flagged.
- **UI**: refund outcome in each reply, refund tool results in the trace, a "Refund desk" with
  approve/reject and the ledger, and a "daily limit" reset.
- **Seed**: reset also clears refund tables; new `daily_limit` variant.

## Impact
- Affected specs: `refund-workflow` (new), `billing-investigation` (adds the refund tool and new
  stopping reasons).
- Affected code: `server/app/services/refund_service.py`, `server/app/agent/tools/refund_tools.py`,
  `server/app/agent/prompts.py`, `server/app/services/investigation_service.py`,
  `server/app/routes/refund_routes.py`, `server/app/models/refund*.py`, `client/src/`.
- **Behaviour change:** Phase 1 questions now run with a write-capable tool available. The live
  re-run on 2026-12-03 shows this changed Phase 1 results (see tasks §6).
