# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Compare recorded baseline/candidate runs without relaxing numerical equality.

Run with the fixed project Python from this directory's repository root.
Raw accepted-step CSVs remain in the corresponding build/probes directories.
"""
import hashlib
import json
from pathlib import Path
import shlex

ROOT = Path(__file__).resolve().parent


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def numerical_lines(path: Path) -> list[str]:
    return [line for line in path.read_text().splitlines()
            if line.startswith(("identity ", "row,", "stage_sha256=", "first_step="))]


def summary(path: Path) -> dict[str, str]:
    line = next(line for line in path.read_text().splitlines() if line.startswith("summary "))
    return dict(item.split("=", 1) for item in line.split()[1:])


def main() -> int:
    pairs = []
    failed = False
    for baseline in sorted(ROOT.glob("*-A-*-r*.log")) + sorted(ROOT.glob("A1-*-r1.log")):
        candidates = [baseline.with_name(baseline.name.replace("-A-", "-B-", 1))]
        if baseline.name.startswith("A1-"):
            candidates = [baseline.with_name(baseline.name.replace("A1-", label, 1)) for label in ("B1-", "B2-", "A2-")]
        for candidate in candidates:
            a, b = summary(baseline), summary(candidate)
            numeric_summary_a = {k: v for k, v in a.items() if k not in ("wall_s", "cpu_s")}
            numeric_summary_b = {k: v for k, v in b.items() if k not in ("wall_s", "cpu_s")}
            traces = [Path(shlex.split(p.with_suffix(".command").read_text())[-1]) for p in (baseline, candidate)]
            trace_bytes = [p.read_bytes() for p in traces]
            exits = [int(p.with_suffix(".exit").read_text()) for p in (baseline, candidate)]
            equal = numerical_lines(baseline) == numerical_lines(candidate) and numeric_summary_a == numeric_summary_b and trace_bytes[0] == trace_bytes[1] and exits == [0, 0]
            failed |= not equal
            pairs.append({"baseline": baseline.name, "candidate": candidate.name,
                          "exact_numerical_equal": equal, "exit_codes": exits,
                          "numeric_lines_sha256": [digest("\n".join(numerical_lines(p)).encode()) for p in (baseline, candidate)],
                          "accepted_step_sha256": [digest(data) for data in trace_bytes],
                          "accepted_step_bytes": [len(data) for data in trace_bytes],
                          "summaries": [a, b]})
    timing = []
    for baseline in sorted(ROOT.glob("A1-*-r1.log")):
        arms = {arm: summary(baseline.with_name(baseline.name.replace("A1", arm, 1))) for arm in ("A1", "B1", "B2", "A2")}
        a = (float(arms["A1"]["wall_s"]) + float(arms["A2"]["wall_s"])) / 2
        b = (float(arms["B1"]["wall_s"]) + float(arms["B2"]["wall_s"])) / 2
        timing.append({"case": baseline.name[3:], "baseline_wall_s": a, "candidate_wall_s": b,
                       "candidate_over_baseline": b / a, "reduction_fraction": 1 - b / a})
    output = {"scope": "0.2s prefixes only; not full long acceptance", "pairs": pairs,
              "abba": timing, "all_exact_equal": bool(pairs) and not failed}
    (ROOT / "comparison.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({"pairs": len(pairs), "all_exact_equal": output["all_exact_equal"], "abba": timing}, indent=2))
    return 1 if failed or not pairs else 0


if __name__ == "__main__":
    raise SystemExit(main())
