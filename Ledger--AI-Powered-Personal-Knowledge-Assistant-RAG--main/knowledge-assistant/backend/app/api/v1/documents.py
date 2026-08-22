"""
Document endpoints, including manual upload for the three "push" source
types (PDF, Markdown, plain text). Upload processing (text extraction,
chunking, embedding) runs as a FastAPI BackgroundTask so the HTTP response
returns quickly with a 202-style document record while indexing continues —
consistent with the "no ingestion inside request handlers" rule, without
needing a full Celery round-trip for small single-file uploads.
"""
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db, session_scope
from app.models.models import User
from app.repositories.content_repository import ChunkRepository, DocumentRepository
from app.schemas.documents import DocumentListItem, DocumentRead
from app.services.ingestion_service import IngestionService
from app.utils.file_processing import SUPPORTED_UPLOAD_TYPES, extract_text
from app.utils.logging import get_logger
from app.utils.storage import get_storage_client

router = APIRouter(prefix="/documents", tags=["documents"])
logger = get_logger(__name__)


@router.get("", response_model=list[DocumentListItem])
async def list_documents(
    limit: int = 50,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = DocumentRepository(db)
    return await repo.list_for_user(current_user.id, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(document_id: uuid.UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    repo = DocumentRepository(db)
    doc = await repo.get(document_id, current_user.id)
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return doc


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    repo = DocumentRepository(db)
    doc = await repo.get(document_id, current_user.id)
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    await repo.soft_delete(doc)
    await db.commit()


async def _process_upload(document_id: uuid.UUID, user_id: uuid.UUID, filename: str, mime_type: str, file_bytes: bytes) -> None:
    """
    Runs in the background after the HTTP response has already been sent.
    Operates on the placeholder Document row created synchronously in the
    request handler (rather than creating a new one), so the document the
    user sees in their list is the same row that ends up indexed.
    """
    try:
        text = extract_text(file_bytes, mime_type)
        if not text.strip():
            logger.warning("upload_extracted_no_text", filename=filename, user_id=str(user_id))
            return

        async with session_scope() as db:
            document_repo = DocumentRepository(db)
            document = await document_repo.get(document_id, user_id)
            if document is None:
                logger.error("upload_placeholder_missing", document_id=str(document_id))
                return
            ingestion_service = IngestionService(document_repo, ChunkRepository(db))
            await ingestion_service.reindex_document(document, text)
        logger.info("upload_indexed", filename=filename, user_id=str(user_id))
    except Exception:
        logger.exception("upload_processing_failed", filename=filename, user_id=str(user_id))


@router.post("/upload", response_model=DocumentRead, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if file.content_type not in SUPPORTED_UPLOAD_TYPES:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Unsupported file type '{file.content_type}'. Supported: {list(SUPPORTED_UPLOAD_TYPES)}",
        )

    file_bytes = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {settings.MAX_UPLOAD_SIZE_MB}MB limit.")

    storage = get_storage_client()
    storage_key = storage.upload_bytes(file_bytes, key_prefix=f"uploads/{current_user.id}", filename=file.filename, content_type=file.content_type)

    # Create a placeholder document row immediately (status: not yet indexed)
    # so the user sees it in their document list right away, then index in the background.
    repo = DocumentRepository(db)
    try:
        placeholder = await repo.create(
            user_id=current_user.id,
            source_id=None,
            external_id=storage_key,
            title=file.filename,
            content_hash="pending-" + storage_key,  # temporary; real hash set once text is extracted
            mime_type=file.content_type,
            storage_path=storage_key,
            doc_metadata={"upload_status": "processing"},
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Failed to register upload.")

    background_tasks.add_task(_process_upload, placeholder.id, current_user.id, file.filename, file.content_type, file_bytes)
    return placeholder
