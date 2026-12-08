from typing import Protocol

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


class ChatResult(Protocol):
    reply: str
    status: str
    actions: tuple[str, ...]


class ChatAssistant(Protocol):
    def handle(self, conversation_id: str, message: str) -> ChatResult: ...


class ChatRequest(BaseModel):
    conversation_id: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9._-]+$",
    )
    message: str = Field(min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    status: str
    actions: list[str]


def create_app(assistant: ChatAssistant) -> FastAPI:
    app = FastAPI(title="Group 80 Appointment Booking Assistant")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        if not request.message.strip():
            raise HTTPException(status_code=422, detail="Message must not be blank.")

        result = assistant.handle(request.conversation_id, request.message)
        return ChatResponse(
            conversation_id=request.conversation_id,
            reply=result.reply,
            status=result.status,
            actions=list(result.actions),
        )

    return app
