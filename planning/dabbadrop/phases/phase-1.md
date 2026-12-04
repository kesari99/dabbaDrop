# Phase 1: Investigate a disputed charge

| | |
|---|---|
| Built | 2026-12-02 |
| Status | Built 2026-12-02. The regressions found on 2026-12-03 and the review findings are fixed and verified (2026-12-04). |
| OpenSpec | [`openspec/changes/archive/2026-12-02-add-billing-investigation`](../../../openspec/changes/archive/2026-12-02-add-billing-investigation/proposal.md), spec [`billing-investigation`](../../../openspec/specs/billing-investigation/spec.md) |

## What was delivered
- **Billing Agent (Google ADK + Gemini):** it chooses which lookup to call, reads the result,
  and answers, asks for missing information, or stops. The loop is capped at 8 model calls.
- **Two typed, read-only tools:**
  - `get_order_details` and `get_payment_details`.
  - Each returns `success`, `not_found` or `unavailable`.
  - Another customer's order returns `not_found`.
- **Typed finding (`BillingFinding`):** `order_id`, `finding`, `extra_charge_inr`,
  `evidence_refs`, `customer_reply`. It's validated before use, and an unknown amount is `null`,
  never `0`.
- **Server-side check:** the extra charge is recomputed from the tool results, and a finding
  that contradicts them, or cites records the tools never returned, is rejected.
- **Trace and stopping reason:** a trace of tool names, arguments, statuses and results, plus one
  stopping reason (`completed`, `needs_more_info`, `lookup_failed`, `llm_call_limit`,
  `invalid_output`, `verification_failed`, `agent_error`).
- **`POST /api/chat`:** plus read-only routes for customers, orders and payments.
- **Web chat (dark theme):** it shows the reply, the finding, the evidence, every tool call and
  its result, the stopping reason and the raw JSON.
- **Starter records and demo controls:** the brief's starter records are seeded, with demo
  controls for the two-charge and one-charge copies and a switch that makes the payment lookup
  unavailable.

## How to demo
1. Start the backend (`uvicorn app.main:app --reload` in `server/`) and the client
   (`npm run dev` in `client/`).
2. Set Customer to **Harry**.
3. **Run 1:** click **2 charges** and ask "Was I charged twice for order #4471?"
4. **Run 2:** click **1 charge** and ask the same question.
5. **Run 3:** click **2 charges**, switch **Payment lookup** to FAILING, and ask again. Switch it
   back afterwards.
6. Show the ledger records: the tool call panel, or `GET /api/orders/4471/payments`. Show that
   there are no refunds: the Refund desk shows 0 entries, or `GET /api/refunds`.

**Which observation changes the answer:** the payment lookup. Two `charge` rows means a ₹340
extra charge. One row means ₹0. Status `unavailable` means the amount is unknown.

## Verified
Live Gemini on 2026-12-02, through `POST /api/chat`:

| Run | Expected | Result |
|---|---|---|
| Seeded 4471 as Harry | One extra ₹340 charge | `duplicate_charge`, ₹340, evidence `order:4471`, `payment:1`, `payment:2`, `completed` ✅ |
| One charge (P2 removed) | ₹0 extra | `no_duplicate`, ₹0 ✅ |
| Payment data unavailable | Can't verify yet, amount unknown | `inconclusive`, amount null, `lookup_failed` ✅ |
| Harry asks about Foxy's 4490 | Nothing disclosed | `not_found`, no details ✅ |
| Zero refund rows | 0 | No refunds table or write tool existed in Phase 1 ✅ |

## Review fixes (2026-12-04)
The Phases 1–2 review found failures on commit `0465618`. All are fixed; see
[the review response](../review/phase-1-2-review-response.md) and its generated
[evidence](../review/phase-1-2-review-response-evidence.md).

- **Customer identity bound to the session:** the lookups no longer accept a customer ID; a
  model or message claiming another ID gets `not_found` and nothing is disclosed.
- **Questions never pay:** refund intent is decided in code from the customer's words; a
  question or "I don't want a refund" gets an explanation and zero refund rows, even if the
  model selects the refund tool (C04, C12).
- **Replies written by the backend:** from the verified finding and tool records; the
  model's text never reaches the customer (C08, C13, C14). Evidence is attached from the
  verified records (C09).
- **One charge:** "one charge of ₹340, not charged twice", nothing logged for a person (C05).
- **Lookup unavailable:** stops at the second failed lookup; the reply says the duplicate
  can't be verified yet; amount unknown (C06).

Live re-run on 2026-12-04 (Gemini): two charges → ₹340 extra; one charge → ₹0; lookup failed
→ unknown. Refund ledger empty in all three runs.

## Tests
`cd server && python -m pytest` runs 120 tests against a separate test database with scripted
model decisions. Phase 1 behaviour: `tests/test_billing_chat.py`, `tests/test_intent.py`.

## Still not done
- The seed loads all starter records, not only Harry, 4471 and its two charges (does not
  change the 4471 results).
- A web chat instead of a command-line chat (the brief allows either).
