from functools import lru_cache

from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

from autospec.config import settings

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@lru_cache
def embedder() -> SentenceTransformer:
    return SentenceTransformer(settings.embed_model, device="cpu")


@lru_cache
def qdrant() -> QdrantClient:
    return QdrantClient(url=settings.qdrant_url)


def dense_search(query: str, k: int = 5) -> list[dict]:
    # Turn the question into a vector
    vector = embedder().encode(
        QUERY_PREFIX + query,
        normalize_embeddings=True,
    )
    # Find the k closest chunks
    hits = qdrant().query_points(
        settings.collection,
        query=vector.tolist(),
        limit=k,
        with_payload=True,
    ).points
    return [{**h.payload, "id": str(h.id), "score": h.score} for h in hits]