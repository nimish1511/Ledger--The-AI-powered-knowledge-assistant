"""
Reranking service using a cross-encoder model.

Why rerank at all: bi-encoder vector search (query and doc embedded
independently, compared by cosine similarity) is fast but less precise,
because the model never sees query and document together. A cross-encoder
scores (query, document) pairs jointly, which is much more accurate but too
slow to run over an entire corpus — so the standard pattern is: retrieve a
wide candidate set (top 20-50) cheaply with vector+BM25, then rerank down to
the top 5 with a cross-encoder before it ever reaches the LLM prompt.
"""
from functools import lru_cache

from app.core.config import settings


class RerankerService:
    def __init__(self):
        self.model_name = settings.RERANKER_MODEL_NAME
        self._model = None

    def _load_model(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(self, query: str, candidates: list[str], top_k: int) -> list[tuple[int, float]]:
        """
        Scores each candidate against the query.
        Returns list of (original_index, score) sorted descending by score,
        truncated to top_k. Index lets the caller map back to chunk objects.
        """
        if not candidates:
            return []

        model = self._load_model()
        pairs = [[query, c] for c in candidates]
        scores = model.predict(pairs)

        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        return [(idx, float(score)) for idx, score in ranked[:top_k]]


@lru_cache
def get_reranker_service() -> RerankerService:
    return RerankerService()
