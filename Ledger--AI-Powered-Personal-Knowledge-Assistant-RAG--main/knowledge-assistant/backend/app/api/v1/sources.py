"""
Knowledge source endpoints: OAuth connect/callback flow for Gmail, Google
Drive, and Notion, plus listing and disconnecting sources.

OAuth `state` is stored in Redis (5 min TTL) mapped to the initiating user's
id, so the callback — which has no auth header, only a `code` and `state`
query param from the provider's redirect — can be tied back to the right
user without relying on cookies/sessions.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.core.redis_client import get_redis
from app.core.security import encrypt_secret
from app.models.models import SourceType, User
from app.repositories.content_repository import SourceRepository
from app.schemas.documents import OAuthAuthorizeResponse, SourceRead
from app.services import oauth_service

router = APIRouter(prefix="/sources", tags=["sources"])

OAUTH_STATE_TTL_SECONDS = 300


@router.get("", response_model=list[SourceRead])
async def list_sources(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    repo = SourceRepository(db)
    return await repo.list_for_user(current_user.id)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(source_id: uuid.UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    repo = SourceRepository(db)
    source = await repo.get(source_id, current_user.id)
    if not source:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Source not found.")
    await repo.delete(source)
    await db.commit()


@router.get("/google/authorize", response_model=OAuthAuthorizeResponse)
async def google_authorize(current_user: User = Depends(get_current_user)):
    url, state = oauth_service.build_google_authorize_url()
    r = get_redis()
    await r.setex(f"oauth_state:{state}", OAUTH_STATE_TTL_SECONDS, str(current_user.id))
    return OAuthAuthorizeResponse(authorization_url=url, state=state)


@router.get("/google/callback")
async def google_callback(code: str = Query(...), state: str = Query(...), db: AsyncSession = Depends(get_db)):
    r = get_redis()
    user_id_str = await r.get(f"oauth_state:{state}")
    if not user_id_str:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired OAuth state.")
    await r.delete(f"oauth_state:{state}")

    token_data = await oauth_service.exchange_google_code(code)
    email = await oauth_service.get_google_user_email(token_data["access_token"])

    repo = SourceRepository(db)
    from datetime import datetime, timedelta, timezone

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=token_data.get("expires_in", 3600))

    # Google's OAuth covers both Gmail and Drive scopes in one grant, so we
    # register both as separate KnowledgeSource rows sharing the same tokens —
    # this keeps sync status/jobs per-service instead of conflating them.
    for source_type in (SourceType.GMAIL, SourceType.GOOGLE_DRIVE):
        await repo.upsert_oauth_source(
            user_id=uuid.UUID(user_id_str),
            source_type=source_type,
            external_account_id=email,
            display_name=email,
            access_token_encrypted=encrypt_secret(token_data["access_token"]),
            refresh_token_encrypted=encrypt_secret(token_data["refresh_token"]) if token_data.get("refresh_token") else None,
            token_expires_at=expires_at,
        )
    await db.commit()
    return {"status": "connected", "email": email}


@router.get("/notion/authorize", response_model=OAuthAuthorizeResponse)
async def notion_authorize(current_user: User = Depends(get_current_user)):
    url, state = oauth_service.build_notion_authorize_url()
    r = get_redis()
    await r.setex(f"oauth_state:{state}", OAUTH_STATE_TTL_SECONDS, str(current_user.id))
    return OAuthAuthorizeResponse(authorization_url=url, state=state)


@router.get("/notion/callback")
async def notion_callback(code: str = Query(...), state: str = Query(...), db: AsyncSession = Depends(get_db)):
    r = get_redis()
    user_id_str = await r.get(f"oauth_state:{state}")
    if not user_id_str:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired OAuth state.")
    await r.delete(f"oauth_state:{state}")

    token_data = await oauth_service.exchange_notion_code(code)

    repo = SourceRepository(db)
    await repo.upsert_oauth_source(
        user_id=uuid.UUID(user_id_str),
        source_type=SourceType.NOTION,
        external_account_id=token_data.get("workspace_id", "unknown"),
        display_name=token_data.get("workspace_name", "Notion workspace"),
        access_token_encrypted=encrypt_secret(token_data["access_token"]),
        refresh_token_encrypted=None,  # Notion access tokens don't expire/rotate
        token_expires_at=None,
    )
    await db.commit()
    return {"status": "connected", "workspace": token_data.get("workspace_name")}
