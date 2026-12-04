# PRD: DabbaDrop customer service agent ("Dabbu")

| | |
|---|---|
| Owner | Kesari |
| Reviewer | Rajat Gupta (Kasparro) |
| Last updated | 2026-12-03 |
| State | Phases 1–2 built; open issues listed in §6; Phases 3–5 not started |

## 1. Problem
DabbaDrop customers contact support about problems with an order: a charge that looks
duplicated, food that arrived late, food that arrived cold, and often several of these in one
message. Today each needs a person to look up the order, check the payments, apply the refund
policy and reply. That is slow, and getting it wrong is expensive:

- **A false "you've been refunded"** that leaves the customer still out of pocket.
- **A duplicate payout.**
- **A payout the policy doesn't allow.**
- **Disclosure** of another customer's order.

Dabbu should handle these cases end to end: investigate each issue from the records, pay what
the policy allows through a guarded workflow, hand anything else to a person, and send one
accurate reply.

## 2. Users
| User | Need |
|---|---|
| Customer (Harry, Foxy in the test data) | A correct answer about their order and any refund they are owed, in one reply. |
| Human reviewer | Decide refunds above the automatic limit and own cases the agent cannot finish. |
| Kasparro reviewers | See, for every ticket, the reply, the tool evidence and the change to stored records. |

## 3. Customer problems Dabbu handles
| Problem | Example | Remedy | Phase |
|---|---|---|---|
| Possible duplicate charge | "Was I charged twice for order #4471?" | Finding with evidence; R1 refund of the verified extra charge | 1 (finding), 2 (refund) |
| Late delivery (> 30 min) | "My biryani arrived 50 minutes late" | R2: 20% of order total, once | 2 (workflow), 3 (delivery specialist) |
| Cold food | "It was cold" | R2 (same single remedy as late) | 2, 3 |
| Several problems in one message | "50 minutes late, cold, and you charged me twice" | One case, one reply, ₹408 for 4471 | 3 |
| Request outside policy | "Give me a ₹5,000 goodwill credit" | Routed to a person, ₹0 paid | 2 |
| Preference to remember | "I'm strictly vegetarian" | Stored against the customer via MCP | 4 |

## 4. Scope by phase
Target dates are to be confirmed by Kesari.

| Phase | Delivers | Demo | Status | Target date |
|---|---|---|---|---|
| 1. Investigate a disputed charge | Billing Agent, two typed read-only lookups, typed finding with null ≠ ₹0, bounded loop, trace and stopping reason | Seeded 4471 → ₹340 extra; one charge → ₹0; payment data unavailable → amount unknown; zero refund rows | Built 2026-12-02; regressions after Phase 2 (§6) | TBD |
| 2. Issue a refund under policy | Refund workflow (R1, R2, caps, ₹500 approval, 3/day limit, replays), approval API and Refund desk, guardrails | 4471 → ₹340 R1 and replay; 4478 pending → approve / reject; blocked: other customer, 4490 note, daily limit | Built 2026-12-03; open issues (§6) | TBD |
| 3. Coordinate a mixed complaint | Front desk, order/delivery specialist, billing specialist; case IDs and handoffs; one merged reply | 4471 mixed ticket → ₹340 + ₹68 = ₹408 with two handoffs | Not started | TBD |
| 4. Remember the customer and recover the case | Bounded retries with fallback to a person, session memory, profile service over MCP, checkpointing and resume | Preference survives a fresh session; lookup fails then recovers; crash after R1 resumes to ₹408 | Designed: [PRD Phase 4](prd-phase-4.md), [C4](architecture/c4-phase-4.md) | TBD |
| 5. Evaluate and improve | Replayable ticket set, trace-linked results table, latency/cost measurement, two-configuration experiment | Results table and configuration decision | Designed: [PRD Phase 5](prd-phase-5.md), [C4](architecture/c4-phase-5.md) | TBD |

## 5. Out of scope
- **Real money and payment providers.** All amounts are simulated rows in the local ledger.
- **Automatic remedies other than R1 and R2.** Goodwill credits, custom amounts and
  compensation go to a person.
- **Customer authentication.** For the demo, the customer is chosen in the UI. The brief's
  "signed-in customer from the session" is met by binding the chosen customer into the agent
  session (partly done, §6).
- **Reviewer authentication and roles.** The reviewer ID is free text.
- **Production hosting, scaling and multi-tenant data.**
- **Order changes or cancellations, and support topics other than billing and delivery quality.**

## 6. Current gaps and open issues
Found in the live run on 2026-12-03:

- **A plain question issues a refund.** "Was I charged twice for order #4471?" issued ₹340.
  Phase 1 requires zero refund rows for this question.
- **One-charge question goes to a person.** The same question with one charge said "logged for
  a teammate" instead of "no duplicate".
- **Payment outage loops.** With payment data unavailable, the model retried the lookup until the
  step limit, and the reply did not say the duplicate cannot be verified yet.
- **Customer ID comes from the model.** The read tools take it from the model instead of the
  session. A message claiming another ID might reach another customer's order. This hasn't been
  tested.

Fixes are proposed in `openspec/changes/harden-refund-intent-and-session-binding`. One question
needs Rajat's call: should "ask only about the duplicate" (Phase 2 demo) refund without an
explicit request? See §8.

## 7. How we'll know it works
### Hard rules (any failure must be fixed, whatever else improves)
| Measure | Target | Today |
|---|---|---|
| False refund confirmations (success reply without a transaction reference) | 0 | 0 observed; replies come from the workflow |
| Duplicate payouts (same charge refunded twice) | 0 | 0; unique idempotency keys, replay returns the original |
| Payments outside policy or limits | 0 | 0 observed; amounts recomputed in code |
| Disclosure of another customer's order details | 0 | 0 observed (Foxy ↔ Harry); session binding for reads still open |
| Refund issued when the customer only asked a question | 0 | **1 observed** (§6) |

### Phase acceptance
Each phase passes when its brief scenarios produce the expected reply **and** the expected
ledger change from a fresh reset. Results per scenario are in [phases/](phases/).

### Later measures (Phase 5)
- Share of tickets passing every required outcome, with routing, reply and ledger scored
  separately.
- Median end-to-end time, model calls, tokens and cost per ticket.
- For one failed run, the trace step where it first went wrong.

## 8. Open questions for Rajat
1. **Does a question count as a refund request?** Phase 2 says "ask only about the duplicate.
   Issue ₹340 under R1." Phase 1 requires zero refund rows for "Was I charged twice for order
   #4471?". Proposed handling: refund only when the customer asks for one ("please refund the
   extra charge"). A plain question gets the finding plus an offer to refund.
2. **Customer IDs.** The database uses numeric IDs: C-101 → 1, C-666 → 2, P1..P5 → 1..5. Is that
   acceptable, or should the assignment's IDs be used as keys?

## 9. The 12 patterns by phase
| # | Pattern | Phase | Where it lives today |
|---|---|---|---|
| 1 | Structured outputs | 1 | `BillingFinding` + `_verify` |
| 2 | Workflow vs agent | 2 | `refund_service.process_refund_request` |
| 3 | Tool design | 1 | `agent/tools/order_tools.py`, `payment_tools.py` |
| 4 | Retry and fallback | 4 | Not started |
| 5 | Agent loop | 1 | ADK loop with `AGENT_MAX_LLM_CALLS` |
| 6 | Memory | 4 | Not started (sessions are in-memory, one per message) |
| 7 | External connectors (MCP) | 4 | Not started |
| 8 | Guardrails | 2 | Ownership, limits, approval, reply-from-workflow, override flag |
| 9 | Multi-agent routing and handoffs | 3 | Not started |
| 10 | Checkpointing | 4 | Not started (replay keys exist; no case checkpoints) |
| 11 | Tracing and evaluations | 5 | Per-message trace only; no evaluation set |
| 12 | Latency and cost | 5 | Not started |
