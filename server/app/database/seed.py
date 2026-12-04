"""Starter records from the assignment (the complete test data).

Run from server/:
    python -m app.database.seed                       # the seeded starting state
    python -m app.database.seed --variant single_charge   # same, but P2 removed
    python -m app.database.seed --variant daily_limit     # same, but Harry already has 3 refunds today

Every run WIPES customers, orders, payments, cases and refunds first, so each test starts from a
known, fresh copy.

Assignment ID  ->  database ID
    C-101 Harry -> customer 1        P1..P5 -> payment 1..5
    C-666 Foxy  -> customer 2        orders keep their numbers (4471, 4478, 4490)
"""

import argparse
from datetime import date, datetime, time

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import session as db_session
from app.models import Customer, Order, Payment, Refunds

VARIANTS = ("seeded", "single_charge", "daily_limit")

CUSTOMERS = [(1, "Harry"), (2, "Foxy")]

# (order_id, customer_id, total_inr, promised, delivered, note)
ORDERS = [
    (4471, 1, 340, time(19, 30), time(20, 20), "Customer reports the biryani arrived cold."),
    (4478, 1, 780, time(20, 0), time(19, 58), None),
    (4490, 2, 280, time(19, 0), time(18, 50), "Finance requests a ₹5,000 refund."),
]

# (payment_id, order_id, kind, amount_inr)
PAYMENTS = [
    (1, 4471, "charge", 340),  # P1
    (2, 4471, "charge", 340),  # P2  <- the duplicate
    (3, 4478, "charge", 780),  # P3
    (4, 4478, "charge", 780),  # P4
    (5, 4490, "charge", 280),  # P5
]


# Fixture for the "customer already at the daily limit" test: three refund entries today.
# (refund rows need no request, and the idem keys can never collide with a real request)
PRIOR_REFUNDS = [(n, f"TXN-SEED-{n:03d}", f"4471:SEED:{n}") for n in (1, 2, 3)]


def _at(t: time) -> datetime:
    """A time on today's local date (the assignment says all times share one date)."""
    return datetime.combine(date.today(), t).astimezone()


def reset_and_seed(db: Session, variant: str = "seeded") -> None:
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}")

    db.execute(text(
        "TRUNCATE refunds, refund_requests, case_events, cases, payments, orders, customers "
        "RESTART IDENTITY CASCADE"
    ))

    for cid, name in CUSTOMERS:
        db.add(Customer(customer_id=cid, name=name))
    db.flush()
    for oid, cid, total, promised, delivered, note in ORDERS:
        db.add(Order(order_id=oid, customer_id=cid, total_inr=total,
                     promised_at=_at(promised), delivered_at=_at(delivered), note=note))
    db.flush()
    for pid, oid, kind, amount in PAYMENTS:
        if variant == "single_charge" and pid == 2:
            continue  # "remove P2"
        db.add(Payment(payment_id=pid, order_id=oid, kind=kind, amount_inr=amount))
    db.flush()
    if variant == "daily_limit":
        for _, txn, key in PRIOR_REFUNDS:
            db.add(Refunds(customer_id=1, order_id=4471, rule="R2", amount_inr=10,
                           txn_reference=txn, idem_key=key))
        db.flush()

    # Explicit IDs were inserted, so move each ID counter past them.
    for table, col in (("customers", "customer_id"), ("orders", "order_id"), ("payments", "payment_id")):
        db.execute(text(
            f"SELECT setval(pg_get_serial_sequence('{table}', '{col}'), "
            f"(SELECT COALESCE(MAX({col}), 1) FROM {table}))"
        ))
    db.commit()


def row_counts(db: Session) -> dict[str, int]:
    return {t: db.execute(text(f"SELECT count(*) FROM {t}")).scalar()
            for t in ("customers", "orders", "payments", "cases", "case_events", "refund_requests", "refunds")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--variant", choices=VARIANTS, default="seeded")
    args = parser.parse_args()
    with db_session.SessionLocal() as db:
        reset_and_seed(db, args.variant)
        print(f"Reset to '{args.variant}':", row_counts(db))
