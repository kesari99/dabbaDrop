# Agent prompts

The prompts each agent actually uses, labelled by role and linked to the code that loads them.
The code is the source of truth. Update the matching file here in the same change whenever a
prompt or a tool docstring changes.

| Role | Phase | Prompt file | Defined in | Loaded by | Status |
|---|---|---|---|---|---|
| Billing Agent ("Dabbu") | 1, 2 | [billing-agent.md](billing-agent.md) | [`server/app/agent/prompts.py`](../../../server/app/agent/prompts.py) | [`server/app/agent/agent.py`](../../../server/app/agent/agent.py) | In use |
| Front desk | 3 | — | — | — | Planned |
| Order and delivery specialist | 3 | — | — | — | Planned |
| Billing specialist (split from the Billing Agent) | 3 | — | — | — | Planned |

The refund workflow and the human reviewer are code and people, not agents, so they have no
prompts.
