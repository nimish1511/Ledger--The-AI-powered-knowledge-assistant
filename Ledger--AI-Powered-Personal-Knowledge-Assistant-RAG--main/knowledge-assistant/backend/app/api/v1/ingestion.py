"""
Ingestion endpoints.

Critically: POST /ingest does NOT perform ingestion inline. It creates a
PENDING IngestionJob row and enqueues a Celery task, then returns
immediately. All actual fetching/chunking/embedding happens in the worker
process (see app/workers/tasks.py).
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.models import JobStatus, User
from app.repositories.content_repository import IngestionJobRepository, SourceRepository
from app.schemas.documents import IngestionJobRead, TriggerIngestionRequest
from app.workers.tasks import run_ingestion_job

router = APIRouter(tags=["ingestion"])


@router.post("/ingest", response_model=IngestionJobRead, status_code=status.HTTP_202_ACCEPTED)
async def trigger_ingestion(
    data: TriggerIngestionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    source_repo = SourceRepository(db)
    source = await source_repo.get(data.source_id, current_user.id)
    if not source:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Source not found.")

    job_repo = IngestionJobRepository(db)
    job = await job_repo.create(
        user_id=current_user.id,
        source_id=source.id,
        job_type=data.job_type,
        status=JobStatus.PENDING,
    )
    await db.commit()

    # .delay() enqueues onto Redis/Celery and returns instantly — the HTTP
    # response does not wait for ingestion to run.
    run_ingestion_job.delay(str(job.id))

    return job


@router.get("/jobs", response_model=list[IngestionJobRead])
async def list_jobs(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    repo = IngestionJobRepository(db)
    return await repo.list_for_user(current_user.id)


@router.get("/jobs/{job_id}", response_model=IngestionJobRead)
async def get_job(job_id: uuid.UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    repo = IngestionJobRepository(db)
    job = await repo.get(job_id, current_user.id)
    if not job:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found.")
    return job
