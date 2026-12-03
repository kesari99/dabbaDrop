# Design: Read-only billing investigation

## Context
One agent, two lookups, one question. The model decides the order of lookups; code checks the
answer. See `planning/dabbadrop/technical-design.md` for the full design.

## Decisions
- **Google ADK `LlmAgent` with `output_schema=BillingFinding`.** Gemini cannot combine native
  structured output with tools, so ADK delivers the final answer through its
  `set_model_response` tool. That call is excluded from the trace shown to users.
- **Nullable fields default to `None`.** ADK drops `null` values from the structured answer, so
  `order_id` and `extra_charge_inr` default to `None` and an omitted amount means "unknown".
- **Server-side verification (`_verify`).** The model's arithmetic is not trusted. The service
  recomputes net paid and the extra charge from the tool results, and downgrades a contradicting
  finding to `inconclusive` / `verification_failed`.
- **Ownership inside the tool query.** Lookups filter on `order_id` and `customer_id` together,
  so another customer's order is indistinguishable from a missing one.
- **Bounded loop.** `RunConfig(max_llm_calls=AGENT_MAX_LLM_CALLS)`; ADK raises
  `LlmCallsLimitExceededError`, mapped to `llm_call_limit`.
- **Model choice.** `gemini-3.1-flash-lite` (configurable through `GEMINI_MODEL`). Larger models
  returned 503 "high demand" on the free tier during development; the project now runs on
  Vertex AI with Application Default Credentials.
- **No curly braces in the prompt.** ADK treats `{name}` in instructions as session-state
  templates.

## Risks
- The read tools accept `customer_id` from the model. A message that claims a different
  customer ID could steer a lookup to another customer's order. Not yet tested; fix proposed in
  `changes/harden-refund-intent-and-session-binding`.
