"""Offline RD72 Crr-interval classifier (CLI + analyze)."""

from __future__ import annotations

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.design_study.cli import ArgumentParser
from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.planning import make_plan
from tools.qa.rd72_interval_input import (
    BoundInputError, definition_diagnostic, pair_bounds, parse_crr_literal,
)
from tools.qa.rd72_candidate_crr import candidate_sensitivity
from tools.qa.rd72_interval_math import (
    G,
    G_SOURCE,
    REL_CROSS,
    REL_ILLEGAL,
    REL_STRICT,
    REL_TIE,
    REL_TOUCH,
    REL_UNKNOWN,
    bind_study,
    classify_interval,
    crr_critical,
    endpoint_payload,
    json_float,
    preferred,
    saving_drag,
    saving_mass,
    speed_label,
)

SCHEMA = "rd72-interval-1"
EXPECTED_STUDY_IDENTITY = (
    "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
)
EXIT_OK = 0
EXIT_FAIL = 2

class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        seen = getattr(namespace, "_seen_options", set())
        if self.dest in seen:
            raise _DuplicateOption(self.option_strings[0])
        seen.add(self.dest)
        namespace._seen_options = seen
        setattr(namespace, self.dest, values)

class _DuplicateOption(ValueError):
    pass

def _fail(path: str, reason: str, *, code: str = "invalid_input", study_identity: str | None = None) -> dict:
    payload = {
        "schema": SCHEMA,
        "command_status": "failed",
        "interval_relation": REL_ILLEGAL,
        "error": {"code": code, "path": path, "reason": reason},
        "diagnostics": [reason],
        "labels": ["assumed", "analytical", "unvalidated"],
        "scientific_validation": "unvalidated",
    }
    if study_identity is not None:
        payload["study_identity"] = study_identity
    return payload

def _input_alias(path: Path) -> str:
    name = path.name
    return name if name and name not in {".", ".."} else "$input"

def analyze(
    input_path: Path,
    crr_min: float | str | Fraction | None,
    crr_max: float | str | Fraction | None,
    *,
    expected_identity: str = EXPECTED_STUDY_IDENTITY,
) -> dict[str, Any]:
    diagnostics: list[str] = []
    try:
        definition = load_definition(input_path)
        bound = bind_study(definition, make_plan(definition))
    except StudyError as error:
        code, path, reason = definition_diagnostic(error)
        return _fail(path, reason, code=code)
    except (ValueError, ZeroDivisionError):
        return _fail("$input", "invalid definition content", code="invalid_input")

    if bound["study_identity"] != expected_identity:
        return _fail(
            "$.study_identity",
            f"study_identity {bound['study_identity']} differs from expected pilot {expected_identity}",
            study_identity=bound["study_identity"],
        )
    try:
        lo, hi, lo_text, hi_text = pair_bounds(crr_min, crr_max)
    except BoundInputError as error:
        return _fail("--crr-min/--crr-max", str(error), study_identity=bound["study_identity"])
    if (lo is None) ^ (hi is None):
        return _fail(
            "--crr-min/--crr-max",
            "provide both --crr-min and --crr-max, or neither for conditional-only output",
            study_identity=bound["study_identity"],
        )
    if lo is not None and hi is not None and hi < lo:
        return _fail(
            "--crr-min/--crr-max",
            "reversed bounds: crr-max < crr-min",
            study_identity=bound["study_identity"],
        )
    declared_lo, declared_hi = bound["declared_lo"], bound["declared_hi"]
    if lo is not None and hi is not None and (lo < declared_lo or hi > declared_hi):
        return _fail(
            "--crr-min/--crr-max",
            f"Crr bounds [{lo_text}, {hi_text}] outside declared rolling-coefficient range "
            f"[{declared_lo}, {declared_hi}]",
            code="out_of_domain",
            study_identity=bound["study_identity"],
        )

    rho: Fraction = bound["rho"]
    speed_rows: list[dict[str, Any]] = []
    relations: list[str] = []
    remeasure: list[str] = []
    for speed in sorted(bound["speeds"]):
        scenario_ids = sorted(bound["speeds"][speed])
        label = speed_label(speed, scenario_ids)
        critical = crr_critical(speed, rho)
        relation = classify_interval(lo, hi, critical)
        relations.append(relation)
        in_declared = declared_lo <= critical <= declared_hi
        if not in_declared:
            diagnostics.append(
                f"{label}: critical Crr {format(float(critical), '.17g')} is outside "
                f"declared range [{float(declared_lo)}, {float(declared_hi)}] "
                "(math intersection only; do not write into research config)"
            )
        row: dict[str, Any] = {
            "speed_label": label,
            "speed_mps": json_float(speed),
            "speed_basis": "pilot_json_float_literal",
            "scenario_ids": scenario_ids,
            "crr_critical": json_float(critical),
            "crr_critical_text": format(float(critical), ".17g"),
            "crr_critical_in_declared_range": in_declared,
            "out_of_domain_math": not in_declared,
            "interval_relation": relation,
            "choice_below_critical": "lower_drag",
            "choice_at_critical": "tie",
            "choice_above_critical": "lighter",
        }
        if lo is None:
            row["conditional"] = {
                "if_crr_below_critical": "lower_drag",
                "if_crr_equals_critical": "tie",
                "if_crr_above_critical": "lighter",
                "note": "no user Crr interval; keep conditional judgment only",
            }
            row["endpoint_deltas_W"] = None
            row["stable_choice_in_interval"] = None
        else:
            row["endpoint_deltas_W"] = {
                "at_crr_min": endpoint_payload(lo, speed, rho),
                "at_crr_max": endpoint_payload(hi, speed, rho),
            }
            row["endpoint_directions"] = {
                "min_vs_critical": ("below" if lo < critical else "above" if lo > critical else "at"),
                "max_vs_critical": ("below" if hi < critical else "above" if hi > critical else "at"),
            }
            if relation == REL_STRICT:
                row["stable_choice_in_interval"] = preferred(lo, speed, rho)
            elif relation == REL_TIE:
                row["stable_choice_in_interval"] = "tie"
            else:
                row["stable_choice_in_interval"] = None
            row["remeasure_priority"] = relation == REL_CROSS
            if relation == REL_CROSS:
                remeasure.append(label)
                row["remeasure_note"] = (
                    "interval crosses critical at this speed; a different observed "
                    "Crr in this interval may change lighter vs lower_drag"
                )
        speed_rows.append(row)

    overall = REL_UNKNOWN
    if lo is not None and hi is not None:
        if any(item == REL_CROSS for item in relations):
            overall = REL_CROSS
        elif any(item == REL_TOUCH for item in relations):
            overall = REL_TOUCH
        elif relations and all(item == REL_TIE for item in relations):
            overall = REL_TIE
        elif relations and all(item == REL_STRICT for item in relations):
            overall = REL_STRICT
        else:
            overall = "mixed"

    crr_interval = None
    if lo is not None and hi is not None:
        crr_interval = {
            "min": json_float(lo), "max": json_float(hi),
            "min_text": lo_text, "max_text": hi_text, "unit": "1",
            "note": "user hypothesis only; not a distribution or calibrated bound",
        }

    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "study_identity": bound["study_identity"],
        "study_id": bound["study_id"],
        "input": _input_alias(Path(input_path)),
        "case_count": bound["case_count"],
        "constants": {
            "g_m_s2": json_float(G),
            "g_source": G_SOURCE,
            "rho_kg_m3": json_float(rho),
            "rho_source": "pilot baseline air-density-kg-m3.value",
            "delta_mass_kg": json_float(bound["delta_mass"]),
            "delta_cda_m2": json_float(bound["delta_cda"]),
            "formula": {
                "saving_mass_W": "Crr * delta_m * g * v",
                "saving_drag_W": "0.5 * rho * delta_CdA * v^3",
                "crr_critical": "(0.5 * rho * delta_CdA * v^2) / (delta_m * g)",
                "drag_minus_mass_sign": "positive => lower_drag; negative => lighter; zero => tie",
            },
        },
        "declared_crr_range": {
            "min": json_float(declared_lo),
            "max": json_float(declared_hi),
            "unit": "1",
            "source": "baseline.rolling-coefficient.range",
        },
        "crr_interval": crr_interval,
        "interval_relation": overall,
        "speeds": speed_rows,
        "remeasure_priority_speeds": remeasure,
        "diagnostics": diagnostics,
        "labels": ["assumed", "analytical", "unvalidated"],
        "scientific_validation": "unvalidated",
        "note": "Exit code is command success only; classification stays unvalidated.",
    }

def build_parser() -> ArgumentParser:
    parser = ArgumentParser(prog="python -B -m tools.qa.rd72_interval", allow_abbrev=False)
    parser.add_argument("--input", required=True, type=Path, action=_Once)
    parser.add_argument("--crr-min", default=None, action=_Once)
    parser.add_argument("--crr-max", default=None, action=_Once)
    parser.add_argument("--candidate-crr-bound", default=None, action=_Once,
                        help="each candidate may independently move by +/-B (dimensionless)")
    parser.add_argument("--format", choices=("json", "html"), default="json", action=_Once)
    return parser

def _candidate_analysis(input_path: Path, literal: str) -> dict:
    try:
        bound = parse_crr_literal(literal, field="--candidate-crr-bound")
        if bound < 0:
            raise BoundInputError("--candidate-crr-bound: bound must be non-negative")
    except BoundInputError as error:
        return _fail("--candidate-crr-bound", str(error))
    try:
        definition = load_definition(input_path)
        plan = make_plan(definition)
        return candidate_sensitivity(definition, plan, bound)
    except StudyError as error:
        code, path, reason = definition_diagnostic(error)
        return _fail(path, reason, code=code)


def _emit(document: str, *, html: bool = False) -> int:
    # Serialize before writing. A failed stream may retain a prefix, never a
    # second success/error document; callers must discard nonzero-exit output.
    stream = getattr(sys.stdout, "buffer", None) if html else None
    payload = document.encode("utf-8") if stream is not None else document
    if stream is None:
        stream = sys.stdout
    try:
        offset = 0
        while offset < len(payload):
            count = stream.write(payload[offset:])
            if not isinstance(count, int) or isinstance(count, bool) or not 0 < count <= len(payload) - offset:
                raise OSError("output stream did not complete a write")
            offset += count
        stream.flush()
    except (OSError, UnicodeError, ValueError):
        return 1
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    output_format = "json"
    candidate_mode = False
    try:
        args = parser.parse_args(argv)
    except _DuplicateOption as error:
        result = _fail("$arguments", f"duplicate option: {error}")
    except StudyError as error:
        result = _fail(error.path, "pass --input FILE and supported options (see --help)")
    except SystemExit as error:
        return EXIT_FAIL if error.code else EXIT_OK
    else:
        output_format = args.format
        candidate_mode = args.candidate_crr_bound is not None
        if args.candidate_crr_bound is not None:
            if args.crr_min is not None or args.crr_max is not None:
                result = _fail("$arguments", "--candidate-crr-bound is mutually exclusive with --crr-min/--crr-max")
            else:
                result = _candidate_analysis(args.input, args.candidate_crr_bound)
        else:
            result = analyze(args.input, args.crr_min, args.crr_max)
    success = (result.get("command_status") == "ok"
               or result.get("schema") == "rd72-candidate-crr-sensitivity-1")
    if output_format == "html" and success:
        from tools.qa.rd72_interval_report import render_html

        if args.candidate_crr_bound is not None:
            document = render_html(result, candidate_bound_text=args.candidate_crr_bound.strip())
        else:
            document = render_html(result)
        return _emit(document, html=True)
    document = json.dumps(result, allow_nan=False, sort_keys=True) + "\n"
    if candidate_mode:
        if _emit(document):
            return 1
    else:
        # Preserve the original JSON text-stream protocol (including newline
        # translation and file-like callers whose write return is unspecified).
        try:
            print(document, end="", file=sys.stdout)
            sys.stdout.flush()
        except (OSError, UnicodeError, ValueError):
            return 1
    return EXIT_OK if success else EXIT_FAIL


def _discard_process_stdout() -> None:
    # Only the module entry point owns process stdout. main() never closes,
    # replaces or detaches a stream lent by an in-process caller. Redirect the
    # failed descriptor before CPython's shutdown flush can override exit 1 with 120.
    import os

    try:
        descriptor = sys.stdout.fileno()
        sink = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(sink, descriptor)
        finally:
            os.close(sink)
    except (OSError, ValueError, AttributeError):
        pass


if __name__ == "__main__":
    exit_code = main()
    if exit_code == 1:
        _discard_process_stdout()
    raise SystemExit(exit_code)
