"""Check actual joint trial history against public commits and DP54 stage time identities."""

import csv
import json
import math
from collections import Counter
from pathlib import Path
from sys import argv
from typing import Final


LEVELS: Final = {"h": (0.004, 1), "h2": (0.002, 2), "h4": (0.001, 4)}
GRID: Final = (0., .004, .008, .012, .016)
DP_C: Final = (0., 1 / 5, 3 / 10, 4 / 5, 8 / 9, 1., 1.)


class TraceError(RuntimeError):
    """Actual telemetry contradicts the frozen case or the step controller contract."""


def check(ok: bool, message: str) -> None:
    if not ok:
        raise TraceError(message)


def near(a: float, b: float) -> bool:
    """Compare equivalent time computations within their rounding precision."""
    return abs(a - b) <= 16 * math.ulp(max(abs(a), abs(b), .001))


def run(directory: Path, sample_step: float = .004, maximum_h: float = .004,
        initial_h: float = .004, interval_count: int = 4) -> None:
    """Reconstruct accepted timeline, rejection categories, and actual step refinement."""
    with (directory / "actual-step-history.csv").open(newline="") as stream:
        trace = tuple(csv.DictReader(stream))
    observed: dict[str, dict[str, float | int | dict[str, int]]] = {}
    grid = tuple(i * sample_step for i in range(int(interval_count) + 1))
    levels = {name: (maximum_h / div, div) for name, (_, div) in LEVELS.items()}
    ids = {(r["level"], r["trial_id"]) for r in trace}
    check(len(trace) == len(ids) and all(level in LEVELS for level, _ in ids), "duplicate or foreign trial")
    for level, (max_h, divisor) in levels.items():
        position = grid[0]
        accepted_h: list[float] = []
        decisions: Counter[str] = Counter()
        max_aux = 0.
        max_mech = 0.
        for i in range(1, len(grid)):
            part = [r for r in trace if r["level"] == level and int(r["public_step"]) == i]
            check(bool(part) and near(position, grid[i - 1]), f"{level}/{i}: public prefix missing")
            check(float(part[0]["h_s"]) <= initial_h / divisor, f"{level}/{i}: first trial exceeds initial cap")
            for row in part:
                h = float(row["h_s"])
                start = float(row["start_s"])
                t = float(row["time_s"])
                n = int(row["completed_stages"])
                label = row["decision"]
                rate = float(row["rate_per_s"])
                joint, mech, aux = (float(row[k]) for k in ("joint_error", "mechanical_error", "auxiliary_error"))
                check(near(start, position) and 0 < h <= max_h and 0 <= n <= 7, f"{row['trial_id']}: wrong origin/cap")
                for j in range(n):
                    check(near(float(row[f"stage{j}_s"]), start + DP_C[j] * h), f"{row['trial_id']}: wrong stage {j}")
                decisions[label] += 1
                match label:
                    case "accepted":
                        check(n == 7 and near(t, start + h) and t > start and t <= grid[i],
                              f"{row['trial_id']}: accepted without all stages or outside public boundary")
                        check(0 <= joint <= 1 and joint == max(mech, aux), f"{row['trial_id']}: accepted wrong error")
                        check(rate > 0 and h <= .2 / (divisor * rate) + 1e-15, f"{row['trial_id']}: accepted above rate cap")
                        accepted_h.append(h)
                        position = t
                        max_aux = max(max_aux, aux)
                        max_mech = max(max_mech, mech)
                    case "embedded_error":
                        check(n == 7 and joint > 1 and joint == max(mech, aux),
                              f"{row['trial_id']}: wrong error rejection")
                    case "rate_limit":
                        check(rate > 0 and h > .2 / (divisor * rate), f"{row['trial_id']}: wrong rate rejection")
                    case _:
                        raise TraceError(f"{row['trial_id']}: {label} in completed A5 run")
            check(near(position, grid[i]), f"{level}/{i}: accepted trials do not cover public step")
        observed[level] = {"accepted": len(accepted_h), "decisions": dict(decisions), "min_h_s": min(accepted_h),
                           "max_h_s": max(accepted_h), "max_accepted_aux_error": max_aux,
                           "max_accepted_mechanical_error": max_mech}
    max_steps = [observed[level]["max_h_s"] for level in LEVELS]
    min_counts = [observed[level]["accepted"] for level in LEVELS]
    check(max_steps[0] > max_steps[1] > max_steps[2] and min_counts[0] < min_counts[1] < min_counts[2],
          "actual accepted steps do not establish refinement")
    (directory / "trace-summary.json").write_text(json.dumps(observed, indent=2) + "\n")


if __name__ == "__main__":
    run(Path(argv[1]), *map(float, argv[2:]))
