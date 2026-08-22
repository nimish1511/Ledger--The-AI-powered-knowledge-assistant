"""
Feedback endpoints.

This is the training-signal capture point for the reranker feedback loop
described in the ML requirements: thumbs up/down on an assistant message is
stored alongside which chunks were retrieved for it (via the message's
`retrieval_metadata`), so a future offline job can build (query, chunk,
label) triples for reranker fine-tuning.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.models import Feedback, User
from app.repositories.conversation_repository import ConversationRepository, MessageRepository
from app.schemas.chat import FeedbackCreate, FeedbackRead

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackRead, status_code=status.HTTP_201_CREATED)
async def submit_feedback(data: FeedbackCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    msg_repo = MessageRepository(db)
    message = await msg_repo.get(data.message_id)
    if not message:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message not found.")

    conv_repo = ConversationRepository(db)
    conversation = await conv_repo.get(message.conversation_id, current_user.id)
    if not conversation:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this message.")

    feedback = Feedback(message_id=data.message_id, rating=data.rating, comment=data.comment)
    db.add(feedback)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Feedback already submitted for this message.")
    await db.refresh(feedback)
    return feedback
