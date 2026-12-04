from google.adk.agents import LlmAgent
from google.genai import types

from app.agent.prompts import DELIVERY_SPECIALIST_INSTRUCTION
from app.agent.tools.delivery_tools import get_delivery_record, record_food_quality_report
from app.core.config import settings
from app.schemas import SpecialistHandoff


def build_delivery_specialist(model=None) -> LlmAgent:
    """Order and Delivery Specialist (Phase 3): delivery evidence and an R2 recommendation.

    Runs as a single-turn sub-agent of the front desk: it receives a SpecialistHandoff
    (the issue IDs), does its work with its own tools, and returns a short summary. It has no
    refund tool. `model` can be swapped for a scripted model in tests.
    """
    return LlmAgent(
        name="delivery_specialist",
        model=model or settings.gemini_model,
        mode="single_turn",
        description=(
            "Order and delivery specialist. Hand it late_delivery and cold_food issues by "
            "issue ID. It reads the delivery record, records the customer's food-quality "
            "report and recommends whether R2 applies. It cannot issue refunds."
        ),
        instruction=DELIVERY_SPECIALIST_INSTRUCTION,
        input_schema=SpecialistHandoff,
        tools=[get_delivery_record, record_food_quality_report],
        generate_content_config=types.GenerateContentConfig(temperature=0),
    )
