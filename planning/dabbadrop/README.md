# DabbaDrop planning documents

Documentation for the DabbaDrop customer service agent ("Dabbu"), built phase by phase. Update
the matching document in the same PR whenever the implementation changes.

| Document | What it covers |
|---|---|
| [PRD](prd.md) | Customer problems, scope by phase, out of scope, how we'll know it works, open questions |
| [C4 architecture](architecture/c4.md) | System context, containers, API components, refund-and-approval sequence |
| [Technical design](technical-design.md) | Agents, tools, handoffs, where refund rules are enforced, failure and resume |
| [Agent prompts](prompts/README.md) | The prompts each agent uses, linked to the code that loads them |
| [Phase 1 report](phases/phase-1.md) | What was built, demo steps, verification, what's not done |
| [Phase 2 report](phases/phase-2.md) | Same, for refunds under policy |

OpenSpec proposals, specs and task lists live in [`openspec/`](../../openspec/project.md).

## Status at a glance (2026-12-03)
| Phase | Status |
|---|---|
| 1. Investigate a disputed charge | ✅ Built and verified 2026-12-02 · ⚠️ regressions after Phase 2 |
| 2. Issue a refund under policy | ✅ Built 2026-12-03; all boundary demos pass live · ⚠️ 3 open behaviour issues |
| 3. Coordinate a mixed complaint | Not started |
| 4. Remember the customer and recover the case | Not started |
| 5. Evaluate and improve | Not started |

Open issues and the proposed fix:
[`openspec/changes/harden-refund-intent-and-session-binding`](../../openspec/changes/harden-refund-intent-and-session-binding/proposal.md).

## Running it locally
1. PostgreSQL with a `dabbadrop` database.
2. `cd server`, create a virtualenv, then `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and fill it in.
4. Sign in to Google Cloud:
   - `gcloud auth application-default login`
   - `gcloud auth application-default set-quota-project <project>`
5. Create the tables and load the starter data:
   - `alembic upgrade head`
   - `python -m app.database.seed`
6. Start the backend: `uvicorn app.main:app --reload` (port 8000).
7. Start the client:
   - `cd client`
   - `npm install`
   - `npm run dev` (port 5173, proxies `/api` to 8000).
