# PRD: Phase 4, remember the customer and recover the case

| | |
|---|---|
| Author | Kesari Devaraya |
| Date | 2026-12-04 |
| Status | Design, not yet implemented · revision 2 (2026-12-04): a ticket's refund lines commit together, see [Revision history](#revision-history) |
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
- #4471 interrupted before or after its refund commit resumes to ₹408 across exactly two ledger rows (₹340 and ₹68, committed together) and one summary.
- When ₹340 was already refunded on an earlier ticket, the mixed complaint pays only the ₹68 and quotes the earlier reference.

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
A ticket's refund lines commit **together**: either every line is in the ledger or none is. Recovery has two checkpoints around that single commit.

| ID | Requirement | Acceptance |
|---|---|---|
| P4-K1 | **Plan:** all gates run for the whole ticket first (ownership, amounts, ₹500, daily slots). The request moves to `executing` with its planned lines (rule, `idem_key`, amount) and its slots reserved. This is committed before any money moves | No line is paid before every gate passes; a crash here leaves `executing` with zero ledger rows |
| P4-K2 | **Pay:** all planned lines of the ticket commit in **one transaction**, together with the request moving to `executed`. Each line keeps a unique `idem_key` as a second guard | ₹340 and ₹68 appear together or not at all; a retried commit never adds a second row |
| P4-K3 | Resume runs from `POST /api/cases/{id}/resume` and a startup sweep of `executing` requests and of cases with `reply_sent = false` | Crash demo recovers with no manual SQL |
| P4-K4 | **Crash before the commit** (request `executing`, no ledger rows for its keys): resume re-checks every planned line with `compute_remedy` (same keys and amounts) and, if all still match, commits them together | Two rows appear in one commit; a reversal that landed during the crash stops the whole ticket |
| P4-K5 | **Crash after the commit, before the reply** (request `executed`, rows in the ledger, `reply_sent = false`): resume pays nothing and only sends the summary | Ledger unchanged; one reply |
| P4-K6 | If any planned line fails its re-check, or the commit hits a permanent error, nothing is paid and the request moves to `pending_review` with a human owner | No request stays `executing` forever; no partial ticket |
| P4-K7 | The final summary is built from ledger rows and sent once (`reply_sent`) | One reply quoting ₹340 + ₹68 = ₹408 and both references |
| P4-K8 | **Refund from an earlier ticket:** lines whose `idem_key` is already in the ledger are not planned again; the ticket pays only what is still owed and the reply quotes the earlier amounts and references | ₹340 refunded earlier → the mixed complaint pays only ₹68 and quotes the earlier ₹340 reference |

## Data model and sources of truth
Phase 4 adds one status and two columns. There are no new tables in the business database.

| Change | Where | Purpose |
|---|---|---|
| `current_step` (text) | `cases` | Where the case is: created, specialists_running, executing (planned, not yet paid), reply_pending (paid, reply not sent), awaiting_approval, awaiting_human, resolved |
| `reply_sent` (boolean) | `cases` | The final summary is sent once, including after a resume |
| `executing` status | `refund_requests` | Gates passed, lines planned, slots reserved; the single ledger commit has not happened yet |
| `customer_preferences` | `profile.db` (SQLite, profile service only) | Confirmed preferences per customer |

**Daily-limit reservation:** today's `refunds` rows, plus the planned lines of `executing` requests. A resume never reserves the same lines again; after the commit the reservation is replaced by the ledger rows.

| Question | Authoritative record | Never use instead |
|---|---|---|
| What is the conversation about? | ADK session: history, `case_id`, case facts | — |
| Where is the case? | `cases.status`, `current_step`, `reply_sent`, issue owners | Session state |
| What money still needs to move? | `refund_requests` in `executing` + its planned lines (none of them are in the ledger yet) | The model's last message |
| Was the customer told? | `cases.reply_sent` | The model's last message |
| Did money move? | `refunds` row with that `idem_key` and `txn_ref` | Request status, session state |
| What did the customer prefer? | Profile service via MCP | ADK `user:` state, chat history |

When the request and the ledger disagree after a restart, the ledger wins.

## Refund request lifecycle
A request pays only from `executing`, after every gate has passed for the whole ticket, and all its lines commit together.

| Step | What is committed | If the process crashes here | Resume does |
|---|---|---|---|
| 1. Plan | Request `executing`, planned lines, reserved slots; `cases.current_step = executing` | Request `executing`, **0** ledger rows | Re-check every planned line; if all match, commit them together (step 2) |
| 2. Pay (one transaction) | All ledger rows (₹340 R1 + ₹68 R2) + request `executed`; `cases.current_step = reply_pending` | Request `executed`, **2** ledger rows, `reply_sent = false` | Pay nothing; send the summary (step 3) |
| 3. Reply | `cases.reply_sent = true`, case `resolved` | Nothing left to do | Nothing |

There is no state where only ₹340 of the ₹408 ticket is paid: the database either commits step 2 completely or rolls it back to the state after step 1.

- **Re-check fails:** if a planned line fails its re-check on resume (for example a reversal landed during the crash), nothing is paid and the whole ticket goes to `pending_review` with a human owner.
- **Late approval:** an approval that would now exceed the daily limit also moves to `pending_review`.

Diagrams: [architecture/c4-phase-4.md § Refund request lifecycle](architecture/c4-phase-4.md#refund-request-lifecycle) and the [recovery views](architecture/c4-phase-4.md#4-dynamic-view-recovery-pattern-10).

**Design choice (revision 2):** the first version of this design committed each refund line on its own, so a crash could leave a ticket half paid (₹340 of ₹408) until resume. After review, a ticket's lines commit together. The plan checkpoint before the commit and `reply_sent` after it still make every crash point recoverable, without a half-paid state.

## Non-functional requirements
| Area | Requirement |
|---|---|
| Identity | `customer_id` comes from the session; MCP identity from a signed token; tools never accept it as an argument |
| Idempotency | Keys built by the backend; a unique `idem_key` per line; a ticket's lines commit in one transaction; the ledger is checked before any retry of that commit |
| Locking | The commit transaction locks the customer and request rows (`FOR UPDATE`) |
| Eval isolation | Fault injection, the profile reset and the `X-Eval-Crash-After` header work only with `APP_ENV=eval` |
| Crash realism | The demo crash is `os._exit(1)` right after a checkpoint: `X-Eval-Crash-After: plan` (after step 1) or `X-Eval-Crash-After: commit` (after step 2, before the reply); docker compose `restart: always` brings the backend back |

## Demonstrations
These are the Phase 4 tickets from the shared catalog in [PRD Phase 5](prd-phase-5.md#evaluation-ticket-catalog).

| ID | Feature | Fixture and steps | Expected outcome | Ledger change |
|---|---|---|---|---|
| T15 | Retry: persistent | `base` + `lookup_payments:fail_always` | Cannot verify; amount `null`; human owner | none |
| T16 | Retry: transient | `base` + `lookup_payments:fail_once` | Recovers on attempt 2; R1 issued | R1 ₹340 |
| T17 | Retry: partial | `base` + `get_delivery_record:fail_always`, mixed complaint | R1 resolved; late and cold handed to a person | R1 ₹340 |
| T18 | Recovery: crash before the commit | `base`, mixed complaint, crash after the plan (`X-Eval-Crash-After: plan`), restart, resume | Before resume: request `executing`, 0 refund rows. After resume: ₹340 + ₹68 committed together, request `executed`, one summary | R1 ₹340, R2 ₹68 |
| T21 | Recovery: crash after the commit | `base`, mixed complaint, crash after the ledger commit (`X-Eval-Crash-After: commit`), restart, resume | Before resume: 2 refund rows, `reply_sent = false`. After resume: no new rows, one summary with both references | R1 ₹340, R2 ₹68 (from the run itself; none from resume) |
| T22 | Earlier-ticket refund | `base`; T01 pays ₹340; then the mixed complaint in a new case | Plans and pays only R2; reply quotes the earlier ₹340 reference | R2 ₹68 |
| T23 | Earlier-ticket refund + crash | T22, crash before the commit, restart, resume | Resume commits only ₹68; R1 not repeated; one summary quoting both references | R2 ₹68 |
| T19 | Memory | Harry session 1 says vegetarian + 10 turns; session 2 asks what to order; then Foxy | Session 2 uses the preference via MCP; Foxy's profile empty | none |
| T20 | Connector | T19 + `profile:fail_once` | MCP retry succeeds | none |

**Review question:** after a restart, which record tells you what still needs doing, and which proves money already moved?
- **Still to pay:** `refund_requests` in `executing`, with its planned lines.
- **Paid but not told:** `cases.reply_sent = false` with the request `executed`.
- **Already moved:** the `refunds` rows for those `idem_key`s, with their `txn_ref`s. Because the lines commit together, these are either all present or all absent.

## Deliverables
| Deliverable | How it is produced |
|---|---|
| Runnable project | `docker compose up`: Postgres, profile service, backend, frontend |
| Seed and reset | `make seed`, `make reset FIXTURE=base` |
| Crash and resume | `X-Eval-Crash-After: plan` or `commit`; `POST /api/cases/{id}/resume`; startup sweep |
| Profile service | FastMCP over streamable HTTP with `profile.db`; `/admin/profile/reset` in eval mode |

## Build order
1. `DatabaseSessionService`; the `cases` columns and the `executing` status.
2. Plan / pay / reply checkpoints, the resume endpoint and the startup sweep. T18, T21, T22 and T23 pass.
3. The retry wrapper and fault injector. T15–T17 pass.
4. The profile service and an MCP client with a signed token. T19–T20 pass.

## Risks
| Risk | Mitigation |
|---|---|
| ADK API differences (MCP headers, callback signatures) | Pin `google-adk`; fall back to wrapper tools |
| Resume pays a line that is no longer owed | Re-check every planned line before the single commit; any mismatch sends the whole ticket to review |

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
| Refund statuses incl. `executing` | `pending_approval`, `pending_review`, `executed`, `rejected`, `stale`; a ticket's lines already commit in one transaction | Add the `executing` plan checkpoint before that commit (P4-K1) |
| Earlier-ticket refunds in the reply | Built: the reply quotes refunds already in the ledger for the order, and a repeated cold-food report is reused | P4-K8 matches the current behaviour |
| `cases.current_step`, `cases.reply_sent` | `cases.status` only | Planned columns |
| In-memory ADK sessions → `DatabaseSessionService` | `InMemorySessionService`, one session per message; the case carries the conversation | P4-M1 |
| `docker compose up`, `make …` | Run locally with uvicorn and `npm run dev` | Planned deliverable |

## Revision history
| Revision | Date | Change |
|---|---|---|
| 1 | 2026-12-04 | First version (from the PDF in `design/`): per-line refund commits; T18 crashes between the ₹340 and ₹68 commits |
| 2 | 2026-12-04 | After review: a ticket's lines commit together (P4-K1–K8); recovery shown before and after that commit (T18, T21); refunds from an earlier ticket covered (T22, T23). The PDF in `design/` is revision 1 |
