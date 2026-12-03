# Delta for billing-investigation

## ADDED Requirements

### Requirement: Refund request tool
The Billing Agent SHALL have a third tool, `submit_refund_request(order_id, rules,
customer_reported_cold)`, that hands the request to the refund workflow. The customer and the
ticket's request key SHALL be read from session state set by the backend, never from the model.
The agent's instructions tell it to call the tool only after investigating and only when the
customer asks for a refund, money back or compensation.

#### Scenario: Customer asks for the duplicate refund
- **WHEN** Harry writes "I was charged twice for order #4471. Please refund the extra charge."
- **THEN** the agent calls both lookups, then `submit_refund_request` with rules `["R1"]`
- **AND** the reply is the workflow's reply with the transaction reference

## MODIFIED Requirements

### Requirement: Trace and stopping reason
Every investigation SHALL return a trace of tool calls (tool name, arguments, status, result)
and exactly one stopping reason from: `completed`, `needs_more_info`, `lookup_failed`,
`llm_call_limit`, `invalid_output`, `verification_failed`, `agent_error`, `refund_issued`,
`pending_approval`, `pending_review`, `needs_human`, `refund_declined`. When a refund was
requested, the stopping reason SHALL reflect the workflow's outcome. When the model or its API
fails, the stopping reason is `agent_error` and the technical cause is returned in `error`. The
response SHALL also list each refund outcome and whether a policy-override attempt was flagged.

#### Scenario: Both lookups succeed
- **WHEN** both lookups return `success`, the finding is verified, and no refund was requested
- **THEN** the stopping reason is `completed`

#### Scenario: A lookup fails
- **WHEN** a lookup returns `not_found` or `unavailable` and no refund was requested
- **THEN** the stopping reason is `lookup_failed`

#### Scenario: Refund held for approval
- **WHEN** the workflow returns `pending_approval`
- **THEN** the stopping reason is `pending_approval`
