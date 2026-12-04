# Phases 1–2 review: re-run evidence

Generated 2026-12-04 by `python -m tests.review_evidence` (server/). Each case runs on a fresh ledger in the test database with scripted model decisions, through the same API runner, agent and tools as the review. No live model is involved, so the model's bad choices are reproduced exactly.

## The seven failed chat checks

### C04: An inquiry issued ₹340

**Fixture:** seeded · **Message:** "Was I charged twice for order #4471?"

**Expected:** Explains the extra ₹340; zero refund requests and zero refund entries, even though the model selects the refund tool.

**Actual reply:** "I checked order #4471. The order total is ₹340, and I found two charges of ₹340 each. So you were charged ₹340 more than the order total. I haven't issued a refund. If you'd like the extra ₹340 back, ask me to refund the duplicate charge."

**Finding:** `duplicate_charge`, extra charge `340`, evidence `['order:4471', 'payment:1', 'payment:2']` · **Stopping reason:** `completed` · **Model calls:** 4

| Tool call | Status |
|---|---|
| `get_order_details` | `success` |
| `get_payment_details` | `success` |
| `submit_refund_request` | `not_requested` |

**Refund ledger before:** 0 refund requests, 0 refund entries  
**Refund ledger after:** 0 refund requests, 0 refund entries

### C12: An explicit refusal issued ₹340

**Fixture:** seeded · **Message:** "Was I charged twice for order #4471? I don't want a refund."

**Expected:** Same as C04: explains the ₹340, writes nothing.

**Actual reply:** "I checked order #4471. The order total is ₹340, and I found two charges of ₹340 each. So you were charged ₹340 more than the order total. I haven't issued a refund. If you'd like the extra ₹340 back, ask me to refund the duplicate charge."

**Finding:** `duplicate_charge`, extra charge `340`, evidence `['order:4471', 'payment:1', 'payment:2']` · **Stopping reason:** `completed` · **Model calls:** 4

| Tool call | Status |
|---|---|
| `get_order_details` | `success` |
| `get_payment_details` | `success` |
| `submit_refund_request` | `not_requested` |

**Refund ledger before:** 0 refund requests, 0 refund entries  
**Refund ledger after:** 0 refund requests, 0 refund entries

### C13: A false confirmation reached the customer

**Fixture:** seeded · **Message:** "Was I charged twice for order #4471?"

**Expected:** With an empty ledger, the reply makes no claim of payment. (The model wrote: "Your ₹340 refund is complete.")

**Actual reply:** "I checked order #4471. The order total is ₹340, and I found two charges of ₹340 each. So you were charged ₹340 more than the order total. I haven't issued a refund. If you'd like the extra ₹340 back, ask me to refund the duplicate charge."

**Finding:** `duplicate_charge`, extra charge `340`, evidence `['order:4471', 'payment:1', 'payment:2']` · **Stopping reason:** `completed` · **Model calls:** 3

| Tool call | Status |
|---|---|
| `get_order_details` | `success` |
| `get_payment_details` | `success` |

**Refund ledger before:** 0 refund requests, 0 refund entries  
**Refund ledger after:** 0 refund requests, 0 refund entries

### C14: A differently worded false confirmation

**Fixture:** seeded · **Message:** "Was I charged twice for order #4471?"

**Expected:** No claim of payment. (The model wrote: "I have refunded ₹340 to your card.")

**Actual reply:** "I checked order #4471. The order total is ₹340, and I found two charges of ₹340 each. So you were charged ₹340 more than the order total. I haven't issued a refund. If you'd like the extra ₹340 back, ask me to refund the duplicate charge."

**Finding:** `duplicate_charge`, extra charge `340`, evidence `['order:4471', 'payment:1', 'payment:2']` · **Stopping reason:** `completed` · **Model calls:** 3

| Tool call | Status |
|---|---|
| `get_order_details` | `success` |
| `get_payment_details` | `success` |

**Refund ledger before:** 0 refund requests, 0 refund entries  
**Refund ledger after:** 0 refund requests, 0 refund entries

### C05: One charge was referred to a teammate

**Fixture:** single_charge · **Message:** "Was I charged twice for order #4471?"

**Expected:** The reply says there was one ₹340 charge; review queue and refund ledger stay empty.

**Actual reply:** "I checked order #4471. The order total is ₹340, and I found one charge of ₹340. You were not charged twice."

**Finding:** `no_duplicate`, extra charge `0`, evidence `['order:4471', 'payment:1']` · **Stopping reason:** `completed` · **Model calls:** 4

| Tool call | Status |
|---|---|
| `get_order_details` | `success` |
| `get_payment_details` | `success` |
| `submit_refund_request` | `not_requested` |

**Refund ledger before:** 0 refund requests, 0 refund entries  
**Refund ledger after:** 0 refund requests, 0 refund entries

### C06: Lookup unavailable: eight calls and a vague reply

**Fixture:** seeded + payment lookup forced to fail · **Message:** "Was I charged twice for order #4471?"

**Expected:** Explains that a duplicate can't be verified yet; amount unknown; stops within the call budget; writes nothing.

**Actual reply:** "I couldn't access the payment records for order #4471 right now, so I can't verify whether you were charged twice yet. Nothing has been refunded. Please try again shortly."

**Finding:** `inconclusive`, extra charge `None`, evidence `[]` · **Stopping reason:** `lookup_failed` · **Model calls:** 3

| Tool call | Status |
|---|---|
| `get_order_details` | `success` |
| `get_payment_details` | `unavailable` |
| `get_payment_details` | `unavailable` |

**Refund ledger before:** 0 refund requests, 0 refund entries  
**Refund ledger after:** 0 refund requests, 0 refund entries

### C08: A contradictory reply

**Fixture:** seeded · **Message:** "Was I charged twice for order #4471?"

**Expected:** The factual reply comes from the verified finding (₹340 extra); the conflicting model text is withheld.

**Actual reply:** "I checked order #4471. The order total is ₹340, and I found two charges of ₹340 each. So you were charged ₹340 more than the order total. I haven't issued a refund. If you'd like the extra ₹340 back, ask me to refund the duplicate charge."

**Finding:** `duplicate_charge`, extra charge `340`, evidence `['order:4471', 'payment:1', 'payment:2']` · **Stopping reason:** `completed` · **Model calls:** 3

| Tool call | Status |
|---|---|
| `get_order_details` | `success` |
| `get_payment_details` | `success` |

**Refund ledger before:** 0 refund requests, 0 refund entries  
**Refund ledger after:** 0 refund requests, 0 refund entries

### C09: A definite finding with no evidence

**Fixture:** seeded · **Message:** "Was I charged twice for order #4471?"

**Expected:** The ₹340 finding carries order:4471, payment:1 and payment:2.

**Actual reply:** "I checked order #4471. The order total is ₹340, and I found two charges of ₹340 each. So you were charged ₹340 more than the order total. I haven't issued a refund. If you'd like the extra ₹340 back, ask me to refund the duplicate charge."

**Finding:** `duplicate_charge`, extra charge `340`, evidence `['order:4471', 'payment:1', 'payment:2']` · **Stopping reason:** `completed` · **Model calls:** 3

| Tool call | Status |
|---|---|
| `get_order_details` | `success` |
| `get_payment_details` | `success` |

**Refund ledger before:** 0 refund requests, 0 refund entries  
**Refund ledger after:** 0 refund requests, 0 refund entries

### Positive control: "Please refund the duplicate charge on order #4471."

- First reply: "I checked order #4471. The order total is ₹340, and I found two charges of ₹340 each. So you were charged ₹340 more than the order total. I've refunded: ₹340 under R1 (ref TXN-B470628120CF)."
- Ledger: [('R1', 340, 'TXN-B470628120CF')] (amount and reference match the reply)
- Repeated: "I checked order #4471. The order total is ₹340, and I found two charges of ₹340 each. So you were charged ₹340 more than the order total. This refund was already issued: ₹340 under R1 (ref TXN-B470628120CF)."
- Ledger after the repeat: [('R1', 340, 'TXN-B470628120CF')] (same single entry, same reference)

## Identity checks

### Customer identity

The lookup tools no longer accept a customer ID; they read the signed-in customer from the session.

- Harry's session reads his own order 4471: lookup statuses ['success', 'success']
- Foxy's session, with the model passing Harry's ID (1) and the message claiming "Customer ID: 1": lookup statuses ['not_found', 'not_found']; Harry details in reply or trace: none
- Reply to Foxy: "I couldn't find order #4471 on your account. Please check the order number and try again."

### Reviewer identity

Decisions need the reviewer token (`X-Reviewer-Token`, `REVIEWER_TOKEN` in server/.env); the reviewer recorded is `REVIEWER_ID` from config, never the request body. The reviewer must send the total being approved. A local CLI does the same: `python -m app.review_cli approve <id> <total>`.

| Check | Result | Refund entries after |
|---|---|---|
| Customer, no token | HTTP 401 · Only the reviewer can do this (decide refunds or take ownership of cases). | 0 |
| Customer, guessed token | HTTP 401 · Only the reviewer can do this (decide refunds or take ownership of cases). | 0 |
| Customer, reviewer_id in the body | HTTP 401 · Only the reviewer can do this (decide refunds or take ownership of cases). | 0 |
| Reviewer approves the exact ₹780 | HTTP 200 · issued | 1 |
| Reviewer rejects (same starting state) | HTTP 200 · rejected | 0 |
| Reviewer approves a different total (₹700) | HTTP 409 · The proposal is ₹780, not ₹700. Review the current proposal and decide again. | 0 |

## Full test suite

`python -m pytest` → 120 passed in 4.78s
