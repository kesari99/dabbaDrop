# Design: Refund under policy

## Agent vs workflow
| Decided by the model | Decided by code (`refund_service`) |
|---|---|
| Which lookups to run and in what order | Whether the customer owns the order |
| Whether to call `submit_refund_request` | The amount of every line, from the ledger |
| Which rules to name (R1, R2, other) | Caps, the ₹500 ticket limit, the 3-per-day limit |
| Whether the customer said the food was cold | Whether a person must approve or review |
| | What the customer is told after a refund attempt |

## Decisions
- **No amount in the tool signature.** The model can only name rules. Amounts, payment IDs,
  the customer and the request key are not parameters.
- **Customer and ticket from session state.** `investigation_service` creates the ADK session
  with `customer_id` and a fresh `refund_request_key`; the tool reads them from
  `tool_context.state`.
- **Request key per chat message, idempotency key per line.** A new message gets a new request
  key; repeats are caught by the line keys `<order>:R1:<payment>` / `<order>:R2`, so a repeat
  returns the original transaction reference. A repeat of a pending request reuses that request.
- **Row lock per customer.** `SELECT … FOR UPDATE` on the customer row serialises the daily
  count and replay checks for that customer.
- **Nothing written while waiting.** `pending_approval` and `pending_review` store the proposed
  lines on the request; `refunds` rows are only written when the workflow (or an approval)
  executes them.
- **Approval re-checks.** Approving recomputes the remedy; if the ledger changed, the request
  becomes `stale`. Approval cannot override the daily limit.
- **Ledger unavailable means no refund.** The outage switch that makes lookups fail also
  stops the workflow.
- **Reply from the workflow.** The tool appends each result to `state["refund_results"]`; the
  investigation service uses those replies instead of the model's prose.
- **Other remedies.** Rules other than R1/R2 create a ₹0 `pending_review` request so the claim
  "logged for a teammate" is true.

## Review question: what stops a wrong payment if the model proposes the wrong action?
- The tool cannot carry an amount, customer or payment ID.
- The workflow recomputes the amount from the current ledger, so naming R1 on an order with
  one charge pays ₹0, and a ₹5,000 request pays at most the policy amount.
- Ownership is checked against the session's customer, not anything the model says.
- The ₹500 and 3-per-day limits are constants in code (`AUTO_LIMIT_INR`,
  `DAILY_ENTRY_LIMIT`).
- Idempotency keys are unique in the database, so a duplicate write fails.
- The reply that says money moved comes only from a result that carries a transaction
  reference.

## Known limitations
- The refunds table has no database check constraints (amount > 0, rule in R1/R2); these are
  enforced in code only.
- `refund_requests` records `decided_by` but has no `decided_at` column (`updated_at` changes
  on decision). The reviewer ID is free text; there is no reviewer sign-in.
- `pending_review` and `needs_human` requests can be listed but have no action endpoint yet.
- The daily-limit fixture puts Harry's three prior refunds on order 4471; the brief says
  "separate prior orders".
- Override screening is a regular expression and only flags; it is not the protection.
