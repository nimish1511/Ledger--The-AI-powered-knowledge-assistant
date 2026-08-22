"""Pydantic schemas for query/chat/feedback endpoints."""
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.models import FeedbackRating


class Citation(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    source_url: str | None
    snippet: str  # short excerpt shown to the user alongside the citation


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)
    source_type_filter: list[str] | None = None
    document_id_filter: list[uuid.UUID] | None = None


class RetrievedChunk(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    content: str
    vector_score: float
    bm25_score: float
    rerank_score: float | None = None


class QueryResponse(BaseModel):
    results: list[RetrievedChunk]
    query_rewritten: str | None = None
    latency_ms: float


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None  # None => start a new conversation
    stream: bool = False


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    role: str = "assistant"
    content: str
    citations: list[Citation]
    latency_ms: float


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    citations: list[Any]
    created_at: datetime


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationRead):
    messages: list[MessageRead]


class FeedbackCreate(BaseModel):
    message_id: uuid.UUID
    rating: FeedbackRating
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    message_id: uuid.UUID
    rating: FeedbackRating
    comment: str | None
    created_at: datetime
