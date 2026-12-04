from google.adk.agents import LlmAgent
from google.genai import types

from app.agent.prompts import BILLING_SPECIALIST_INSTRUCTION
from app.agent.tools.billing_tools import get_billing_record, submit_case_refund
from app.core.config import settings
from app.schemas import SpecialistHandoff


def build_billing_specialist(model=None) -> LlmAgent:
    """Billing Specialist (Phase 3): charges, prior refunds, and one combined refund ticket.

    Runs as a single-turn sub-agent of the front desk. Its refund tool takes no rules or
    amounts from the model: the ticket is built from the case's verified findings and the
    Phase 2 workflow recomputes every amount. `model` can be swapped for a scripted model.
    """
    return LlmAgent(
        name="billing_specialist",
        model=model or settings.gemini_model,
        mode="single_turn",
        description=(
            "Billing specialist. Hand it duplicate_charge issues by issue ID, after the delivery "
            "specialist has finished any delivery issues. It reads charges and prior refunds and "
            "submits one combined refund ticket (R1 and R2) to the guarded refund workflow."
        ),
        instruction=BILLING_SPECIALIST_INSTRUCTION,
        input_schema=SpecialistHandoff,
        tools=[get_billing_record, submit_case_refund],
        generate_content_config=types.GenerateContentConfig(temperature=0),
    )
