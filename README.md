# AutoSpec Assistant

![CI](https://github.com/Dvaghani/autospec-assistant/actions/workflows/ci.yml/badge.svg)

Ask questions about AUTOSAR specifications and get answers with page-level citations.
It works as an **MCP server** for Claude and other MCP clients, and as a **LangGraph agent** that also
analyses HiL test logs. Runs fully locally (Ollama + Qwen 2.5 7B, CPU embeddings); no paid API needed.

![demo](docs/demo.gif)

*Claude Code calling `analyze_test_log` and `search_specs` on the local MCP server (sped up 1.5×).*

**Retrieval hit@5: 52% → 100%** (dense only → hybrid + rerank), on 25 hand-written dev questions over 4 AUTOSAR specs.

## Results

Golden set: 40 hand-written questions over 4 specs (NvM, Fee, MemIf, Dem): lookup, requirement-ID,
multi-document and unanswerable. 30 dev / 10 held-out test. Raw runs are in [`evals/results/`](evals/results/).

**Retrieval** (dev, 25 answerable questions)

| Mode | hit@5 | MRR | Multi-doc: all refs in top 5 |
| --- | --- | --- | --- |
| Dense only (bge-small) | 52% | 0.40 | – |
| BM25 only | 88% | 0.67 | – |
| Hybrid (BM25 + dense, RRF) | 84% | 0.64 | 1/5 |
| Hybrid + cross-encoder rerank | 100% | 0.91 | 3/5 |
| + query decomposition | 100% | 0.91 | **5/5** |

**Answers** (Qwen 2.5 7B, graded by two separate LLM judges)

| Split | Mode | Correct | Faithful | Refusal on unanswerable |
| --- | --- | --- | --- | --- |
| Dev | hybrid + rerank | 24/25 | 24/25 | 5/5 |
| Dev | + decomposition | <DECOMP_CORRECT>/25 | <DECOMP_FAITHFUL>/25 | <DECOMP_REFUSAL>/5 |
| Test (single clean run) | hybrid + rerank | 5/8 | – | 2/2 |

**Agent router** (Qwen 2.5 7B): route + log file correct on 8/8 hand-written requests
(log / spec / both), see `evals/check_routes.py`.

The test split was run once, before any decomposition work, so it is the honest number.
Dev scores are likely optimistic: the questions were written after reading the specs.

## Architecture

```mermaid
flowchart LR
  PDF[AUTOSAR PDFs] --> P[PyMuPDF + clean] --> C[220-word chunks<br/>40 overlap]
  C --> E[bge-small embeddings] --> Q[(Qdrant)]
  C --> B[(BM25 corpus<br/>chunks.jsonl)]
  U[Question] --> D[Decompose<br/>Qwen, ≤3 parts]
  D --> H[Dense + BM25<br/>RRF fusion]
  Q --> H
  B --> H
  H --> R[bge-reranker-base] --> G[Qwen 2.5 7B<br/>JSON schema output]
  G --> A[Answer + doc/page citations<br/>or explicit refusal]
```

- **Ingestion:** PyMuPDF → cleaning (re-joins requirement IDs split across lines, e.g. `NVM_E_` / `REQ_FAILED`) → word chunks → bge-small-en-v1.5 → Qdrant.
- **Retrieval:** BM25 with a tokenizer that keeps IDs like `SWS_NvM_00279` whole, fused with dense search by RRF, top 20 reranked by `BAAI/bge-reranker-base`. For multi-part questions, the LLM splits the question and each part is searched separately (round-robin merge).
- **Generation:** constrained JSON output `{covered, answer, sources}`. Invalid source numbers are dropped; `covered=false` returns a fixed refusal.
- **MCP server** ([`mcp_server.py`](src/autospec/mcp_server.py)): tools `search_specs`, `answer_spec_question`, `analyze_test_log`; resource `spec://{doc}/{page}`; prompt `explain_requirement`.
- **Agent** ([`agent.py`](src/autospec/agent.py)): LangGraph graph that is itself an MCP client:

```mermaid
flowchart LR
  S([start]) --> route
  route -->|log / both| analyze_log
  route -->|spec| search
  analyze_log -->|both| search
  analyze_log -->|log only| answer
  search --> answer
  answer -->|not covered, < 2 rewrites| rewrite --> search
  answer --> E([end])
```

Fully local run (Qwen 2.5 7B via Ollama, no API key; idle time trimmed):

![local agent demo](docs/agent_demo.gif)

## Quickstart

Needs Docker, [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
git clone https://github.com/Dvaghani/autospec-assistant && cd autospec-assistant
cp .env.example .env                      # defaults work with a local Ollama
ollama pull qwen2.5:7b
docker compose up -d qdrant               # Qdrant on 127.0.0.1:6333
uv sync
uv run python scripts/download_specs.py   # specs are not in the repo
uv run python -m autospec.ingest          # ~2 min on CPU
uv run python -m autospec.rag "What does SWS_Fee_00172 require?"
```

Evals:

```bash
uv run python evals/check_retrieval.py              # retrieval, dev split
SPLIT=dev uv run python evals/run_evals.py          # answers + LLM judges
```

## HTTP API (Docker)

After ingesting, run the FastAPI service in a container. The image has the embedder and
reranker baked in (CPU-only torch, ~1.7 GB compressed) and runs as a non-root user.

```bash
docker compose up -d --build              # first build takes a few minutes
docker compose ps                         # api shows (healthy) once models are loaded
curl -s "localhost:8000/search?q=NVM_E_WRITE_PROTECTED&k=3"
```

| Endpoint | What it does |
|---|---|
| `GET /health` | liveness check |
| `GET /search?q=…&k=5` | hybrid + rerank passages with doc/page |
| `POST /ask` `{"question": "…"}` | cited answer via the local LLM (Ollama on the host) |
| `GET /logs/{name}` | HiL test log summary |

Interactive docs at `localhost:8000/docs`. The container uses host networking, so it reaches
Qdrant and Ollama on localhost; `data/` is mounted read-only.

## Use it from Claude Code (MCP)

```bash
claude mcp add autospec -e HF_HUB_OFFLINE=1 -- \
  uv --directory /path/to/autospec-assistant run python -m autospec.mcp_server
```

Then ask, for example: *"Analyse run_01.csv, then check in the NvM spec what NvM_WriteBlock does when a block is write protected."*

`search_specs` returns passages (not a finished answer), so a strong client model does the reasoning
over the evidence; `answer_spec_question` is there for weak clients. Note: when Claude is the client,
the retrieved passages are sent to Anthropic. With the agent or `rag.ask`, everything stays local.

## Data

Specs are not included. `scripts/download_specs.py` fetches them from autosar.org; see their license terms.
Test logs in `data/samples/logs/` are synthetic (`scripts/make_test_logs.py`). No company data is used.

---
Code is MIT licensed (see `LICENSE`). The license covers this code only, not the AUTOSAR specifications.