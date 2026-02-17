"""Internal RAG search: embed query and return top-K chunks from Qdrant."""
import uuid
from typing import List, Optional

from app.clients.embeddings_client import embeddings_client
from app.clients.qdrant_client import qdrant_client


def search_context(
    book_id: uuid.UUID,
    query: str,
    top_k: int = 5,
    character_name: Optional[str] = None,
) -> List[str]:
    """Embed query, search Qdrant by book_id, return list of chunk texts."""
    vector = embeddings_client.embed_query(query)
    payloads = qdrant_client.search(
        book_id=book_id,
        vector=vector,
        top_k=top_k,
        character_name=character_name,
    )
    return [p.get("text", "") for p in payloads if p.get("text")]


class SearchService:
    search_context = staticmethod(search_context)


search_service = SearchService()
