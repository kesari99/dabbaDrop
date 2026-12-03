# Technical design: DabbaDrop support agent

| | |
|---|---|
| Covers | Phases 1–2 as built on 2026-12-03; later phases marked *planned* |
| Related | [PRD](prd.md) · [C4 diagrams](architecture/c4.md) · [Prompts](prompts/README.md) · OpenSpec: [`openspec/`](../../openspec/project.md) |

## 1. Overview
One FastAPI server hosts the API, the Billing Agent (Google ADK on Gemini) and the refund
workflow. PostgreSQL holds the orders, payments and the refund ledger. A React app is the chat
and the reviewer's Refund desk.

Request path for a chat message:

`POST /api/chat` → `chat_routes` → `chat_controller` → `investigation_service` → ADK `Runner`
→ Billing Agent → tools → services → PostgreSQL

Server layers (each only calls the one below):

| Layer | Folder | Holds |
|---|---|---|
| Routes | `server/app/routes/` | Paths, request validation, response models |
| Controllers | `server/app/controllers/` | HTTP input → service calls; 404/409 errors |
| Services | `server/app/services/` | Business rules and SQL; no FastAPI imports |
| Agent | `server/app/agent/` | Agent definition, prompt, tools |
| Schemas | `server/app/schemas/schemas.py` | Every Pydantic model |
| Models | `server/app/models/` | SQLAlchemy tables |

## 2. Agents and their responsibilities
| Agent | Status | Responsibility | Tools | Authority |
|---|---|---|---|---|
| **Billing Agent** (`dabbadrop_billing_agent`) | Built (Phases 1–2) | Find the order and its payments, decide whether there is a duplicate, return a typed finding, request a refund when asked | `get_order_details`, `get_payment_details`, `submit_refund_request` | Read orders/payments of the session's customer; *request* a refund. It cannot set amounts or write the ledger. |
| Front desk | Planned (Phase 3) | Split a message into issues, route to specialists, send one reply, open a human handoff | Delegation only; no refund writer | — |
| Order and delivery specialist | Planned (Phase 3) | Read the delivery record, record the food-quality report, recommend R2 | Order/delivery read, report recorder | — |
| Billing specialist | Planned (Phase 3) | Today's Billing Agent, receiving R2 recommendations and submitting one combined ticket | As today | — |

The model runs with temperature 0 and at most `AGENT_MAX_LLM_CALLS` (default 8) model calls per
message. Its final answer must match `BillingFinding`.

## 3. Tools
| Tool | Inputs (from the model) | Inputs (from the backend) | Returns | Writes |
|---|---|---|---|---|
| `get_order_details` | `customer_id`, `order_id` | — | `success` (total, promised/delivered times, note) / `not_found` / `unavailable` | No |
| `get_payment_details` | `customer_id`, `order_id` | outage switch | `success` (payments list, may be empty) / `not_found` / `unavailable` | No |
| `submit_refund_request` | `order_id`, `rules`, `customer_reported_cold` | `customer_id`, `refund_request_key` from session state | workflow result: `status`, `customer_reply`, `refunds[]` with `txn_ref`, `request_id`, `amount_inr` | Only through the workflow |

Ownership: both lookups filter on order **and** customer, so another customer's order and a
missing order give the same `not_found`.

**Known gap:** the read tools still take `customer_id` from the model, which reads it from the
`Customer ID:` line the backend adds. The refund tool already takes it from session state.
Moving the read tools to session state is proposed in
`openspec/changes/harden-refund-intent-and-session-binding`.

## 4. Handoffs
There are no agent-to-agent handoffs yet (Phase 3). Two handoffs exist today:

1. **Agent → refund workflow (code).** The agent can only name the order, the rules and the
   cold-food flag. `refund_service.process_refund_request` takes over and decides everything
   else.
2. **Workflow → human reviewer.** The workflow records a `refund_requests` row and writes no
   refund entries when:
   - **`pending_approval`:** the ticket total is above ₹500. A person approves or rejects it with
     `POST /api/refund-requests/{id}/decision` (Refund desk in the UI).
   - **`pending_review`:** the daily limit would be exceeded. It's listed, but there's no action
     endpoint yet.
   - **`needs_human`:** the remedy isn't R1 or R2. A ₹0 request is logged.

   What the handoff carries is the request row: customer, order, proposed lines (rule, amount,
   payment, idempotency key, basis), total, status and, after a decision, `decided_by`.

## 5. Where refund rules are enforced
All in `server/app/services/refund_service.py`. The order of checks is fixed:

| Step | Check | Result if it fails |
|---|---|---|
| 0 | Payment records readable (outage switch off) | `unavailable`, nothing written |
| 1 | Customer row locked (`SELECT … FOR UPDATE`); order belongs to the customer | `blocked`, same reply for missing and foreign orders |
| — | Same request key seen before | stored outcome returned |
| — | Rules other than R1/R2 | `needs_human`, ₹0 request logged |
| 2 | `compute_remedy`: R1 extra charge less reversed/refunded; R2 = 20% once, strictly > 30 min late or cold reported; cap at the amount still refundable; idempotency keys detect replays | `already_issued` (original txn) or `no_eligible_refund` |
| — | Same lines already pending | that pending request returned |
| 3 | Ticket total ≤ ₹500 (`AUTO_LIMIT_INR`) | `pending_approval`, nothing written |
| 4 | Entries today + new lines ≤ 3 (`DAILY_ENTRY_LIMIT`, India time) | `pending_review`, nothing written |
| 5 | Write all lines in one transaction, each with a new `TXN-…` reference | `issued` |

On approval, `decide_refund_request` recomputes the remedy. If the result differs from the
proposal, the request becomes `stale`. The daily limit still applies. Only `pending_approval` can
be decided; anything else returns 409.

**Guardrails outside the workflow** (in `investigation_service`):
- **Reply source:** the customer reply after a refund attempt is taken from the workflow results
  (`state["refund_results"]`), not from the model.
- **False claims:** if no refund was made but the model's reply claims one
  (`claims_money_moved`), the reply is replaced.
- **Override attempts:** messages matching `is_policy_override_attempt` are flagged, and a
  system note is added for the model. This screening doesn't protect anything by itself; the
  workflow does.
- **Finding check:** `_verify` recomputes the extra charge from the tool results and rejects
  invented evidence.

## 6. Data
| Table | Purpose | Key constraints |
|---|---|---|
| `customers` | Harry (1), Foxy (2) | — |
| `orders` | Total, promised/delivered times, untrusted note | `total_inr >= 0` |
| `payments` | Append-only charges and reversals | kind in (charge, reversal); amount > 0; reversal must reference a charge |
| `refund_requests` | One decision per ticket: proposed lines (JSONB), total, status, `decided_by` | `request_key` unique |
| `refunds` | The ledger; a row exists only if money moved | `idem_key` unique, `txn_reference` unique |

Migrations: `3c0fc4389521` (customers, orders, payments), `cd1baae3174b` (refund tables).

## 7. How a case resumes after a failure
| Failure | What happens today | Gap / plan |
|---|---|---|
| Model or API error | Stops with `agent_error`, a safe fallback reply and the cause in `error`. Nothing is written. | — |
| Step budget exhausted | Stops with `llm_call_limit`. The amount stays null. | The reply is generic; a trace-based reply is proposed. |
| Lookup unavailable | Tool returns `unavailable`; the finding should be inconclusive. | The model sometimes retries until the limit (proposed fix). Bounded retries with fallback to a person are Phase 4. |
| Crash after a refund is written | The ledger and request rows are committed in one transaction. Asking again returns `already_issued` with the original reference, via idempotency keys. | No case checkpoint: a multi-line case can't resume at a step yet (Phase 4). |
| Server restart | Ledger and refund requests survive in PostgreSQL. Pending approvals can still be decided. | Chat sessions are in-memory, one per message, so a conversation can't resume (Phase 4). The outage switch resets to off. |

Review answer: after a restart, the `refund_requests` row (status `pending_approval` /
`pending_review`) tells you what still needs doing. The `refunds` row with its `txn_reference`
proves money moved.

## 8. Configuration
`server/.env` (template: `server/.env.example`):
- **`DATABASE_URL`:** the PostgreSQL connection string.
- **`GOOGLE_GENAI_USE_ENTERPRISE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`:** Vertex AI
  through Application Default Credentials (`gcloud auth application-default login`).
- **`GEMINI_MODEL`:** default `gemini-3.1-flash-lite`.
- **`AGENT_MAX_LLM_CALLS`:** default 8.
- **`LOG_LEVEL`:** default INFO.

## 9. API
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/chat` | One message to the Billing Agent; returns reply, finding, trace, stopping reason, refunds, override flag |
| GET | `/api/customers`, `/api/customers/{id}`, `/api/customers/{id}/orders` | Read customers |
| GET | `/api/orders/{id}`, `/api/orders/{id}/payments` | Read an order and its ledger records |
| GET | `/api/payments/{id}` | Read a payment |
| GET | `/api/refunds` | Refund ledger |
| GET | `/api/refund-requests`, `/api/refund-requests/pending` | Refund requests |
| POST | `/api/refund-requests/{id}/decision` | Approve or reject (404 / 409 when not allowed) |
| GET | `/api/health` | Database check (503 if down) |
| POST | `/api/dev/reset`, GET/POST `/api/dev/faults` | **Demo only:** reset data (`seeded`, `single_charge`, `daily_limit`), payment-outage switch |

## 10. Security notes
- **Sign-in:** there is none, by decision for the demo. Customer and reviewer IDs are not
  authenticated.
- **Demo endpoints:** `/api/dev/*` have no protection and must be removed before anything is
  public.
- **Secrets:** they live only in `server/.env` (git-ignored). Google credentials stay in the
  user's gcloud folder, outside the repository.
