import json
import sys
import time
import os

from datetime import date
from pathlib import Path

from autospec.config import settings
from autospec.generate import client, format_sources
from autospec.rag import ask

SPLIT = os.environ.get("SPLIT", "dev")
GOLDEN = [
    q for q in (json.loads(line) for line in Path("evals/golden.jsonl").read_text().splitlines() if line.strip())
    if q["split"] == SPLIT
]

FAITHFUL = """You check whether an answer to a question is supported by its sources.
Use the question only to understand what the answer means.
Do NOT judge whether it answers the question correctly; that is checked separately.
Return JSON with:
- reason: one short sentence.
- faithful: true if every factual claim in the answer is stated in the sources.
A short or incomplete answer can still be faithful."""

CORRECT = """You compare an answer with the expected answer to a question about AUTOSAR specs.
Return JSON with:
- reason: one short sentence.
- correct: true if the answer contains the key facts of the expected answer.
Extra details, quoting the source, or different wording are fine.
It is incorrect only if a key fact is missing or contradicted."""


def verdict(system: str, user: str, field: str) -> dict:
    schema = {
        "type": "object",
        "properties": {"reason": {"type": "string"}, field: {"type": "boolean"}},
        "required": ["reason", field],
    }
    resp = client.chat.completions.create(
        model=settings.llm_model,
        temperature=0,
        max_tokens=300,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_schema", "json_schema": {"name": field, "schema": schema}},
    )
    return json.loads(resp.choices[0].message.content or "")


def judge(question: str, answer: str, expected: str, sources: list[dict]) -> dict:
    f = verdict(
        FAITHFUL,
        f"Question: {question}\n\nSources:\n{format_sources(sources)}\n\nAnswer: {answer}",
        "faithful",
    )
    c = verdict(CORRECT, f"Question: {question}\nExpected answer: {expected}\nAnswer: {answer}", "correct")
    return {
        "faithful": f["faithful"],
        "correct": c["correct"],
        "reason": f"F: {f['reason']} / C: {c['reason']}",
    }

def grade(q: dict, mode: str) -> dict:
    out = ask(q["question"], mode=mode)
    row = {"id": q["id"], "type": q["type"], "answer": out["answer"],
           "pages": [c["page"] for c in out["citations"]]}

    if not q["refs"]:  # unanswerable: it should refuse
        row["refused"] = not out["covered"]
        return row

    row["page_ok"] = any(
        c["doc"] == r["doc"] and c["page"] in r["pages"]
        for c in out["citations"] for r in q["refs"]
    )
    if not out["covered"]:
        row |= {"correct": False, "faithful": None, "reason": "refused"}
    elif not out["citations"]:
        row |= {"correct": False, "faithful": False, "reason": "no citations"}
    else:
        cited = [out["chunks"][c["n"] - 1] for c in out["citations"]]
        row |= judge(q["question"], out["answer"], q["answer"], cited)
    return row


def share(values: list) -> str:
    values = [v for v in values if v is not None]
    return f"{sum(values) / len(values):.0%} ({sum(values)}/{len(values)})" if values else "n/a"


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "decomp_rerank"
    rows = []
    for q in GOLDEN:
        start = time.time()
        row = grade(q, mode)
        rows.append(row)
        print(f"{row['id']} {time.time() - start:5.1f}s  "
              + "  ".join(f"{k}={row[k]}" for k in ("correct", "faithful", "page_ok", "refused") if k in row))

    answerable = [r for r in rows if "refused" not in r]
    unanswerable = [r for r in rows if "refused" in r]
    summary = [
        f"# Eval: {mode}, split={SPLIT} ({date.today()}, {settings.llm_model})",
        "",
        "| Metric | Score |",
        "| --- | --- |",
        f"| Correct | {share([r['correct'] for r in answerable])} |",
        f"| Faithful (answered only) | {share([r['faithful'] for r in answerable])} |",
        f"| Right page cited | {share([r['page_ok'] for r in answerable])} |",
        f"| Refusal accuracy | {share([r['refused'] for r in unanswerable])} |",
        "",
        "| id | type | correct | faithful | pages | answer | judge reason |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        summary.append(
            f"| {r['id']} | {r['type']} | {r.get('correct', '-')} | {r.get('faithful', '-')} "
            f"| {r['pages']} | {r['answer'][:150]} | {r.get('reason', '')[:150]} |"
        )

    out = Path(f"evals/results/{date.today()}-{SPLIT}-{mode}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    out.write_text("\n".join(summary) + "\n")
    print("\n" + "\n".join(summary[:8]))
    print(f"\nSaved: {out}")
