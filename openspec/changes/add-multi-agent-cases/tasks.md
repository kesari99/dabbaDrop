# Tasks: Coordinate a mixed complaint (Phase 3)

## 1. Data
- [x] 1.1 `cases`, `case_events`, `refund_requests.case_id`; migration `5af22378e85d` (rollback tested)
- [x] 1.2 Reset clears the new tables
- [x] 1.3 `case_service`: cases, issues, routing, handoff packets, findings, human handoff, ownership, case record

## 2. Agents and tools
- [x] 2.1 Delivery specialist: `get_delivery_record` (lateness in code), `record_food_quality_report` (customer's own words)
- [x] 2.2 Billing specialist: `get_billing_record`, `submit_case_refund` (ticket built from findings)
- [x] 2.3 Front desk: `record_issues`, `open_human_handoff`, `request_clarification`; specialists as single-turn sub-agents
- [x] 2.4 Handoff callbacks: routing, delivery before billing, handoff and return recorded
- [x] 2.5 Complaint vs question rule (`wants_remedy`), shared with Phase 2

## 3. Runtime, reply, API, UI
- [x] 3.1 `run_case_chat`: open/continue a case, session state, trace by agent, every issue settled
- [x] 3.2 Reply from the case record (`case_reply.py`)
- [x] 3.3 Routes: case chat, case record (customer-scoped), take ownership (reviewer)
- [x] 3.4 UI mode and case panel
- [x] 3.5 Reviewer decisions update the case

## 4. Verification
- [x] 4.1 Tests: `tests/test_front_desk.py`, `tests/test_specialists.py`, `tests/test_case_service.py`
- [x] 4.2 Live Gemini: worked example ₹408, billing-only, inquiry, approval, goodwill, ownership, Foxy, clarification, delivery-only, on time, outage

## 5. Not done
- [ ] 5.1 Persistent agent sessions and case checkpoints (Phase 4)
- [ ] 5.2 Pay the independently verified R2 when payment records are unavailable (the cap needs the ledger; today the issue goes to a person)
