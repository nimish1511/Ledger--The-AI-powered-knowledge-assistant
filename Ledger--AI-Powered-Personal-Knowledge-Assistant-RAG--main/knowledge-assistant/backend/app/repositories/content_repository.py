"""Repository for content-related entities: sources, documents, chunks, embeddings, jobs."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.models import (
    Chunk,
    Document,
    Embedding,
    IngestionJob,
    JobStatus,
    KnowledgeSource,
    SourceType,
)


class SourceRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_for_user(self, user_id: uuid.UUID) -> list[KnowledgeSource]:
        result = await self.db.execute(
            select(KnowledgeSource).where(KnowledgeSource.user_id == user_id).order_by(KnowledgeSource.created_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, source_id: uuid.UUID, user_id: uuid.UUID) -> KnowledgeSource | None:
        result = await self.db.execute(
            select(KnowledgeSource).where(KnowledgeSource.id == source_id, KnowledgeSource.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def upsert_oauth_source(
        self,
        user_id: uuid.UUID,
        source_type: SourceType,
        external_account_id: str,
        display_name: str,
        access_token_encrypted: str,
        refresh_token_encrypted: str | None,
        token_expires_at: datetime | None,
    ) -> KnowledgeSource:
        result = await self.db.execute(
            select(KnowledgeSource).where(
                KnowledgeSource.user_id == user_id,
                KnowledgeSource.source_type == source_type,
                KnowledgeSource.external_account_id == external_account_id,
            )
        )
        source = result.scalar_one_or_none()
        if source is None:
            source = KnowledgeSource(
                user_id=user_id,
                source_type=source_type,
                external_account_id=external_account_id,
                display_name=display_name,
            )
            self.db.add(source)
        source.access_token_encrypted = access_token_encrypted
        source.refresh_token_encrypted = refresh_token_encrypted
        source.token_expires_at = token_expires_at
        source.is_active = True
        await self.db.flush()
        await self.db.refresh(source)
        return source

    async def delete(self, source: KnowledgeSource) -> None:
        await self.db.delete(source)

    async def update_sync_state(self, source: KnowledgeSource, cursor: str | None) -> None:
        source.last_synced_at = datetime.now(timezone.utc)
        source.sync_cursor = cursor
        await self.db.flush()


class DocumentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_content_hash(self, user_id: uuid.UUID, content_hash: str) -> Document | None:
        """Used for cross-source dedup: same content ingested twice is skipped."""
        result = await self.db.execute(
            select(Document).where(Document.user_id == user_id, Document.content_hash == content_hash, Document.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()

    async def get_by_external_id(self, source_id: uuid.UUID, external_id: str) -> Document | None:
        result = await self.db.execute(
            select(Document).where(Document.source_id == source_id, Document.external_id == external_id)
        )
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> Document:
        doc = Document(**kwargs)
        self.db.add(doc)
        await self.db.flush()
        await self.db.refresh(doc)
        return doc

    async def get(self, document_id: uuid.UUID, user_id: uuid.UUID) -> Document | None:
        result = await self.db.execute(
            select(Document).where(Document.id == document_id, Document.user_id == user_id, Document.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: uuid.UUID, limit: int = 50, offset: int = 0) -> list[Document]:
        result = await self.db.execute(
            select(Document)
            .where(Document.user_id == user_id, Document.deleted_at.is_(None))
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def soft_delete(self, document: Document) -> None:
        document.deleted_at = datetime.now(timezone.utc)
        await self.db.flush()

    async def mark_indexed(self, document: Document, indexed: bool = True) -> None:
        document.is_indexed = indexed
        await self.db.flush()


class ChunkRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def bulk_create(self, chunks: list[Chunk]) -> list[Chunk]:
        self.db.add_all(chunks)
        await self.db.flush()
        return chunks

    async def delete_for_document(self, document_id: uuid.UUID) -> None:
        result = await self.db.execute(select(Chunk).where(Chunk.document_id == document_id))
        for chunk in result.scalars().all():
            await self.db.delete(chunk)
        await self.db.flush()

    async def vector_search(self, user_id: uuid.UUID, query_vector: list[float], top_k: int) -> list[tuple[Chunk, float]]:
        """
        Cosine-distance nearest neighbor search via pgvector's `<=>` operator.
        Returns (chunk, similarity_score) where similarity = 1 - distance.
        """
        distance = Embedding.vector.cosine_distance(query_vector).label("distance")
        stmt = (
            select(Chunk, distance)
            .join(Embedding, Embedding.chunk_id == Chunk.id)
            .join(Document, Document.id == Chunk.document_id)
            .where(Document.user_id == user_id, Document.deleted_at.is_(None))
            .options(selectinload(Chunk.document))
            .order_by(distance.asc())
            .limit(top_k)
        )
        result = await self.db.execute(stmt)
        return [(chunk, 1.0 - dist) for chunk, dist in result.all()]

    async def bm25_search(self, user_id: uuid.UUID, query_text: str, top_k: int) -> list[tuple[Chunk, float]]:
        """
        Keyword search via Postgres full-text search (ts_rank as a BM25-like proxy).
        Combined with vector_search results for hybrid retrieval.
        """
        ts_query = func.plainto_tsquery("english", query_text)
        ts_vector = func.to_tsvector("english", Chunk.content)
        rank = func.ts_rank(ts_vector, ts_query).label("rank")
        stmt = (
            select(Chunk, rank)
            .join(Document, Document.id == Chunk.document_id)
            .where(Document.user_id == user_id, Document.deleted_at.is_(None), ts_vector.op("@@")(ts_query))
            .options(selectinload(Chunk.document))
            .order_by(rank.desc())
            .limit(top_k)
        )
        result = await self.db.execute(stmt)
        return [(chunk, float(r)) for chunk, r in result.all()]


class IngestionJobRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, **kwargs) -> IngestionJob:
        job = IngestionJob(**kwargs)
        self.db.add(job)
        await self.db.flush()
        await self.db.refresh(job)
        return job

    async def get(self, job_id: uuid.UUID, user_id: uuid.UUID) -> IngestionJob | None:
        result = await self.db.execute(select(IngestionJob).where(IngestionJob.id == job_id, IngestionJob.user_id == user_id))
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: uuid.UUID, limit: int = 20) -> list[IngestionJob]:
        result = await self.db.execute(
            select(IngestionJob).where(IngestionJob.user_id == user_id).order_by(IngestionJob.created_at.desc()).limit(limit)
        )
        return list(result.scalars().all())

    async def update_status(
        self,
        job: IngestionJob,
        status: JobStatus,
        documents_processed: int | None = None,
        documents_failed: int | None = None,
        error_message: str | None = None,
        started_at: datetime | None = None,
        finished_at: datetime | None = None,
    ) -> None:
        job.status = status
        if documents_processed is not None:
            job.documents_processed = documents_processed
        if documents_failed is not None:
            job.documents_failed = documents_failed
        if error_message is not None:
            job.error_message = error_message
        if started_at is not None:
            job.started_at = started_at
        if finished_at is not None:
            job.finished_at = finished_at
        await self.db.flush()
