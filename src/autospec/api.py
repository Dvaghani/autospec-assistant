from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from autospec.config import settings
from autospec.logs import analyze_log
from autospec.rag import ask
from autospec.retrieve import search
from autospec.schemas import Answer, Citation, LogSummary, Passage

app = FastAPI(
    title="AutoSpec Assistant",
    description="Search and question-answering over AUTOSAR specs, plus HiL test-log analysis.",
)

Mode = Literal["dense", "bm25", "hybrid", "hybrid_rerank", "decomp_rerank"]


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    mode: Mode = "decomp_rerank"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/search")
def search_endpoint(
    q: Annotated[str, Query(min_length=3, max_length=500)],
    k: Annotated[int, Query(ge=1, le=10)] = 5,
) -> list[Passage]:
    hits = search(q, k=k, mode="hybrid_rerank")
    return [Passage(doc=h["doc"], page=h["page"], text=h["text"]) for h in hits]


@app.post("/ask")
def ask_endpoint(req: AskRequest) -> Answer:
    if not settings.ask_enabled:
        raise HTTPException(503, "Answering runs locally only")
    out = ask(req.question, mode=req.mode)
    return Answer(
        covered=out["covered"],
        answer=out["answer"],
        citations=[Citation(doc=c["doc"], page=c["page"]) for c in out["citations"]],
    )


@app.get("/logs/{name}")
def log_endpoint(name: str) -> LogSummary:
    try:
        return LogSummary(**analyze_log(name))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
