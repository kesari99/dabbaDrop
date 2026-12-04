"""Local reviewer CLI: decide refund requests as the configured reviewer (REVIEWER_ID).

Run from server/:
    python -m app.review_cli list
    python -m app.review_cli approve <request_id> <total_inr>
    python -m app.review_cli reject  <request_id> <total_inr>

<total_inr> is the proposal you are deciding on. If the request no longer matches it, the
decision is refused and nothing is written.
"""

import argparse
import sys

from app.core.config import settings
from app.core.exceptions import AppError
from app.database import session as db_session
from app.services import refund_service


def _list() -> None:
    with db_session.SessionLocal() as db:
        rows = refund_service.list_pending_approvals(db)
    if not rows:
        print("No requests pending approval.")
    for r in rows:
        lines = ", ".join(f"{line['rule']} ₹{line['amount_inr']}" for line in r.lines)
        print(f"#{r.request_id}  customer {r.customer_id}  order {r.order_id}  ₹{r.total_inr}  [{lines}]")


def _decide(decision: str, request_id: int, total_inr: int) -> int:
    try:
        with db_session.SessionLocal() as db:
            outcome = refund_service.decide_refund_request(
                db, request_id, decision, settings.reviewer_id, total_inr
            )
    except AppError as exc:
        print(f"Refused: {exc.detail}")
        return 1
    print(f"{outcome['status']}: {outcome['customer_reply']}  (decided by {settings.reviewer_id})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="requests pending approval")
    for name in ("approve", "reject"):
        p = sub.add_parser(name)
        p.add_argument("request_id", type=int)
        p.add_argument("total_inr", type=int, help="the proposal total you are deciding on")
    args = parser.parse_args()
    if args.command == "list":
        _list()
        return 0
    return _decide(args.command, args.request_id, args.total_inr)


if __name__ == "__main__":
    sys.exit(main())
