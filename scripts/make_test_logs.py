import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

SIGNALS = ["VehicleSpeed", "EngineRpm", "BrakePressure", "DoorLockState"]


def make_log(path: Path, steps: int = 200, fail_rate: float = 0.05, seed: int = 0) -> None:
    rng = random.Random(seed)
    t0 = datetime(2026, 1, 1, 8, 0)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "test_id", "signal", "expected", "measured", "result"])
        for i in range(steps):
            expected = round(rng.uniform(0, 100), 1)
            fail = rng.random() < fail_rate
            measured = expected + (rng.uniform(5, 20) if fail else rng.uniform(-0.5, 0.5))
            w.writerow([
                (t0 + timedelta(milliseconds=100 * i)).isoformat(),
                f"TC_{i // 20:03d}",
                rng.choice(SIGNALS),
                expected,
                round(measured, 1),
                "FAIL" if fail else "PASS",
            ])


if __name__ == "__main__":
    out = Path("data/samples/logs")
    out.mkdir(parents=True, exist_ok=True)
    for n in range(3):
        make_log(out / f"run_{n:02d}.csv", seed=n)
        print("wrote", out / f"run_{n:02d}.csv")
