from app.schemas import ChatRequest, ChatResponse
from app.services.investigation_service import run_billing_investigation


async def handle_chat(body: ChatRequest) -> ChatResponse:
    result = await run_billing_investigation(
        user_message=body.message,
        customer_id=body.customer_id,
    )
    return ChatResponse(
        content=result.finding.customer_reply,
        finding=result.finding,
        trace=result.trace,
        stopping_reason=result.stopping_reason,
        error=result.error,
        refunds=result.refunds,
        policy_override_attempt=result.policy_override_attempt,
    )
