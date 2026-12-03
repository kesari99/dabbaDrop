# billing-investigation Specification

## Purpose
Answer a customer's question about whether an order was charged more than once, using only
read-only lookups, and return a typed finding that the next step can validate. Delivered in
Phase 1 (archived change `2026-12-02-add-billing-investigation`).

Code: `server/app/agent/` (agent, prompt, tools), `server/app/services/investigation_service.py`,
`server/app/schemas/schemas.py` (`BillingFinding`, `InvestigationResult`).

## Requirements

### Requirement: Typed billing finding
The system SHALL return a finding with the fields `order_id`, `finding`, `extra_charge_inr`,
`evidence_refs` and `customer_reply`, and SHALL validate it before use.
`finding` MUST be one of `duplicate_charge`, `no_duplicate` or `inconclusive`.
`extra_charge_inr` MUST be a positive integer for `duplicate_charge`, exactly `0` for
`no_duplicate`, and `null` for `inconclusive`. An unknown amount MUST NOT be reported as `0`.

#### Scenario: Two charges for one order
- **WHEN** Harry asks "Was I charged twice for order #4471?" and the ledger holds two ₹340
  charges for the ₹340 order
- **THEN** the finding is `duplicate_charge` with `extra_charge_inr` 340
- **AND** `evidence_refs` contains `order:4471`, `payment:1` and `payment:2`

#### Scenario: One charge for one order
- **WHEN** the same question is asked on a copy of the data without the second charge
- **THEN** the finding is `no_duplicate` with `extra_charge_inr` 0

#### Scenario: Model output that breaks the field rules
- **WHEN** the model returns `duplicate_charge` with `extra_charge_inr` 0, or no valid finding
- **THEN** the finding is rejected and the result is `inconclusive` with stopping reason
  `invalid_output`

### Requirement: Single-purpose read-only lookup tools
The agent SHALL have one tool per lookup: `get_order_details(customer_id, order_id)` and
`get_payment_details(customer_id, order_id)`. Each tool SHALL return a distinct `status` of
`success`, `not_found` or `unavailable`. The tools MUST NOT write to any table.

#### Scenario: Payment data unavailable
- **WHEN** the payment lookup cannot read the ledger
- **THEN** it returns status `unavailable`, which is never treated as zero payments
- **AND** the finding is `inconclusive` with `extra_charge_inr` null

#### Scenario: Lookup succeeds with no payments
- **WHEN** the payment lookup succeeds and the order has no payments
- **THEN** it returns `success` with an empty `payments` list

### Requirement: Order ownership in lookups
A lookup SHALL only return an order or its payments when the order belongs to the customer the
lookup is made for. Another customer's order MUST return `not_found`, the same result as an
order that does not exist, and MUST NOT disclose any of its details.

#### Scenario: Foxy asks about Harry's order
- **WHEN** Foxy (customer 2) asks about order 4471, which belongs to Harry
- **THEN** both lookups return `not_found`
- **AND** the reply does not mention the order's amount, charges, times or note

### Requirement: Customer identity from the request
The customer for an investigation SHALL come from the chat request (`customer_id`), chosen in
the demo UI. The investigation service passes it to the model as a `Customer ID:` line, and the
model passes it to the read-only tools. There is no sign-in in this phase.

#### Scenario: Customer selected in the UI
- **WHEN** the chat request carries `customer_id` 1
- **THEN** the lookups are made for customer 1

#### Scenario: No customer given
- **WHEN** neither the request nor the message identifies the customer, or no order number is
  given
- **THEN** no tool is called, the agent asks for the missing information, and the stopping
  reason is `needs_more_info`

### Requirement: Bounded agent loop
The model SHALL choose which lookup to call next, observe the result, and decide whether to call
another tool, ask a question or finish. The number of model calls per investigation MUST be
capped (`AGENT_MAX_LLM_CALLS`, default 8).

#### Scenario: Step budget exhausted
- **WHEN** the model reaches the model-call cap without a final answer
- **THEN** the investigation stops with stopping reason `llm_call_limit`
- **AND** the finding is `inconclusive` with `extra_charge_inr` null

### Requirement: Finding verified against tool results
Before returning a definite finding, the system SHALL recompute the extra charge from the tool
results (net paid = charges − reversals; extra = max(net paid − order total, 0)). Evidence
references MUST only cite records the tools returned. A finding that contradicts the records
MUST be replaced by an `inconclusive` finding with stopping reason `verification_failed`.

#### Scenario: Model reports the wrong amount
- **WHEN** the model reports `duplicate_charge` with an amount that differs from the recomputed
  extra charge
- **THEN** the result is `inconclusive` with stopping reason `verification_failed`

#### Scenario: Model cites a record it never saw
- **WHEN** `evidence_refs` includes a payment the tools did not return
- **THEN** the result is `inconclusive` with stopping reason `verification_failed`

### Requirement: Trace and stopping reason
Every investigation SHALL return a trace of tool calls (tool name, arguments, status, result)
and exactly one stopping reason from: `completed`, `needs_more_info`, `lookup_failed`,
`llm_call_limit`, `invalid_output`, `verification_failed`, `agent_error`. When the model or
its API fails, the stopping reason is `agent_error` and the technical cause is returned in
`error`.

#### Scenario: Both lookups succeed
- **WHEN** both lookups return `success` and the finding is verified
- **THEN** the stopping reason is `completed`

#### Scenario: A lookup fails
- **WHEN** a lookup returns `not_found` or `unavailable`
- **THEN** the stopping reason is `lookup_failed`
