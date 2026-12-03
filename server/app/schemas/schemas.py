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
    decision: Literal["approve", "reject"]
    # Demo only: replace with the signed-in reviewer from your auth dependency.
    reviewer_id: str = Field(min_length=1, max_length=64)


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
    status: str
    lines: list[dict[str, Any]]
    total_inr: int
    decided_by: str | None
    created_at: datetime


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
