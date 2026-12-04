"""Every Pydantic schema in the app: API request/response bodies and the agent's typed output.

Sections: common · health · customers/orders/payments · refunds · agent · chat · dev.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


# --------------------------------------------------------------------------------------
# Common
# --------------------------------------------------------------------------------------
class ORMModel(BaseModel):
    """Base for responses built straight from SQLAlchemy objects."""

    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------------------
# Health
# --------------------------------------------------------------------------------------
class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["connected", "unreachable"]


# --------------------------------------------------------------------------------------
# Customers, orders, payments
# --------------------------------------------------------------------------------------
class CustomerOut(ORMModel):
    customer_id: int
    name: str
    created_at: datetime


class OrderOut(ORMModel):
    order_id: int
    customer_id: int
    total_inr: int
    promised_at: datetime | None
    delivered_at: datetime | None
    note: str | None
    created_at: datetime


class PaymentOut(ORMModel):
    payment_id: int
    order_id: int
    kind: Literal["charge", "reversal"]
    amount_inr: int
    ref_payment_id: int | None
    created_at: datetime


# --------------------------------------------------------------------------------------
# Refunds
# --------------------------------------------------------------------------------------
RefundStatus = Literal[
    "issued",  # money moved; txn references returned
    "already_issued",  # a replay: the original refund is returned, nothing new is paid
    "pending_approval",  # over the per-ticket limit; a person must approve
    "pending_review",  # the daily limit would be exceeded; a person must review
    "needs_human",  # a remedy the workflow may not pay automatically
    "no_eligible_refund",  # nothing is owed under the policy
    "blocked",  # ownership could not be verified
    "unavailable",  # payment records could not be read, so nothing was paid
    "rejected",  # a person declined the request
    "stale",  # the ledger changed after the proposal; a new request is needed
]


class RefundLine(BaseModel):
    """One refund entry as reported back to the caller."""

    rule: str
    amount_inr: int
    txn_ref: str
    order_id: int | None = None
    payment_id: int | None = None


class RefundOutcome(BaseModel):
    """What the refund workflow returned for one request or decision."""

    status: RefundStatus
    customer_reply: str
    request_id: int | None = None
    amount_inr: int | None = None
    refunds: list[RefundLine] = Field(default_factory=list)


class RefundDecisionRequest(BaseModel):
    """A reviewer's decision. Who the reviewer is comes from the X-Reviewer-Token header."""

    decision: Literal["approve", "reject"]
    # The total the reviewer is deciding on. If the proposal changed, the decision is refused.
    expected_total_inr: int = Field(ge=0)


class LedgerEntryOut(ORMModel):
    """A row in the refunds ledger. A row exists only if money moved."""

    refund_id: int
    request_id: int | None
    customer_id: int
    order_id: int
    payment_id: int | None
    rule: str
    amount_inr: int
    txn_ref: str = Field(validation_alias="txn_reference")
    created_at: datetime


class RefundRequestOut(ORMModel):
    request_id: int
    customer_id: int
    order_id: int
    case_id: int | None = None
    status: str
    lines: list[dict[str, Any]]
    total_inr: int
    decided_by: str | None
    created_at: datetime


# --------------------------------------------------------------------------------------
# Cases (Phase 3): one ticket, its issues, and the history of who did what
# --------------------------------------------------------------------------------------
IssueType = Literal["duplicate_charge", "late_delivery", "cold_food", "other"]
IssueStatus = Literal[
    "open",  # identified, not yet handed to anyone
    "assigned",  # handed to a specialist
    "investigated",  # the specialist returned a finding
    "resolved",  # has an outcome
    "needs_human",  # handed to the human reviewer
    "waiting_customer",  # the front desk asked the customer for more information
]
CaseAgent = Literal[
    "front_desk",
    "delivery_specialist",
    "billing_specialist",
    "refund_workflow",
    "human_reviewer",
    "system",
]
CaseStatus = Literal["open", "in_progress", "waiting_customer", "waiting_human", "resolved"]


class CaseIssue(BaseModel):
    issue_id: str  # "I1", "I2", ... unique within the case
    type: IssueType
    status: IssueStatus = "open"
    assigned_to: CaseAgent | None = None
    owner: str | None = None  # a named person who took ownership
    customer_text: str | None = None  # the customer's own words for this issue
    customer_report: str | None = None  # recorded food-quality report (cold food)
    finding: dict[str, Any] | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    recommendation: str | None = None  # e.g. "R1", "R2", "none"
    outcome: str | None = None


class CaseOut(ORMModel):
    case_id: int
    customer_id: int
    order_id: int | None
    status: CaseStatus
    issues: list[CaseIssue]
    created_at: datetime
    updated_at: datetime


class CaseEventOut(ORMModel):
    event_id: int
    case_id: int
    agent: str
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


class HandoffPacket(BaseModel):
    """What travels with every handoff between the front desk and a specialist."""

    case_id: int
    customer_id: int  # verified: comes from the session, never from a model
    order_id: int | None  # verified as belonging to the customer
    issues: list[CaseIssue]  # the issues assigned in this handoff
    evidence_refs: list[str]
    findings: list[dict[str, Any]]
    action_status: str
    next_owner: CaseAgent


class ReportedIssue(BaseModel):
    """One problem the front desk found in the customer's message."""

    type: IssueType = Field(description="duplicate_charge, late_delivery, cold_food or other.")
    customer_text: str = Field(
        min_length=1,
        max_length=300,
        description="The customer's own words for this problem, copied from their message.",
    )


class SpecialistHandoff(BaseModel):
    """The front desk's call to a specialist: which issues on the case it should handle.

    The case, customer and order are not part of it: they come from the session.
    """

    issue_ids: list[str] = Field(
        min_length=1,
        description='Issue IDs from the case to hand over, e.g. ["I2", "I3"].',
    )


class CaseRecordOut(BaseModel):
    """Everything about one case: issues, history, refund requests and refunds paid."""

    case: CaseOut
    events: list[CaseEventOut]
    refund_requests: list["RefundRequestOut"]
    refunds: list["LedgerEntryOut"]


# --------------------------------------------------------------------------------------
# Agent (the Billing Agent's typed output and the investigation result)
# --------------------------------------------------------------------------------------
class BillingFinding(BaseModel):
    """What the Billing Agent must return (enforced as ADK's output_schema)."""

    # order_id and extra_charge_inr default to None because ADK drops null values from
    # the structured answer; an omitted field must mean "unknown", not "invalid".
    order_id: int | None = Field(
        default=None,
        description="The order being investigated. Leave out if the customer has not given an order ID.",
    )
    finding: Literal["duplicate_charge", "no_duplicate", "inconclusive"] = Field(
        description="duplicate_charge, no_duplicate, or inconclusive if records could not be verified."
    )
    extra_charge_inr: int | None = Field(
        default=None,
        description=(
            "Verified extra charge in INR. Use 0 when the records confirm no duplicate. "
            "Leave out (null) when the amount cannot be verified."
        ),
    )
    evidence_refs: list[str] = Field(
        default_factory=list,
        description="Records used as evidence, written as order:<order_id> and payment:<payment_id>.",
    )
    customer_reply: str = Field(
        min_length=1,
        description="Clear customer-facing reply based only on verified records.",
    )

    @model_validator(mode="after")
    def _check_amount_matches_finding(self) -> "BillingFinding":
        # An unknown amount must be null, never 0.
        if self.finding == "duplicate_charge":
            if self.extra_charge_inr is None or self.extra_charge_inr <= 0:
                raise ValueError("duplicate_charge needs a positive extra_charge_inr")
        elif self.finding == "no_duplicate":
            if self.extra_charge_inr != 0:
                raise ValueError("no_duplicate needs extra_charge_inr == 0")
        elif self.extra_charge_inr is not None:
            raise ValueError("inconclusive needs extra_charge_inr == null")
        return self


StoppingReason = Literal[
    "completed",  # both lookups succeeded and the finding was verified
    "needs_more_info",  # customer ID or order number missing; no tools were called
    "lookup_failed",  # an order/payment lookup was not_found / unavailable
    "llm_call_limit",  # hit the LLM-call ceiling
    "invalid_output",  # model never produced a valid BillingFinding
    "verification_failed",  # finding contradicted the records the tools returned
    "agent_error",  # unexpected failure (e.g. model/API error)
    # How a refund request ended (decided by the refund service, never by the model)
    "refund_issued",  # money moved; a transaction reference exists
    "pending_approval",  # over 500 INR on one ticket; waiting for a person, nothing written
    "pending_review",  # daily limit would be exceeded; waiting for a person, nothing written
    "needs_human",  # a remedy the agent may not pay (goodwill, specific amount)
    "refund_declined",  # blocked, nothing owed, or the ledger was unavailable
]


class TraceEntry(BaseModel):
    """One tool call made by the agent, with what it returned."""

    agent: str | None = None  # which agent made the call (Phase 3: front desk or a specialist)
    tool_name: str
    args: dict[str, Any] = Field(default_factory=dict)
    status: str
    result: dict[str, Any] = Field(default_factory=dict)


class InvestigationResult(BaseModel):
    finding: BillingFinding
    trace: list[TraceEntry]
    stopping_reason: StoppingReason
    error: str | None = None  # technical cause, set only when the agent itself failed
    # What the refund service returned for each submit_refund_request call.
    refunds: list[dict[str, Any]] = Field(default_factory=list)
    # True when the message tried to change policy; the attempt was ignored.
    policy_override_attempt: bool = False


# --------------------------------------------------------------------------------------
# Chat
# --------------------------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    # Optional. If left out, the customer can type their ID in the message.
    customer_id: int | None = None


class ChatResponse(BaseModel):
    role: Literal["assistant"] = "assistant"
    content: str  # the customer-facing reply
    finding: BillingFinding
    trace: list[TraceEntry]
    stopping_reason: StoppingReason
    error: str | None = None
    refunds: list[RefundOutcome] = Field(default_factory=list)
    policy_override_attempt: bool = False


class CaseChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    customer_id: int | None = None  # the signed-in customer (demo: chosen in the UI)
    case_id: int | None = None  # continue an existing case; omit to open a new one


CaseStoppingReason = Literal[
    "completed",  # every issue has an outcome or a named owner
    "needs_more_info",  # the front desk asked the customer a question
    "waiting_human",  # at least one issue is with the human reviewer
    "llm_call_limit",  # hit the model-call ceiling; open issues were handed to a person
    "agent_error",  # the model or its API failed; open issues were handed to a person
]


class CaseChatResponse(BaseModel):
    role: Literal["assistant"] = "assistant"
    content: str  # the one customer reply, written from the case record
    case_id: int | None
    case: CaseOut | None
    trace: list[TraceEntry]  # every tool call, with the agent that made it
    refunds: list[LedgerEntryOut]  # refund entries linked to this case (txn references)
    refund_requests: list[RefundRequestOut]
    stopping_reason: CaseStoppingReason
    error: str | None = None
    policy_override_attempt: bool = False


# --------------------------------------------------------------------------------------
# Dev (demo-only helpers)
# --------------------------------------------------------------------------------------
ResetVariant = Literal["seeded", "single_charge", "daily_limit"]


class ResetRequest(BaseModel):
    variant: ResetVariant = "seeded"


class ResetResponse(BaseModel):
    variant: ResetVariant
    rows: dict[str, int]
    payment_lookup_unavailable: bool


class FaultsState(BaseModel):
    payment_lookup_unavailable: bool
