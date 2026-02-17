"""Qdrant client for vector storage and search."""
import uuid
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import get_settings

settings = get_settings()

_client: Optional[QdrantClient] = None


def _get_client() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(url=settings.QDRANT_URL)
    return _client


def ensure_collection() -> None:
    """Create book_chunks collection if it does not exist."""
    client = _get_client()
    collections = client.get_collections().collections
    names = [c.name for c in collections]
    if settings.QDRANT_COLLECTION not in names:
        client.create_collection(
            collection_name=settings.QDRANT_COLLECTION,
            vectors_config=qmodels.VectorParams(
                size=settings.QDRANT_VECTOR_SIZE,
                distance=qmodels.Distance.COSINE,
            ),
        )


def upsert_chunks(
    book_id: uuid.UUID,
    points: list[tuple[str, list[float], dict]],
) -> None:
    """Upsert chunk vectors. points: list of (id, vector, payload)."""
    client = _get_client()
    ensure_collection()
    qpoints = [
        qmodels.PointStruct(
            id=pid,
            vector=vec,
            payload={**payload, "book_id": str(book_id)},
        )
        for pid, vec, payload in points
    ]
    client.upsert(collection_name=settings.QDRANT_COLLECTION, points=qpoints)


def delete_by_book_id(book_id: uuid.UUID) -> None:
    """Delete all points in collection with given book_id."""
    client = _get_client()
    client.delete(
        collection_name=settings.QDRANT_COLLECTION,
        points_selector=qmodels.FilterSelector(
            filter=qmodels.Filter(
                must=[qmodels.FieldCondition(key="book_id", match=qmodels.MatchValue(value=str(book_id)))]
            )
        ),
    )


def search(
    book_id: uuid.UUID,
    vector: list[float],
    top_k: int = 5,
    character_name: Optional[str] = None,
) -> list[dict]:
    """Semantic search in book chunks. Returns list of payloads (with 'text')."""
    client = _get_client()
    must = [qmodels.FieldCondition(key="book_id", match=qmodels.MatchValue(value=str(book_id)))]
    if character_name:
        must.append(
            qmodels.FieldCondition(
                key="mentioned_characters",
                match=qmodels.MatchAny(any=[character_name]),
            )
        )
    response = client.query_points(
        collection_name=settings.QDRANT_COLLECTION,
        query=vector,
        query_filter=qmodels.Filter(must=must),
        limit=top_k,
        with_payload=True,
    )
    return [hit.payload or {} for hit in response.points]


def search_with_scores(
    book_id: uuid.UUID,
    vector: list[float],
    top_k: int = 10,
) -> list[dict]:
    """Semantic search in book chunks. Returns list of dicts with 'text' and 'score'."""
    client = _get_client()
    must = [qmodels.FieldCondition(key="book_id", match=qmodels.MatchValue(value=str(book_id)))]
    response = client.query_points(
        collection_name=settings.QDRANT_COLLECTION,
        query=vector,
        query_filter=qmodels.Filter(must=must),
        limit=top_k,
        with_payload=True,
    )
    out = []
    for hit in response.points:
        payload = hit.payload or {}
        text = payload.get("text", "")
        if text:
            out.append({"text": text, "score": float(hit.score)})
    return out


class QdrantClientWrapper:
    """Wrapper for Qdrant operations."""

    ensure_collection = staticmethod(ensure_collection)
    upsert_chunks = staticmethod(upsert_chunks)
    delete_by_book_id = staticmethod(delete_by_book_id)
    search = staticmethod(search)
    search_with_scores = staticmethod(search_with_scores)


qdrant_client = QdrantClientWrapper()
