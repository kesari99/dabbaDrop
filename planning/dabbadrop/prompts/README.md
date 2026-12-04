# Agent prompts

The prompts each agent actually uses, labelled by role and linked to the code that loads them.
The files are generated from the code; the code is the source of truth. Update them in the same
change whenever a prompt or a tool docstring changes.

| Role | Phase | Prompt file | Loaded by | Status |
|---|---|---|---|---|
| Billing Agent ("Dabbu", `/api/chat`) | 1, 2 | [billing-agent.md](billing-agent.md) | [`server/app/agent/agent.py`](../../../server/app/agent/agent.py) | In use |
| Front desk (`/api/cases/chat`) | 3 | [front-desk.md](front-desk.md) | [`server/app/agent/front_desk_agent.py`](../../../server/app/agent/front_desk_agent.py) | In use |
| Order and delivery specialist | 3 | [delivery-specialist.md](delivery-specialist.md) | [`server/app/agent/delivery_agent.py`](../../../server/app/agent/delivery_agent.py) | In use |
| Billing specialist | 3 | [billing-specialist.md](billing-specialist.md) | [`server/app/agent/billing_specialist.py`](../../../server/app/agent/billing_specialist.py) | In use |

All instructions are in [`server/app/agent/prompts.py`](../../../server/app/agent/prompts.py).
The refund workflow and the human reviewer are code and people, not agents, so they have no prompts.
