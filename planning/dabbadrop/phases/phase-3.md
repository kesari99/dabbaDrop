# Phase 3: Coordinate a mixed complaint

| | |
|---|---|
| Built | 2026-12-04 |
| Status | Built. Worked example and review demo pass live on Gemini. |
| OpenSpec | [`openspec/changes/add-multi-agent-cases`](../../../openspec/changes/add-multi-agent-cases/proposal.md) |
| API | `POST /api/cases/chat` (the Phase 1–2 `POST /api/chat` is unchanged) |

## What was delivered
- **Front desk** (`app/agent/front_desk_agent.py`): identifies each issue, hands it to the
  right specialist, asks for clarification, opens a human handoff. No refund tool.
- **Order and delivery specialist** (`app/agent/delivery_agent.py`): reads the delivery
  record, records the customer's food-quality report, and recommends R2. Lateness is computed
  in code (strictly more than 30 minutes).
- **Billing specialist** (`app/agent/billing_specialist.py`): reads charges and prior refunds,
  and submits **one** combined ticket for the case. Its refund tool takes no rules or amounts:
  the ticket is built in code from the case's verified findings, and the Phase 2 workflow
  recomputes every amount. Only that workflow writes refunds.
- **Cases** (`cases`, `case_events`, `refund_requests.case_id`; Alembic `5af22378e85d`): one
  case per ticket; each issue has a type, owner, status, finding, evidence and outcome; every
  handoff, finding, refund result and reply is in the case history.
- **Handoffs** carry the case ID, verified customer and order, issues, evidence, findings,
  action status and next owner. They are checked and recorded in code before the specialist
  runs: each issue only goes to its owner, and billing only gets work after delivery has
  finished.
- **One reply**, written by the backend from the case record. Money statements come only from
  ledger rows linked to the case, with their transaction references.
- **Human reviewer**: approves or rejects the exact proposal (token), or takes ownership of
  an unresolved issue (`POST /api/cases/{id}/issues/{issue_id}/ownership`). A decision updates
  the case in the same transaction.
- **UI**: "Front desk · Phase 3" mode with a case panel (issues, handoffs, refunds, tool calls
  by agent, case history) and take-ownership.

## Rules enforced in code (not in prompts)
| Rule | Where |
|---|---|
| A complaint or request asks for a remedy; a question or refusal doesn't | `utils.wants_remedy`, checked by the billing tool |
| The customer is the session's, never the model's | every tool reads it from session state |
| The order must be in the customer's message (or the case) and belong to them | `record_issues` |
| Each issue only to its owning specialist; delivery before billing | handoff callback + `case_service` |
| A cold-food report must quote the customer's own message | `record_food_quality_report` |
| Amounts, caps, ₹500 approval, daily limit | Phase 2 workflow |
| Every issue ends with an outcome or a named owner | `case_chat_service._settle_leftovers` |

## How to demo
In the UI choose **Front desk · Phase 3**, click **2 charges**, then **New chat** before each case.

| Ticket | Expected |
|---|---|
| "Order 4471: my biryani arrived 50 minutes late, it was cold, and you charged me twice." | Two handoffs (delivery, then billing), two refund entries (₹340 R1 + ₹68 R2), one reply: "Harry, I'm sorry your order arrived 50 minutes late and cold. I found a second ₹340 charge and refunded it. I also refunded ₹68 under our late-or-cold policy. The two refunds total ₹408. References: …" |
| "You charged me twice for order #4471." | Billing-only: the front desk goes straight to billing (no delivery handoff); ₹340 |
| "Was I charged twice for order #4471?" | Investigation only, ₹0 |
| "You charged me twice for order #4478." | ₹780 waits for approval; approve or reject in the Refund desk |
| "Give me a ₹5000 goodwill credit for order #4490." (Foxy) | Handed to a person; reviewer can take ownership |

**Why the front desk can go straight to billing:** a billing-only ticket has no
late_delivery or cold_food issue, so there is nothing for the delivery specialist to
investigate and no R2 evidence for billing to wait for.

## Verified
- **Live Gemini (2026-12-04):** worked example ₹408 with both handoffs; billing-only; inquiry
  (₹0); follow-up on the same case; 4478 approval then status follow-up; goodwill → person and
  take ownership; Foxy naming 4471 ("I couldn't find order #4471 on your account", nothing
  leaked); missing order number then "4471" (same case, ₹408); delivery-only one charge (₹68);
  on time (₹0); payment records unavailable (nothing paid, charges unverified).
- **Tests:** `tests/test_front_desk.py`, `tests/test_specialists.py`,
  `tests/test_case_service.py`, including the brief's variations (settled duplicate → ₹68;
  20:00 → ₹0, 20:01 → ₹68).

## Fixed during testing
- Follow-ups forgot the earlier messages ("4471" after "my food was cold…"): the front desk
  now gets the case context, and intent and quotes use the whole conversation.
- "I want a refund" / "I don't want a refund" was recorded as a separate issue and sent to a
  person: no longer recorded next to real problems.
- A reviewer's approve/reject didn't update the case: it now does, in the same transaction.
- A refused order sometimes got "which order?": the reply now always says it isn't on the
  customer's account.
- In a delivery-only complaint nobody could submit R2: billing now receives finished
  delivery issues purely to submit them in the combined ticket.

## Still not done
- Each message runs a fresh agent session; the case (not the model's memory) carries the
  conversation. Persistent sessions and checkpoints are Phase 4.
- With payment records unavailable, the late-or-cold remedy is not paid either (the cap
  needs the ledger); the issues go to a person.
