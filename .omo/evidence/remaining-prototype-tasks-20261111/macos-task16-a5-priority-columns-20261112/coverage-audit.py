"""Audit the unresolved prior columns and retain every formal per-column verdict."""
from collections import Counter
import csv
import json
from pathlib import Path
from sys import argv

root, old = map(Path, argv[1:])


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def has_clean(d: dict) -> bool:
    return d["class"] == "resolved_decreasing_maxima" and not (
        d["pointwise_increase_above_floor_s"] or d["resolved_sign_reversal_s"])


def main() -> None:
    methods = read(root / "case.json")
    baseline = read(old / "matrix-summary.json")
    prev = [read(old / "prior-vector.json"), *(read(old / f"formal-{i}" / "vector.json") for i in (1,3,7,17))]
    outstanding = sorted(set(baseline["prior_and_formal_no_clean_witness"]) - {"dc_return_J"})
    assert len(outstanding) == 23
    priority = [k for k in outstanding if any(v[k]["class"] == "varying_one_pair_at_floor" for v in prev)]
    plateau = sorted(set(outstanding) - set(priority))
    assert len(priority) == 14 and len(plateau) == 9
    assert all(all(v[k]["mid_fine_max_over_floor"] <= 1. for v in prev) for k in outstanding)
    cases = {}
    summary = {}
    for label in methods["formal_cases"]:
        directory = root / label
        data = cases[label] = read(directory / "vector.json")
        assert sorted(data) == sorted(prev[0])
        assert data["dc_return_J"]["class"] == "exact_constant"
        with (directory / "differences.csv").open(newline="") as stream:
            diffs = list(csv.DictReader(stream))
        assert len(diffs) == 165
        fine = [d for d in diffs if (d["coarse"], d["fine"]) == ("h2","h4") and d["component"] != "temperature_rise_K"]
        assert sorted(d["component"] for d in fine) == sorted(data)
        trace = read(directory / "trace-summary.json")
        summary[label] = {
            "accepted": [r["accepted"] for r in trace.values()],
            "rejected": [sum(r["decisions"].values()) - r["accepted"] for r in trace.values()],
            "max_accepted_step_s": [r["max_h_s"] for r in trace.values()],
            "worst_finest": max(fine, key=lambda r: float(r["max_scaled"])),
            "outside_frozen_limit": [r["component"] for r in fine if float(r["max_scaled"]) > .01],
            "classes": dict(sorted(Counter(d["class"] for d in data.values()).items())),
            "resolved_increase_columns": [k for k,d in data.items() if d["pointwise_increase_above_floor_s"]],
            "resolved_sign_reversal_columns": [k for k,d in data.items() if d["resolved_sign_reversal_s"]],
            "new_clean": [k for k in outstanding if has_clean(data[k])],
        }
    found = [k for k in outstanding if any(has_clean(d[k]) for d in cases.values())]
    found_p = sorted(set(found) & set(priority))
    found_b = sorted(set(found) & set(plateau))
    resolved = [k for k in outstanding if any(d[k]["class"].startswith("resolved_") for d in cases.values())]
    matrix = {"previous_clean": baseline["prior_and_formal_clean_coverage"], "priority": priority,
              "both_pairs_at_floor_previously": plateau,
              "newly_resolved_both_maxima": resolved, "new_clean_priority": found_p, "new_clean_prior_plateau": found_b,
              "new_clean": found, "still_missing": sorted(set(outstanding) - set(found)),
              "remaining_priority": sorted(set(priority) - set(found)),
              "remaining_prior_plateau": sorted(set(plateau) - set(found)),
              "combined_clean": baseline["prior_and_formal_clean_coverage"] + len(found),
              "structural_constant": "dc_return_J", "cases": summary}
    (root / "coverage-summary.json").write_text(json.dumps(matrix, indent=2) + "\n")
    with (root / "priority-coverage.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("component","prior_group","formal_case","class","coarse_mid_max_over_floor","mid_fine_max_over_floor",
                         "above_screen_increase_s","resolved_sign_reversal_s","clean"))
        for k in priority + plateau:
            for label, data in cases.items():
                d = data[k]
                writer.writerow((k, "one_pair" if k in priority else "both_at_floor", label, d["class"],
                                 d["coarse_mid_max_over_floor"], d["mid_fine_max_over_floor"],
                                 " ".join(map(str,d["pointwise_increase_above_floor_s"])),
                                 " ".join(map(str,d["resolved_sign_reversal_s"])), has_clean(d)))


if __name__ == "__main__":
    main()
