"""
Search endpoint: pure retrieval (hybrid search + rerank) without LLM
generation. Useful for a "search results" UI view, and for debugging/tuning
the retrieval pipeline independently of prompt/generation quality.
"""
import time

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.models import User
from app.repositories.content_repository import ChunkRepository
from app.schemas.chat import QueryRequest, QueryResponse
from app.services.rag_service import RAGService

router = APIRouter(tags=["search"])


@router.post("/query", response_model=QueryResponse)
async def query(data: QueryRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    start = time.perf_counter()
    rag_service = RAGService(ChunkRepository(db))
    top_k = data.top_k or settings.RERANK_TOP_K
    results = await rag_service.retrieve(current_user.id, data.query, vector_top_k=settings.RETRIEVAL_TOP_K, final_top_k=top_k)
    latency_ms = (time.perf_counter() - start) * 1000
    return QueryResponse(results=results, latency_ms=latency_ms)
