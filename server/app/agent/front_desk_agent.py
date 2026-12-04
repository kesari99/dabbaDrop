from google.adk.agents import LlmAgent
from google.genai import types

from app.agent.billing_specialist import build_billing_specialist
from app.agent.delivery_agent import build_delivery_specialist
from app.agent.prompts import FRONT_DESK_INSTRUCTION
from app.agent.tools.front_desk_tools import (
    after_specialist_handoff,
    before_specialist_handoff,
    open_human_handoff,
    record_issues,
    request_clarification,
)
from app.core.config import settings


def build_front_desk(model=None, delivery_model=None, billing_model=None) -> LlmAgent:
    """Front Desk (Phase 3): identifies issues, delegates to specialists, owns the case.

    The two specialists are single-turn sub-agents, so ADK exposes them to the front desk as
    tools named delivery_specialist and billing_specialist. Every handoff is checked and
    recorded by the before/after tool callbacks. The front desk has no refund tool.
    Each model can be swapped for a scripted model in tests.
    """
    return LlmAgent(
        name="front_desk",
        model=model or settings.gemini_model,
        description="DabbaDrop front desk: splits a complaint into issues and coordinates specialists.",
        instruction=FRONT_DESK_INSTRUCTION,
        tools=[record_issues, open_human_handoff, request_clarification],
        sub_agents=[
            build_delivery_specialist(model=delivery_model),
            build_billing_specialist(model=billing_model),
        ],
        before_tool_callback=before_specialist_handoff,
        after_tool_callback=after_specialist_handoff,
        generate_content_config=types.GenerateContentConfig(temperature=0),
    )
