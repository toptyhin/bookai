"""Pytest fixtures and shared test configuration."""
import os
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

# Set internal API key before app imports so get_settings() picks it up
os.environ.setdefault("INTERNAL_API_KEY", "test-internal-api-key")


@pytest.fixture
def app():
    """FastAPI application under test."""
    from app.main import app
    return app


@pytest.fixture
def client(app):
    """Test client for the FastAPI app."""
    return TestClient(app)


@pytest.fixture
def internal_api_headers():
    """Headers for internal API (callback) requests."""
    return {"X-Internal-Api-Key": os.environ.get("INTERNAL_API_KEY", "test-internal-api-key")}


@pytest.fixture
def mock_get_db(app):
    """Override get_db to yield a mock session (no real DB)."""
    from app.core.database import get_db

    async def _mock_get_db():
        session = MagicMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.close = MagicMock()
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = _mock_get_db
    yield
    app.dependency_overrides.pop(get_db, None)
