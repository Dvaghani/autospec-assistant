import json
from pathlib import Path

from autospec.agent import classify

CASES = [json.loads(line) for line in Path("evals/agent_routes.jsonl").read_text().splitlines() if line.strip()]

ok = 0
for c in CASES:
    got = classify(c["question"])
    good = got["route"] == c["route"] and got["log_file"] == c["log_file"]
    ok += good
    print(f"{'OK ' if good else 'BAD'} {c['route']:>4} -> {got['route']:<4} | {got['spec_question'][:70]}")
print(f"\nRoute + log file correct: {ok}/{len(CASES)}")