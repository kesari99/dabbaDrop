# Project context: DabbaDrop customer service agent ("Dabbu")

## Purpose
Dabbu is a customer service agent for DabbaDrop, a food-delivery service. A customer can
describe one or more problems with an order (a duplicate charge, a late or cold delivery) and
get one accurate answer. Dabbu investigates the records, issues the refunds the policy allows
through a guarded workflow, and explains what happened.

The work is the Kasparro five-phase assignment. Each phase must be runnable before the next:

| Phase | Capability | OpenSpec change | Status |
|---|---|---|---|
| 1 | Investigate a disputed charge (read-only) | `changes/archive/2026-12-02-add-billing-investigation` | Implemented and archived |
| 2 | Issue a refund under policy | `changes/add-policy-refunds` | Implemented; review fixes done |
| — | Review fixes (intent, replies, identity) | `changes/harden-refund-intent-and-session-binding` | Implemented 2026-12-04 |
| 3 | Coordinate a mixed complaint (multi-agent) | `changes/add-multi-agent-cases` | Implemented 2026-12-04 |
| 4 | Remember the customer and recover the case | not started | Designed: `planning/dabbadrop/prd-phase-4.md` |
| 5 | Evaluate and improve the agents | not started | Designed: `planning/dabbadrop/prd-phase-5.md` |

Planning documents (PRD, C4 diagrams, technical design, prompts) live in
[`planning/dabbadrop/`](../planning/dabbadrop/README.md).

## Tech stack
- **Agent:** Google ADK 2.15 (`LlmAgent`, `Runner`, in-memory sessions), Gemini
  `gemini-3.1-flash-lite` on Vertex AI (Application Default Credentials, project set in
  `server/.env`).
- **Backend:** Python, FastAPI, SQLAlchemy 2 (psycopg 3), Alembic migrations, PostgreSQL.
- **Frontend:** Vite, React, TypeScript, Tailwind v4, shadcn/ui. Dev server proxies `/api` to
  FastAPI; in production FastAPI serves the built client.

## Code layout (server)
```
server/app/
  routes/        HTTP routes, one file per area; routes/__init__.py mounts them under /api
  controllers/   HTTP input -> service calls -> response schemas (no SQL, no business rules)
  services/      business logic and database access (no FastAPI imports)
  agent/         agent.py, prompts.py, tools/ (the only code the model can call)
  schemas/       every Pydantic schema (API bodies and the agent's typed output)
  models/        SQLAlchemy models
  core/          settings, exceptions, logging, demo fault switch
  utils/         shared helpers
  database/      engine/session, seed data
server/migrations/  Alembic
```

## Conventions
- Money is simulated, in integer rupees (`*_inr` columns).
- "Amount unknown" is `null`, never `0`.
- The model never sets an amount, a customer or a limit. Code recomputes them.
- Every refund entry has an idempotency key (`idem_key`) and a transaction reference.
- Demo-only endpoints live under `/api/dev/*` and must be removed before anything is public.

## Test data
The assignment's starter records (customers Harry and Foxy, orders 4471/4478/4490, payments
P1–P5) are loaded by `server/app/database/seed.py`. Assignment IDs map to database IDs as
C-101 → 1, C-666 → 2, P1..P5 → 1..5; order numbers are unchanged.

## Spec format
Requirements use SHALL/MUST. Each requirement has at least one `#### Scenario:` with
**WHEN**/**THEN** steps. Changes describe deltas under `## ADDED`, `## MODIFIED` or
`## REMOVED Requirements`; accepted changes move to `changes/archive/` and their requirements
are merged into `specs/`.
