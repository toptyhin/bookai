"""Library service: FastAPI app entrypoint."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import Base, engine
from app.models import Book, BookEnvironment, Character, CharacterEvent  # noqa: F401 - ensure tables created
from app.api.endpoints.books import router as books_router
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
    title="Library Service",
    version="0.1.0",
    description="Book upload, extraction, chunking, embeddings, characters",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Traefik strips /api/v1/library, so mount at root
app.include_router(books_router, tags=["books"])
app.include_router(internal_router, tags=["internal"])
