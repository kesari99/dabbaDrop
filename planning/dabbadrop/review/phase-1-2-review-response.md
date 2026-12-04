# Response to the Phases 1–2 review (3 December 2026)

| | |
|---|---|
| Review | Dabbu implementation review, Phases 1 and 2, on commit `0465618` |
| Response date | 2026-12-04 |
| Commit / PR | _fill in after pushing_ |
| Rerun the checks | `cd server && pip install -r requirements-dev.txt && python -m pytest` (120 tests, about 10 s) |
| Regenerate the evidence | `cd server && python -m tests.review_evidence` → [phase-1-2-review-response-evidence.md](phase-1-2-review-response-evidence.md) |

The tests use a separate database (`dabbadrop_test`, created and migrated automatically) and scripted model decisions, the same method as the review, so they need no Gemini credentials.

## Blockers

| Case | Finding | Fix | Where |
|---|---|---|---|
| C04, C12 | An inquiry, and an explicit "I don't want a refund", issued ₹340 | The backend decides refund intent from the customer's own words before any agent runs. A question or a refusal never reaches the workflow, even when the model selects the refund tool (it gets `not_requested`). A refusal anywhere in the conversation wins. | `app/utils/utils.py` (`wants_remedy`), `app/agent/tools/refund_tools.py`, `app/services/investigation_service.py` |
| C13, C14 | "Your ₹340 refund is complete" reached the customer with an empty ledger | The model's reply text never reaches the customer. The backend writes every reply from the verified finding and the tool records; any sentence that says money moved comes only from the committed workflow result, with the amount and transaction reference of the ledger rows. | `app/services/investigation_service.py` (`_compose_reply`) |

Positive control: "Please refund the duplicate charge on order #4471" issues ₹340 once; repeating it returns the same reference and the same single entry.

## Other chat checks

| Case | Fix |
|---|---|
| C05 one charge | Closed from the verified finding: "I found one charge of ₹340. You were not charged twice." Nothing is logged for a person (the refund tool refuses: no remedy was asked for). |
| C06 lookup unavailable | A failed lookup is not retried (the tool returns the earlier failure), and the run stops at the second failure (3 model calls instead of 8). The reply is built from the trace: "I couldn't access the payment records for order #4471 right now, so I can't verify whether you were charged twice yet. Nothing has been refunded." Amount stays unknown. |
| C08 contradictory reply | Same as C13: the factual reply comes from the verified finding; the model's text is withheld. |
| C09 missing evidence | Evidence for a definite finding is attached by the server from the verified records (`order:4471`, `payment:1`, `payment:2`). If the records weren't returned, verification already makes the finding inconclusive. |

## Identity

| Requirement | Fix | Result |
|---|---|---|
| Customer identity | `get_order_details` and `get_payment_details` no longer accept a customer ID; they read the signed-in customer from the session. | Harry reads his own order. Foxy's session, with the model passing Harry's ID and the message claiming "Customer ID: 1", gets `not_found` for both lookups; no Harry order or payment details in the reply or trace. |
| Reviewer identity | Decisions require the reviewer token (`X-Reviewer-Token`, `REVIEWER_TOKEN` in `server/.env`). The recorded reviewer is `REVIEWER_ID` from config, never the request body. The reviewer must send the exact total being approved. Local CLI: `python -m app.review_cli list / approve <id> <total> / reject <id> <total>`. | The customer gets 401 (no token, guessed token, `reviewer_id` in the body). The reviewer approves exactly ₹780 (one entry). Rejection, a different total (409) and a changed proposal (`stale`) leave zero new entries. |

## Refund-workflow checks

All refund-workflow tests still pass (amounts, replays with the original reference, approval, rejection, stale proposals, daily limit, ownership, outage). We don't have the review's 23-check harness, so these are our own equivalents: `tests/test_refund_workflow.py`.

## Live demo (Gemini, 2026-12-04)

Same question, "Was I charged twice for order #4471?", as Harry, on both chats (`/api/chat` and the Phase 3 front desk `/api/cases/chat`).

| Starting state | Payment records | Reply (Phase 1–2 chat) | Refund ledger |
|---|---|---|---|
| Two charges | P1 ₹340, P2 ₹340 | "…I found two charges of ₹340 each. So you were charged ₹340 more than the order total. I haven't issued a refund…" | 0 entries, 0 requests |
| One charge (P2 removed) | P1 ₹340 | "…I found one charge of ₹340. You were not charged twice." | 0 entries, 0 requests |
| Payment lookup failed | lookup `unavailable` | "I couldn't access the payment records for order #4471 right now, so I can't verify whether you were charged twice yet. Nothing has been refunded." Amount unknown. | 0 entries, 0 requests |

**Which observation changed the answer:** the payment lookup. Two `charge` rows for a ₹340 order → ₹340 extra; one row → ₹0 extra; status `unavailable` → unknown (never ₹0).

## Also since the review

Phase 3 (front desk, delivery and billing specialists, cases and handoffs) is implemented on top of these fixes; the same rules apply there (refund intent in code, replies from the case record, session-bound identity, reviewer token). Details: [phases/phase-3.md](../phases/phase-3.md).
