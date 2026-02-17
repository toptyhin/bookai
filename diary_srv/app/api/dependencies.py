"""Shared API dependencies (internal key, optional user)."""
from typing import Annotated
from uuid import UUID
import logging

from fastapi import Header, HTTPException, status
from jose import JWTError, jwt

from app.core.config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

# Default stub user_id when no auth (all zeros)
STUB_USER_ID = UUID("00000000-0000-0000-0000-000000000000")
JWT_ALGORITHM = "HS256"


def verify_internal_api_key(
    x_internal_api_key: Annotated[str | None, Header(alias="X-Internal-Api-Key")] = None,
) -> None:
    """Require valid internal API key for service-to-service calls."""
    if not x_internal_api_key or x_internal_api_key != settings.INTERNAL_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing internal API key",
        )


def _user_id_from_jwt(authorization: str | None) -> UUID | None:
    """Extract user_id from JWT Bearer token. Identity stores sub=str(user.id)."""
    if not authorization or not authorization.startswith("Bearer "):
        logger.error("Failed to decode JWT: no authorization or not Bearer")
        return None
    token = authorization[7:].strip()
    if not token:
        logger.error("Failed to decode JWT: no token")
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[JWT_ALGORITHM])
        sub = payload.get("sub")
        if sub is None:
            logger.error("Failed to decode JWT: no sub")
            return None
        user_id_int = int(sub)
        return UUID(int=user_id_int)
    except (JWTError, ValueError, TypeError):
        logger.error("Failed to decode JWT: %s", e)
        return None


def get_optional_user_id(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> UUID:
    """Return user id from X-User-Id header, or from JWT (sub claim), or stub."""
    if x_user_id:
        try:
            return UUID(x_user_id)
        except ValueError:
            pass
    uid = _user_id_from_jwt(authorization)
    if uid is not None:
        return uid
    return STUB_USER_ID
