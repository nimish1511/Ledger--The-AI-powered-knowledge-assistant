"""
Chat endpoints. Wraps RAGService with conversation persistence: every user
message and assistant reply is stored, and prior turns are passed back into
the RAG pipeline as conversational memory for query rewriting + follow-ups.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.models import User
from app.repositories.content_repository import ChunkRepository
from app.repositories.conversation_repository import ConversationRepository, MessageRepository
from app.schemas.chat import ChatRequest, ChatResponse, ConversationDetail, ConversationRead
from app.services.rag_service import RAGService

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(data: ChatRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    conv_repo = ConversationRepository(db)
    msg_repo = MessageRepository(db)

    if data.conversation_id:
        conversation = await conv_repo.get(data.conversation_id, current_user.id)
        if not conversation:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found.")
    else:
        # Title is a truncated version of the first message — good enough
        # without a separate summarization call.
        title = data.message[:60] + ("..." if len(data.message) > 60 else "")
        conversation = await conv_repo.create(current_user.id, title=title)

    history_msgs = await msg_repo.get_history(conversation.id)
    history = [{"role": m.role, "content": m.content} for m in history_msgs]

    await msg_repo.create(conversation.id, role="user", content=data.message)

    rag_service = RAGService(ChunkRepository(db))
    answer_text, citations, retrieved, latency_ms = await rag_service.answer(current_user.id, data.message, history=history)

    assistant_msg = await msg_repo.create(
        conversation.id,
        role="assistant",
        content=answer_text,
        citations=[c.model_dump(mode="json") for c in citations],
        retrieval_metadata={"latency_ms": latency_ms, "retrieved_chunk_ids": [str(r.chunk_id) for r in retrieved]},
    )
    await conv_repo.touch(conversation)
    await db.commit()

    return ChatResponse(
        conversation_id=conversation.id,
        message_id=assistant_msg.id,
        content=answer_text,
        citations=citations,
        latency_ms=latency_ms,
    )


@router.get("/history", response_model=list[ConversationRead])
async def list_conversations(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    repo = ConversationRepository(db)
    return await repo.list_for_user(current_user.id)


@router.get("/history/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: uuid.UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    repo = ConversationRepository(db)
    conversation = await repo.get(conversation_id, current_user.id, with_messages=True)
    if not conversation:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found.")
    return conversation
