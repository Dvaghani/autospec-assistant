import json
import re
from functools import lru_cache
from pathlib import Path

from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer, CrossEncoder

from autospec.config import settings
from autospec.decompose import decompose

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

TOKEN = re.compile(r"[A-Za-z0-9_]+")  # keeps SWS_NvM_00279 as one word


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN.findall(text)]


@lru_cache
def bm25_index() -> tuple[BM25Okapi, list[dict]]:
    lines = Path("data/chunks.jsonl").read_text(encoding="utf-8").splitlines()
    docs = [json.loads(line) for line in lines if line.strip()]
    return BM25Okapi([tokenize(d["text"]) for d in docs]), docs


def bm25_search(query: str, k: int = 5) -> list[dict]:
    bm25, docs = bm25_index()
    scores = bm25.get_scores(tokenize(query))
    ranked = sorted(range(len(docs)), key=lambda i: scores[i], reverse=True)[:k]
    return [{**docs[i], "score": float(scores[i])} for i in ranked]


def rrf(*result_lists: list[dict], k: int = 60) -> list[dict]:
    fused, items = {}, {}
    for results in result_lists:
        for rank, hit in enumerate(results, start=1):
            fused[hit["id"]] = fused.get(hit["id"], 0.0) + 1 / (k + rank)
            items[hit["id"]] = hit
    order = sorted(fused, key=fused.get, reverse=True)
    return [items[i] | {"rrf": fused[i]} for i in order]

@lru_cache
def reranker() -> CrossEncoder:
    return CrossEncoder(settings.rerank_model, device="cpu", max_length=512)


def rerank(query: str, hits: list[dict], top_n: int = 5) -> list[dict]:
    scores = reranker().predict([(query, h["text"]) for h in hits])
    ranked = sorted(zip(hits, scores), key=lambda pair: pair[1], reverse=True)
    return [h | {"rerank": float(s)} for h, s in ranked[:top_n]]

def round_robin(lists: list[list[dict]], k: int) -> list[dict]:
    seen, merged = set(), []
    for rank in range(max((len(lst) for lst in lists), default=0)):
        for lst in lists:
            if rank < len(lst) and lst[rank]["id"] not in seen:
                seen.add(lst[rank]["id"])
                merged.append(lst[rank])
                if len(merged) == k:
                    return merged
    return merged

def search(query: str, k: int = 5, mode: str = "hybrid") -> list[dict]:
    if mode == "dense":
        return dense_search(query, k=k)
    if mode == "bm25":
        return bm25_search(query, k=k)
    if mode in ("hybrid", "hybrid_rerank"):
        fused = rrf(dense_search(query, k=20), bm25_search(query, k=20))
        if mode == "hybrid":
            return fused[:k]
        return rerank(query, fused[:20], top_n=k)
    if mode == "decomp_rerank":
        parts = decompose(query)
        if len(parts) == 1:  # one topic: keep the user's own wording
            return search(query, k=k, mode="hybrid_rerank")
        lists = [search(q, k=k, mode="hybrid_rerank") for q in (query, *parts)]
        return round_robin(lists, k)
    raise ValueError(f"unknown mode: {mode}")