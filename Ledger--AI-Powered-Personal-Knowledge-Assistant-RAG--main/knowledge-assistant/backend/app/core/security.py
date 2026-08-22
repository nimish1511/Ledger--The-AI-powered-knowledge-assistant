"""
Security primitives: password hashing, JWT issuance/verification, and
symmetric encryption for OAuth tokens stored at rest.
"""
import base64
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum

from cryptography.fernet import Fernet
from jose import jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=[settings.PASSWORD_HASH_SCHEME], deprecated="auto")

# Fernet requires a 32-byte urlsafe-base64 key. Derived once from JWT_SECRET_KEY
# so we don't need a second secret in .env for the common case; for production,
# set a dedicated TOKEN_ENCRYPTION_KEY instead if you want key separation.
_derived_key = base64.urlsafe_b64encode(hashlib.sha256(settings.JWT_SECRET_KEY.encode()).digest())
_fernet = Fernet(_derived_key)


class TokenType(str, Enum):
    ACCESS = "access"
    REFRESH = "refresh"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def encrypt_secret(value: str) -> str:
    """Encrypt an OAuth token before persisting it to the database."""
    return _fernet.encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    return _fernet.decrypt(value.encode()).decode()


def create_token(subject: uuid.UUID, token_type: TokenType, expires_delta: timedelta | None = None) -> tuple[str, datetime]:
    """Create a signed JWT. Returns (token, expiry) so callers can persist expiry for refresh tokens."""
    if expires_delta is None:
        expires_delta = (
            timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            if token_type == TokenType.ACCESS
            else timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        )
    expire = datetime.now(timezone.utc) + expires_delta
    payload = {
        "sub": str(subject),
        "type": token_type.value,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "jti": str(uuid.uuid4()),  # unique token id, useful for revocation lists
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expire


def decode_token(token: str) -> dict:
    """Raises jose.JWTError on invalid/expired token — caller converts to HTTP 401."""
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


def hash_token_for_storage(token: str) -> str:
    """We never store raw refresh tokens — only a hash, like a password."""
    return hashlib.sha256(token.encode()).hexdigest()
