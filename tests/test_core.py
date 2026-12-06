"""Fast tests for logic that needs no Qdrant, no Ollama and no model download."""

import pytest

from autospec import retrieve
from autospec.agent import describe_log
from autospec.ingest import chunk_page, clean
from autospec.logs import analyze_log, safe_path
from autospec.retrieve import round_robin, rrf, tokenize


# --- ingestion ---------------------------------------------------------------

def test_chunks_overlap():
    chunks = chunk_page(" ".join(str(i) for i in range(300)), size=220, overlap=40)
    assert len(chunks) == 2
    assert chunks[1].startswith("180")  # second chunk repeats the last 40 words


def test_clean_rejoins_split_identifiers():
    assert clean("NVM_E_\nREQ_FAILED") == "NVM_E_REQ_FAILED"
    assert clean("Mem-\nIf") == "MemIf"


# --- retrieval ---------------------------------------------------------------

def test_tokenize_keeps_requirement_ids():
    assert "sws_nvm_00279" in tokenize("see [SWS_NvM_00279].")


def test_rrf_rewards_agreement():
    a = [{"id": "x"}, {"id": "y"}]
    b = [{"id": "y"}, {"id": "z"}]
    assert rrf(a, b)[0]["id"] == "y"


def test_round_robin_dedupes_and_stops_at_k():
    a = [{"id": "1"}, {"id": "2"}, {"id": "3"}]
    b = [{"id": "1"}, {"id": "4"}]
    assert [h["id"] for h in round_robin([a, b], k=3)] == ["1", "2", "4"]


def test_decomp_single_part_searches_original_question(monkeypatch):
    seen = []
    monkeypatch.setattr(retrieve, "decompose", lambda q: ("rewritten",))
    monkeypatch.setattr(retrieve, "dense_search", lambda q, k: seen.append(q) or [])
    monkeypatch.setattr(retrieve, "bm25_search", lambda q, k: [])
    monkeypatch.setattr(retrieve, "rerank", lambda q, hits, top_n: [])
    retrieve.search("original question", mode="decomp_rerank")
    assert seen == ["original question"]


# --- logs / MCP tool safety ----------------------------------------------------

@pytest.mark.parametrize("name", ["../../.env", "/etc/passwd", "run_01.txt", "nope.csv"])
def test_safe_path_rejects_bad_names(name):
    with pytest.raises(ValueError):
        safe_path(name)


def test_analyze_log_counts():
    s = analyze_log("run_01.csv")
    assert (s["total_steps"], s["passed"], s["failed"]) == (200, 186, 14)
    assert len(s["first_failures"]) <= 5


def test_describe_log_formats_facts_in_code():
    text = describe_log({"file": "r.csv", "total_steps": 10, "failed": 2, "passed": 8,
                         "failed_tests": ["TC_1"], "failed_signals": {"A": 1, "B": 2}})
    assert text == "r.csv: 2 of 10 steps failed, in tests TC_1. Failures per signal: B 2, A 1."
    assert describe_log({"error": "boom"}).startswith("Could not read the log")
