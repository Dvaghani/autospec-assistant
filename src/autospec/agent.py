import asyncio
import json
import re
import sys
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from mcp import Client

from autospec.generate import REFUSAL, ask_json, format_sources
from autospec.mcp_client import SERVER

MAX_REWRITES = 2


class State(TypedDict, total=False):
    question: str
    route: str  # "spec", "log" or "both"
    log_file: str
    query: str
    passages: list[dict]
    log_summary: dict
    covered: bool
    answer: str
    sources: list[int]
    attempts: int
    trace: list[str]
    spec_question: str

LOG_FILE = re.compile(r"[\w.-]+\.csv")

ROUTE = """Decide which tools a request needs, and extract the specification question.
- "log": only about a test log (pass/fail counts, failed tests, failing signals).
- "spec": only about AUTOSAR specification behaviour, APIs or requirements.
- "both": asks about a test log AND about AUTOSAR specification behaviour.
spec_question: the part of the request about the AUTOSAR specs, rewritten as a standalone
question without the log part. Empty string if the route is "log".

Examples:
"Which tests failed in run_02.csv?" -> log, ""
"What does NvM_ReadBlock return on a CRC error?" -> spec, "What does NvM_ReadBlock return on a CRC error?"
"Summarise run_00.csv and explain what NvM_WriteAll does on failure." -> both, "What does NvM_WriteAll do on failure?"

Return JSON with: route, spec_question."""

ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "route": {"type": "string", "enum": ["spec", "log", "both"]},
        "spec_question": {"type": "string"},
    },
    "required": ["route", "spec_question"],
}

ANSWER = """Answer the user's request using ONLY the material given. The material can be
a test-log summary, numbered AUTOSAR spec passages, or both.
Return JSON with:
- covered: true if the material answers the request, even partly; otherwise false.
- answer: the answer. Empty string if not covered.
- sources: numbers of the spec passages you used, like [1, 3]. Empty list if none."""
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "covered": {"type": "boolean"},
        "answer": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["covered", "answer", "sources"],
}

REWRITE = """A search of the AUTOSAR specs found nothing useful for this question.
Write ONE better search query using AUTOSAR terms (module and API names such as
NvM_WriteBlock). Return JSON with: query."""
REWRITE_SCHEMA = {
    "type": "object",
    "properties": {"query": {"type": "string"}},
    "required": ["query"],
}

def describe_log(s: dict) -> str:
    if "error" in s:
        return f"Could not read the log: {s['error']}"
    signals = ", ".join(
        f"{name} {count}"
        for name, count in sorted(s["failed_signals"].items(), key=lambda kv: -kv[1])
    )
    return (
        f"{s['file']}: {s['failed']} of {s['total_steps']} steps failed, "
        f"in tests {', '.join(s['failed_tests'])}. Failures per signal: {signals}."
    )

def classify(question: str) -> dict:
    """Route a request and extract the log file and the spec part of the question."""
    r = ask_json(ROUTE, question, ROUTE_SCHEMA)
    match = LOG_FILE.search(question)
    return {
        "route": r["route"],
        "log_file": match.group(0) if match else "",
        "spec_question": r["spec_question"].strip() or question,
    }

def build_graph(mcp: Client):
    async def route(state: State) -> State:
        c = await asyncio.to_thread(classify, state["question"])
        return {**c, "query": c["spec_question"], "attempts": 0, "passages": [],
                "log_summary": {},
                "trace": [(f"route -> {c['route']} (log_file={c['log_file']!r}, "
                           f"spec_question={c['spec_question']!r})")]}

    async def analyze_log(state: State) -> State:
        res = await mcp.call_tool("analyze_test_log", {"file_name": state["log_file"]})
        summary = {"error": res.content[0].text} if res.is_error else res.structured_content
        return {"log_summary": summary,
                "trace": state["trace"] + [f"analyze_test_log({state['log_file']!r}) error={res.is_error}"]}

    async def search(state: State) -> State:
        res = await mcp.call_tool("search_specs", {"query": state["query"], "top_k": 5})
        passages = [] if res.is_error else res.structured_content["result"]
        pages = [p["page"] for p in passages]
        return {"passages": passages,
                "trace": state["trace"] + [f"search_specs({state['query']!r}) -> pages {pages}"]}

    async def answer(state: State) -> State:
        parts = []
        if state["log_summary"]:
            parts.append(f"Test-log summary:\n{json.dumps(state['log_summary'])}")
        if state["passages"]:
            parts.append(f"Spec passages:\n{format_sources(state['passages'])}")
        parts.append(f"Request: {state['question']}")
        material = "\n\n".join(parts)
        if state["route"] == "both":
            spec_material = (f"Spec passages:\n{format_sources(state['passages'])}\n\n"
                             f"Request: {state['spec_question']}")
            r = await asyncio.to_thread(ask_json, ANSWER, spec_material, ANSWER_SCHEMA)
            spec_text = r["answer"] if r["covered"] else REFUSAL
            text = f"Test log: {describe_log(state['log_summary'])}\n\nSpec: {spec_text}"
        else:
            r = await asyncio.to_thread(ask_json, ANSWER, material, ANSWER_SCHEMA)
            text = r["answer"] if r["covered"] else REFUSAL
        valid = sorted({n for n in r["sources"] if 1 <= n <= len(state["passages"])})
        return {"covered": r["covered"], "answer": text,
                "sources": valid, "trace": state["trace"] + [f"answer -> covered={r['covered']}"]}

    async def rewrite(state: State) -> State:
        user = f"Question: {state['spec_question']}\nPrevious query: {state['query']}"
        r = await asyncio.to_thread(ask_json, REWRITE, user, REWRITE_SCHEMA)
        return {"query": r["query"], "attempts": state["attempts"] + 1,
                "trace": state["trace"] + [f"rewrite -> {r['query']!r}"]}

    def after_route(state: State) -> str:
        if state["route"] in ("log", "both") and state["log_file"]:
            return "analyze_log"
        return "search"

    def after_log(state: State) -> str:
        return "search" if state["route"] == "both" else "answer"

    def after_answer(state: State) -> str:
        retry = not state["covered"] and state["route"] != "log" and state["attempts"] < MAX_REWRITES
        return "rewrite" if retry else END

    g = StateGraph(State)
    for name, fn in [("route", route), ("analyze_log", analyze_log), ("search", search),
                     ("answer", answer), ("rewrite", rewrite)]:
        g.add_node(name, fn)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", after_route, ["analyze_log", "search"])
    g.add_conditional_edges("analyze_log", after_log, ["search", "answer"])
    g.add_edge("search", "answer")
    g.add_conditional_edges("answer", after_answer, ["rewrite", END])
    g.add_edge("rewrite", "search")
    return g.compile()


async def run(question: str) -> State:
    async with Client(SERVER) as mcp:
        graph = build_graph(mcp)
        return await graph.ainvoke({"question": question})


if __name__ == "__main__":
    final = asyncio.run(run(" ".join(sys.argv[1:])))
    print("\n--- trace ---")
    print("\n".join(final["trace"]))
    print("\n--- answer ---")
    print(final["answer"])
    for n in final.get("sources", []):
        p = final["passages"][n - 1]
        print(f"  [{n}] {p['doc']}, p. {p['page']}")
