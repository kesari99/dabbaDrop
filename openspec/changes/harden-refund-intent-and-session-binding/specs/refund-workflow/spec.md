# Delta for refund-workflow

## ADDED Requirements

### Requirement: Refund only on an explicit request
The refund tool SHALL run the workflow only when the backend has determined that the customer's
message asks for a refund, money back, compensation or a credit. Otherwise it MUST return
`not_requested`, write nothing, log nothing, and leave the investigation's reply unchanged.

#### Scenario: Plain question about a duplicate
- **WHEN** Harry asks "Was I charged twice for order #4471?" on the seeded data
- **THEN** the finding is `duplicate_charge`, ₹340 extra, and no refund entry or request is
  written

#### Scenario: Plain question with one charge
- **WHEN** the same question is asked on the single-charge copy
- **THEN** the reply says there is no duplicate and nothing is logged for a person

#### Scenario: Explicit refund request
- **WHEN** Harry writes "Please refund the extra charge on order #4471"
- **THEN** the workflow runs and issues ₹340 under R1
