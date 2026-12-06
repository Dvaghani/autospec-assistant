import json
import re
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

import pymupdf
from qdrant_client import QdrantClient, models
from sentence_transformers import SentenceTransformer

from autospec.config import settings


@dataclass
class Chunk:
    text: str
    doc: str 
    page: int
    chunk_no: int

    @property
    def id(self) -> str:
        key = f"{self.doc}:{self.page}:{self.chunk_no}"
        return str(uuid.uuid5(uuid.NAMESPACE_URL, key))

def load_pages(path: Path) -> list[tuple[int, str]]:
    with pymupdf.open(path) as pdf:
        return [(number, page.get_text("text")) for number, page in enumerate (pdf, start=1)]

def clean(text: str) -> str:
    text = re.sub(r"_[ \t]*\n[ \t]*(\w)", r"_\1", text)
    text = re.sub(r"-\n(\w)", r"\1", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{2,}", "\n\n", text).strip()


def chunk_page(text: str, size: int = 220, overlap: int = 40) -> list[str]:
    words = text.split()
    step = size - overlap
    last_start = max(len(words) - overlap, 1)
    return [" ".join(words[start : start + size]) for start in range(0, last_start, step)]


def build_chunks(raw_dir: Path) -> list[Chunk]:
    chunks = []
    for pdf in sorted(raw_dir.glob("*.pdf")):
        for page_no, text in load_pages(pdf):
            for number, piece in enumerate(chunk_page(clean(text))):
                if len(piece) > 50:
                    chunks.append(Chunk(piece, pdf.stem, page_no, number))
    return chunks

def index(chunks: list[Chunk]) -> None:
    # 1. Turn every chunk into a vector
    model = SentenceTransformer(settings.embed_model, device="cpu")
    vectors = model.encode(
        [c.text for c in chunks],
        batch_size=32,
        normalize_embeddings=True,
        show_progress_bar=True,
    )

    # 2. Make a fresh collection (deletes the old one)
    client = QdrantClient(url=settings.qdrant_url)
    if client.collection_exists(settings.collection):
        client.delete_collection(settings.collection)
    client.create_collection(
        settings.collection,
        vectors_config=models.VectorParams(
            size=vectors.shape[1],
            distance=models.Distance.COSINE,
        ),
    )

    # 3. Save each vector with its text, document and page
    client.upload_points(
        settings.collection,
        points=[
            models.PointStruct(id=c.id, vector=v.tolist(), payload=asdict(c))
            for c, v in zip(chunks, vectors, strict=True)
        ],
        wait=True,
    )
    print("Stored:", client.count(settings.collection).count)

CHUNKS_PATH = Path("data/chunks.jsonl")


def save_chunks(chunks: list[Chunk], path: Path = CHUNKS_PATH) -> None:
    with path.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps({**asdict(c), "id": c.id}) + "\n")
    print("Saved:", path)

if __name__ == "__main__":
    chunks = build_chunks(Path("data/raw"))
    if not chunks:
        raise SystemExit("No chunks found: check data/raw")
    print("Chunks:", len(chunks))
    index(chunks)
    save_chunks(chunks)