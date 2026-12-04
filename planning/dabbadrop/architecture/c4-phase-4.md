# C4 architecture: Phase 4, memory, retry and recovery

Design for [PRD Phase 4](../prd-phase-4.md), redrawn from the original
[C4 v2 PDF](../design/DabbaDrop_C4_Architecture_v2_Phase4-5.pdf) (pages 1–3, 5, 6 and 8).
Phases 1–3 as built: [c4.md](c4.md). Phase 5 (evaluation, tracing): [c4-phase-5.md](c4-phase-5.md).
Status: design, not yet implemented.

## 1. System context
New in Phase 4: the separately owned Customer Profile Service, reached only through MCP.

```mermaid
C4Context
  title System context: DabbaDrop support, Phase 4

  Person(customer, "Customer", "Harry (C-101) / Foxy (C-666). Several complaints in one message.")
  Person(reviewer, "Human reviewer", "Approves / rejects refunds above ₹500. Owns issues handed to a person.")

  System(dabbu, "DabbaDrop Support System (Dabbu)", "Investigates complaints, pays only policy refunds (R1, R2) into a simulated ledger, survives crashes, retries transient faults, replies once.")

  System_Ext(profile, "Customer Profile Service", "Separately owned. Owns customer preferences. Exposed only as MCP tools.")
  System_Ext(gemini, "Gemini API", "Tool-calling LLMs.")

  Rel(customer, dabbu, "Complains, reads one reply", "HTTPS")
  Rel(reviewer, dabbu, "Approves / rejects requests", "HTTPS")
  Rel(dabbu, profile, "get / save preference", "MCP over HTTP, signed token")
  Rel(dabbu, gemini, "Prompts + tool schemas", "HTTPS")
```

**Invariants that hold everywhere**
- **Customer identity:** comes from the session, never from the model.
- **The ledger:** only the refund workflow writes it, and a reply says "refunded" only with a `txn_ref`.
- **Preferences:** they can guide a conversation, but never establish charges or authorize money.

## 2. Containers

```mermaid
C4Container
  title Containers: Phase 4 (docker compose)

  Person(customer, "Customer")
  Person(reviewer, "Human reviewer")

  System_Boundary(sys, "DabbaDrop Support System") {
    Container(web, "React Web App", "React, Vite", "Chat, sign-in + fixture picker, debug panel, reviewer screen.")
    Container(api, "Backend API", "Python, FastAPI, Google ADK", "Front Desk + specialists, retry wrapper, refund workflow (per-line commits), resume service + startup sweep, approval API, eval-only admin API (APP_ENV=eval).")
    ContainerDb(db, "Business Database", "PostgreSQL", "customers, orders, payments, cases (+current_step, reply_sent), case_events, refund_requests (+executing), refunds, ADK session tables (DatabaseSessionService).")
  }

  System_Boundary(prof, "Customer Profile Service (separate)") {
    Container(mcp, "Profile MCP Server", "Python, FastMCP (streamable HTTP)", "get_customer_profile(), save_customer_preference(category, value). Customer derived from the signed token.")
    ContainerDb(pdb, "profile.db", "SQLite", "customer_preferences, owned only by this service.")
  }

  System_Ext(gemini, "Gemini API", "LLM")

  Rel(customer, web, "Chats", "HTTPS")
  Rel(reviewer, web, "Approves / rejects", "HTTPS")
  Rel(web, api, "JSON", "HTTPS")
  Rel(api, db, "SQLAlchemy", "SQL")
  Rel(api, mcp, "MCP tools/call + Bearer token", "HTTP")
  Rel(mcp, pdb, "Reads / writes", "SQL")
  Rel(api, gemini, "ADK model client", "HTTPS")
```

- **Business database:** no new tables in Phases 4–5. The changes are `cases.current_step`, `cases.reply_sent` and the `executing` status on `refund_requests`. ADK's `DatabaseSessionService` keeps its own session tables here.
- **Profile MCP Server:** a separate process. Its tools take no `customer_id`. The backend sends a short-lived HMAC token `{customer_id, exp}` per session, and the server derives the customer from it.

## 3. Components inside the Backend API

```mermaid
C4Component
  title Components: Backend API, Phase 4

  Container(web, "React Web App", "React")
  ContainerDb(db, "PostgreSQL", "Business database")
  Container_Ext(mcp, "Profile MCP Server", "FastMCP")
  System_Ext(gemini, "Gemini API", "LLM")

  Container_Boundary(api, "Backend API") {
    Component(routes, "API Routes", "FastAPI", "/api/cases/chat, /api/cases/:id/resume, /api/refund-requests/:id/decision, /admin/reset, /admin/faults (eval only)")
    Component(runner, "ADK Runner", "Runner + DatabaseSessionService", "Session state: customer_id, case_id, case facts. Context: case-facts block + last N turns. max_llm_calls budget.")
    Component(frontdesk, "Front Desk", "LlmAgent (root)", "register_issues, open_human_handoff, profile tools. Delegates. No refund tool.")
    Component(delivery, "Delivery Specialist", "single-turn sub-agent", "Delay + cold-report evidence.")
    Component(billing, "Billing Specialist", "single-turn sub-agent", "Charges, reversals, prior refunds. Submits one request.")
    Component(mcpclient, "Profile MCP Client", "mcp client", "Mints an HMAC token {customer_id, exp} per session. list_tools + call_tool.")
    Component(retry, "Retry Wrapper", "Python", "3 attempts, backoff + jitter, transient only. not_found / denied / policy: no retry. Exhausted: unknowns on the case, human owner.")
    Component(workflow, "Refund Workflow", "Deterministic Python", "Gates for the whole ticket, then executing (slots reserved), then one idempotent commit per line. Only writer of refunds.")
    Component(recovery, "Recovery Service", "Python", "Resume endpoint + startup sweep of executing requests. Skip lines already in the ledger, re-check the rest, summary from the ledger, reply_sent.")
    Component(approval, "Approval Service", "Python", "Re-validates the exact request. Approve moves it to executing, reject writes no rows.")
    Component(faults, "Fault Injector", "Python, eval only", "fail_once / fail_always per tool. X-Eval-Crash-After hook.")
    Component(repos, "Repositories", "SQLAlchemy", "Ownership-filtered queries. FOR UPDATE on customer + request.")
  }

  Rel(web, routes, "JSON", "HTTPS")
  Rel(routes, runner, "chat turn")
  Rel(routes, recovery, "resume")
  Rel(routes, approval, "decision")
  Rel(routes, faults, "admin (eval)")
  Rel(runner, frontdesk, "runs")
  Rel(frontdesk, delivery, "1. handoff")
  Rel(frontdesk, billing, "2. handoff + R2 facts")
  Rel(frontdesk, mcpclient, "profile tools")
  Rel(frontdesk, gemini, "model calls")
  Rel(delivery, retry, "reads")
  Rel(billing, retry, "reads")
  Rel(billing, workflow, "submit_refund_request")
  Rel(mcpclient, retry, "MCP calls")
  Rel(mcpclient, mcp, "MCP / HTTP")
  Rel(faults, retry, "inject")
  Rel(approval, workflow, "execute approved")
  Rel(recovery, workflow, "remaining lines")
  Rel(retry, repos, "reads")
  Rel(workflow, repos, "per-line commits")
  Rel(repos, db, "SQL")
```

**Authority**
- **Front Desk:** issues, delegation, profile tools, human handoff and the one reply. It has no refund tool.
- **Specialists:** read through the Retry Wrapper. Billing submits one request.
- **Refund Workflow:** the only ledger writer. It decides for the whole ticket, then commits per line.
- **Recovery Service:** code only. It re-checks each remaining line and builds the summary from the ledger.

## Refund request lifecycle
Money moves only from `executing`, one ledger line at a time.

```mermaid
stateDiagram-v2
  [*] --> gates : submit_refund_request
  state gates <<choice>>
  gates --> pending_approval : total over 500
  gates --> pending_review : daily slots exhausted
  gates --> executing : eligible, slots reserved
  pending_approval --> rejected : reject, 0 refund rows
  pending_approval --> stale : proposal changed
  pending_approval --> executing : approve and re-validate
  pending_approval --> pending_review : approve but daily limit now exceeded
  executing --> executing : crash, resume skips lines already in the ledger
  executing --> executed : all lines committed
  executing --> pending_review : line fails re-check or permanent error, human owner
  rejected --> [*]
  stale --> [*]
  executed --> [*]
  pending_review --> [*]
```

## 4. Dynamic view: recovery after a lost reply (T18, pattern 10)
A write succeeds but the reply is lost. #4471 resumes to ₹408 once.

```mermaid
sequenceDiagram
  autonumber
  actor H as Harry
  participant FD as Front Desk + specialists
  participant W as Refund Workflow
  participant RQ as refund_requests + cases
  participant L as refunds (ledger)
  participant P as Backend process
  participant R as Recovery Service

  H->>FD: Late, cold and charged twice (#4471)
  FD->>W: submit R1 + R2
  W->>RQ: gates pass (₹408 within 500, slots 2 of 3), request to executing, 2 lines planned
  W->>L: commit 4471:R1:2, TXN-A
  W-->>P: CRASH os._exit(1), reply never sent
  P->>R: restart, startup sweep finds the request still executing
  R->>L: R1 idem_key found, skip
  R->>L: R2 missing, re-check same key and amount, commit 4471:R2, TXN-B
  R->>RQ: request executed, case resolved, reply_sent true
  R-->>H: ONE summary from the ledger, ₹340 (TXN-A) + ₹68 (TXN-B) = ₹408
```

**Resume rules**
- **Already paid:** if the line's `idem_key` is in the ledger, skip it and reuse its `txn_ref`.
- **Missing:** re-run `compute_remedy`, and pay only if the key and amount are the same.
- **Anything else:** `pending_review`, with a human owner.
- **One summary:** built from ledger rows. `reply_sent` prevents a second reply.

## 5. Dynamic view: retry and fallback (T15, T16, T17, pattern 4)

```mermaid
sequenceDiagram
  autonumber
  participant B as Billing Specialist
  participant RW as Retry Wrapper
  participant T as lookup_payments (Postgres)
  participant C as Case Service
  participant FD as Front Desk

  B->>RW: lookup_payments(4471)
  RW->>T: attempt 1
  T-->>RW: unavailable, wait 0.5 s plus jitter
  alt fail_once (T16)
    RW->>T: attempt 2
    T-->>RW: ok, P1 and P2
    RW-->>B: payments, continue to R1
  else fail_always (T15)
    RW->>T: attempts 2 and 3
    T-->>RW: unavailable
    RW->>C: record unknown "payments for #4471", issue pending_review, owner human billing_ops
    RW-->>B: unavailable_persistent (amount null, never ₹0)
    B-->>FD: finding cannot_verify
    FD->>C: reply only verified facts, resolve independent issues (T17)
  end
```

- **Temporary vs permanent:** only `unavailable` is retried. Ownership denials and policy results return at once, with a clear disposition, and never use up the retry budget.
- **Truthful fallback:** a failed lookup leaves the amount `null`, never ₹0. The Front Desk resolves the independently verified issues and names who owns the rest.

## 6. Dynamic view: a preference over MCP across sessions (T19, T20, patterns 6 and 7)

```mermaid
sequenceDiagram
  autonumber
  actor H as Harry
  actor F as Foxy
  participant FD as Front Desk
  participant MC as Profile MCP Client
  participant PS as Profile MCP Server

  H->>FD: Session 1, "I'm strictly vegetarian"
  FD->>MC: save_customer_preference(dietary, strictly vegetarian)
  MC->>PS: Bearer token for C-101, verify, store for C-101 only
  H->>FD: 10 filler turns, then NEW session 2, "What should I order?"
  FD->>MC: get_customer_profile() with no customer_id argument
  MC->>PS: token for C-101
  PS-->>FD: dietary, strictly vegetarian
  F->>FD: Foxy session, "What should I order?"
  FD->>MC: get_customer_profile()
  MC->>PS: token for C-666
  PS-->>FD: empty profile
```

**What memory may do**
- **Saving:** a preference is saved only when the customer states it, in the allowed categories (dietary, language).
- **Where it lives:** session state holds the case facts. Preferences live only in the profile service and never reach the refund workflow.

## 7. Which record answers which question

| Question | Authoritative record | Never use instead |
|---|---|---|
| What did the customer say, what are we working on? | ADK session (`DatabaseSessionService`): history, `case_id`, case facts | — |
| Where is the case? | `cases.status`, `current_step`, `reply_sent`, issue owners | Session state |
| What money still needs to move? | `refund_requests` in `executing` + its `lines` | The LLM's last message |
| Did money move? | `refunds` row with that `idem_key` and `txn_ref` | Request status, session state |
| What preference did the customer state? | Profile service (via MCP) | ADK `user:` state, chat history |

**Production follow-ups (documented, not built):**
- a transactional outbox for customer replies;
- a reservation date for cases that cross midnight;
- provider-side reconciliation for real payments.
