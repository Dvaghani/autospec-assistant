import json
import statistics
import sys
from pathlib import Path

from autospec.retrieve import search

GOLDEN = [
    json.loads(line)
    for line in Path("evals/golden.jsonl").read_text().splitlines()
    if line.strip()
]
ANSWERABLE = [q for q in GOLDEN if q["pages"]]


def first_hit_rank(hits: list[dict], item: dict) -> int | None:
    for rank, hit in enumerate(hits, start=1):
        if hit["doc"] == item["doc"] and hit["page"] in item["pages"]:
            return rank
    return None


modes = sys.argv[1:] or ["dense", "bm25", "hybrid"]
ranks = {
    mode: [first_hit_rank(search(q["question"], k=5, mode=mode), q) for q in ANSWERABLE]
    for mode in modes
}

print(f"\n{'id':4} {'type':7} " + " ".join(f"{m:>7}" for m in modes))
for i, q in enumerate(ANSWERABLE):
    print(f"{q['id']:4} {q['type']:7} " + " ".join(f"{ranks[m][i] or '-':>7}" for m in modes))

print()
for mode in modes:
    r = ranks[mode]
    hit = sum(x is not None for x in r) / len(r)
    mrr = statistics.mean(1 / x if x else 0 for x in r)
    print(f"{mode:7}  hit@5 {hit:4.0%}   MRR {mrr:.2f}")