# Change: Add read-only billing investigation (Phase 1)

## Why
Harry asks, "Was I charged twice for order #4471?" Support needs an agent that checks the order
and payment records and gives a typed, verifiable answer before any refund capability exists.
The answer must keep "amount unknown" distinct from ₹0, so the next phase can safely act on it.

## What Changes
- Add the Billing Agent ("Dabbu"), a Google ADK `LlmAgent` on Gemini with a bounded loop.
- Add two typed, read-only tools: `get_order_details` and `get_payment_details`, each returning
  `success`, `not_found` or `unavailable`.
- Add the typed finding (`BillingFinding`) and the investigation result (trace + stopping reason).
- Verify the model's finding against the tool results on the server.
- Add `POST /api/chat`, read-only REST routes for customers/orders/payments, and a web chat UI
  that shows the reply, finding, tool calls and stopping reason.
- Add the customers, orders and payments tables (Alembic `3c0fc4389521`) and a seed that loads
  the assignment's starter records.
- Add demo-only controls: reset to the seeded or single-charge data, and a switch that makes the
  payment lookup return `unavailable`.

## Impact
- Affected specs: `billing-investigation` (new).
- Affected code: `server/app/agent/`, `server/app/services/investigation_service.py`,
  `server/app/schemas/schemas.py`, `server/app/routes/`, `server/app/controllers/`,
  `server/app/database/seed.py`, `server/app/core/faults.py`, `client/src/`.
- No writes to money tables. Phase 1 has no refunds table and no tool that writes.

## Deviations from the brief (agreed or open)
- **Customer identity:** the brief binds the customer to the signed-in session. Sign-in was left
  out on purpose for the demo; the customer comes from the chat request and is passed to the
  model, which passes it to the tools. Tracked for a fix in
  `changes/harden-refund-intent-and-session-binding`.
- **Starting data:** the seed loads all starter records, not only Harry and order 4471. The extra
  rows do not affect the 4471 runs.
- **Interface:** a web chat instead of a command-line chat (the brief allows either).
