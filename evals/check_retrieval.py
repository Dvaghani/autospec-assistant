import json
import statistics
import sys
import os

from pathlib import Path

from autospec.retrieve import search

SPLIT = os.environ.get("SPLIT", "dev")
GOLDEN = [
    q for q in (json.loads(line) for line in Path("evals/golden.jsonl").read_text().splitlines() if line.strip())
    if q["split"] == SPLIT
]
ANSWERABLE = [q for q in GOLDEN if q["refs"]]


def matches(hit: dict, item: dict) -> bool:
    return any(hit["doc"] == r["doc"] and hit["page"] in r["pages"] for r in item["refs"])


def first_hit_rank(hits: list[dict], item: dict) -> int | None:
    for rank, hit in enumerate(hits, start=1):
        if matches(hit, item):
            return rank
    return None

def all_refs_found(hits: list[dict], item: dict) -> bool:
    return all(
        any(h["doc"] == r["doc"] and h["page"] in r["pages"] for h in hits)
        for r in item["refs"]
    )

modes = sys.argv[1:] or ["dense", "bm25", "hybrid"]
hits = {mode: [search(q["question"], k=5, mode=mode) for q in ANSWERABLE] for mode in modes}
ranks = {mode: [first_hit_rank(h, q) for h, q in zip(hits[mode], ANSWERABLE)] for mode in modes}

print(f"\n{'id':4} {'type':7} " + " ".join(f"{m:>7}" for m in modes))
for i, q in enumerate(ANSWERABLE):
    print(f"{q['id']:4} {q['type']:7} " + " ".join(f"{ranks[m][i] or '-':>7}" for m in modes))

print()
for mode in modes:
    r = ranks[mode]
    hit = sum(x is not None for x in r) / len(r)
    mrr = statistics.mean(1 / x if x else 0 for x in r)
    print(f"{mode:7}  hit@5 {hit:4.0%}   MRR {mrr:.2f}")

multi = [i for i, q in enumerate(ANSWERABLE) if len(q["refs"]) > 1]
if multi:
    print()
    for mode in modes:
        found = [all_refs_found(hits[mode][i], ANSWERABLE[i]) for i in multi]
        missed = [ANSWERABLE[i]["id"] for i, ok in zip(multi, found) if not ok]
        print(f"{mode:13}  all refs in top 5 (multihop): {sum(found)}/{len(multi)}   missed: {missed}")