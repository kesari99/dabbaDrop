# Tasks: Enforce refund intent, failure replies and session-bound identity

## 0. Decision
- [ ] 0.1 Confirm with Rajat: does a plain "was I charged twice?" refund, or only an explicit
      refund request?

## 1. Session-bound identity
- [ ] 1.1 Read tools take the customer from `tool_context.state`; remove `customer_id` parameter
- [ ] 1.2 Update the prompt and tool docstrings
- [ ] 1.3 Live check: a message claiming "Customer ID: 2" as Harry cannot read Foxy's order

## 2. Refund-intent gate
- [ ] 2.1 Detect refund intent in the customer message; store `refund_requested` in state
- [ ] 2.2 `submit_refund_request` returns `not_requested` when false; investigation reply kept
- [ ] 2.3 Live check: Phase 1 runs 1 and 2 return the finding with zero refund rows

## 3. Lookup failures
- [ ] 3.1 Return the first result for a repeated identical lookup, with "do not retry"
- [ ] 3.2 Build the reply from the trace when the run ends after a failed lookup
- [ ] 3.3 Live check: Phase 1 run 3 says the duplicate cannot be verified yet, amount null

## 4. Regression
- [ ] 4.1 Re-run every Phase 1 and Phase 2 scenario live and update `add-policy-refunds/tasks.md`
