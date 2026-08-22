"""Auth service: business logic for registration, login, and token lifecycle."""
import uuid

from fastapi import HTTPException, status

from app.core.security import (
    TokenType,
    create_token,
    hash_password,
    hash_token_for_storage,
    verify_password,
)
from app.repositories.user_repository import RefreshTokenRepository, UserRepository
from app.schemas.auth import TokenPair, UserCreate


class AuthService:
    def __init__(self, user_repo: UserRepository, refresh_repo: RefreshTokenRepository):
        self.user_repo = user_repo
        self.refresh_repo = refresh_repo

    async def register(self, data: UserCreate):
        existing = await self.user_repo.get_by_email(data.email)
        if existing:
            raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")
        user = await self.user_repo.create(
            email=data.email, hashed_password=hash_password(data.password), full_name=data.full_name
        )
        return user

    async def _issue_token_pair(self, user_id: uuid.UUID) -> TokenPair:
        access_token, access_expiry = create_token(user_id, TokenType.ACCESS)
        refresh_token, refresh_expiry = create_token(user_id, TokenType.REFRESH)
        await self.refresh_repo.create(user_id, hash_token_for_storage(refresh_token), refresh_expiry)

        from datetime import datetime, timezone

        expires_in = int((access_expiry - datetime.now(timezone.utc)).total_seconds())
        return TokenPair(access_token=access_token, refresh_token=refresh_token, expires_in=expires_in)

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self.user_repo.get_by_email(email)
        if not user or not verify_password(password, user.hashed_password):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password.")
        if not user.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated.")
        return await self._issue_token_pair(user.id)

    async def refresh(self, refresh_token: str) -> TokenPair:
        from jose import JWTError

        from app.core.security import decode_token

        try:
            payload = decode_token(refresh_token)
        except JWTError:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token.")

        if payload.get("type") != TokenType.REFRESH.value:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token type.")

        token_hash = hash_token_for_storage(refresh_token)
        stored = await self.refresh_repo.get_valid(token_hash)
        if not stored:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token expired or revoked.")

        # Rotate: revoke the used refresh token and issue a fresh pair.
        # This limits the blast radius if a refresh token is ever leaked.
        await self.refresh_repo.revoke(token_hash)
        return await self._issue_token_pair(uuid.UUID(payload["sub"]))

    async def logout(self, refresh_token: str) -> None:
        await self.refresh_repo.revoke(hash_token_for_storage(refresh_token))
