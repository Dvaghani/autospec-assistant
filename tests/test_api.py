"""API tests: search and the LLM are replaced by fakes, so no Qdrant or Ollama is needed."""

import pytest
from fastapi.testclient import TestClient

from autospec import api
from autospec.config import settings

client = TestClient(api.app)

FAKE_HIT = {"doc": "AUTOSAR_CP_SWS_NVRAMManager", "page": 72, "text": "NVM_E_WRITE_PROTECTED ..."}


@pytest.fixture
def fake_backend(monkeypatch):
    calls = {}

    def fake_search(q, k, mode):
        calls["search"] = (q, k, mode)
        return [FAKE_HIT] * k

    def fake_ask(question, mode):
        calls["ask"] = (question, mode)
        return {"covered": True, "answer": "It reports NVM_E_WRITE_PROTECTED.",
                "citations": [{"n": 1, "doc": FAKE_HIT["doc"], "page": 72}], "chunks": []}

    monkeypatch.setattr(api, "search", fake_search)
    monkeypatch.setattr(api, "ask", fake_ask)
    return calls


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_search_returns_passages(fake_backend):
    r = client.get("/search", params={"q": "write protected block", "k": 2})
    assert r.status_code == 200
    assert r.json() == [FAKE_HIT, FAKE_HIT]
    assert fake_backend["search"] == ("write protected block", 2, "hybrid_rerank")


@pytest.mark.parametrize("params", [{"q": "x"}, {"q": "valid query", "k": 50}, {"q": "valid query", "k": 0}])
def test_search_rejects_bad_input(fake_backend, params):
    assert client.get("/search", params=params).status_code == 422
    assert "search" not in fake_backend  # rejected before any work is done


def test_ask_uses_decomposition_by_default(fake_backend):
    r = client.post("/ask", json={"question": "What happens on a write-protected block?"})
    assert r.status_code == 200
    assert r.json()["citations"] == [{"doc": FAKE_HIT["doc"], "page": 72}]
    assert fake_backend["ask"][1] == "decomp_rerank"


def test_ask_rejects_unknown_mode(fake_backend):
    r = client.post("/ask", json={"question": "valid question", "mode": "magic"})
    assert r.status_code == 422


def test_ask_can_be_disabled(fake_backend, monkeypatch):
    monkeypatch.setattr(settings, "ask_enabled", False)
    r = client.post("/ask", json={"question": "valid question"})
    assert r.status_code == 503
    assert "ask" not in fake_backend


def test_log_summary():
    r = client.get("/logs/run_01.csv")
    assert r.status_code == 200
    assert r.json()["failed"] == 14


@pytest.mark.parametrize("name", ["nope.csv", "notes.txt", "..%2F..%2F.env"])
def test_log_rejects_unknown_files(name):
    assert client.get(f"/logs/{name}").status_code == 404
