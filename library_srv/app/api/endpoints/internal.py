"""Internal endpoints for Diary Orchestrator and Generation Worker."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import verify_internal_api_key
from app.core.database import get_db
from app.repositories.book_repository import book_repository
from app.repositories.character_repository import character_repository
from app.schemas.character import CharacterAvatarUpdateRequest, CharacterInternal
from app.schemas.environment import BookEnvironmentInternal
from app.schemas.search import SearchContextRequest, SearchContextResponse
from app.services.search_service import search_service
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(dependencies=[Depends(verify_internal_api_key)])


@router.get("/internal/books/{book_id}/characters", response_model=list[CharacterInternal])
async def get_book_characters(
    book_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Return characters for a book (Diary Orchestrator)."""
    book = await book_repository.get_by_id(db, book_id)
    if not book:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found")
    characters = await character_repository.get_by_book_id(db, book_id)
    return [CharacterInternal.model_validate(c) for c in characters]


@router.patch("/internal/characters/{character_id}/avatar")
async def update_character_avatar(
    character_id: UUID,
    body: CharacterAvatarUpdateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Update character avatar URL (called by Diary worker after generating avatar image)."""
    character = await character_repository.update_avatar_url(
        db, character_id, body.avatar_url
    )
    if not character:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Character not found"
        )
    return {"status": "ok", "avatar_url": character.avatar_url}


@router.get("/internal/books/{book_id}/environment", response_model=BookEnvironmentInternal | None)
async def get_book_environment(
    book_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Return book environment/setting (Diary Orchestrator, Generation Worker)."""
    book = await book_repository.get_by_id(db, book_id)
    if not book:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found")
    env = await book_repository.get_environment_by_book_id(db, book_id)
    return BookEnvironmentInternal.model_validate(env) if env else None


@router.post("/internal/search/context", response_model=SearchContextResponse)
async def search_context(
    body: SearchContextRequest,
):
    """Semantic search for RAG context (Generation Worker). Returns top-K chunks."""
    chunks = search_service.search_context(
        book_id=body.book_id,
        query=body.query,
        top_k=body.top_k,
        character_name=body.character_name,
    )
    return SearchContextResponse(chunks=chunks)
