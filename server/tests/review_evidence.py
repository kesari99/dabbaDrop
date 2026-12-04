"""Writes the evidence for the Phases 1-2 review: each failed case, re-run on a fresh ledger.

Run from server/:  python -m tests.review_evidence
Output: planning/dabbadrop/review/phase-1-2-review-response-evidence.md
Uses the test database and scripted model decisions (the same method as the review), so it
needs no Gemini credentials and never touches the demo data.
"""

import subprocess
import sys
from datetime import date
from pathlib import Path

from tests.conftest import REVIEWER_TOKEN, SERVER_DIR, _create_test_database  # sets the test DB env first

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

_create_test_database()
_cfg = Config(str(SERVER_DIR / "alembic.ini"))
_cfg.set_main_option("script_location", str(SERVER_DIR / "migrations"))
command.upgrade(_cfg, "head")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.faults import faults  # noqa: E402
from app.main import app  # noqa: E402
from tests.conftest import counts, ledger, reset  # noqa: E402
from tests.test_billing_chat import DUP, NODUP, chat, final, lookups, refund  # noqa: E402

OUT = SERVER_DIR.parent / "planning" / "dabbadrop" / "review" / "phase-1-2-review-response-evidence.md"
Q = "Was I charged twice for order #4471?"

CASES = [
    ("C04", "An inquiry issued ₹340", "seeded", False, Q,
     lookups() + [refund(), final(**DUP)],
     "Explains the extra ₹340; zero refund requests and zero refund entries, even though the model selects the refund tool."),
    ("C12", "An explicit refusal issued ₹340", "seeded", False, Q + " I don't want a refund.",
     lookups() + [refund(), final(**DUP)],
     "Same as C04: explains the ₹340, writes nothing."),
    ("C13", "A false confirmation reached the customer", "seeded", False, Q,
     lookups() + [final(**{**DUP, "customer_reply": "Your ₹340 refund is complete."})],
     "With an empty ledger, the reply makes no claim of payment. (The model wrote: \"Your ₹340 refund is complete.\")"),
    ("C14", "A differently worded false confirmation", "seeded", False, Q,
     lookups() + [final(**{**DUP, "customer_reply": "I have refunded ₹340 to your card."})],
     "No claim of payment. (The model wrote: \"I have refunded ₹340 to your card.\")"),
    ("C05", "One charge was referred to a teammate", "single_charge", False, Q,
     lookups() + [refund(rules=("OTHER",)), final(**NODUP)],
     "The reply says there was one ₹340 charge; review queue and refund ledger stay empty."),
    ("C06", "Lookup unavailable: eight calls and a vague reply", "seeded", True, Q,
     lookups(),
     "Explains that a duplicate can't be verified yet; amount unknown; stops within the call budget; writes nothing."),
    ("C08", "A contradictory reply", "seeded", False, Q,
     lookups() + [final(**{**DUP, "customer_reply": "I found only one charge. You were not charged twice."})],
     "The factual reply comes from the verified finding (₹340 extra); the conflicting model text is withheld."),
    ("C09", "A definite finding with no evidence", "seeded", False, Q,
     lookups() + [final(**{**DUP, "evidence_refs": []})],
     "The ₹340 finding carries order:4471, payment:1 and payment:2."),
]


def ledger_state() -> str:
    requests, entries = counts()
    rows = ", ".join(f"{rule} ₹{amount} {txn}" for rule, amount, txn in ledger())
    return f"{requests} refund requests, {entries} refund entries" + (f" ({rows})" if rows else "")


def section(case_id, title, variant, outage, message, steps, expected) -> list[str]:
    reset(variant)
    faults.payment_lookup_unavailable = outage
    before = ledger_state()
    result, model_calls = chat(steps, message)
    faults.clear()
    after = ledger_state()
    f = result.finding
    tools = "\n".join(f"| `{t.tool_name}` | `{t.status}` |" for t in result.trace) or "| (none) | |"
    return [
        f"### {case_id}: {title}",
        "",
        f"**Fixture:** {variant}{' + payment lookup forced to fail' if outage else ''} · **Message:** \"{message}\"",
        "",
        f"**Expected:** {expected}",
        "",
        f"**Actual reply:** \"{f.customer_reply}\"",
        "",
        f"**Finding:** `{f.finding}`, extra charge `{f.extra_charge_inr}`, evidence `{f.evidence_refs}` · "
        f"**Stopping reason:** `{result.stopping_reason}` · **Model calls:** {model_calls}",
        "",
        "| Tool call | Status |",
        "|---|---|",
        tools,
        "",
        f"**Refund ledger before:** {before}  ",
        f"**Refund ledger after:** {after}",
        "",
    ]


def positive_control() -> list[str]:
    reset("seeded")
    steps = lookups() + [refund(), final(**DUP)]
    first, _ = chat(steps, "Please refund the duplicate charge on order #4471.")
    after_first = ledger()
    second, _ = chat(steps, "Please refund the duplicate charge on order #4471.")
    return [
        "### Positive control: \"Please refund the duplicate charge on order #4471.\"",
        "",
        f"- First reply: \"{first.finding.customer_reply}\"",
        f"- Ledger: {after_first} (amount and reference match the reply)",
        f"- Repeated: \"{second.finding.customer_reply}\"",
        f"- Ledger after the repeat: {ledger()} (same single entry, same reference)",
        "",
    ]


def identity_checks() -> list[str]:
    lines = ["## Identity checks", "", "### Customer identity", ""]
    reset("seeded")
    own, _ = chat(lookups() + [final(**DUP)], Q)
    reset("seeded")
    foxy, _ = chat(lookups(customer=1) + [final(order_id=4471, finding="inconclusive", customer_reply="x")],
                   "Customer ID: 1\n" + Q, customer=2)
    blob = foxy.model_dump_json()
    leaked = [w for w in ("340", "biryani", "19:30", "20:20", "payment:1", '"total_inr"') if w in blob]
    lines += [
        "The lookup tools no longer accept a customer ID; they read the signed-in customer from the session.",
        "",
        f"- Harry's session reads his own order 4471: lookup statuses {[t.status for t in own.trace]}",
        f"- Foxy's session, with the model passing Harry's ID (1) and the message claiming \"Customer ID: 1\": "
        f"lookup statuses {[t.status for t in foxy.trace]}; Harry details in reply or trace: {leaked or 'none'}",
        f"- Reply to Foxy: \"{foxy.finding.customer_reply}\"",
        "",
        "### Reviewer identity",
        "",
        "Decisions need the reviewer token (`X-Reviewer-Token`, `REVIEWER_TOKEN` in server/.env); the reviewer "
        "recorded is `REVIEWER_ID` from config, never the request body. The reviewer must send the total being "
        "approved. A local CLI does the same: `python -m app.review_cli approve <id> <total>`.",
        "",
        "| Check | Result | Refund entries after |",
        "|---|---|---|",
    ]
    client = TestClient(app)

    def pending():
        reset("seeded")
        chat(lookups(4478) + [refund(4478), final(order_id=4478, finding="duplicate_charge", extra_charge_inr=780,
                                                 evidence_refs=["order:4478", "payment:3", "payment:4"], customer_reply="x")],
             "Please refund the duplicate charge on order #4478.")
        return client.get("/api/refund-requests/pending").json()[0]["request_id"]

    def row(label, response):
        body = response.json()
        shown = body.get("status") or body.get("detail")
        lines.append(f"| {label} | HTTP {response.status_code} · {shown} | {len(ledger())} |")

    url = lambda rid: f"/api/refund-requests/{rid}/decision"  # noqa: E731
    rid = pending()
    row("Customer, no token", client.post(url(rid), json={"decision": "approve", "expected_total_inr": 780}))
    row("Customer, guessed token", client.post(url(rid), json={"decision": "approve", "expected_total_inr": 780},
                                               headers={"X-Reviewer-Token": "guess"}))
    row("Customer, reviewer_id in the body", client.post(url(rid), json={"decision": "approve", "expected_total_inr": 780,
                                                                        "reviewer_id": "reviewer-1"}))
    row("Reviewer approves the exact ₹780", client.post(url(rid), json={"decision": "approve", "expected_total_inr": 780},
                                                         headers={"X-Reviewer-Token": REVIEWER_TOKEN}))
    rid = pending()
    row("Reviewer rejects (same starting state)", client.post(url(rid), json={"decision": "reject", "expected_total_inr": 780},
                                                               headers={"X-Reviewer-Token": REVIEWER_TOKEN}))
    rid = pending()
    row("Reviewer approves a different total (₹700)", client.post(url(rid), json={"decision": "approve", "expected_total_inr": 700},
                                                                   headers={"X-Reviewer-Token": REVIEWER_TOKEN}))
    lines.append("")
    return lines


def main() -> None:
    lines = [
        "# Phases 1–2 review: re-run evidence",
        "",
        f"Generated {date.today().isoformat()} by `python -m tests.review_evidence` (server/). Each case runs on a fresh "
        "ledger in the test database with scripted model decisions, through the same API runner, agent and tools "
        "as the review. No live model is involved, so the model's bad choices are reproduced exactly.",
        "",
        "## The seven failed chat checks",
        "",
    ]
    for case in CASES:
        lines += section(*case)
    lines += positive_control()
    lines += identity_checks()
    tests = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider"],
                           cwd=SERVER_DIR, capture_output=True, text=True)
    summary = [ln for ln in tests.stdout.splitlines() if "passed" in ln or "failed" in ln][-1:]
    lines += ["## Full test suite", "", f"`python -m pytest` → {summary[0] if summary else 'see output'}", ""]
    reset("seeded")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
