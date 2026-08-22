"""
Embedding service.

Supports two providers, selected by settings.EMBEDDING_PROVIDER:
  - "local": sentence-transformers running BAAI/bge-small-en-v1.5 (or similar)
             on CPU/GPU in-process. No external cost, no network dependency,
             good default for a portfolio project.
  - "openai": OpenAI's embeddings API, useful if you want higher quality and
              don't mind the API cost/latency.

The model is loaded once per worker process (lazy singleton) since loading
a transformer model is expensive (~1-2s) and must not happen per-request.
"""
from functools import lru_cache


from app.core.config import settings


class EmbeddingService:
    def __init__(self):
        self.provider = settings.EMBEDDING_PROVIDER
        self.model_name = settings.EMBEDDING_MODEL_NAME
        self._model = None
        self._openai_client = None

    def _load_local_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def _load_openai_client(self):
        if self._openai_client is None:
            from openai import OpenAI

            self._openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)
        return self._openai_client

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Batch-embed a list of texts. Always batch instead of looping one-by-one —
        this is the single biggest ingestion throughput lever for local models."""
        if not texts:
            return []

        if self.provider == "local":
            model = self._load_local_model()
            # normalize_embeddings=True => cosine similarity == dot product, which
            # is what pgvector's cosine_distance operator assumes.
            vectors = model.encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
            return [v.tolist() for v in vectors]

        elif self.provider == "openai":
            client = self._load_openai_client()
            # OpenAI caps batch size; chunk requests defensively.
            all_vectors: list[list[float]] = []
            batch_size = 96
            for i in range(0, len(texts), batch_size):
                batch = texts[i : i + batch_size]
                response = client.embeddings.create(model="text-embedding-3-small", input=batch)
                all_vectors.extend([d.embedding for d in response.data])
            return all_vectors

        raise ValueError(f"Unknown embedding provider: {self.provider}")

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
