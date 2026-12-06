import csv
from collections import Counter
from pathlib import Path

LOG_DIR = Path("data/samples/logs").resolve()


def available_logs() -> list[str]:
    return sorted(p.name for p in LOG_DIR.glob("*.csv"))


def safe_path(name: str) -> Path:
    path = (LOG_DIR / name).resolve()
    if not path.is_relative_to(LOG_DIR) or path.suffix != ".csv" or not path.is_file():
        raise ValueError(f"Unknown log {name!r}. Available: {available_logs()}")
    return path


def analyze_log(name: str) -> dict:
    with safe_path(name).open(newline="") as f:
        rows = list(csv.DictReader(f))
    counts = Counter(r["result"] for r in rows)
    failures = [r for r in rows if r["result"] == "FAIL"]
    return {
        "file": name,
        "total_steps": len(rows),
        "passed": counts.get("PASS", 0),
        "failed": counts.get("FAIL", 0),
        "failed_tests": sorted({r["test_id"] for r in failures}),
        "failed_signals": dict(Counter(r["signal"] for r in failures)),
        "first_failures": failures[:5],
    }
