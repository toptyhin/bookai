"""Optional JWT validation (shared SECRET_KEY with Identity). Stub until Identity is used."""
from typing import Any, Optional

from app.core.config import get_settings

settings = get_settings()


def get_user_id_from_token(token: str) -> Optional[str]:
    """Extract user id (sub) from JWT. Returns string for UUID compatibility. Stub: returns None."""
    # When Identity is integrated: decode JWT and return str(payload.get("sub"))
    return None
