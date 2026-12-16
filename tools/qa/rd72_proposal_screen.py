"""Estimate one mass or drag edit across the four frozen initial-road-load scenarios.

Calls rd72_proposal.propose once and projects that result. It does not reopen the
pilot, accept an external proposal document, copy the planner, or start a solver.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256, require_label
from tools.qa.rd72_proposal_screen_math import evaluate, recorded
from tools.qa.rd72_proposal_screen_report import render_html

SCHEMA = "rd72-proposal-screen-1"
_ARG_REASON = "pass exactly one --input and exactly one of --mass-kg or --drag-area-m2"
_OUTPUT_LIMIT = 16384
_HASH = re.compile(r"^[0-9a-f]{64}$")
_SCENARIO_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PROPOSAL_SCHEMA = "rd72-design-proposal-1"
_PARAMETER_KEYS = frozenset({
    "name", "candidate_id", "absolute_target", "previous_override", "baseline",
    "absolute_reduction", "relative_reduction", "relative_reduction_formula",
    "unit", "source", "calibration_status", "range",
})
_CASE_KEYS = frozenset({
    "scenario_id", "candidate_id", "before_case_id", "after_case_id",
    "option", "before", "after", "unit",
})
_TARGETS = {
    "mass-kg": ("lighter", "kg", "lower_drag", "drag-area-m2", "m^2"),
    "drag-area-m2": ("lower_drag", "m^2", "lighter", "mass-kg", "kg"),
}
_ZERO = (("road-grade", "1"), ("wind", "m/s"), ("throttle", "1"), ("brake", "1"))
_SCENARIO_FIELDS = frozenset({"initial-speed", "rolling-coefficient"})


def _dump(payload: dict[str, Any]) -> str:
    try:
        text = json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)
    except (TypeError, ValueError) as error:
        raise StudyError(ErrorCode.INPUT, "$stdout", "screen result is not finite ASCII JSON") from error
    if not text.isascii() or len(text.encode("utf-8")) + 1 > _OUTPUT_LIMIT:
        raise StudyError(ErrorCode.BUDGET, "$stdout", "screen exceeds bounded ASCII output")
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
        "further_runs_authorized": False,
        "invocations_started": 0,
    }


def scrub(reason: str, path: Path | None) -> str:
    text = reason
    if path is not None:
        name = path.name
        for item in (str(path), str(path.absolute()), name if len(name) > 1 else ""):
            if item and item not in {".", ".."}:
                text = text.replace(item, "$input")
    return text


def _fraction(value: object, path: str):
    try:
        return recorded(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise StudyError(ErrorCode.DOMAIN, path, "non-finite recorded value") from error


def _mapping(value: object, path: str) -> dict:
    if not isinstance(value, dict):
        raise StudyError(ErrorCode.INPUT, path, "frozen object required")
    return value


def _block(mapping: dict, name: str, path: str) -> dict:
    block = mapping.get(name)
    if not isinstance(block, dict):
        raise StudyError(ErrorCode.MISSING, path, "frozen parameter is missing")
    return block


def _labeled_value(block: dict, unit: str, path: str):
    source = block.get("source")
    calibration = block.get("calibration_status")
    if not isinstance(source, str) or not isinstance(calibration, str):
        raise StudyError(ErrorCode.INPUT, path, "design target source and calibration must remain assumed and unvalidated")
    require_label(source, calibration, path)
    if block.get("unit") != unit:
        raise StudyError(ErrorCode.INPUT, path + ".unit", "frozen unit required")
    return _fraction(block.get("value"), path + ".value")


def _bounds(block: dict, value, path: str):
    span = block.get("range")
    if not isinstance(span, list) or len(span) != 2:
        raise StudyError(ErrorCode.INPUT, path + ".range", "declared range required")
    low = _fraction(span[0], path + ".range")
    high = _fraction(span[1], path + ".range")
    if high < low or not low <= value <= high:
        raise StudyError(ErrorCode.DOMAIN, path, "value outside the declared range")
    return low, high


def _by_id(items: object, path: str) -> dict[str, dict]:
    if not isinstance(items, list):
        raise StudyError(ErrorCode.INPUT, path, "frozen list required")
    found: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"] or item["id"] in found:
            raise StudyError(ErrorCode.INPUT, path, "frozen id layout required")
        found[item["id"]] = item
    return found


def _flags(proposal: dict) -> None:
    if proposal.get("schema") != _PROPOSAL_SCHEMA or proposal.get("command_status") != "ok":
        raise StudyError(ErrorCode.INPUT, "$proposal", "expected one checked design proposal")
    if proposal.get("scientific_validation") != "unvalidated" or proposal.get("results") != "unknown":
        raise StudyError(ErrorCode.INPUT, "$proposal", "scientific validation remains unvalidated and results remain unknown")
    if proposal.get("invocations_started") != 0 or proposal.get("newly_started") != 0 or proposal.get("old_batch_remainder") != 0:
        raise StudyError(ErrorCode.INPUT, "$proposal", "proposal must not start invocations")
    if proposal.get("further_runs_authorized") is not False or proposal.get("pilot_write_approved") is not False:
        raise StudyError(ErrorCode.INPUT, "$proposal", "proposal is not authorized to run or write")
    if proposal.get("affected_case_count") != 4 or proposal.get("unchanged_case_count") != 8:
        raise StudyError(ErrorCode.INPUT, "$.cases", "expected 4 affected cases and 8 unchanged cases")
    if proposal.get("case_id_changes_without_option_change") != 0:
        raise StudyError(ErrorCode.INPUT, "$.cases", "case id changes only when the effective option changes")


def _identity(proposal: dict) -> tuple[str, str, str]:
    original = _mapping(proposal.get("original"), "$.original")
    identity = original.get("study_identity")
    digest = original.get("source_sha256")
    revised = proposal.get("study_identity")
    if identity != EXPECTED_IDENTITY:
        raise StudyError(ErrorCode.INPUT, "$.original.study_identity", "upstream is not the frozen pilot")
    if digest != EXPECTED_SHA256:
        raise StudyError(ErrorCode.INPUT, "$.original.source_sha256", "input SHA-256 does not match the frozen pilot")
    if not isinstance(revised, str) or _HASH.fullmatch(revised) is None or revised == identity:
        raise StudyError(ErrorCode.INPUT, "$.study_identity", "proposal identity is not a new frozen digest")
    return identity, digest, revised


def _parameter(proposal: dict) -> tuple[dict, str, str, str, str, str]:
    parameter = _mapping(proposal.get("parameter"), "$.parameter")
    if set(parameter) != _PARAMETER_KEYS:
        raise StudyError(ErrorCode.INPUT, "$.parameter", "proposal parameter fields do not match the checked proposal")
    if parameter.get("relative_reduction_formula") != "(baseline - absolute_target) / baseline":
        raise StudyError(ErrorCode.INPUT, "$.parameter.relative_reduction_formula", "proposal reduction formula changed")
    if parameter.get("source") != "assumed" or parameter.get("calibration_status") != "unvalidated":
        raise StudyError(ErrorCode.INPUT, "$.parameter", "design target source and calibration must remain assumed and unvalidated")
    name = parameter.get("name")
    if name not in _TARGETS:
        raise StudyError(ErrorCode.INPUT, "$.parameter.name", "proposal must edit mass-kg or drag-area-m2")
    candidate, unit, other_candidate, other_name, other_unit = _TARGETS[name]
    if parameter.get("candidate_id") != candidate or parameter.get("unit") != unit:
        raise StudyError(ErrorCode.INPUT, "$.parameter", "proposal candidate or unit does not match the edited parameter")
    _fraction(parameter.get("absolute_reduction"), "$.parameter.absolute_reduction")
    _fraction(parameter.get("relative_reduction"), "$.parameter.relative_reduction")
    return parameter, name, candidate, other_candidate, other_name, other_unit


def _comparison(definition: dict) -> dict:
    groups = definition.get("comparison_groups")
    if not isinstance(groups, list) or len(groups) != 1:
        raise StudyError(ErrorCode.INPUT, "$.comparison_groups", "fixed comparison group required")
    group = _mapping(groups[0], "$.comparison_groups[0]")
    if group.get("id") != "vehicle":
        raise StudyError(ErrorCode.INPUT, "$.comparison_groups[0].id", "fixed comparison id required")
    if group.get("candidate_ids") != ["baseline", "lighter", "lower_drag"]:
        raise StudyError(ErrorCode.INPUT, "$.comparison_groups[0].candidate_ids", "fixed comparison candidates required")
    scenarios = group.get("scenario_ids")
    varied = group.get("varied_parameters")
    if not isinstance(scenarios, list) or len(scenarios) != 4 or len(set(scenarios)) != 4:
        raise StudyError(ErrorCode.INPUT, "$.comparison_groups[0].scenario_ids", "fixed four-scenario comparison required")
    if not isinstance(varied, list) or set(varied) != {"mass-kg", "drag-area-m2"} or len(varied) != 2:
        raise StudyError(ErrorCode.INPUT, "$.comparison_groups[0].varied_parameters", "fixed comparison varies only mass and drag")
    if not all(isinstance(item, str) and _SCENARIO_ID.fullmatch(item) for item in scenarios):
        raise StudyError(ErrorCode.INPUT, "$.comparison_groups[0].scenario_ids", "fixed scenario id required")
    return group


def _zeros(baseline: dict) -> None:
    for name, unit in _ZERO:
        path = "$.baseline." + name
        value = _labeled_value(_block(baseline, name, path), unit, path)
        _bounds(_block(baseline, name, path), value, path)
        if value != 0:
            raise StudyError(ErrorCode.DOMAIN, path, "initial road load requires flat road, calm wind, and zero throttle/brake")


def _candidate_value(candidate: dict, name: str, unit: str, path: str):
    overrides = candidate.get("overrides")
    if not isinstance(overrides, dict) or set(overrides) != {name}:
        raise StudyError(ErrorCode.INPUT, path, "candidate must override exactly one parameter")
    block = _block(overrides, name, path + "." + name)
    value = _labeled_value(block, unit, path + "." + name)
    _bounds(block, value, path + "." + name)
    return value, block


def _cases(proposal: dict, name: str, candidate: str, unit: str, previous, target) -> dict[str, dict]:
    rows = proposal.get("affected_cases")
    if not isinstance(rows, list) or len(rows) != 4:
        raise StudyError(ErrorCode.INPUT, "$.affected_cases", "expected 4 affected cases")
    found: dict[str, dict] = {}
    seen: set[str] = set()
    for index, row in enumerate(rows):
        path = f"$.affected_cases[{index}]"
        if not isinstance(row, dict) or set(row) != _CASE_KEYS:
            raise StudyError(ErrorCode.INPUT, path, "affected case fields do not match the checked proposal")
        scenario_id = row.get("scenario_id")
        if not isinstance(scenario_id, str) or _SCENARIO_ID.fullmatch(scenario_id) is None or scenario_id in found:
            raise StudyError(ErrorCode.INPUT, path + ".scenario_id", "affected scenario id required")
        if row.get("candidate_id") != candidate or row.get("option") != name or row.get("unit") != unit:
            raise StudyError(ErrorCode.INPUT, path, "affected case does not match the edited parameter")
        if _fraction(row.get("before"), path + ".before") != previous or _fraction(row.get("after"), path + ".after") != target:
            raise StudyError(ErrorCode.INPUT, path, "affected case values do not match the checked parameter")
        before_id = row.get("before_case_id")
        after_id = row.get("after_case_id")
        if (not isinstance(before_id, str) or not isinstance(after_id, str)
                or _HASH.fullmatch(before_id) is None or _HASH.fullmatch(after_id) is None
                or before_id == after_id or before_id in seen or after_id in seen):
            raise StudyError(ErrorCode.INPUT, path, "affected case ids must be distinct frozen digests")
        seen.add(before_id)
        seen.add(after_id)
        found[scenario_id] = row
    return found


def _scenario_condition(scenario: dict, path: str):
    overrides = scenario.get("overrides")
    if not isinstance(overrides, dict) or set(overrides) != _SCENARIO_FIELDS:
        raise StudyError(ErrorCode.INPUT, path, "scenario must override only initial speed and rolling resistance")
    speed_block = _block(overrides, "initial-speed", path + ".initial-speed")
    crr_block = _block(overrides, "rolling-coefficient", path + ".rolling-coefficient")
    speed = _labeled_value(speed_block, "m/s", path + ".initial-speed")
    crr = _labeled_value(crr_block, "1", path + ".rolling-coefficient")
    _bounds(speed_block, speed, path + ".initial-speed")
    _bounds(crr_block, crr, path + ".rolling-coefficient")
    if speed <= 0 or crr < 0:
        raise StudyError(ErrorCode.DOMAIN, path, "initial road load requires positive speed and non-negative rolling resistance")
    return speed, crr


def _project(proposal: dict[str, Any]) -> dict[str, Any]:
    _flags(proposal)
    identity, digest, revised = _identity(proposal)
    parameter, name, candidate_id, other_id, other_name, other_unit = _parameter(proposal)
    definition = _mapping(proposal.get("definition"), "$.definition")
    if definition.get("schema") != "longitudinal-design-study-1" or definition.get("model") != "legacy":
        raise StudyError(ErrorCode.DOMAIN, "$.model", "initial road load requires the legacy model")
    study_id = _mapping(proposal.get("original"), "$.original").get("study_id")
    if not isinstance(study_id, str) or definition.get("study_id") != study_id or proposal.get("definition_study_id") != study_id:
        raise StudyError(ErrorCode.INPUT, "$.study_id", "proposal changed the frozen study id")
    group = _comparison(definition)
    baseline = _mapping(definition.get("baseline"), "$.baseline")
    _zeros(baseline)
    candidates = _by_id(definition.get("candidates"), "$.candidates")
    if set(candidates) != {"baseline", "lighter", "lower_drag"}:
        raise StudyError(ErrorCode.INPUT, "$.candidates", "fixed comparison candidates required")
    if candidates["baseline"].get("overrides") != {}:
        raise StudyError(ErrorCode.INPUT, "$.candidates.baseline", "baseline candidate must not carry overrides")
    target = _fraction(parameter.get("absolute_target"), "$.parameter.absolute_target")
    previous = _fraction(parameter.get("previous_override"), "$.parameter.previous_override")
    declared = _fraction(parameter.get("baseline"), "$.parameter.baseline")
    base_block = _block(baseline, name, "$.baseline." + name)
    baseline_value = _labeled_value(base_block, parameter["unit"], "$.baseline." + name)
    base_low, base_high = _bounds(base_block, baseline_value, "$.baseline." + name)
    if baseline_value != declared or not base_low <= previous <= base_high or not base_low <= target <= base_high:
        raise StudyError(ErrorCode.INPUT, "$.parameter.baseline", "parameter baseline does not match the checked definition")
    changed_value, changed_block = _candidate_value(
        candidates[candidate_id], name, parameter["unit"], "$.candidates." + candidate_id,
    )
    changed_low, changed_high = _bounds(changed_block, changed_value, "$.candidates." + candidate_id + "." + name)
    if changed_value != target or not changed_low <= previous <= changed_high:
        raise StudyError(ErrorCode.INPUT, "$.candidates." + candidate_id, "checked target does not match the candidate override")
    low, high = max(base_low, changed_low), min(base_high, changed_high)
    span = parameter.get("range")
    if not isinstance(span, list) or len(span) != 2 or (_fraction(span[0], "$.parameter.range"), _fraction(span[1], "$.parameter.range")) != (low, high):
        raise StudyError(ErrorCode.INPUT, "$.parameter.range", "parameter range is not the frozen intersection")
    if not low <= target <= high or not low <= previous <= high or not target < baseline_value or not previous < baseline_value or target == previous:
        raise StudyError(ErrorCode.INPUT, "$.parameter", "target must stay inside the frozen range and strictly below the baseline")
    other_base = _labeled_value(_block(baseline, other_name, "$.baseline." + other_name), other_unit, "$.baseline." + other_name)
    _bounds(_block(baseline, other_name, "$.baseline." + other_name), other_base, "$.baseline." + other_name)
    other_value, _other_block = _candidate_value(
        candidates[other_id], other_name, other_unit, "$.candidates." + other_id,
    )
    if not other_value < other_base:
        raise StudyError(ErrorCode.INPUT, "$.candidates." + other_id, "fixed comparison must remain a reduction versus baseline")
    rho = _labeled_value(_block(baseline, "air-density-kg-m3", "$.baseline.air-density-kg-m3"), "kg/m^3", "$.baseline.air-density-kg-m3")
    _bounds(_block(baseline, "air-density-kg-m3", "$.baseline.air-density-kg-m3"), rho, "$.baseline.air-density-kg-m3")
    if rho <= 0:
        raise StudyError(ErrorCode.DOMAIN, "$.baseline.air-density-kg-m3", "initial road load requires positive air density")
    delta_before = baseline_value - previous
    delta_after = baseline_value - target
    delta_other = other_base - other_value
    cases = _cases(proposal, name, candidate_id, parameter["unit"], previous, target)
    scenarios = _by_id(definition.get("scenarios"), "$.scenarios")
    if set(scenarios) != set(group["scenario_ids"]) or set(cases) != set(group["scenario_ids"]):
        raise StudyError(ErrorCode.INPUT, "$.scenarios", "affected scenarios do not match the fixed comparison")
    rows = []
    for scenario_id in sorted(cases):
        speed, crr = _scenario_condition(scenarios[scenario_id], "$.scenarios." + scenario_id)
        try:
            numbers = evaluate(name, delta_before, delta_after, delta_other, speed, crr, rho)
        except (TypeError, ValueError, OverflowError, ZeroDivisionError) as error:
            raise StudyError(ErrorCode.DOMAIN, "$.scenarios." + scenario_id, "non-finite initial road-load saving") from error
        case = cases[scenario_id]
        rows.append({
            "scenario_id": scenario_id,
            "before_case_id": case["before_case_id"],
            "after_case_id": case["after_case_id"],
            "candidate_id": candidate_id,
            "other_candidate_id": other_id,
            **numbers,
        })
    return {
        "schema": SCHEMA,
        "original_study_identity": identity,
        "source_sha256": digest,
        "proposal_study_identity": revised,
        "parameter": {key: parameter[key] for key in parameter},
        "precision": "decimal-as-recorded",
        "scope": "analytical_initial_road_load_only",
        "source": "assumed",
        "scientific_validation": "unvalidated",
        "results": "unknown",
        "invocations_started": 0,
        "further_runs_authorized": False,
        "pilot_write_approved": False,
        "scenarios": rows,
    }


def screen(path: Path, *, mass_kg: str | None = None, drag_area_m2: str | None = None) -> dict[str, Any]:
    return _project(propose(path, mass_kg=mass_kg, drag_area_m2=drag_area_m2))


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise StudyError(ErrorCode.INPUT, "$arguments", _ARG_REASON)
        setattr(namespace, self.dest, values)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise StudyError(ErrorCode.INPUT, "$arguments", _ARG_REASON)


def _accepted_count(written: object, expected: int) -> bool:
    return type(written) is int and written == expected


def _write_text_line(stream: Any, text: str) -> None:
    # One text write. The count is Python characters and includes the trailing newline.
    line = text + "\n"
    written = stream.write(line)
    if not _accepted_count(written, len(line)):
        raise OSError("incomplete text write")
    stream.flush()


def _write_html_bytes(stream: Any, text: str) -> None:
    # UTF-8 bytes on the binary buffer. No text fallback and no remainder retry.
    encoded = text.encode("utf-8")
    buffer = stream.buffer
    written = buffer.write(encoded)
    if not _accepted_count(written, len(encoded)):
        raise OSError("incomplete stdout write")
    buffer.flush()


def _emit(payload: dict[str, Any]) -> int:
    """Write one diagnostic object. 2 means stderr accepted every character; 1 means it did not."""
    try:
        _write_text_line(sys.stderr, _dump(payload))
    except (OSError, ValueError, AttributeError, TypeError):
        return 1
    return 2


def _sink_failed_stdio() -> None:
    # python -m failure tail only. Shutdown flushes a dead buffer, ignores OSError, and exits 120.
    try:
        null = os.open(os.devnull, os.O_WRONLY)
        try:
            if null < 3:
                spare = os.dup(null)
                os.close(null)
                null = spare
            for number in (1, 2):
                try:
                    os.dup2(null, number)
                except OSError:
                    pass
        finally:
            os.close(null)
    except OSError:
        return


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python -B -m tools.qa.rd72_proposal_screen",
        description="Estimate one absolute mass or drag target on the four initial scenarios.",
        allow_abbrev=False,
    )
    parser.add_argument("--input", required=True, type=Path, action=_Once)
    parser.add_argument("--mass-kg", default=None, action=_Once)
    parser.add_argument("--drag-area-m2", default=None, action=_Once)
    parser.add_argument("--format", choices=("json", "html"), default=None, action=_Once)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    source: Path | None = None
    try:
        args = parser.parse_args(argv)
        source = args.input
        result = screen(source, mass_kg=args.mass_kg, drag_area_m2=args.drag_area_m2)
        output = render_html(result) if args.format == "html" else _dump(result)
    except StudyError as error:
        return _emit(_fail(error.path, scrub(error.reason, source), code=str(error.code)))
    except SystemExit as error:
        return 0 if error.code in (0, None) else 2
    except OSError:
        return _emit(_fail("$input", "input read failed", code=str(ErrorCode.IO)))
    try:
        if args.format == "html":
            # Bypass the host's locale encoding and newline translation for HTML only.
            _write_html_bytes(sys.stdout, output)
        else:
            _write_text_line(sys.stdout, output)
        return 0
    except (OSError, ValueError, AttributeError, TypeError):
        # Closed streams and encoding errors are ValueError. The caller still owns stdout.
        _emit(_fail("$stdout", "output write failed", code="output_io"))
        return 1


if __name__ == "__main__":
    status = main()
    if status == 1:
        _sink_failed_stdio()
    raise SystemExit(status)
