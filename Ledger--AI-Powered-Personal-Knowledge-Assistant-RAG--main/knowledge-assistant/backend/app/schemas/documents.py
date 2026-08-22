"""Pydantic schemas for knowledge sources, documents, and ingestion jobs."""
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.models import JobStatus, JobType, SourceType


class SourceConnectRequest(BaseModel):
    source_type: SourceType
    # For OAuth sources this kicks off a redirect flow; for file-based sources
    # (pdf/markdown/text) this endpoint isn't used — see /documents/upload instead.


class SourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_type: SourceType
    display_name: str
    is_active: bool
    last_synced_at: datetime | None
    created_at: datetime


class OAuthAuthorizeResponse(BaseModel):
    authorization_url: str
    state: str


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    mime_type: str
    source_url: str | None
    doc_metadata: dict[str, Any]
    is_indexed: bool
    created_at: datetime
    updated_at: datetime


class DocumentListItem(BaseModel):
    """Lighter-weight version for list endpoints (no full metadata blob)."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    mime_type: str
    is_indexed: bool
    created_at: datetime


class IngestionJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_type: JobType
    status: JobStatus
    documents_processed: int
    documents_failed: int
    retry_count: int
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class TriggerIngestionRequest(BaseModel):
    source_id: uuid.UUID
    job_type: JobType = JobType.INCREMENTAL_SYNC
