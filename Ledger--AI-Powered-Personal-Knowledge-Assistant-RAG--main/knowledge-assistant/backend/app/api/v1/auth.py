"""Authentication endpoints: register, login, refresh, logout."""
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.models import User
from app.repositories.user_repository import RefreshTokenRepository, UserRepository
from app.schemas.auth import RefreshRequest, TokenPair, UserCreate, UserLogin, UserRead
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _get_auth_service(db: AsyncSession = Depends(get_db)) -> AuthService:
    return AuthService(UserRepository(db), RefreshTokenRepository(db))


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, db: AsyncSession = Depends(get_db), auth_service: AuthService = Depends(_get_auth_service)):
    user = await auth_service.register(data)
    await db.commit()
    return user


@router.post("/login", response_model=TokenPair)
async def login(data: UserLogin, db: AsyncSession = Depends(get_db), auth_service: AuthService = Depends(_get_auth_service)):
    tokens = await auth_service.login(data.email, data.password)
    await db.commit()
    return tokens


@router.post("/refresh", response_model=TokenPair)
async def refresh(data: RefreshRequest, db: AsyncSession = Depends(get_db), auth_service: AuthService = Depends(_get_auth_service)):
    tokens = await auth_service.refresh(data.refresh_token)
    await db.commit()
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, db: AsyncSession = Depends(get_db), auth_service: AuthService = Depends(_get_auth_service)):
    await auth_service.logout(data.refresh_token)
    await db.commit()


@router.get("/me", response_model=UserRead)
async def me(current_user: User = Depends(get_current_user)):
    return current_user
