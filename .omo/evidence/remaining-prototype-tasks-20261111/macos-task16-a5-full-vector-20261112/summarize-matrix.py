"""Summarize the five named vector audits without dropping per-case exceptions."""
from collections import Counter
import csv
import json
from pathlib import Path
from sys import argv


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def main(root: Path) -> None:
    modes = ("1", "3", "7", "17")
    scopes = {"prior": read(root / "prior-vector.json")}
    scopes.update({m: read(root / f"formal-{m}" / "vector.json") for m in modes})
    columns = sorted(scopes["prior"])
    assert len(columns) == 54
    assert all(sorted(v) == columns for v in scopes.values())
    summary = {}
    for case, audit in scopes.items():
        entry = {
            "classes": dict(sorted(Counter(v["class"] for v in audit.values()).items())),
            "raw_point_increase_columns": sum(bool(v["pointwise_increase_s"]) for v in audit.values()),
            "resolved_point_increase_columns": sum(bool(v["pointwise_increase_above_floor_s"]) for v in audit.values()),
            "resolved_sign_reversal_columns": sum(bool(v["resolved_sign_reversal_s"]) for v in audit.values()),
            "exact_constants": [k for k, v in audit.items() if v["class"] == "exact_constant"],
            "resolved_nonshrinking_maxima": [k for k, v in audit.items() if v["class"] == "resolved_maximum_does_not_shrink"],
        }
        if case in modes:
            base = root / f"formal-{case}"
            with (base / "differences.csv").open(newline="") as stream:
                diffs = list(csv.DictReader(stream))
            fine = [r for r in diffs if r["coarse"] == "h2" and r["fine"] == "h4" and r["component"] != "temperature_rise_K"]
            assert len(fine) == 54 and len(diffs) == 165
            assert sorted(r["component"] for r in fine) == columns
            worst = max(fine, key=lambda r: float(r["max_scaled"]))
            traces = read(base / "trace-summary.json")
            entry.update(
                worst_finest_pair={k: worst[k] for k in ("component", "max_scaled", "max_scaled_time_s")},
                finest_pair_exceeding_1_percent=[r["component"] for r in fine if float(r["max_scaled"]) > .01],
                accepted=[t["accepted"] for t in traces.values()],
                rejected=[sum(t["decisions"].values()) - t["accepted"] for t in traces.values()],
                actual_max_h_s=[t["max_h_s"] for t in traces.values()],
            )
        summary[case] = entry

    def witnesses(k: str, candidates: tuple[str, ...], pointwise: bool) -> list[str]:
        out = []
        for c in candidates:
            v = scopes[c][k]
            if v["class"] == "resolved_decreasing_maxima" and (
                not pointwise or not (v["pointwise_increase_above_floor_s"] or v["resolved_sign_reversal_s"])
            ):
                out.append(c)
        return out

    with (root / "coverage.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("component", *(f"{c}_class" for c in scopes),
                         "formal_resolved_decreasing_cases", "formal_clean_witness_cases",
                         "prior_and_formal_clean_witness_cases"))
        for k in columns:
            writer.writerow((k, *(a[k]["class"] for a in scopes.values()),
                             " ".join(witnesses(k, modes, False)), " ".join(witnesses(k, modes, True)),
                             " ".join(witnesses(k, tuple(scopes), True))))

    formal_missing = [k for k in columns if not witnesses(k, modes, True)]
    combined_missing = [k for k in columns if not witnesses(k, tuple(scopes), True)]
    constants = [k for k in columns if all(scopes[c][k]["class"] == "exact_constant" for c in modes)]
    never_resolved_both = [k for k in combined_missing if all(
        not scopes[c][k]["class"].startswith("resolved_") for c in scopes
    )]
    activated = sorted(set(summary["prior"]["exact_constants"]) - set(constants))
    out = {
        "case_summaries": summary,
        "formal_active": len(columns) - len(constants),
        "formal_exact_constants": constants,
        "formal_resolved_decreasing_coverage": sum(bool(witnesses(k, modes, False)) for k in columns),
        "formal_clean_coverage": len(columns) - len(formal_missing),
        "prior_and_formal_clean_coverage": len(columns) - len(combined_missing),
        "formal_no_clean_witness": formal_missing,
        "prior_and_formal_no_clean_witness": combined_missing,
        "never_resolved_both_at_maxima": never_resolved_both,
        "activated_former_constants_spans": {k: {c: scopes[c][k]["max_time_span"] for c in modes} for k in activated},
        "scope": "Union describes column coverage across different test cases only. A clean witness has resolved decreasing maxima and neither an above-screen pointwise increase nor a resolved sign reversal in that case."
    }
    (root / "matrix-summary.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(argv[1]))
