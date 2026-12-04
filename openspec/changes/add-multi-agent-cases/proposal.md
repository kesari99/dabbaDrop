# Change: Coordinate a mixed complaint (Phase 3)

**Status:** implemented 2026-12-04.

## Why
Harry's full ticket, "My biryani arrived 50 minutes late, it was cold, and you charged me
twice", has three problems owned by different decisions: lateness and cold food (delivery
evidence, R2) and the duplicate charge (billing, R1). One agent doing everything blurs who
decided what. The brief asks for a front desk and specialists with their own instructions and
tools, handoffs that carry the case, one combined refund ticket, and one reply.

## What Changes
- **Agents:** a front desk (no refund tool) with two single-turn specialist sub-agents: order
  and delivery, and billing. The Phase 1–2 billing agent and `/api/chat` stay unchanged.
- **Cases:** tables `cases` and `case_events`, and `refund_requests.case_id` (Alembic
  `5af22378e85d`). A case holds the issues with owner, status, finding, evidence and outcome.
- **Handoffs:** checked and recorded in code around each specialist call (routing by issue
  type, delivery before billing).
- **Billing ticket built in code** from the verified findings; submitted once to the Phase 2
  workflow under a stable per-case key.
- **Reply written by the backend** from the case record; money statements from ledger rows.
- **Reviewer:** take ownership of an unresolved issue (token); refund decisions update the case.
- **API:** `POST /api/cases/chat`, `GET /api/cases/{id}`, `POST /api/cases/{id}/issues/{issue_id}/ownership`.
- **UI:** "Front desk · Phase 3" mode with a case panel.

## Impact
- New spec: `case-coordination`.
- Code: `app/agent/front_desk_agent.py`, `delivery_agent.py`, `billing_specialist.py`,
  `app/agent/tools/front_desk_tools.py`, `delivery_tools.py`, `billing_tools.py`,
  `case_context.py`, `app/services/case_service.py`, `case_chat_service.py`, `case_reply.py`,
  `app/models/case.py`, `case_event.py`, `app/routes/case_routes.py`, `client/src/components/CasePanel.tsx`.
- Shared with Phase 2: `wants_remedy` (complaints ask for a remedy), the refund workflow
  (now accepts `case_id`, and syncs reviewer decisions into the case).
