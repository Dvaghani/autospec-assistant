import logging
from functools import lru_cache
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

from autospec.ingest import clean, load_pages
from autospec.rag import ask
from autospec.retrieve import search
from autospec.logs import analyze_log

logger = logging.getLogger(__name__)
mcp = MCPServer("autospec")
RAW = Path("data/raw")


class Passage(BaseModel):
    doc: str
    page: int
    text: str


class Citation(BaseModel):
    doc: str
    page: int


class Answer(BaseModel):
    covered: bool
    answer: str
    citations: list[Citation]

class LogSummary(BaseModel):
    file: str
    total_steps: int
    passed: int
    failed: int
    failed_tests: list[str]
    failed_signals: dict[str, int]
    first_failures: list[dict[str, str]]

@lru_cache
def spec_pages(doc: str) -> list[str]:
    known = {p.stem for p in RAW.glob("*.pdf")}
    if doc not in known:
        raise ValueError(f"Unknown document {doc!r}. Known: {sorted(known)}")
    return [clean(text) for _, text in load_pages(RAW / f"{doc}.pdf")]


@mcp.tool()
def search_specs(query: str, top_k: int = 5) -> list[Passage]:
    """Search the AUTOSAR specifications and return the best matching passages.

    Use this for questions about AUTOSAR modules, API functions or requirement IDs
    such as SWS_NvM_00279. Each passage has the document name, PDF page number and text.
    Cite the document and page when you use a passage.
    """
    top_k = max(1, min(top_k, 10))
    hits = search(query, k=top_k, mode="hybrid_rerank")
    logger.info("search_specs %r -> pages %s", query, [h["page"] for h in hits])
    return [Passage(doc=h["doc"], page=h["page"], text=h["text"]) for h in hits]


@mcp.tool()
def answer_spec_question(question: str) -> Answer:
    """Answer a question about the AUTOSAR specs with a local model, citing doc and page.

    Slow (about 30 seconds). If you can read passages yourself, prefer search_specs.
    """
    out = ask(question)
    logger.info("answer_spec_question %r -> covered=%s", question, out["covered"])
    return Answer(
        covered=out["covered"],
        answer=out["answer"],
        citations=[Citation(doc=c["doc"], page=c["page"]) for c in out["citations"]],
    )

@mcp.tool()
def analyze_test_log(file_name: str) -> LogSummary:
    """Summarise a synthetic HiL test log (CSV in data/samples/logs), e.g. run_01.csv.

    Returns pass/fail counts, failed test IDs, which signals failed and the first failures.
    """
    try:
        result = analyze_log(file_name)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc  # safe to show: we wrote this message
    logger.info("analyze_test_log %r -> %s failed", file_name, result["failed"])
    return LogSummary(**result)


@mcp.resource("spec://{doc}/{page}")
def spec_page(doc: str, page: str) -> str:
    """Full text of one page of an AUTOSAR spec. page is the PDF page number, from 1."""
    pages = spec_pages(doc)
    if not page.isdigit() or not 1 <= int(page) <= len(pages):
        raise ValueError(f"page must be a number from 1 to {len(pages)}")
    return pages[int(page) - 1]


@mcp.prompt()
def explain_requirement(requirement_id: str) -> str:
    """Explain one AUTOSAR requirement in plain words."""
    return (
        f"Use the search_specs tool to find {requirement_id}. Quote the requirement "
        "exactly, explain it in plain words, and name the document and page."
    )


if __name__ == "__main__":
    mcp.run()
