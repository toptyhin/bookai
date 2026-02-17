"""Auth business logic: register, login."""
from datetime import timedelta
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token, get_password_hash, verify_password
from app.repositories.user_repository import user_repository
from app.schemas.user import UserCreate, UserResponse
from app.models.user import User

settings = get_settings()


class AuthService:
    """Registration and login."""

    async def register(self, db: AsyncSession, user_in: UserCreate) -> User:
        """Register a new user. Raises ValueError if email already exists."""
        existing = await user_repository.get_by_email(db, user_in.email)
        if existing:
            raise ValueError("Email already registered")
        hashed = get_password_hash(user_in.password)
        user = await user_repository.create(db, email=user_in.email, hashed_password=hashed)
        return user

    async def authenticate(self, db: AsyncSession, email: str, password: str) -> Optional[User]:
        """Verify credentials and return user or None."""
        user = await user_repository.get_by_email(db, email)
        if not user or not verify_password(password, user.hashed_password):
            return None
        return user

    def create_token_for_user(self, user: User) -> str:
        """Create JWT access token for user (sub = user id as string)."""
        expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        return create_access_token(data={"sub": str(user.id)}, expires_delta=expires)


auth_service = AuthService()
