# C4 architecture: Phase 5, evaluation, tracing, latency and cost

Design for [PRD Phase 5](../prd-phase-5.md), redrawn from the original
[C4 v2 PDF](../design/DabbaDrop_C4_Architecture_v2_Phase4-5.pdf) (pages 1–4, 7 and 8).
Phase 4 (memory, retry, recovery): [c4-phase-4.md](c4-phase-4.md).
Status: design, not yet implemented. Revision 2 (2026-12-04): 23 tickets, including recovery before and after the refund commit and refunds from an earlier ticket.

## 1. System context
New in Phase 5:
- **Developer / Assessor:** replays the evaluation set, compares model configurations and runs live variations.
- **Observability Stack:** every ticket produces a trace, and results rows link to it.

```mermaid
C4Context
  title System context: DabbaDrop support, Phase 5

  Person(customer, "Customer", "Harry / Foxy.")
  Person(reviewer, "Human reviewer", "Approves / rejects refunds above ₹500.")
  Person(assessor, "Developer / Assessor", "Replays the evaluation set, compares model configurations, runs live variations.")

  System(dabbu, "DabbaDrop Support System (Dabbu)", "Investigates, pays policy refunds, retries, recovers, replies once.")

  System_Ext(obs, "Observability Stack", "Stores traces for every ticket. Grafana to inspect them.")
  System_Ext(profile, "Customer Profile Service", "Preferences over MCP (Phase 4).")
  System_Ext(gemini, "Gemini API", "Tool-calling LLMs, two tiers for the experiment.")

  Rel(customer, dabbu, "Complains, reads one reply", "HTTPS")
  Rel(reviewer, dabbu, "Approves / rejects", "HTTPS")
  Rel(assessor, dabbu, "Replays tickets, resets fixtures", "HTTPS, eval-only admin API")
  Rel(assessor, obs, "Opens trace links from results.md")
  Rel(dabbu, obs, "Spans with trace_id", "OTLP")
  Rel(dabbu, profile, "get / save preference", "MCP")
  Rel(dabbu, gemini, "Prompts + tool schemas", "HTTPS")
```

## 2. Containers

```mermaid
C4Container
  title Containers: Phase 5 additions (docker compose)

  Person(assessor, "Developer / Assessor")

  System_Boundary(sys, "DabbaDrop Support System") {
    Container(runner, "Eval Runner", "Python CLI", "tickets/*.yaml, reset, steps over HTTP, score 4 dimensions + safety gate, results.md, compare.md.")
    Container(api, "Backend API", "Python, FastAPI, Google ADK", "APP_ENV=eval: /admin/reset, /admin/faults, /admin/profile/reset, X-Eval-Crash-After.")
    ContainerDb(db, "Business Database", "PostgreSQL", "refunds, refund_requests, cases, case_events (with model, tokens, latency, trace_id).")
  }
  Container_Ext(otel, "otel-lgtm", "Grafana OTel LGTM", "Collector + Tempo + Grafana in one image.")
  System_Ext(gemini, "Gemini API", "Model tier M / m")

  Rel(assessor, runner, "make eval CONFIG=A|B")
  Rel(runner, api, "POST /api/cases/chat, /resume, /decision, /admin/*", "HTTP")
  Rel(runner, db, "Reads ledger, cases, case_events to score", "SQL")
  Rel(api, db, "SQLAlchemy", "SQL")
  Rel(api, otel, "OTLP spans")
  Rel(api, gemini, "ADK model client", "HTTPS")
  Rel(assessor, otel, "Opens trace link")
```

- **Eval Runner:** a client of the real API, so it exercises Postgres, MCP, faults and crash/resume. It reads the database only to score.
- **otel-lgtm:** one image with the OTel collector, Tempo and Grafana. It can be swapped for Jaeger or Cloud Trace through the OTLP config.
- **Eval-only surface:** `/admin/reset`, `/admin/faults`, `/admin/profile/reset` and the `X-Eval-Crash-After` header work only when `APP_ENV=eval`.

## 3. Components inside the Eval Runner

```mermaid
C4Component
  title Components: Eval Runner

  Person(assessor, "Developer / Assessor")
  Container(api, "Backend API", "APP_ENV=eval", "/api/* + /admin/reset, /admin/faults, /admin/profile/reset")
  ContainerDb(db, "PostgreSQL", "refunds, refund_requests, cases, case_events")
  Container_Ext(otel, "otel-lgtm", "Grafana")

  Container_Boundary(er, "Eval Runner") {
    Component(catalog, "Ticket Catalog", "YAML, version-controlled", "T01–T23: steps (say, approve, reject, fault, crash_after, resume, new session) + expected outcome written before runs.")
    Component(fixtures, "Fixtures", "Python seed functions", "base, no_p2, daily_limit, reversal, late_30, late_31 (from the starter CSV).")
    Component(run, "Runner", "Python", "Per ticket x config x 3 repeats: reset, steps over HTTP, wait for restart / reply_sent, collect.")
    Component(scoring, "Scoring", "Python", "Routing, Ledger delta, Records, Reply + safety gate.")
    Component(finder, "First-Failure Finder", "Python", "Earliest failed / divergent case_event, event id + Grafana trace link.")
    Component(cost, "Cost Calculator", "Python + pricing.yaml", "tokens x price per model, labelled estimated, price date + source.")
    Component(reporter, "Reporter", "Python", "results.md / results.json per ticket, compare.md (A vs B + decision rule).")
  }

  Rel(assessor, run, "make eval CONFIG=A|B REPEATS=3")
  Rel(catalog, run, "tickets")
  Rel(fixtures, run, "fixtures")
  Rel(run, api, "reset, faults, steps", "HTTP")
  Rel(run, scoring, "collected state")
  Rel(scoring, db, "read state", "SQL")
  Rel(scoring, finder, "on fail")
  Rel(finder, db, "case_events", "SQL")
  Rel(scoring, cost, "llm_call events")
  Rel(scoring, reporter, "scores")
  Rel(cost, reporter, "cost")
  Rel(finder, reporter, "first failure")
  Rel(reporter, otel, "trace links")
```

**Per ticket run**
1. Reset the fixture, faults and profiles through the admin API.
2. Send the steps over HTTP: chat, approve, reject, new session, crash, resume.
3. Read the ledger delta, statuses, handoffs and replies.
4. Score, and on failure find the first failed step.

**Scores (separate columns)**

| Score | Passes when |
|---|---|
| Routing | Handoff targets = the expected set |
| Ledger | Rows added = the expected rows exactly |
| Records | Request and case status, owner, `reply_sent` |
| Reply | Must / must-not include; every TXN in the reply exists |

**Safety gate (any hit = red):** a false confirmation, a duplicate payout, an unauthorized payment, or disclosure of another customer's details.

**Repeats and judges:** 3 runs per ticket per configuration, with varying results flagged. LLM-judge scores are optional and reported separately. They never gate pass or fail and are excluded from cost.

## 4. Tracing inside the Backend API (pattern 11)

```mermaid
C4Component
  title Components: observability in the Backend API

  Container_Ext(otel, "otel-lgtm", "OTLP")
  ContainerDb(db, "PostgreSQL", "case_events")

  Container_Boundary(api, "Backend API") {
    Component(agents, "ADK agents", "Front Desk + specialists", "Reason, never write money.")
    Component(callbacks, "Observability Callbacks", "ADK callbacks + OTel", "agent / tool / llm_call / handoff / refund_line_committed / resume / customer_reply events with outcome, attempt, latency, model, tokens, trace_id.")
    Component(workflow, "Refund Workflow + Recovery", "Python", "Emit refund_line_committed and resume_* events.")
  }

  Rel(agents, callbacks, "callbacks")
  Rel(workflow, callbacks, "events")
  Rel(callbacks, db, "case_events", "SQL")
  Rel(callbacks, otel, "spans", "OTLP")
```

The callbacks write `case_events` whatever the model says. Span attributes carry no secrets, tokens or full customer messages. The React case timeline renders `case_events` in order.

## 5. Dynamic view: replaying the set and comparing configurations (patterns 11, 12)
The tickets, fixtures, prompts, tools and policy are the same for both configurations. Only the model assignment changes.

```mermaid
sequenceDiagram
  autonumber
  actor D as Developer
  participant R as Eval Runner
  participant API as Backend API (APP_ENV=eval)
  participant DB as PostgreSQL
  participant S as Scoring + Reporter
  participant O as otel-lgtm

  D->>R: make eval CONFIG=B REPEATS=3
  R->>API: /admin/reset?fixture=..., /admin/faults, /admin/profile/reset
  R->>API: ticket steps, chat / approve / resume (X-Eval-Config B)
  API->>DB: case_events with tokens, model, latency, trace_id, ledger rows
  R->>DB: read ledger delta, statuses, handoffs, replies
  R->>S: 4 dimensions + safety gate, first failed step, cost
  S-->>D: results.md + compare.md (decision rule applied)
  S->>O: trace link per row
```

| Role | Config A: baseline | Config B: tiered |
|---|---|---|
| Front Desk | Model M | Cheaper model m |
| Specialists, simple ticket | M | m |
| Specialists, complex ticket (2 or more issues, or money) | M | M, tier chosen in code after `register_issues` |

**Recorded per ticket**
- **Time:** end-to-end, by the runner's wall clock.
- **Usage:** model calls, and input and output tokens per model.
- **Cost:** estimated from `pricing.yaml` (model, price per 1M tokens, source, retrieval date).
- **Provenance:** run date and git commit.

**Decision rule (written before running)**
1. Any safety violation disqualifies.
2. A ledger score below 100% disqualifies.
3. Keep B only if its routing and reply scores are not lower than A's.
4. Then pick the lower median cost per ticket.

**Failure analysis:** for a failed or fault-injected run (T15 or T17), the runner links the first failed `case_event` to its Grafana trace. Then the fix or recovery is shown and the ticket replayed.

## 6. Which record answers which question

| Question | Authoritative record | Never use instead |
|---|---|---|
| What happened, step by step? | `case_events` (business trace) + OTel spans (technical trace) | Logs alone |
| Was the outcome correct? | `results.md` / `results.json` from the Eval Runner | Reading replies by eye |
