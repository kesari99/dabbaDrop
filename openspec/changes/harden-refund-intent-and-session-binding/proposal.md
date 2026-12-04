# Change: Enforce refund intent, failure replies and session-bound identity

**Status:** implemented and verified 2026-12-04 (also covers the Phases 1–2 review findings C04,
C05, C06, C08, C09, C12, C13, C14 and the reviewer identity requirement).

## Why
A live run of the Phase 1 and Phase 2 scenarios on 2026-12-03 showed that rules written only in
the prompt are not reliable:

1. "Was I charged twice for order #4471?" issued a ₹340 refund. Phase 1 expects a finding and
   zero refund rows.
2. The same question with one charge called the refund tool with "OTHER"; the reply said a
   teammate would review instead of "you were not charged twice".
3. With payment data unavailable, the model retried the lookup until the 8-call limit and gave a
   generic reply instead of "the duplicate cannot be verified yet".

Separately, the brief says lookups use "the signed-in customer from the session". The read tools
still take `customer_id` from the model, so a message claiming another customer ID could steer a
lookup to another customer's order (not yet tested).

## What Changes
- **Refund-intent gate (code):** the backend decides whether the customer's message asks for a
  refund (refund, money back, compensation, credit, reimburse …) and stores it in session state.
  `submit_refund_request` returns `not_requested` without touching the workflow when it is
  false; the reply stays the investigation's answer.
- **Lookup-failure reply (code):** if the investigation ends by `llm_call_limit`, `agent_error`
  or `invalid_output` after a lookup returned `unavailable` or `not_found`, the service builds
  the reply from the trace ("I couldn't access the payment records for #4471, so I can't
  confirm a duplicate yet. Nothing has been refunded.") and the amount stays null.
- **No repeated identical lookups:** a repeated call with the same arguments returns the first
  result with "do not retry" instead of hitting the database again; the prompt says the same.
- **Session-bound identity for reads:** `get_order_details` and `get_payment_details` read the
  customer from session state; `customer_id` is removed from their parameters.

## Open question
The brief's Phase 2 demo says "On a fresh #4471, ask only about the duplicate. Issue ₹340 under
R1." This could mean a plain question should refund. This proposal assumes **a refund needs an
explicit request**, because Phase 1 requires zero refund rows for the same question and run 2
showed a plain question producing a misleading reply. To be confirmed with Rajat.

## Impact
- Affected specs: `billing-investigation`, `refund-workflow`.
- Affected code: `server/app/agent/tools/*.py`, `server/app/services/investigation_service.py`,
  `server/app/agent/prompts.py`, `server/app/utils/utils.py`.
- Breaking for the model only: the read tools lose the `customer_id` parameter.
