"""Diary service: FastAPI app entrypoint."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import Base, engine
from app.api.endpoints.diary import router as diary_router
from app.api.endpoints.internal import router as internal_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create DB tables on startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(
    title="Diary Service",
    version="0.1.0",
    description="Diary orchestration: setup, generate, callback API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Traefik strips /api/v1/diary, so mount at root
app.include_router(diary_router, tags=["diary"])
app.include_router(internal_router, tags=["internal"])
