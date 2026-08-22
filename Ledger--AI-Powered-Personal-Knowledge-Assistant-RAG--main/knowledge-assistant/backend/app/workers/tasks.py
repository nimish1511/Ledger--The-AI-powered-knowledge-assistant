"""
Celery tasks — the actual ingestion pipeline execution.

Celery tasks are synchronous by default; each task opens its own asyncio
event loop via asyncio.run() to drive the async DB/service layer, since
Celery workers and FastAPI's async runtime don't share a loop.

Retry policy: a failed document within a job increments `documents_failed`
and processing continues (one bad email shouldn't abort an entire sync).
A failure in the *job-level* fetch (e.g. auth expired) retries the whole task
with exponential backoff via Celery's autoretry.
"""
import asyncio
import uuid
from datetime import datetime, timezone

from celery.utils.log import get_task_logger
from sqlalchemy import select

from app.core.database import session_scope
from app.core.security import decrypt_secret
from app.models.models import IngestionJob, JobStatus, JobType, SourceType
from app.repositories.content_repository import ChunkRepository, DocumentRepository, IngestionJobRepository, SourceRepository
from app.services.ingestion_service import IngestionService, compute_content_hash
from app.workers.celery_app import celery_app
from app.workers.connectors.base import BaseConnector
from app.workers.connectors.drive_connector import GoogleDriveConnector
from app.workers.connectors.gmail_connector import GmailConnector
from app.workers.connectors.notion_connector import NotionConnector

logger = get_task_logger(__name__)

CONNECTOR_REGISTRY: dict[SourceType, type[BaseConnector]] = {
    SourceType.GMAIL: GmailConnector,
    SourceType.GOOGLE_DRIVE: GoogleDriveConnector,
    SourceType.NOTION: NotionConnector,
}


async def _run_ingestion_job_async(job_id: str) -> None:
    async with session_scope() as db:
        job_repo = IngestionJobRepository(db)
        source_repo = SourceRepository(db)
        document_repo = DocumentRepository(db)
        chunk_repo = ChunkRepository(db)

        # job.user_id is trusted here since it was validated at creation time by the API layer
        job = (await db.execute(select(IngestionJob).where(IngestionJob.id == uuid.UUID(job_id)))).scalar_one_or_none()
        if job is None:
            logger.error("job_not_found", job_id=job_id)
            return

        await job_repo.update_status(job, JobStatus.RUNNING, started_at=datetime.now(timezone.utc))

        source = await source_repo.get(job.source_id, job.user_id) if job.source_id else None
        if source is None:
            await job_repo.update_status(
                job, JobStatus.FAILED, error_message="Source not found or was disconnected.", finished_at=datetime.now(timezone.utc)
            )
            return

        connector_cls = CONNECTOR_REGISTRY.get(source.source_type)
        if connector_cls is None:
            await job_repo.update_status(
                job, JobStatus.FAILED, error_message=f"No connector registered for {source.source_type}", finished_at=datetime.now(timezone.utc)
            )
            return

        access_token = decrypt_secret(source.access_token_encrypted)
        refresh_token = decrypt_secret(source.refresh_token_encrypted) if source.refresh_token_encrypted else None
        connector = connector_cls(access_token=access_token, refresh_token=refresh_token)
        ingestion_service = IngestionService(document_repo, chunk_repo)

        processed = 0
        failed = 0

        try:
            fetch_iter = (
                connector.fetch_full()
                if job.job_type == JobType.FULL_SYNC or not source.sync_cursor
                else connector.fetch_incremental(source.sync_cursor)
            )

            async for fetched_doc in fetch_iter:
                try:
                    existing = await document_repo.get_by_external_id(source.id, fetched_doc.external_id)
                    if existing:
                        new_hash = compute_content_hash(fetched_doc.text)
                        if existing.content_hash != new_hash:
                            await ingestion_service.reindex_document(existing, fetched_doc.text)
                    else:
                        await ingestion_service.ingest_document(
                            user_id=job.user_id,
                            source_id=source.id,
                            external_id=fetched_doc.external_id,
                            title=fetched_doc.title,
                            raw_text=fetched_doc.text,
                            mime_type=fetched_doc.mime_type,
                            source_url=fetched_doc.source_url,
                            doc_metadata=fetched_doc.metadata,
                        )
                    processed += 1
                except Exception:
                    logger.exception("document_ingestion_failed", external_id=fetched_doc.external_id)
                    failed += 1

                # periodic progress checkpoint so /jobs/{id} reflects live progress, not just the final state
                if processed % 20 == 0:
                    await job_repo.update_status(job, JobStatus.RUNNING, documents_processed=processed, documents_failed=failed)

            await source_repo.update_sync_state(source, connector.get_new_cursor())
            await job_repo.update_status(
                job,
                JobStatus.SUCCESS,
                documents_processed=processed,
                documents_failed=failed,
                finished_at=datetime.now(timezone.utc),
            )

        except Exception as e:
            logger.exception("ingestion_job_failed", job_id=job_id)
            await job_repo.update_status(
                job,
                JobStatus.FAILED,
                documents_processed=processed,
                documents_failed=failed,
                error_message=str(e)[:2000],
                finished_at=datetime.now(timezone.utc),
            )
            raise


@celery_app.task(bind=True, max_retries=3, default_retry_delay=120)
def run_ingestion_job(self, job_id: str) -> None:
    try:
        asyncio.run(_run_ingestion_job_async(job_id))
    except Exception as exc:
        raise self.retry(exc=exc)


async def _run_scheduled_sync_async() -> None:
    """Enqueues an incremental-sync job for every active source across all users."""
    import sqlalchemy as sa

    from app.models.models import IngestionJob, KnowledgeSource

    async with session_scope() as db:
        result = await db.execute(sa.select(KnowledgeSource).where(KnowledgeSource.is_active.is_(True)))
        sources = list(result.scalars().all())

        job_ids = []
        for source in sources:
            job = IngestionJob(
                user_id=source.user_id,
                source_id=source.id,
                job_type=JobType.INCREMENTAL_SYNC,
                status=JobStatus.PENDING,
            )
            db.add(job)
            await db.flush()
            job_ids.append(str(job.id))

    for job_id in job_ids:
        run_ingestion_job.delay(job_id)


@celery_app.task
def run_scheduled_sync_for_all_sources() -> None:
    asyncio.run(_run_scheduled_sync_async())
