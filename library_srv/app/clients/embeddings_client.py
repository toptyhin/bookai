"""Embeddings client via OpenRouter SDK."""
from typing import List

from openrouter import OpenRouter

from app.core.config import get_settings

settings = get_settings()


def embed_texts(texts: List[str]) -> List[List[float]]:
    """Embed a list of texts. Returns list of vectors."""
    if not texts:
        return []
    with OpenRouter(api_key=settings.OPENROUTER_API_KEY) as open_router:
        resp = open_router.embeddings.generate(
            input=texts,
            model=settings.EMBEDDING_MODEL_OPENROUTER,
        )
    order = sorted(resp.data, key=lambda d: d.index)
    return [d.embedding for d in order]


def embed_query(text: str) -> List[float]:
    """Embed a single query string."""
    return embed_texts([text])[0]


class EmbeddingsClient:
    embed_texts = staticmethod(embed_texts)
    embed_query = staticmethod(embed_query)


embeddings_client = EmbeddingsClient()
