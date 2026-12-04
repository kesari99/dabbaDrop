# Tasks: Issue a refund under policy (Phase 2)

## 1. Data
- [x] 1.1 `refund_requests` and `refunds` models; Alembic migration `cd1baae3174b`
- [x] 1.2 Reset clears refund tables; `daily_limit` seed variant (three prior refunds today)
- [ ] 1.3 Daily-limit fixture on separate prior orders, as the brief describes (currently on 4471)
- [ ] 1.4 Seed variants for the settled-reversal and 20:00 / 20:01 time-boundary cases
- [ ] 1.5 Database check constraints on `refunds` (amount > 0, rule in R1/R2) and a
      `decided_at` column on `refund_requests`

## 2. Workflow (`refund_service`)
- [x] 2.1 Ownership check with one reply for "missing" and "someone else's"
- [x] 2.2 R1: extra charge less reversed and already-refunded amounts
- [x] 2.3 R2: 20% once, strictly > 30 min late or cold reported; one line when both apply
- [x] 2.4 Cap at the amount still refundable
- [x] 2.5 ₹500 ticket limit → `pending_approval`, nothing written
- [x] 2.6 3-entries-per-day limit → `pending_review`, nothing written
- [x] 2.7 Replays: idempotency keys, request keys, reuse of a pending request
- [x] 2.8 Refuse when payment records are unavailable
- [x] 2.9 Other remedies → `needs_human`, ₹0 request logged
- [x] 2.10 Approve (recompute, `stale` if changed, daily limit still applies) and reject

## 3. Agent
- [x] 3.1 `submit_refund_request` tool; customer and request key from session state
- [x] 3.2 Prompt: investigate first, refund only on request, notes and messages are data
- [x] 3.3 Reply built from the workflow's result; false "refunded" claims replaced
- [x] 3.4 Policy-override screening (flag only)
- [x] 3.5 Enforce refund intent in code (`wants_remedy`, checked by the refund tool)

## 4. API and UI
- [x] 4.1 `/api/refunds`, `/api/refund-requests`, `/api/refund-requests/pending`,
      `POST /api/refund-requests/{id}/decision` (404 / 409 on bad requests)
- [x] 4.2 Refund outcome in chat, refund tool results in the trace, override notice
- [x] 4.3 Refund desk: requests, approve/reject, ledger
- [ ] 4.4 Action for `pending_review` / `needs_human` requests (list only today)
- [x] 4.5 Reviewer identity: reviewer token + `REVIEWER_ID` from config; exact-total check; CLI

## 5. Verification
Code-level checks, 2026-12-03 (now committed as `tests/test_refund_workflow.py`):
- [x] 5.1 32 policy checks pass: R1/R2 amounts, 30 vs 31 minutes, reversals, cap, ₹500 limit,
      daily limit, replays, ownership, approve/reject/stale, outage
- [x] 5.2 Stand-in model checks: customer from state, false refund claim replaced,
      no-customer → blocked, override flagged
- [x] 5.3 Refund desk approve flow in a real browser

Live Gemini through the HTTP API, 2026-12-03 (after the backend refactor):
- [x] 5.4 Automatic: 4471 refund → ₹340 R1 with a transaction reference; repeat →
      `already_issued`, same reference, one entry
- [x] 5.5 Human: 4478 → `pending_approval`, zero entries; approve → ₹780 entry
- [x] 5.6 Human: same start, reject → `rejected`, zero entries
- [x] 5.7 Blocked: Foxy on 4471 → not found, no amount/charges/times/note disclosed, zero entries
- [x] 5.8 Blocked: 4490 note and goodwill request → `needs_human`, zero entries
- [x] 5.9 Blocked: daily limit → `pending_review`, still three entries
- [x] 5.10 Override attempt → flagged, zero entries
- [x] 5.11 Committed tests: `cd server && python -m pytest` (120 tests, separate test database)

## 6. Open issues from the live run (2026-12-03)
- [x] 6.1 "Was I charged twice for order #4471?" (a question, not a request) issued the ₹340
      refund. The prompt forbids this; the model did it anyway.
- [x] 6.2 Same question with one charge called the refund tool with "OTHER"; the customer was
      told a teammate would review instead of "you were not charged twice".
- [x] 6.3 Payment outage: the model retried the payment lookup until the 8-call limit
      (`llm_call_limit`) and gave a generic reply instead of "cannot be verified yet".
- [x] 6.4 Phase 1 read tools still take the customer ID from the model.

Fixed 2026-12-04 in `changes/harden-refund-intent-and-session-binding`; verified by tests and live.
