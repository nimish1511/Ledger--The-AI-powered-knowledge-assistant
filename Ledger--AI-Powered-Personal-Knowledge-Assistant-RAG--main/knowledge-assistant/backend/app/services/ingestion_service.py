"""
Ingestion service: the shared "middle" of the pipeline that every connector
(Gmail, Drive, Notion, file upload) funnels into once it has raw text.

Connector-specific fetching lives in app/workers/connectors/*; this module
owns: dedup, chunking, embedding, and persistence — the part that's the same
regardless of where the text came from.
"""
import hashlib
import uuid

from app.models.models import Chunk, Document, Embedding
from app.repositories.content_repository import ChunkRepository, DocumentRepository
from app.services.chunking_service import chunk_text, count_tokens
from app.services.embedding_service import get_embedding_service


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class IngestionService:
    def __init__(self, document_repo: DocumentRepository, chunk_repo: ChunkRepository):
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.embedding_service = get_embedding_service()

    async def ingest_document(
        self,
        user_id: uuid.UUID,
        source_id: uuid.UUID | None,
        external_id: str,
        title: str,
        raw_text: str,
        mime_type: str = "text/plain",
        source_url: str | None = None,
        storage_path: str | None = None,
        doc_metadata: dict | None = None,
    ) -> tuple[Document, bool]:
        """
        Idempotent single-document ingestion. Returns (document, was_newly_indexed).

        Dedup strategy: content hash catches identical content re-ingested from
        the same or a different source (e.g. a note pasted into both Notion and
        a text file). external_id catches "this exact provider record was
        already ingested" so incremental syncs don't reprocess unchanged items.
        """
        content_hash = compute_content_hash(raw_text)

        if source_id is not None:
            existing_by_external = await self.document_repo.get_by_external_id(source_id, external_id)
            if existing_by_external and existing_by_external.content_hash == content_hash:
                return existing_by_external, False  # unchanged, skip re-embedding

        existing_by_hash = await self.document_repo.get_by_content_hash(user_id, content_hash)
        if existing_by_hash:
            return existing_by_hash, False

        document = await self.document_repo.create(
            user_id=user_id,
            source_id=source_id,
            external_id=external_id,
            title=title[:1024],
            content_hash=content_hash,
            mime_type=mime_type,
            storage_path=storage_path,
            source_url=source_url,
            doc_metadata=doc_metadata or {},
        )

        await self._chunk_and_embed(document, raw_text)
        await self.document_repo.mark_indexed(document, True)
        return document, True

    async def reindex_document(self, document: Document, raw_text: str) -> None:
        """Used when a document's content changed (content_hash differs) on incremental sync."""
        await self.chunk_repo.delete_for_document(document.id)
        new_hash = compute_content_hash(raw_text)
        document.content_hash = new_hash
        await self._chunk_and_embed(document, raw_text)
        await self.document_repo.mark_indexed(document, True)

    async def _chunk_and_embed(self, document: Document, raw_text: str) -> None:
        text_chunks = chunk_text(raw_text)
        if not text_chunks:
            return

        vectors = self.embedding_service.embed_texts(text_chunks)

        chunk_objects = [
            Chunk(document_id=document.id, chunk_index=i, content=c, token_count=count_tokens(c))
            for i, c in enumerate(text_chunks)
        ]
        await self.chunk_repo.bulk_create(chunk_objects)

        from app.core.config import settings

        embedding_objects = [
            Embedding(chunk_id=chunk.id, model_name=settings.EMBEDDING_MODEL_NAME, vector=vector)
            for chunk, vector in zip(chunk_objects, vectors)
        ]
        self.chunk_repo.db.add_all(embedding_objects)
        await self.chunk_repo.db.flush()
