"""The one customer reply for a case, written from the case record (never by a model).

Facts come from the specialists' verified findings on the case. Any statement that money
moved comes only from refund rows in the ledger that are linked to the case, with their
transaction references. Pure function: no database, no LLM.
"""

from typing import Any

from app.models import Case, RefundRequest, Refunds
from app.utils import format_inr

_ISSUE_LABEL = {
    "duplicate_charge": "the duplicate charge",
    "late_delivery": "the late delivery",
    "cold_food": "the cold food",
    "other": "your request",
}
_COUNT = {2: "two", 3: "three", 4: "four"}


def compose_case_reply(
    *,
    customer_name: str,
    case: Case | None,
    refunds: list[Refunds],
    requests: list[RefundRequest],
    remedy_requested: bool,
    clarification: str | None,
    failed: bool,
    order_not_found: int | None = None,
    payments_unavailable: bool = False,
    earlier_refunds: list[Refunds] = (),
) -> str:
    if failed and (case is None or not case.issues):
        return (f"{customer_name}, sorry, I couldn't finish checking your order just now. "
                "Nothing has been refunded. Please try again in a few minutes.")
    if order_not_found is not None and (case is None or case.order_id is None):
        # Someone else's order and a missing one get the same answer: nothing leaks.
        return (f"{customer_name}, I couldn't find order #{order_not_found} on your account. "
                "Please check the order number and try again.")
    if clarification == "order_number":
        return f"{customer_name}, which order is this about? Please share the order number."
    if clarification == "issue_details":
        return f"{customer_name}, could you tell me what went wrong with your order?"
    if case is None or case.order_id is None:
        return (f"{customer_name}, I couldn't find that order on your account. "
                "Please check the order number and try again.")

    issues = {i["type"]: i for i in case.issues}
    paid = {r.rule: r for r in refunds}  # refunded on this case
    paid_before = {r.rule: r for r in earlier_refunds}  # refunded on an earlier ticket
    parts: list[str] = []

    # Delivery: apology for what the evidence supports, or why the policy doesn't apply.
    late = issues.get("late_delivery")
    cold = issues.get("cold_food")
    late_finding = (late or {}).get("finding") or {}
    was_late = bool(late_finding.get("late_over_30_min"))
    was_cold = bool(cold and cold.get("customer_report"))
    minutes = late_finding.get("minutes_late")
    if was_late and was_cold:
        parts.append(f"I'm sorry your order arrived {minutes} minutes late and cold.")
    elif was_late:
        parts.append(f"I'm sorry your order arrived {minutes} minutes late.")
    elif was_cold:
        parts.append("I'm sorry your order arrived cold.")
    if late and late_finding and not was_late:
        when = "on time" if (minutes or 0) <= 0 else f"{minutes} minutes after the promised time"
        parts.append(f"Your order was delivered {when}, which is within our 30-minute window, "
                     "so the late-delivery refund doesn't apply.")
    if cold and not was_cold and cold.get("status") != "needs_human":
        parts.append("I couldn't record a cold-food report from your message, so I haven't "
                     "applied the cold-food policy.")

    # Billing: what the charges show, and the R1 refund if the ledger has one.
    dup = issues.get("duplicate_charge")
    dup_finding = (dup or {}).get("finding") or {}
    if dup_finding:
        extra = dup_finding.get("extra_charge_inr", 0)
        total = dup_finding.get("order_total_inr")
        if extra > 0:
            found = (f"I found a second {format_inr(total)} charge" if extra == total
                     else f"I found {format_inr(extra)} in extra charges")
            parts.append(f"{found} and refunded it." if "R1" in paid else f"{found}.")
        else:
            parts.append(f"I checked the charges: you paid {format_inr(dup_finding.get('net_paid_inr', 0))} "
                         f"for a {format_inr(total)} order, so there's no duplicate charge.")

    # R2 refund, totals and references: only from ledger rows.
    if "R2" in paid:
        also = "I also refunded" if "R1" in paid else "I've refunded"
        parts.append(f"{also} {format_inr(paid['R2'].amount_inr)} under our late-or-cold policy.")
    if len(refunds) > 1:
        count = _COUNT.get(len(refunds), str(len(refunds)))
        parts.append(f"The {count} refunds total {format_inr(sum(r.amount_inr for r in refunds))}.")
    if refunds:
        refs = ", ".join(f"{r.txn_reference} ({r.rule})" for r in refunds)
        parts.append(f"Reference{'s' if len(refunds) > 1 else ''}: {refs}.")

    # A repeat complaint: what was already refunded on an earlier ticket, with the references.
    if earlier_refunds:
        lines = " and ".join(
            f"{format_inr(r.amount_inr)} under {r.rule} (ref {r.txn_reference})" for r in earlier_refunds
        )
        total = sum(r.amount_inr for r in earlier_refunds)
        tail = f", {format_inr(total)} in total" if len(earlier_refunds) > 1 else ""
        parts.append(f"Already refunded on an earlier ticket: {lines}{tail}.")
        if not refunds:
            parts.append("Nothing new has been refunded.")

    # Requests waiting for a person, and remedies not yet asked for.
    for req in requests:
        if req.status in ("pending_approval", "pending_review") and req.total_inr > 0:
            step = "approval" if req.status == "pending_approval" else "a review"
            parts.append(f"Your refund of {format_inr(req.total_inr)} needs {step} from our team "
                         "before it can be paid. Nothing has been refunded yet.")
        elif req.status == "rejected":
            parts.append(f"Our team reviewed your refund request of {format_inr(req.total_inr)} and "
                         "declined it. Nothing has been refunded.")
        elif req.status == "stale":
            parts.append("Your order's records changed after the refund was proposed, so it wasn't "
                         "paid; a teammate will look at it again.")
    eligible = _eligible_unpaid(case, {**paid_before, **paid})
    if eligible and not remedy_requested and not requests:
        parts.append("I haven't issued a refund. If you'd like this put right, ask me to refund it.")

    # Payment records couldn't be read: say what is unknown; nothing is assumed to be ₹0.
    if payments_unavailable and not refunds:
        parts.append(f"I couldn't access the payment records for order #{case.order_id} right now, so I "
                     "can't verify the charges or pay a refund yet. Nothing has been refunded; a "
                     "teammate will follow up once the records are available.")

    # Issues with a person.
    for issue in case.issues:
        if payments_unavailable and issue["status"] == "needs_human" and issue["type"] != "other":
            continue  # already explained above
        if issue["status"] == "needs_human" and not _covered_by_request(issue, requests):
            parts.append(f"I've passed {_ISSUE_LABEL[issue['type']]} to a teammate. "
                         "Nothing has been paid for it yet.")

    if not parts:
        parts.append("I've looked into your order.")
    text = " ".join(parts)
    if not text.startswith(("I ", "I'")):
        text = text[0].lower() + text[1:]  # "Harry, your order..." not "Harry, Your order..."
    return f"{customer_name}, {text}"


def _eligible_unpaid(case: Case, paid: dict[str, Any]) -> bool:
    for issue in case.issues:
        rec = issue.get("recommendation")
        if rec in ("R1", "R2") and rec not in paid:
            return True
    return False


def _covered_by_request(issue: dict, requests: list[RefundRequest]) -> bool:
    """A needs_human issue whose remedy is already described by a pending refund request."""
    return issue["type"] != "other" and any(
        r.status in ("pending_approval", "pending_review") and r.total_inr > 0 for r in requests
    )
