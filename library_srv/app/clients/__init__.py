"""External service clients."""
from app.clients.s3_client import s3_client
from app.clients.qdrant_client import qdrant_client
from app.clients.embeddings_client import embeddings_client

__all__ = ["s3_client", "qdrant_client", "embeddings_client"]
