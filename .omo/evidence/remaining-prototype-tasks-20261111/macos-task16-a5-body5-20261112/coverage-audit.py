"""Trace new per-column witnesses back to the preceding scope, without pooling trajectories."""
from collections import Counter
import csv
import json
from pathlib import Path
from sys import argv

root, previous = map(Path, argv[1:])


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def clean(d: dict) -> bool:
    return d["class"] == "resolved_decreasing_maxima" and not (
        d["pointwise_increase_above_floor_s"] or d["resolved_sign_reversal_s"])


def main() -> None:
    method = read(root / "case.json")
    old = read(previous / "coverage-summary.json")
    priority = ["yaw_rad"]
    plateau = sorted(set(old["remaining_secondary"]) - set(priority))
    targets = priority + plateau
    assert len(priority) == 1 and len(plateau) == 4 and sorted(targets) == old["remaining_secondary"]
    prior_cases = {k: read(previous / k / "vector.json") for k in old["cases"]}
    formal_cases = {}
    results = {}
    for case in method["formal_cases"]:
        p = root / case
        data = formal_cases[case] = read(p / "vector.json")
        assert len(data) == 54 and data["dc_return_J"]["class"] == "exact_constant"
        with (p / "differences.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == 165
        fine = {r["component"]: r for r in rows if (r["coarse"], r["fine"]) == ("h2", "h4")
                and r["component"] != "temperature_rise_K"}
        assert sorted(fine) == sorted(data)
        trace = read(p / "trace-summary.json")
        results[case] = {
            "grid_s": read(p / "comparison-summary.json")["grid_s"],
            "accepted": [d["accepted"] for d in trace.values()],
            "rejected": [sum(d["decisions"].values()) - d["accepted"] for d in trace.values()],
            "max_accepted_step_s": [d["max_h_s"] for d in trace.values()],
            "classes": dict(sorted(Counter(x["class"] for x in data.values()).items())),
            "worst_finest": max(fine.values(), key=lambda row: float(row["max_scaled"])),
            "outside_frozen_limit": [k for k,r in fine.items() if float(r["max_scaled"]) > .01],
            "resolved_increase_columns": [k for k,x in data.items() if x["pointwise_increase_above_floor_s"]],
            "resolved_sign_reversal_columns": [k for k,x in data.items() if x["resolved_sign_reversal_s"]],
            "new_clean": [k for k in targets if clean(data[k])],
        }

    found = {k: [c for c,d in formal_cases.items() if clean(d[k])] for k in targets}
    new = sorted(k for k, cases in found.items() if cases)
    new_priority = sorted(set(new) & set(priority))
    new_plateau = sorted(set(new) & set(plateau))
    summary = {
        "prior_clean": old["combined_clean"], "prior_priority": priority, "prior_secondary": plateau,
        "new_clean": new, "new_priority": new_priority, "new_secondary": new_plateau,
        "remaining_priority": sorted(set(priority)-set(new_priority)),
        "remaining_secondary": sorted(set(plateau)-set(new_plateau)),
        "combined_clean": old["combined_clean"]+len(new), "structural_constant": "dc_return_J",
        "formal_clean_witnesses": found, "cases": results,
    }
    (root / "coverage-summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    with (root / "target-coverage.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("component","priority","prior_candidate","previous_best_decreasing_fine_over_screen","case","class",
                         "coarse_mid_max","mid_fine_max","coarse_mid_max_over_screen","mid_fine_max_over_screen",
                         "above_screen_increase_s","resolved_sign_reversal_s","clean"))
        for k in targets:
            candidates = [(c,x[k]) for c,x in prior_cases.items()
                          if x[k]["coarse_mid_max"] > x[k]["mid_fine_max"]
                          and not (x[k]["pointwise_increase_above_floor_s"] or x[k]["resolved_sign_reversal_s"])]
            source, prior = max(candidates, key=lambda c: c[1]["mid_fine_max_over_floor"])
            best = prior["mid_fine_max_over_floor"]
            for case,d in formal_cases.items():
                x=d[k]
                writer.writerow((k,k in priority,source,best,case,x["class"],x["coarse_mid_max"],x["mid_fine_max"],
                                 x["coarse_mid_max_over_floor"],x["mid_fine_max_over_floor"],
                                 " ".join(map(str,x["pointwise_increase_above_floor_s"])),
                                 " ".join(map(str,x["resolved_sign_reversal_s"])),clean(x)))


if __name__ == "__main__":
    main()
