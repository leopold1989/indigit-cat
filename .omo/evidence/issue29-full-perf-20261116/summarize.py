# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# How to run: fixed CPython 3.12.6 -I -B summarize.py, after the runner has exited.
"""Audit current receipts against the existing CTest and 600s/1ms protocol."""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
from typing import Final, TypedDict
import xml.etree.ElementTree as ET

ROOT: Final = Path(__file__).resolve().parent
PROJECT: Final = ROOT.parents[2]
BUILD: Final = PROJECT / "build-issue29-full-perf-20261116"


class EnvironmentSummary(TypedDict):
    samples: int
    max_utc_gap_s: float | None
    clock_discontinuities_over_5s: int
    speed_limit_min: int | None
    speed_limit_max: int | None
    samples_on_ac: int
    query_failures: int
    actual_cpu_temperature_frequency: str


def environment(directory: Path) -> EnvironmentSummary:
    """The 5s clock-difference flag diagnoses sleep; it is not an acceptance tolerance."""
    rows = [json.loads(line) for line in (directory / "environment.jsonl").read_text().splitlines()]
    gaps = [(datetime.fromisoformat(b["utc"]) - datetime.fromisoformat(a["utc"])).total_seconds()
            for a, b in zip(rows, rows[1:])]
    breaks = sum(utc - (b["elapsed_s"] - a["elapsed_s"]) > 5
                 for a, b, utc in zip(rows, rows[1:], gaps))
    limits = [int(match.group(1)) for row in rows
              if (match := re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", row["thermal"]))]
    return EnvironmentSummary(samples=len(rows), max_utc_gap_s=max(gaps, default=None),
                              clock_discontinuities_over_5s=breaks,
                              speed_limit_min=min(limits, default=None), speed_limit_max=max(limits, default=None),
                              samples_on_ac=sum("Now drawing from 'AC Power'" in row["battery"] for row in rows),
                              query_failures=sum(row[key] != 0 for row in rows for key in ("thermal_exit", "battery_exit", "ps_exit")),
                              actual_cpu_temperature_frequency="UNAVAILABLE")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> int:
    """Produce explicit per-gate results; a zero CLI exit alone cannot pass a run."""
    frozen = json.loads((ROOT / "frozen-inputs.json").read_text())
    changed_inputs = [name for name, value in frozen["files"].items()
                      if digest(PROJECT / name) != value["sha256"]]
    registry = json.loads((ROOT / "registered-all.json").read_text())["tests"]
    expected = {test["name"] for test in registry}
    labels = {test["name"]: {prop["name"]: prop["value"] for prop in test["properties"]} for test in registry}
    suite = ET.parse(ROOT / "full-ctest.xml").getroot()
    cases = suite.findall("testcase")
    ctest_result = json.loads((ROOT / "full-ctest/result.json").read_text())
    details = [{"name": case.attrib["name"], "seconds": float(case.attrib["time"]),
                "status": case.attrib.get("status"),
                "passed": case.attrib.get("status") == "run" and
                          all(case.find(kind) is None for kind in ("failure", "error", "skipped")),
                "failure": case.find("failure").attrib if case.find("failure") is not None else None,
                "labels": labels[case.attrib["name"]].get("LABELS", [])} for case in cases]
    names = [row["name"] for row in details]
    ctest = {"exit": ctest_result["exit_code"], "registered": len(expected), "executed": len(cases),
             "passed": sum(row["passed"] for row in details),
             "missing": sorted(expected - set(names)), "unexpected": sorted(set(names) - expected),
             "duplicate_names": len(names) != len(set(names)), "tests": details,
             "monitor_elapsed_s": ctest_result["elapsed_s"], "environment": environment(ROOT / "full-ctest")}
    perf = []
    for model in ("legacy", "extended"):
        options_hashes = []
        for repetition in (1, 2, 3):
            label = f"{model}-{repetition}"
            directory = ROOT / "perf" / label
            raw = BUILD / "formal-perf" / label
            process = json.loads((directory / "process.json").read_text())
            required = [directory / "run.json", raw / "run.csv", raw / "run.csv.manifest.json"]
            missing = [str(path) for path in required if not path.is_file()]
            record = {"label": label, "process": process, "missing_artifacts": missing,
                      "environment": environment(ROOT / "perf-monitor" / label)}
            if missing:
                record["passed"] = False
                perf.append(record)
                continue
            report = json.loads(required[0].read_text())
            manifest = json.loads(required[2].read_text())
            shutil.copyfile(required[2], directory / "run.csv.manifest.json")
            csv_hash = digest(required[1])
            options_hash = hashlib.sha256(json.dumps(manifest["options"], sort_keys=True).encode()).hexdigest()
            options_hashes.append(options_hash)
            row_count = 0
            first_time = None
            last_time = None
            monotone = True
            with required[1].open() as stream:
                for line in stream:
                    if line.startswith("#") or line.startswith("time_s,"):
                        continue
                    t = float(line.partition(",")[0])
                    monotone = monotone and math.isfinite(t) and (last_time is None or t > last_time)
                    if first_time is None:
                        first_time = t
                    last_time = t
                    row_count += 1
            wall_usable = math.isfinite(report["wall_time_s"]) and report["wall_time_s"] > 0
            ratio_recomputed = report["simulated_time_s"] / report["wall_time_s"] if wall_usable else None
            checks = {"exit_zero": process["exit_code"] == 0,
                      "model": report["model"] == model and manifest["model"] == model,
                      "step_1ms": report["step_s"] == 0.001 and manifest["step_s"] == 0.001,
                      "duration_600s": report["simulated_time_s"] == 600,
                      "accepted_600000": report["accepted_steps"] == 600000,
                      "positive_finite_wall": wall_usable,
                      "finite_ratio_ge_one": math.isfinite(report["realtime_ratio"]) and report["realtime_ratio"] >= 1,
                      "ratio_matches_duration_over_wall": wall_usable and report["realtime_ratio"] == ratio_recomputed,
                      "completed_manifest": manifest["execution_status"] == "completed",
                      "csv_hash_matches": manifest["csv_sha256"] == csv_hash,
                      "csv_size_matches": manifest["csv_bytes"] == required[1].stat().st_size,
                      "rows_initial_plus_600000": row_count == 600001,
                      "csv_time_endpoints": first_time == 0 and last_time == 600 and monotone,
                      "same_scenario_options": len(set(options_hashes)) == 1}
            record.update(report=report, checks=checks, passed=all(checks.values()),
                          csv={"local_path": str(required[1]), "bytes": required[1].stat().st_size,
                               "sha256": csv_hash, "data_rows": row_count, "first_time_s": first_time,
                               "last_time_s": last_time, "monotone": monotone},
                          scenario_options_sha256=options_hash,
                          ratio_recomputed=ratio_recomputed,
                          manifest_scientific_validation=manifest["scientific_validation"])
            perf.append(record)
    all_ctest = (ctest["exit"] == 0 and ctest["passed"] == len(expected) and not ctest["missing"]
                 and not ctest["unexpected"] and not ctest["duplicate_names"])
    summary = {"candidate": frozen["candidate"], "changed_frozen_inputs": changed_inputs, "ctest": ctest,
               "performance": perf, "ctest_pass": all_ctest, "each_performance_run_pass": all(row["passed"] for row in perf),
               "science": "EXCLUDED", "scope": "current macOS headless configuration; Qt and optional disabled suites excluded"}
    (ROOT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"ctest": [ctest["passed"], len(expected), ctest["exit"]],
                      "performance": [(row["label"], row["passed"]) for row in perf],
                      "changed_frozen_inputs": changed_inputs}))
    return 0 if all_ctest and all(row["passed"] for row in perf) and not changed_inputs else 1


if __name__ == "__main__":
    raise SystemExit(main())
