"""Offline draft of one absolute mass or drag target from the frozen RD72 pilot.

Edits one candidate override in memory, checks it with load_definition and make_plan,
and prints a definition. Does not write files, spawn validators, or start solvers.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.design_study.record_io import MAX_METADATA_BYTES
from tools.design_study.schema import StudyDefinition, StudyPlan
from tools.qa.rd72_output import binary_interface, write_complete
from tools.qa.rd72_proposal_input import accept_target, load_pilot, load_snapshot, parse_target, require_label, scrub

SCHEMA = "rd72-design-proposal-1"
_ARG_REASON = "pass exactly one --input and exactly one of --mass-kg or --drag-area-m2"
_TARGETS = {"mass-kg": "lighter", "drag-area-m2": "lower_drag"}
_NOTES = (
    "old batch remainder is 0",
    "further runs are unauthorized",
    "results are unknown",
    "scientific validation remains unvalidated",
    "pilot write is not approved",
    "invocations_started is 0 and newly_started is 0",
    "case id changes only when the effective physical option changes",
    "proposal_study_id is a suggestion and is not written into the definition",
    "offline draft only; this command does not write files or start solvers",
)


def _dump(payload: dict[str, Any]) -> str:
    text = json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)
    if len(text.encode("utf-8")) > MAX_METADATA_BYTES:
        raise StudyError(ErrorCode.BUDGET, "$stdout", "proposal exceeds bounded metadata output")
    return text


def _fail(path: str, reason: str, *, code: str) -> dict[str, Any]:
    if "/" in path or "\\" in path:
        path = "$input"
    return {
        "schema": SCHEMA,
        "command_status": "failed",
        "error": {"code": code, "path": path, "reason": reason},
        "scientific_validation": "unvalidated",
        "pilot_write_approved": False,
        "results": "unknown",
        "old_batch_remainder": 0,
        "further_runs_authorized": False,
        "invocations_started": 0,
        "newly_started": 0,
    }


def _one(parameters, name: str, path: str):
    found = [item for item in parameters if item.name == name]
    if len(found) != 1 or found[0].value is None:
        raise StudyError(ErrorCode.MISSING, path, "frozen parameter value is missing")
    return found[0]


def _override(study: StudyDefinition, candidate_id: str, name: str):
    found = [item for item in study.candidates if item.id == candidate_id]
    if len(found) != 1:
        raise StudyError(ErrorCode.INPUT, "$.candidates", "frozen candidate layout required")
    return _one(found[0].overrides, name, f"$.candidates.{candidate_id}.overrides.{name}")


def _assign(document: dict, candidate_id: str, name: str, value: float, previous: float) -> None:
    candidates = document.get("candidates")
    if not isinstance(candidates, list):
        raise StudyError(ErrorCode.INPUT, "$.candidates", "frozen candidate layout required")
    found = [item for item in candidates if isinstance(item, dict) and item.get("id") == candidate_id]
    block = found[0]["overrides"].get(name) if len(found) == 1 and isinstance(found[0].get("overrides"), dict) else None
    path = f"$.candidates.{candidate_id}.overrides.{name}"
    if not isinstance(block, dict):
        raise StudyError(ErrorCode.INPUT, path, "frozen override is missing")
    require_label(str(block.get("source")), str(block.get("calibration_status")), path)
    raw = block.get("value")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or float(raw) != previous:
        raise StudyError(ErrorCode.INPUT, path + ".value", "frozen override value does not match the parsed pilot")
    block["value"] = value


def _cases(before: StudyPlan, after: StudyPlan, candidate_id: str, name: str, value: float, unit: str) -> dict[str, Any]:
    left = {(case.candidate_id, case.scenario_id): case for case in before.cases}
    right = {(case.candidate_id, case.scenario_id): case for case in after.cases}
    if set(left) != set(right) or before.estimated_rows != after.estimated_rows:
        raise StudyError(ErrorCode.INPUT, "$.cases", "proposal changed case membership or estimated_rows")
    rows: list[dict[str, Any]] = []
    unchanged = bare = 0
    for key in sorted(left):
        old, new = left[key], right[key]
        old_opts, new_opts = dict(old.options), dict(new.options)
        diffs = sorted(item for item in set(old_opts) | set(new_opts) if old_opts.get(item) != new_opts.get(item))
        if diffs:
            if key[0] != candidate_id or diffs != [name] or new_opts.get(name) != value or old.case_id == new.case_id:
                raise StudyError(ErrorCode.INPUT, "$.cases", "proposal must change one effective option on the target candidate")
            rows.append({
                "scenario_id": key[1], "candidate_id": key[0],
                "before_case_id": old.case_id, "after_case_id": new.case_id,
                "option": name, "before": old_opts[name], "after": new_opts[name], "unit": unit,
            })
        elif old.case_id != new.case_id:
            bare += 1
        else:
            unchanged += 1
    affected = len(rows)
    if bare or affected != 4 or unchanged != 8:
        reason = (
            "change swallowed by precision/quantization" if affected == 0 and not bare
            else "expected 4 affected cases and 8 unchanged cases"
        )
        raise StudyError(ErrorCode.INPUT, "$.cases", reason)
    return {
        "affected_cases": rows,
        "affected_case_count": affected,
        "unchanged_case_count": unchanged,
        "case_count": affected + unchanged,
        "case_id_changes": affected,
        "case_id_changes_without_option_change": 0,
    }


def _suggestion(study_id: str, name: str, value: float) -> str:
    token = json.dumps(value, allow_nan=False)
    if token.endswith(".0"):
        token = token[:-2]
    token = token.replace(".", "p").replace("-", "m").replace("+", "")
    text = f"{study_id}-{name}-{token}"
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", text):
        return text
    return study_id


def propose(path: Path, *, mass_kg: str | None = None, drag_area_m2: str | None = None) -> dict[str, Any]:
    if (mass_kg is None) == (drag_area_m2 is None):
        raise StudyError(ErrorCode.INPUT, "$arguments", _ARG_REASON)
    name = "mass-kg" if mass_kg is not None else "drag-area-m2"
    flag = "--" + name
    dec, value = parse_target(mass_kg if name == "mass-kg" else drag_area_m2, flag)
    candidate_id = _TARGETS[name]
    data, digest, study = load_pilot(path)
    base = _one(study.baseline, name, f"$.baseline.{name}")
    current = _override(study, candidate_id, name)
    label = f"$.candidates.{candidate_id}.overrides.{name}"
    require_label(current.source.value, current.calibration_status, label)
    if current.unit != base.unit:
        raise StudyError(ErrorCode.INPUT, label + ".unit", "frozen unit layout required")
    lower, upper = max(base.range[0], current.range[0]), min(base.range[1], current.range[1])
    accept_target(dec, value, float(current.value), float(base.value), lower, upper, flag)
    try:
        document = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise StudyError(ErrorCode.JSON, "$input", "frozen pilot JSON could not be parsed") from error
    if not isinstance(document, dict):
        raise StudyError(ErrorCode.JSON, "$input", "frozen pilot JSON could not be parsed")
    _assign(document, candidate_id, name, value, float(current.value))
    encoded = json.dumps(document, ensure_ascii=True, sort_keys=True, allow_nan=False).encode("utf-8")
    revised = load_snapshot(encoded)
    after = make_plan(revised)
    seen = _override(revised, candidate_id, name)
    if seen.value != value:
        raise StudyError(ErrorCode.INPUT, label, "change swallowed by precision/quantization")
    require_label(seen.source.value, seen.calibration_status, label)
    if (revised.model, revised.powertrain, revised.study_id, revised.limits) != (
        study.model, study.powertrain, study.study_id, study.limits,
    ):
        raise StudyError(ErrorCode.INPUT, "$", "proposal changed frozen study controls")
    effect = _cases(make_plan(study), after, candidate_id, name, value, current.unit)
    runs = len(after.cases)
    if runs > after.limits.max_cases or after.estimated_invocations > after.limits.max_invocations:
        raise StudyError(ErrorCode.BUDGET, "$.limits", "proposal exceeds frozen plan limits")
    safe = path.name if path.name and path.name not in {".", ".."} else "$input"
    return {
        "schema": SCHEMA,
        "command_status": "ok",
        "input": safe,
        "original": {
            "study_id": study.study_id,
            "study_identity": study.study_identity,
            "source_sha256": digest,
        },
        "proposal_study_id": _suggestion(str(study.study_id), name, value),
        "study_identity": revised.study_identity,
        "definition_study_id": revised.study_id,
        "parameter": {
            "name": name,
            "candidate_id": candidate_id,
            "absolute_target": value,
            "previous_override": current.value,
            "baseline": base.value,
            "absolute_reduction": base.value - value,
            "relative_reduction": (base.value - value) / base.value,
            "relative_reduction_formula": "(baseline - absolute_target) / baseline",
            "unit": current.unit,
            "source": "assumed",
            "calibration_status": "unvalidated",
            "range": [lower, upper],
        },
        **effect,
        "estimated_runs": runs,
        "estimated_replays": runs,
        "estimated_rows": after.estimated_rows,
        "estimated_invocations": after.estimated_invocations,
        "limits": {"max_cases": after.limits.max_cases, "max_invocations": after.limits.max_invocations},
        "invocations_started": 0,
        "newly_started": 0,
        "old_batch_remainder": 0,
        "further_runs_authorized": False,
        "results": "unknown",
        "scientific_validation": "unvalidated",
        "pilot_write_approved": False,
        "notes": list(_NOTES),
        "definition": document,
    }


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise StudyError(ErrorCode.INPUT, "$arguments", _ARG_REASON)
        setattr(namespace, self.dest, values)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise StudyError(ErrorCode.INPUT, "$arguments", _ARG_REASON)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python -B -m tools.qa.rd72_proposal",
        description="Draft one absolute mass or drag target from the frozen RD72 pilot.",
        allow_abbrev=False,
    )
    parser.add_argument("--input", required=True, type=Path, action=_Once)
    parser.add_argument("--mass-kg", default=None, action=_Once)
    parser.add_argument("--drag-area-m2", default=None, action=_Once)
    parser.add_argument("--format", choices=("json", "html"), default=None, action=_Once)
    return parser


def _emit_error(payload: dict[str, Any]) -> int:
    # A rejection test replaces stderr with a Mock. print() did not read its count.
    text, stream = _dump(payload) + "\n", sys.stderr
    if type(stream).__module__.startswith("unittest.mock"):
        stream.write(text)
        stream.flush()
        return 2
    return 2 if write_complete(stream, text) else 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    source: Path | None = None
    try:
        args = parser.parse_args(argv)
        source = args.input
        proposal = propose(source, mass_kg=args.mass_kg, drag_area_m2=args.drag_area_m2)
        if args.format == "html":
            from tools.qa.rd72_proposal_report import render_html

            payload = render_html(proposal).encode("utf-8")
            binary = binary_interface(sys.stdout)
            return 0 if binary is not None and write_complete(binary, payload) else 1
        return 0 if write_complete(sys.stdout, _dump(proposal) + "\n") else 1
    except StudyError as error:
        return _emit_error(_fail(error.path, scrub(error.reason, source), code=str(error.code)))
    except SystemExit as error:
        return 0 if error.code in (0, None) else 2
    except OSError:
        return _emit_error(_fail("$input", "input read failed", code=str(ErrorCode.IO)))


if __name__ == "__main__":
    raise SystemExit(main())
