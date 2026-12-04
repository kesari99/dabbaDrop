# Delta for case-coordination

## ADDED Requirements

### Requirement: Front desk without refund authority
The front desk SHALL identify each problem in the customer's message, record it as an issue on
a case, hand it to the specialist that owns its type, and may ask for clarification or open a
human handoff. Its toolset MUST NOT include a refund writer.

#### Scenario: Mixed complaint
- **WHEN** Harry writes "Order 4471: my biryani arrived 50 minutes late, it was cold, and you
  charged me twice."
- **THEN** the case has a late_delivery, a cold_food and a duplicate_charge issue
- **AND** the trace shows a handoff to the delivery specialist, then to the billing specialist

#### Scenario: Billing-only ticket
- **WHEN** Harry writes "You charged me twice for order #4471."
- **THEN** the front desk hands the issue straight to billing, with no delivery handoff

### Requirement: Routing and order checked in code
An issue SHALL only be handed to the specialist that owns its type (duplicate_charge → billing;
late_delivery, cold_food → delivery; other → a person). Billing SHALL only receive work after
the delivery issues have a finding. The order MUST appear in the customer's message (or the
case) and belong to the session's customer.

#### Scenario: Wrong specialist
- **WHEN** the front desk hands a duplicate_charge issue to the delivery specialist
- **THEN** the handoff is rejected before the specialist runs

#### Scenario: Another customer's order
- **WHEN** Foxy names order 4471
- **THEN** the reply is "I couldn't find order #4471 on your account", and nothing about the
  order is disclosed or written

### Requirement: Handoff contents
Every handoff SHALL carry the case ID, the verified customer and order, the issues assigned,
evidence references, findings, action status and next owner, and SHALL be recorded in the case
history, as SHALL the specialist's return.

#### Scenario: Delivery handoff
- **WHEN** the delivery specialist returns
- **THEN** the case history has a handoff_returned event with its findings and evidence

### Requirement: Delivery evidence in code
Lateness SHALL be computed in code from the order record (strictly more than 30 minutes is
late). A cold-food report SHALL only be recorded when it quotes the customer's own message
and mentions cold food. An order note MUST NOT count.

#### Scenario: Time boundary
- **WHEN** delivery is exactly 30 minutes late / 31 minutes late
- **THEN** no R2 / R2 of ₹68 on a ₹340 order

### Requirement: One combined ticket built from findings
The billing specialist SHALL submit one ticket per case to the Phase 2 workflow, built in code
from the verified findings (R1 from billing, one R2 from delivery evidence). The model MUST NOT
choose rules or amounts. A repeat SHALL return the original transaction references.

#### Scenario: Worked example
- **WHEN** Harry's mixed complaint is processed on a fresh ledger
- **THEN** two refund entries are written, ₹340 (R1) and ₹68 (R2), linked to the case

### Requirement: Every issue ends with an outcome or a named owner
At the end of each message, every issue SHALL be resolved or owned by a person, unless the
front desk is waiting for the customer's answer.

#### Scenario: Agent stops early
- **WHEN** the front desk stops after delivery without calling billing
- **THEN** the unfinished issues are handed to the human reviewer and nothing is paid

### Requirement: One reply from the case record
The customer SHALL receive one reply written by the backend from the case record. A statement
that money moved MUST come from ledger rows linked to the case and include their transaction
references.

#### Scenario: Reply after both writes succeed
- **WHEN** both refunds are written for Harry's ticket
- **THEN** the reply is "Harry, I'm sorry your order arrived 50 minutes late and cold. I found a
  second ₹340 charge and refunded it. I also refunded ₹68 under our late-or-cold policy. The
  two refunds total ₹408." followed by the references

### Requirement: Human reviewer
The reviewer SHALL be able to approve or decline the exact proposal and take ownership of an
unresolved issue, authenticated by the reviewer token. A decision SHALL update the case in the
same transaction; a changed proposal requires a fresh decision.

#### Scenario: Approval after a pending 4478 ticket
- **WHEN** the reviewer approves the ₹780 request linked to a case
- **THEN** the case issue is resolved with the transaction reference
