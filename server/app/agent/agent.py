from google.adk.agents import LlmAgent
from google.genai import types

from app.agent.prompts import BILLING_AGENT_INSTRUCTION
from app.agent.tools.order_tools import get_order_details
from app.agent.tools.payment_tools import get_payment_details
from app.agent.tools.refund_tools import submit_refund_request
from app.core.config import settings
from app.schemas import BillingFinding


def build_billing_agent(model=None) -> LlmAgent:
    """The Billing Agent: one agent, two read-only lookups and one refund request tool.

    It has no database access of its own; everything goes through the tools, and the
    refund tool hands off to a fixed workflow that decides every amount and limit.
    `model` can be swapped for a fake model in tests.
    """
    return LlmAgent(
        name="dabbadrop_billing_agent",
        model=model or settings.gemini_model,
        description="Investigates whether a DabbaDrop order was charged more than once and requests policy refunds.",
        instruction=BILLING_AGENT_INSTRUCTION,
        tools=[get_order_details, get_payment_details, submit_refund_request],
        output_schema=BillingFinding,
        generate_content_config=types.GenerateContentConfig(temperature=0),
    )


billing_agent = build_billing_agent()
