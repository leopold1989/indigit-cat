"""Bounded offline request for one checked RD72 initial road-load scenario."""

import argparse
import json
from pathlib import Path
import re
import sys

from tools.design_study.errors import StudyError
from tools.qa.rd72_output import write_complete
from tools.qa.rd72_request_evidence import read_evidence

SCHEMA = "rd72-answer-request-1"
MAX_OUTPUT_BYTES = 16384
ROLES = ("baseline", "lighter", "lower_drag")


class RequestError(ValueError):
    def __init__(self, classification: str, code: int):
        self.classification, self.code = classification, code


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        raise RequestError("invalid_arguments", 2)


def make_request(study: Path, scenario_id: str) -> dict:
    _check_scenario_id(scenario_id)
    summary, archive = read_evidence(study)
    return _request_from_evidence(summary, archive, scenario_id)


def _check_scenario_id(scenario_id: str) -> None:
    if not isinstance(scenario_id, str) or re.fullmatch(r"[A-Za-z0-9_-]{1,64}", scenario_id) is None:
        raise RequestError("invalid_scenario_id", 2)


def _request_from_evidence(summary: dict, archive, scenario_id: str) -> dict:
    """Project only the trusted reader's checked inputs, never a caller brief."""
    comparisons = [row for row in summary["comparisons"] if row["scenario_id"] == scenario_id]
    if not comparisons:
        raise RequestError("unknown_scenario", 3)
    cases = {row["candidate_id"]: row for row in summary["cases"] if row["scenario_id"] == scenario_id}
    if set(ROLES) - cases.keys():
        raise RequestError("missing_role", 4)
    if summary["execution_status"] != "completed":
        raise RequestError("incomplete_execution", 4)
    if any(row["record_status"] != "complete" for row in cases.values()):
        raise RequestError("incomplete_record", 4)
    if not summary["record_integrity_complete"]:
        raise RequestError("incomplete_study", 4)
    savings = [row for row in summary["savings"] if row["scenario_id"] == scenario_id]
    if any(cases[role]["status"] != "available" for role in ROLES):
        raise RequestError("inapplicable_initial_sample", 5)
    if len(savings) != 2 or any(row["status"] != "available" for row in savings):
        raise RequestError("incomparable_roles", 5)
    evidence_keys = ("case_id", "record_status", "status", "csv_sha256", "manifest_sha256",
                     "row_index", "speed_mps", "rolling_x_N", "aero_x_N", "power_W")
    evidence = {role: {key: cases[role][key] for key in evidence_keys} | {"time_s": 0} for role in ROLES}
    assertions = [{"id": role + "_saving", "type": "saving_W", "scenario_id": scenario_id,
                   "candidate_id": role, "value": None} for role in ROLES[1:]]
    assertions.append({"id": "choice", "type": "preferred", "scenario_id": scenario_id, "value": None})
    return {
        "schema": SCHEMA, "status": "ready", "scenario_id": scenario_id,
        "study_identity": summary["study_identity"], "index_sha256": summary["index_sha256"],
        "scientific_validation": "unvalidated", "index_numerical_reproduction": summary["numerical_reproduction"],
        "execution": {"status": summary["execution_status"], "sha256": archive.execution_sha256},
        "record_integrity_complete": summary["record_integrity_complete"], "cases": evidence,
        "units": {"time_s": "s", "speed_mps": "m/s", "rolling_x_N": "N", "aero_x_N": "N", "power_W": "W"},
        "calculation": {
            "power_W": "-(rolling_x_N + aero_x_N) * speed_mps",
            "saving_W": "baseline.power_W - candidate.power_W",
            "preferred_rule": "Compare unrounded savings: greater chooses lighter or lower_drag; equal chooses tie.",
            "arithmetic": "IEEE-754 binary64, round-to-nearest ties-to-even, in the stated operation order; power_W is the checked result.",
            "submission": "Replace only the three null values. Submit finite JSON numbers using binary64 round-trip decimal literals; do not round before choosing. Optional display_decimals 0..12 uses checker ROUND_HALF_EVEN on evidence only.",
        },
        "scope": {
            "conditions": "Legacy model; positive initial speed; flat road; no wind; zero throttle and brake; matched single-variable variants.",
            "sign": "World +X is forward; rolling_x_N and aero_x_N oppose motion (nonpositive). Resistance power is nonnegative W, not energy or source power.",
            "row_index": "Zero-based native data row, after CSV header. time_s is zero.",
            "provenance": "Read-only checked native CSV and manifest; archived scientific status remains unvalidated.",
            "unknowns": "Real-vehicle performance, fuel, SOC, manufacturing feasibility and cross-scenario reversal are unknown: this request contains only one initial sample per role.",
            "recommendation_source": "Recipient supplies the choice by the stated comparison rule; no model recommendation or score is supplied.",
        },
        "answer_template": {"schema": "rd72-answer-check-1", "study_identity": summary["study_identity"],
                            "index_sha256": summary["index_sha256"], "assertions": assertions},
        "template_status": "incomplete_null_placeholders_rejected_by_checker",
    }


def _emit(payload: dict, stream) -> None:
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n"
    if len(text.encode("ascii")) > MAX_OUTPUT_BYTES:
        raise RequestError("output_budget", 2)
    if not write_complete(stream, text):
        raise OSError("output write failed")


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="python -B -m tools.qa.rd72_answer_request", allow_abbrev=False)
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--scenario-id", required=True)
    try:
        args = parser.parse_args(argv)
        payload = make_request(args.study, args.scenario_id)
    except RequestError as error:
        classification, code = error.classification, error.code
    except (StudyError, OSError, ValueError, UnicodeError, RecursionError):
        classification, code = "invalid_evidence", 2
    else:
        try:
            _emit(payload, sys.stdout)
            return 0
        except RequestError:
            classification, code = "output_budget", 2
        except (OSError, UnicodeError):
            classification, code = "output_io", 1
    try:
        _emit({"schema": SCHEMA, "status": "rejected", "error": {"classification": classification}}, sys.stderr)
    except (OSError, UnicodeError):
        return 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
