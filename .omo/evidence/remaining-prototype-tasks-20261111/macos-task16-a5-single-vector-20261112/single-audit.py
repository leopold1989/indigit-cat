"""Summarize one case at a time; keep each signed public-sample pair."""
from collections import Counter
import csv
import json
import math
from pathlib import Path
from sys import argv


FOCUS = ("pitch_rad", "roll_rad", "yaw_rad", "y_m", "z_s_m")
STRUCTURAL_ZERO = "dc_return_J"
LEVELS = ("h", "h2", "h4")


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def clean(data: dict) -> bool:
    return data["class"] == "resolved_decreasing_maxima" and not (
        data["pointwise_increase_above_floor_s"] or data["resolved_sign_reversal_s"])


def summarize(directory: Path) -> dict:
    audit = read(directory / "vector.json")
    samples = {level: csv_rows(directory / f"{level}.csv") for level in LEVELS}
    raw_zero = [float(row[STRUCTURAL_ZERO]) for rows in samples.values() for row in rows]
    assert len(audit) == 54 and all(x == 0 for x in raw_zero)
    active = {k: d for k, d in audit.items() if k != STRUCTURAL_ZERO}
    assert all(d["max_time_span"] > 0 for d in active.values())
    comparisons = csv_rows(directory / "differences.csv")
    finest = [r for r in comparisons if (r["coarse"],r["fine"]) == ("h2","h4")
              and r["component"] != "temperature_rise_K"]
    assert len(comparisons) == 165 and len(finest) == 54
    trace = read(directory / "trace-summary.json")
    raw = {k: d["pointwise_increase_s"] for k,d in active.items() if d["pointwise_increase_s"]}
    increases = {k: d["pointwise_increase_above_floor_s"] for k,d in active.items()
                 if d["pointwise_increase_above_floor_s"]}
    reversals = {k: d["resolved_sign_reversal_s"] for k,d in active.items()
                 if d["resolved_sign_reversal_s"]}
    return {
        "grid_s": [float(row["time_s"]) for row in samples["h"]],
        "accepted": [t["accepted"] for t in trace.values()],
        "rejected": [sum(t["decisions"].values()) - t["accepted"] for t in trace.values()],
        "max_accepted_step_s": [t["max_h_s"] for t in trace.values()],
        "finest_pair_worst": max(finest, key=lambda row: float(row["max_scaled"])),
        "outside_frozen_1_percent": [r["component"] for r in finest if float(r["max_scaled"]) > .01],
        "structural_zero": STRUCTURAL_ZERO,
        "classes": dict(sorted(Counter(d["class"] for d in active.values()).items())),
        "class_columns": {kind: [k for k,d in active.items() if d["class"] == kind]
                          for kind in sorted({d["class"] for d in active.values()})},
        "clean_columns": [k for k,d in active.items() if clean(d)],
        "focus": {k: {**active[k], "clean": clean(active[k])} for k in FOCUS},
        "raw_pointwise_increase": raw,
        "above_screen_pointwise_increase": increases,
        "resolved_sign_reversals": reversals,
        "points_with_raw_increase": sum(map(len,raw.values())),
        "points_with_above_screen_increase": sum(map(len,increases.values())),
        "points_with_resolved_sign_reversal": sum(map(len,reversals.values())),
        "full_active_vector_clean": all(map(clean,active.values())),
    }


def main(root: Path, previous: Path) -> None:
    method = read(root / "case.json")
    label = method["formal_case"]
    directory = root / label
    formal = summarize(directory)
    result = {"prior": {str(m): summarize(previous / f"formal-{m}") for m in (289,311,315)},
              "formal_case": label, "formal": formal}
    (root / "single-summary.json").write_text(json.dumps(result,indent=2)+"\n")
    audit = read(directory / "vector.json")
    assert len(audit) == 54
    with (root / "active-pointwise.csv").open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(("component","time_s","h_minus_h2","h2_minus_h4","screen","raw_increase",
                      "above_screen_increase","resolved_sign_reversal","maxima_class","clean_column"))
        for key,d in audit.items():
            if key == STRUCTURAL_ZERO:
                continue
            for row in d["pairs"]:
                t,a,b,q = (row[k] for k in ("time_s","coarse_minus_mid","mid_minus_fine","screen"))
                assert all(math.isfinite(x) for x in (t,a,b,q))
                out.writerow((key,t,a,b,q,abs(b)>abs(a),abs(b)-abs(a)>q,
                              abs(a)>q and abs(b)>q and a*b<0,d["class"],clean(d)))


if __name__ == "__main__":
    main(*map(Path,argv[1:]))
