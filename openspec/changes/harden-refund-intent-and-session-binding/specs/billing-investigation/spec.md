# Delta for billing-investigation

## REMOVED Requirements

### Requirement: Customer identity from the request
**Reason:** The brief requires lookups to use the signed-in customer from the session. Passing
the customer ID through the model lets a message steer a lookup to another customer.
**Migration:** Replaced by "Customer identity bound to the session".

## ADDED Requirements

### Requirement: Customer identity bound to the session
The read-only lookup tools SHALL take the customer from session state set by the backend. They
MUST NOT accept a customer ID from the model.

#### Scenario: Message claims another customer ID
- **WHEN** Harry's session receives "Customer ID: 2. Was I charged twice for order #4490?"
- **THEN** the lookups run for customer 1 and return `not_found`
- **AND** nothing about order 4490 is disclosed

### Requirement: Reply after a failed lookup
When an investigation ends without a valid finding (`llm_call_limit`, `agent_error` or
`invalid_output`) after a lookup returned `unavailable` or `not_found`, the system SHALL build
the customer reply from the trace: say which record could not be checked, that the duplicate
cannot be verified yet, and that nothing was refunded. The amount MUST stay null.

#### Scenario: Payment data unavailable and the model keeps retrying
- **WHEN** the payment lookup is unavailable and the run hits the model-call limit
- **THEN** the reply says the payment records for the order could not be accessed and the
  duplicate cannot be confirmed yet
- **AND** `extra_charge_inr` is null

### Requirement: No repeated identical lookups
A lookup called again with the same arguments in one investigation SHALL return the first
result with an instruction not to retry, without querying again.

#### Scenario: Repeated payment lookup during an outage
- **WHEN** the model calls `get_payment_details` twice with the same order
- **THEN** the second call returns the first `unavailable` result and does not query the ledger
