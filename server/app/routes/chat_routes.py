from fastapi import APIRouter

from app.controllers import chat_controller
from app.schemas import ChatRequest, ChatResponse

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest):
    """Send one customer message to Dabbu, the Billing Agent."""
    return await chat_controller.handle_chat(body)
