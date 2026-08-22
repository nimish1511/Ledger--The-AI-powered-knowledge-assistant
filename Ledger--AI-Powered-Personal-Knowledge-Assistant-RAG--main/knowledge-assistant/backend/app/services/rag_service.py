"""
RAG orchestration service.

Pipeline: query rewrite -> embed -> vector search + BM25 search (parallel) ->
merge/dedupe -> cross-encoder rerank -> prompt construction -> LLM generation
-> citation extraction -> logging.

This is the central piece that ties the ML components (embeddings, reranker,
LLM) to the data layer (ChunkRepository) and is what both /query and /chat
endpoints call into.
"""
import time
import uuid

from app.repositories.content_repository import ChunkRepository
from app.schemas.chat import Citation, RetrievedChunk
from app.services.embedding_service import get_embedding_service
from app.services.llm_service import get_llm_service
from app.services.reranker_service import get_reranker_service


class RAGService:
    def __init__(self, chunk_repo: ChunkRepository):
        self.chunk_repo = chunk_repo
        self.embedding_service = get_embedding_service()
        self.reranker_service = get_reranker_service()
        self.llm_service = get_llm_service()

    async def retrieve(
        self,
        user_id: uuid.UUID,
        query: str,
        vector_top_k: int = 20,
        final_top_k: int = 5,
    ) -> list[RetrievedChunk]:
        """Hybrid retrieve + rerank. Returns final_top_k chunks ranked by cross-encoder score."""
        query_vector = self.embedding_service.embed_query(query)

        vector_results = await self.chunk_repo.vector_search(user_id, query_vector, vector_top_k)
        bm25_results = await self.chunk_repo.bm25_search(user_id, query, vector_top_k)

        # Merge by chunk id, keeping best score from each method for transparency/debugging.
        merged: dict[uuid.UUID, dict] = {}
        for chunk, score in vector_results:
            merged[chunk.id] = {"chunk": chunk, "vector_score": score, "bm25_score": 0.0}
        for chunk, score in bm25_results:
            if chunk.id in merged:
                merged[chunk.id]["bm25_score"] = score
            else:
                merged[chunk.id] = {"chunk": chunk, "vector_score": 0.0, "bm25_score": score}

        if not merged:
            return []

        candidates = list(merged.values())
        rerank_input = [c["chunk"].content for c in candidates]
        reranked = self.reranker_service.rerank(query, rerank_input, top_k=final_top_k)

        results: list[RetrievedChunk] = []
        for idx, rerank_score in reranked:
            entry = candidates[idx]
            chunk = entry["chunk"]
            results.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    document_title=chunk.document.title,
                    content=chunk.content,
                    vector_score=entry["vector_score"],
                    bm25_score=entry["bm25_score"],
                    rerank_score=rerank_score,
                )
            )
        return results

    async def answer(
        self,
        user_id: uuid.UUID,
        query: str,
        history: list[dict] | None = None,
        vector_top_k: int = 20,
        final_top_k: int = 5,
    ) -> tuple[str, list[Citation], list[RetrievedChunk], float]:
        """
        Full RAG answer generation. Returns (answer_text, citations, retrieved_chunks, latency_ms).
        `history` is prior conversation turns as [{"role": "user"|"assistant", "content": str}].
        """
        start = time.perf_counter()

        rewritten_query = await self.llm_service.rewrite_query(query, history)
        retrieved = await self.retrieve(user_id, rewritten_query, vector_top_k, final_top_k)

        if not retrieved:
            latency_ms = (time.perf_counter() - start) * 1000
            return (
                "I couldn't find anything in your connected knowledge sources related to that. "
                "Try rephrasing, or check that the relevant source has been synced.",
                [],
                [],
                latency_ms,
            )

        prompt_chunks = [
            {"index": i + 1, "title": r.document_title, "content": r.content} for i, r in enumerate(retrieved)
        ]
        answer_text = await self.llm_service.generate(rewritten_query, prompt_chunks, history)

        citations = [
            Citation(
                chunk_id=r.chunk_id,
                document_id=r.document_id,
                document_title=r.document_title,
                source_url=None,  # populated by caller if it has document.source_url handy
                snippet=r.content[:240],
            )
            for r in retrieved
        ]

        latency_ms = (time.perf_counter() - start) * 1000
        return answer_text, citations, retrieved, latency_ms
