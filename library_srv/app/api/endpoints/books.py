"""Public book endpoints: upload, list, get, delete."""
import io
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, status, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user_id
from app.core.database import get_db
from app.repositories.book_repository import book_repository
from app.clients.embeddings_client import embeddings_client
from app.clients.qdrant_client import qdrant_client
from app.schemas.book import (
    AskRequest,
    AskResponse,
    BookCreateResponse,
    BookDetailResponse,
    BookListItem,
    BookListResponse,
    ChunkScore,
)
from app.schemas.character import CharacterPreview
from app.services.book_service import book_service

router = APIRouter()


@router.post("/books", response_model=BookCreateResponse, status_code=status.HTTP_201_CREATED)
async def upload_book(
    current_user_id: Annotated[int, Depends(get_current_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
):
    """Upload .epub book. Returns book_id and status processing."""
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing filename")
    content = await file.read()
    book, err = await book_service.upload_book(
        db, current_user_id, io.BytesIO(content), file.filename
    )
    if err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
    return BookCreateResponse(book_id=book.id, status="processing")


@router.get("/books", response_model=BookListResponse)
async def list_books(
    current_user_id: Annotated[int, Depends(get_current_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None),
):
    """List current user's books with pagination and optional status filter."""
    items, total = await book_repository.list_by_user(
        db, current_user_id, skip=skip, limit=limit, status=status
    )
    return BookListResponse(
        items=[BookListItem.model_validate(b) for b in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/books/{book_id}", response_model=BookDetailResponse)
async def get_book(
    book_id: UUID,
    current_user_id: Annotated[int, Depends(get_current_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Book detail. If status is ready, includes character preview."""
    book = await book_repository.get_by_id_and_user(db, book_id, current_user_id, load_characters=True)
    if not book:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found")
    data = BookDetailResponse.model_validate(book)
    if book.status == "ready" and book.characters:
        data.characters = [CharacterPreview.model_validate(c) for c in book.characters]
    else:
        data.characters = None
    return data


@router.delete("/books/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_book(
    book_id: UUID,
    current_user_id: Annotated[int, Depends(get_current_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Delete book, its S3 file, Qdrant chunks, and DB record."""
    err = await book_service.delete_book(db, book_id, current_user_id)
    if err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=err)


@router.post("/books/{book_id}/ask", response_model=AskResponse)
async def ask_book(
    book_id: UUID,
    body: AskRequest,
    current_user_id: Annotated[int, Depends(get_current_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Convert question to vector, search Qdrant for relevant chunks in this book. Book must be ready."""
    book = await book_repository.get_by_id_and_user(db, book_id, current_user_id)
    if not book:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found")
    if book.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Book is not ready for search (status must be 'ready')",
        )
    vector = embeddings_client.embed_query(body.question)
    chunks_with_scores = qdrant_client.search_with_scores(
        book_id=book_id,
        vector=vector,
        top_k=10,
    )
    return AskResponse(chunks=[ChunkScore(text=c["text"], score=c["score"]) for c in chunks_with_scores])
