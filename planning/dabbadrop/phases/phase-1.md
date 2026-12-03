# Phase 1: Investigate a disputed charge

| | |
|---|---|
| Built | 2026-12-02 |
| Status | Built and verified live on 2026-12-02. Regressions found on 2026-12-03 after Phase 2 (see "Not done / open"). |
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

## Not done / open
- **Customer identity isn't bound to the session for lookups.**
  - The brief says the tools use the signed-in customer from the session.
  - Today the customer comes from the chat request (the UI's Customer dropdown) and reaches the
    tools through the model.
  - A message claiming a different customer ID could steer a lookup to another customer's order.
    This hasn't been tested.
  - Fix proposed: [`harden-refund-intent-and-session-binding`](../../../openspec/changes/harden-refund-intent-and-session-binding/proposal.md).
- **Regressions since Phase 2** (live run, 2026-12-03, same three questions):
  - **Run 1:** the plain question now **issues a ₹340 refund**. Phase 1 expects zero refund rows.
  - **Run 2:** the finding is still correct (₹0), but the model called the refund tool, and the
    reply says a teammate will review.
  - **Run 3:** the model retried the payment lookup until the 8-call limit. The amount stayed
    unknown and no money moved, but the reply didn't say the duplicate can't be verified yet.
  - Fix proposed in the same change.
- **First-run data:** the seed loads all starter records, not only Harry, 4471 and its two
  charges. This doesn't change the 4471 results.
- **Tests:** there are no committed, replayable tests. Testing was manual (UI and Postman).
  Replayable evaluation is Phase 5.
- **Command-line chat:** there isn't one. A web chat is used instead, which the brief allows.
