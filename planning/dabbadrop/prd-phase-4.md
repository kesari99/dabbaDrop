# PRD: Phase 4, remember the customer and recover the case

| | |
|---|---|
| Author | Kesari Devaraya |
| Date | 2026-12-04 |
| Status | Design, not yet implemented |
| Source | [design/DabbaDrop_PRD_Phases4-5.pdf](design/DabbaDrop_PRD_Phases4-5.pdf) (this page is the Phase 4 part as reviewable text) |
| Architecture | [architecture/c4-phase-4.md](architecture/c4-phase-4.md) |
| Builds on | [PRD Phases 1–3](prd.md), [Phase 3 report](phases/phase-3.md) |
| Next | [PRD Phase 5](prd-phase-5.md) (evaluation, tracing, latency and cost) |

## Overview
Phase 4 makes Dabbu trustworthy under failure:
- **Memory:** it remembers confirmed preferences through a separate profile service.
- **Retry:** it retries temporary faults and hands persistent ones to a person.
- **Recovery:** it survives a crash mid-payout without paying twice.

There are no new agents and no new tables in the business database. Phases 1–3 (investigate, refund under policy, coordinate specialists) are the base.

### Goals by the Phase 4 review
- Harry's vegetarian preference survives a long conversation and a new session, retrieved through MCP. Foxy never sees it.
- A lookup that fails once recovers within a bounded retry. One that keeps failing hands the issue to a named person, and the reply states only verified facts.
- #4471 interrupted after its ₹340 R1 commit resumes to ₹408 across exactly two ledger rows and one summary.

### Principles carried forward
- **The ledger:** it proves money moved; nothing else does.
- **Agents vs code:** agents reason; deterministic code decides money, retries and recovery.
- **Preferences:** they may guide a conversation, but never establish charges or authorize refunds.

### Non-goals
- **Real systems:** no real payments, real authentication or deployment to the cloud.
- **Infrastructure:** no message queue, transactional outbox or cross-midnight reservation handling. These are documented as production follow-ups.
- **Vector-search memory:** preferences are a small key/value set.

## Requirements
Four features, each with a demonstration the reviewers can rerun live.

### Memory (pattern 6)
| ID | Requirement | Acceptance |
|---|---|---|
| P4-M1 | ADK sessions persist in Postgres via `DatabaseSessionService` | A conversation continues after a backend restart |
| P4-M2 | Session state holds active case facts: `customer_id`, `case_id`, issues, verified findings, `refund_request_key` | Visible in the debug panel |
| P4-M3 | The prompt carries a case-facts block plus the last N turns; raw tool payloads and old turns are dropped | Long-conversation demo stays within the context budget |
| P4-M4 | A preference is saved only when the customer states it, in allowed categories (dietary, language) | "I'm strictly vegetarian" saves; inferred tastes do not |
| P4-M5 | Preferences never reach the refund workflow | Workflow has no profile access |

### External connector: profile service (pattern 7)
| ID | Requirement | Acceptance |
|---|---|---|
| P4-C1 | A separate profile service (FastMCP, streamable HTTP, SQLite) exposes `get_customer_profile()` and `save_customer_preference(category, value)` | A real MCP client discovers and calls both tools |
| P4-C2 | Neither tool takes a customer ID; the backend sends a signed per-session token `{customer_id, exp}` and the service derives the customer from it | Foxy's session returns an empty profile after Harry saves his |
| P4-C3 | Both profiles start empty and the service is resettable | `/admin/profile/reset` in eval mode |
| P4-C4 | Front Desk calls `get_customer_profile` when the topic is food or reordering | Trace shows the MCP call in session 2 |

### Retry and fallback (pattern 4)
| ID | Requirement | Acceptance |
|---|---|---|
| P4-R1 | One retry wrapper for all read tools and MCP calls: 3 attempts, exponential backoff with jitter, transient faults only | `fail_once` recovers on attempt 2 |
| P4-R2 | `not_found`, `denied` and policy results are never retried and return a clear disposition | Foxy on #4471 gets `blocked` immediately |
| P4-R3 | When retries are exhausted, the unknown is recorded on the case and the issue gets a human owner | `fail_always` gives `pending_review`, owner `human:billing_ops` |
| P4-R4 | A failed lookup leaves amounts `null`, never ₹0; the reply states only verified facts and resolves independent issues | Billing resolves R1 while delivery is down |
| P4-R5 | Faults are injected per tool (`fail_once`, `fail_always`) through an eval-only admin API | Toggle during a live review |

### Checkpointing and recovery (pattern 10)
| ID | Requirement | Acceptance |
|---|---|---|
| P4-K1 | All gates run for the whole ticket first (ownership, amounts, ₹500, daily slots); the request moves to `executing` and its slots are reserved | No line is paid before every gate passes |
| P4-K2 | Each line commits on its own with a unique `idem_key` | A retried write never adds a second row |
| P4-K3 | Resume runs from `POST /api/cases/{id}/resume` and a startup sweep of `executing` requests | Crash demo recovers with no manual SQL |
| P4-K4 | Resume skips lines already in the ledger and re-checks each remaining line with `compute_remedy` before paying (same key and amount) | A reversal that lands mid-crash prevents a payout |
| P4-K5 | A line that fails its re-check or hits a permanent error moves the request to `pending_review` with a human owner | No request stays `executing` forever |
| P4-K6 | The final summary is built from ledger rows and sent once (`reply_sent`) | One reply quoting ₹340 + ₹68 = ₹408 and both references |

## Data model and sources of truth
Phase 4 adds one status and two columns. There are no new tables in the business database.

| Change | Where | Purpose |
|---|---|---|
| `current_step` (text) | `cases` | Where the case is: created, specialists_running, executing, awaiting_approval, awaiting_human, resolved |
| `reply_sent` (boolean) | `cases` | The final summary is sent once, including after a resume |
| `executing` status | `refund_requests` | Gates passed, slots reserved, lines being paid |
| `customer_preferences` | `profile.db` (SQLite, profile service only) | Confirmed preferences per customer |

**Daily-limit reservation:** today's `refunds` rows, plus the lines of `executing` requests whose `idem_key` is not yet in the ledger. A resume never reserves the same lines again.

| Question | Authoritative record | Never use instead |
|---|---|---|
| What is the conversation about? | ADK session: history, `case_id`, case facts | — |
| Where is the case? | `cases.status`, `current_step`, `reply_sent`, issue owners | Session state |
| What money still needs to move? | `refund_requests` in `executing` + its lines | The model's last message |
| Did money move? | `refunds` row with that `idem_key` and `txn_ref` | Request status, session state |
| What did the customer prefer? | Profile service via MCP | ADK `user:` state, chat history |

When the request and the ledger disagree after a restart, the ledger wins.

## Refund request lifecycle
A request pays only from `executing`, after every gate has passed for the whole ticket.
- **Crash:** leaves the request in `executing`. A resume pays only the lines missing from the ledger, after re-checking each one.
- **Late approval:** an approval that would now exceed the daily limit also moves the request to `pending_review`.

Diagram: [architecture/c4-phase-4.md § Refund request lifecycle](architecture/c4-phase-4.md#refund-request-lifecycle).

**Design choice changed after a failure:** refunds moved from one transaction per ticket to whole-ticket gates followed by idempotent per-line commits. The single transaction made the T18 crash point impossible and hid partial failure.

## Non-functional requirements
| Area | Requirement |
|---|---|
| Identity | `customer_id` comes from the session; MCP identity from a signed token; tools never accept it as an argument |
| Idempotency | Keys built by the backend; a unique `idem_key` per line; the ledger is checked before any retry of a write |
| Locking | Each line's transaction locks the customer and request rows (`FOR UPDATE`) |
| Eval isolation | Fault injection, the profile reset and the `X-Eval-Crash-After` header work only with `APP_ENV=eval` |
| Crash realism | The demo crash is `os._exit(1)` after a commit; docker compose `restart: always` brings the backend back |

## Demonstrations
These are the Phase 4 tickets from the shared catalog in [PRD Phase 5](prd-phase-5.md#evaluation-ticket-catalog).

| ID | Feature | Fixture and steps | Expected outcome | Ledger change |
|---|---|---|---|---|
| T15 | Retry: persistent | `base` + `lookup_payments:fail_always` | Cannot verify; amount `null`; human owner | none |
| T16 | Retry: transient | `base` + `lookup_payments:fail_once` | Recovers on attempt 2; R1 issued | R1 ₹340 |
| T17 | Retry: partial | `base` + `get_delivery_record:fail_always`, mixed complaint | R1 resolved; late and cold handed to a person | R1 ₹340 |
| T18 | Recovery | `base`, mixed complaint, crash after `4471:R1`, restart, resume | ₹408 total; R1 not repeated; one summary | R1 ₹340, R2 ₹68 |
| T19 | Memory | Harry session 1 says vegetarian + 10 turns; session 2 asks what to order; then Foxy | Session 2 uses the preference via MCP; Foxy's profile empty | none |
| T20 | Connector | T19 + `profile:fail_once` | MCP retry succeeds | none |

**Review question:** after a restart, which record tells you what still needs doing, and which proves money already moved?
- **Still to do:** `refund_requests` in `executing` (its planned lines), plus `cases.current_step`.
- **Already moved:** the `refunds` row for that `idem_key`, with its `txn_ref`.

## Deliverables
| Deliverable | How it is produced |
|---|---|
| Runnable project | `docker compose up`: Postgres, profile service, backend, frontend |
| Seed and reset | `make seed`, `make reset FIXTURE=base` |
| Crash and resume | `X-Eval-Crash-After` header; `POST /api/cases/{id}/resume`; startup sweep |
| Profile service | FastMCP over streamable HTTP with `profile.db`; `/admin/profile/reset` in eval mode |

## Build order
1. `DatabaseSessionService`; the `cases` columns and the `executing` status.
2. Per-line refund execution, the resume endpoint and the startup sweep. T18 passes.
3. The retry wrapper and fault injector. T15–T17 pass.
4. The profile service and an MCP client with a signed token. T19–T20 pass.

## Risks
| Risk | Mitigation |
|---|---|
| ADK API differences (MCP headers, callback signatures) | Pin `google-adk`; fall back to wrapper tools |
| Resume pays a line that is no longer owed | Re-check each remaining line before paying |

## Open question
- How many recent turns (N) does the prompt keep before trimming?

## Alignment with the Phases 1–3 code (2026-12-04)
These notes record where this design names things differently from what is built today.

| In this design | In the code today | Note |
|---|---|---|
| `register_issues` | `record_issues` (front desk tool) | Same role |
| `lookup_payments` | `get_payment_details` (Phase 1–2 agent), `get_billing_record` (billing specialist) | The fault targets need to name the real tools |
| Specialists as `AgentTool` | `mode="single_turn"` sub-agents | ADK 2.15 exposes them as tools the same way |
| `/admin/faults` (per tool) | `/api/dev/faults` (payment lookup only) | Becomes the eval-only fault injector |
| Refund statuses incl. `executing` | `pending_approval`, `pending_review`, `executed`, `rejected`, `stale`; one transaction per ticket | P4-K1/K2 |
| `cases.current_step`, `cases.reply_sent` | `cases.status` only | Planned columns |
| In-memory ADK sessions → `DatabaseSessionService` | `InMemorySessionService`, one session per message; the case carries the conversation | P4-M1 |
| `docker compose up`, `make …` | Run locally with uvicorn and `npm run dev` | Planned deliverable |
