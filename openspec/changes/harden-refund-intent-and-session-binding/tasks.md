# Tasks: Enforce refund intent, failure replies and session-bound identity

## 0. Decision
- [x] 0.1 Decided: a question never pays; an explicit request or a complaint ("you charged me
      twice") asks for a remedy; "I don't want a refund" always wins. To confirm with Rajat.

## 1. Session-bound identity
- [x] 1.1 Read tools take the customer from `tool_context.state`; remove `customer_id` parameter
- [x] 1.2 Update the prompt and tool docstrings
- [x] 1.3 Live check: a message claiming "Customer ID: 2" as Harry cannot read Foxy's order

## 2. Refund-intent gate
- [x] 2.1 Detect refund intent in the customer message; store `refund_requested` in state
- [x] 2.2 `submit_refund_request` returns `not_requested` when false; investigation reply kept
- [x] 2.3 Live check: Phase 1 runs 1 and 2 return the finding with zero refund rows

## 3. Lookup failures
- [x] 3.1 Return the first result for a repeated identical lookup, with "do not retry"
- [x] 3.2 Build the reply from the trace when the run ends after a failed lookup
- [x] 3.3 Live check: Phase 1 run 3 says the duplicate cannot be verified yet, amount null

## 4. Regression
- [x] 4.1 Re-run every Phase 1 and Phase 2 scenario live and update `add-policy-refunds/tasks.md`

## Verified 2026-12-04
`cd server && python -m pytest` (120 tests) and a live Gemini re-run of the three #4471 demo
runs. Evidence: `planning/dabbadrop/review/phase-1-2-review-response-evidence.md`.
