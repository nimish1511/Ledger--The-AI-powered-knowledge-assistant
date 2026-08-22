"""
Analytics endpoint: aggregate usage/quality stats for the current user —
document counts, query volume, feedback ratio. Deliberately simple SQL
aggregates rather than a separate analytics warehouse, appropriate for a
single-tenant-per-user personal assistant rather than a multi-tenant SaaS
with heavy BI needs.
"""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.models import Conversation, Document, Feedback, FeedbackRating, Message, User

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("")
async def get_analytics(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    doc_count = (
        await db.execute(select(func.count(Document.id)).where(Document.user_id == current_user.id, Document.deleted_at.is_(None)))
    ).scalar_one()

    indexed_count = (
        await db.execute(
            select(func.count(Document.id)).where(
                Document.user_id == current_user.id, Document.deleted_at.is_(None), Document.is_indexed.is_(True)
            )
        )
    ).scalar_one()

    conversation_count = (await db.execute(select(func.count(Conversation.id)).where(Conversation.user_id == current_user.id))).scalar_one()

    message_count = (
        await db.execute(
            select(func.count(Message.id))
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.user_id == current_user.id, Message.role == "assistant")
        )
    ).scalar_one()

    feedback_counts = (
        await db.execute(
            select(Feedback.rating, func.count(Feedback.id))
            .join(Message, Message.id == Feedback.message_id)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.user_id == current_user.id)
            .group_by(Feedback.rating)
        )
    ).all()
    feedback_map = {rating.value: count for rating, count in feedback_counts}

    return {
        "documents_total": doc_count,
        "documents_indexed": indexed_count,
        "conversations_total": conversation_count,
        "assistant_messages_total": message_count,
        "feedback_up": feedback_map.get(FeedbackRating.UP.value, 0),
        "feedback_down": feedback_map.get(FeedbackRating.DOWN.value, 0),
    }
