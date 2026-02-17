"""Token response schema."""
from pydantic import BaseModel


class Token(BaseModel):
    """OAuth2 token response."""

    access_token: str
    token_type: str = "bearer"
