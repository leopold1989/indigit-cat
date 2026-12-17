"""How far one absolute intent sits from the frozen four-scenario open boundary.

``intent_limits(path, raw)`` reads the operator's four-field intent bytes and
calls ``all_case_targets`` once. The distance is the open critical minus the
token's original decimal rational, in kg or m^2. It is not watts, and the
token is not moved onto the 1 kg or 0.001 m^2 teaching grid.

The function does not call the proposal command, write a file, or authorize a
run. ``scientific_validation`` stays ``unvalidated``.
"""

from __future__ import annotations

import hashlib
import math
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, NoReturn

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa.rd72_all_case_targets import SCHEMA as _ALL_CASE_SCHEMA
from tools.qa.rd72_all_case_targets import all_case_targets
from tools.qa.rd72_design_intent import _IN, _Intent, _PAIRS, _STDIN_MAX, _intent
from tools.qa.rd72_proposal_input import _json_decimal, accept_target, parse_target, scrub

SCHEMA = "rd72-intent-limits-1"
_ROW_COUNTS = {"nominal_density": 4, "declared_density_stress": 8}
_EXPERIMENT = (
    "density endpoints are not repeated vehicle experiments and do not "
    "extrapolate manufacturing, energy use, or a measured uncertainty"
)
_GRID_POWER = "teaching_grid_target_not_the_submitted_target"


_PARAMETER_FLAGS = frozenset({"--mass-kg", "--drag-area-m2"})
_READ_PREFIX = "cannot read definition: "


def _redact_intent(text: str, raw: bytes) -> str:
    try:
        decoded = raw.decode("utf-8")
    except UnicodeError:
        return text
    if not decoded:
        return text
    return text.replace(decoded, "$intent")


def _business_locator(text: str) -> bool:
    """Canonical parameter flags and JSON pointers, not filesystem paths."""
    if text in _PARAMETER_FLAGS:
        return True
    return text.startswith("$") and "/" not in text and "\\" not in text


def _bare_relative(path: Path) -> bool:
    rendered = str(path)
    if path.is_absolute() or not rendered or rendered in {".", ".."}:
        return False
    return "/" not in rendered and "\\" not in rendered


def _absolute_forms(path: Path) -> list[str]:
    forms: list[str] = []

    def add(item: str) -> None:
        if not item or item in forms:
            return
        core = item.replace("/", "").replace("\\", "")
        if not core or ("/" not in item and "\\" not in item):
            return
        forms.append(item)

    try:
        add(str(path.absolute()))
    except (OSError, RuntimeError, ValueError):
        pass
    try:
        add(str(path.resolve()))
    except (OSError, RuntimeError, ValueError):
        pass
    if path.is_absolute():
        add(str(path))
    forms.sort(key=len, reverse=True)
    return forms


def _redact_read_name(text: str, path: Path) -> str:
    name = path.name
    if not name or name in {".", ".."}:
        return text
    if text.startswith(_READ_PREFIX) and text[len(_READ_PREFIX):] == name:
        return _READ_PREFIX + "$input"
    return text


def _scrub_text(text: str, path: Path, raw: bytes) -> str:
    cleaned = _redact_intent(text, raw)
    if _business_locator(cleaned):
        return cleaned
    if _bare_relative(path):
        for item in _absolute_forms(path):
            cleaned = cleaned.replace(item, "$input")
    else:
        cleaned = scrub(cleaned, path)
    return _redact_read_name(cleaned, path)


def _reraise(error: StudyError, path: Path, raw: bytes) -> NoReturn:
    reason = _scrub_text(error.reason, path, raw)
    locator = _scrub_text(error.path, path, raw)
    if reason == error.reason and locator == error.path:
        raise error
    raise StudyError(error.code, locator, reason) from None


def _recorded_float(value: Fraction, flag: str) -> float:
    """Float for ``accept_target`` only when it is still the recorded decimal."""
    if type(value) is not Fraction:
        raise TypeError("frozen bound is not a Fraction")
    number = float(value)
    if not math.isfinite(number) or Fraction(str(number)) != value:
        raise StudyError(ErrorCode.DOMAIN, flag, "frozen bound is not the recorded decimal")
    if Fraction(_json_decimal(number)) != value:
        raise StudyError(ErrorCode.DOMAIN, flag, "frozen bound is not the recorded decimal")
    return number


def _side(report: dict[str, Any], parameter: str) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    selected = []
    apertures = report["apertures"]
    for name in ("nominal_density", "declared_density_stress"):
        aperture = apertures[name]
        matches = [item for item in aperture["designs"].values() if item["parameter"] == parameter]
        if len(matches) != 1:
            raise StudyError(ErrorCode.INPUT, "$apertures", "frozen aperture does not contain the selected side")
        selected.append((name, aperture, matches[0]))
    return selected


def _same_frozen_bound(left: dict[str, Any], right: dict[str, Any]) -> None:
    for key in ("baseline", "previous_override", "declared_range", "unit", "candidate_id", "opponent_candidate_id"):
        if left[key] != right[key]:
            raise StudyError(ErrorCode.INPUT, "$apertures", "density apertures disagree on the frozen bound")
    if left["opponent_unchanged"] is not True or right["opponent_unchanged"] is not True:
        raise StudyError(ErrorCode.INPUT, "$apertures", "the opponent candidate is not the unchanged vehicle")


def _rows(design: dict[str, Any], target: Fraction, densities: set[Fraction]) -> list[dict[str, Any]]:
    rows = []
    seen: set[tuple[str, Fraction]] = set()
    for item in design["rows"]:
        critical = item["critical_absolute_target"]
        density = item["density_kg_m3"]
        scenario = item["scenario_id"]
        if type(critical) is not Fraction or type(density) is not Fraction or not isinstance(scenario, str):
            raise TypeError("open boundary row is not the recorded rational")
        if density not in densities:
            raise StudyError(ErrorCode.INPUT, "$apertures", "row density is not in the declared aperture")
        key = (scenario, density)
        if key in seen:
            raise StudyError(ErrorCode.DUPLICATE, "$apertures", "duplicate scenario and density")
        seen.add(key)
        rows.append({
            "scenario_id": scenario,
            "density_kg_m3": density,
            "open_boundary": critical,
            "parameter_margin": critical - target,
        })
    return rows


def _aperture_view(
    name: str,
    aperture: dict[str, Any],
    design: dict[str, Any],
    target: Fraction,
    unit: str,
) -> dict[str, Any]:
    if aperture["not_a_measured_uncertainty"] is not True or aperture["not_an_additional_execution"] is not True:
        raise StudyError(ErrorCode.INPUT, "$apertures", "density aperture is not the frozen teaching check")
    densities = aperture["densities_kg_m3"]
    if not isinstance(densities, list) or not densities:
        raise StudyError(ErrorCode.INPUT, "$apertures", "frozen aperture has no densities")
    rows = _rows(design, target, set(densities))
    if len(rows) != _ROW_COUNTS[name]:
        raise StudyError(ErrorCode.INPUT, "$apertures", "frozen aperture does not have its four-scenario rows")
    minimum = min(item["parameter_margin"] for item in rows)
    ties = [
        {"scenario_id": item["scenario_id"], "density_kg_m3": item["density_kg_m3"]}
        for item in rows
        if item["parameter_margin"] == minimum
    ]
    ties.sort(key=lambda item: (item["scenario_id"], item["density_kg_m3"]))
    worst = design["worst_margin"]
    if worst is not None and not isinstance(worst, dict):
        raise TypeError("teaching-grid power margin is not a record")
    return {
        "name": name,
        "density_role": aperture["density_role"],
        "densities_kg_m3": list(densities),
        "not_a_measured_uncertainty": True,
        "not_an_additional_execution": True,
        "all_rows_strict": all(item["parameter_margin"] > 0 for item in rows),
        "rows": rows,
        "minimum_parameter_margin": {
            "margin": minimum,
            "unit": unit,
            "ties": ties,
        },
        "teaching_grid_power_margin": {
            "margin_W": None if worst is None else design["worst_power_margin_W"],
            "scenario_id": None if worst is None else worst["scenario_id"],
            "density_kg_m3": None if worst is None else worst["density_kg_m3"],
            "grid_target_token": design["target_token"],
            "applies_to": _GRID_POWER,
        },
    }


def intent_limits(path: Path, raw: bytes) -> dict[str, Any]:
    """Return the signed kg or m^2 distance from ``raw`` to each frozen open critical.

    Positive means that row's initial resistance power is strictly lower than
    the unchanged opponent. Zero is equality and does not pass. Negative has
    not reached the boundary. The watt margin of the teaching-grid target is
    kept beside this distance and is not replaced by it.

    Empty bytes and anything longer than ``_STDIN_MAX`` are rejected on the
    original length, before decode, hash, parse, or the pilot read.
    """
    if not isinstance(path, Path):
        raise TypeError("path must be pathlib.Path")
    if not isinstance(raw, bytes):
        raise TypeError("raw intent must be bytes")
    if not raw or len(raw) > _STDIN_MAX:
        raise StudyError(ErrorCode.INPUT, "$intent", "invalid design intent") from None
    try:
        parameter, token = _intent(raw)
    except _Intent:
        raise StudyError(ErrorCode.INPUT, "$intent", "invalid design intent") from None
    flag = "--" + parameter
    dec, value = parse_target(token, flag)
    try:
        report = all_case_targets(path)
    except StudyError as error:
        _reraise(error, path, raw)
    if report["schema"] != _ALL_CASE_SCHEMA:
        raise StudyError(ErrorCode.INPUT, "$apertures", "frozen target report is not the all-case contract")
    if (
        report["invocations_started"] != 0
        or report["further_runs_authorized"] is not False
        or report["pilot_write_approved"] is not False
        or report["results"] != "unknown"
        or report["scientific_validation"] != "unvalidated"
        or report["source"] != "assumed"
    ):
        raise StudyError(ErrorCode.INPUT, "$authorization", "frozen report is not an unauthorised preview")
    selected = _side(report, parameter)
    _same_frozen_bound(selected[0][2], selected[1][2])
    design = selected[0][2]
    unit = _PAIRS[parameter]
    if design["unit"] != unit:
        raise StudyError(ErrorCode.INPUT, "$apertures", "frozen unit does not match the intent")
    span = design["declared_range"]
    if not isinstance(span, (list, tuple)) or len(span) != 2:
        raise StudyError(ErrorCode.INPUT, "$apertures", "frozen declared range is not a pair")
    try:
        accept_target(
            dec,
            value,
            _recorded_float(design["previous_override"], flag),
            _recorded_float(design["baseline"], flag),
            _recorded_float(span[0], flag),
            _recorded_float(span[1], flag),
            flag,
        )
    except StudyError as error:
        _reraise(error, path, raw)
    target = Fraction(dec)
    assumptions = list(report["assumptions"])
    if _EXPERIMENT not in assumptions:
        assumptions.append(_EXPERIMENT)
    views = {
        name: _aperture_view(name, aperture, item, target, unit)
        for name, aperture, item in selected
    }
    return {
        "schema": SCHEMA,
        "target_token": token,
        "target": target,
        "unit": unit,
        "parameter": parameter,
        "candidate_id": design["candidate_id"],
        "opponent_candidate_id": design["opponent_candidate_id"],
        "opponent_unchanged": True,
        "intent_summary": {
            "schema": _IN,
            "parameter": parameter,
            "target": token,
            "unit": unit,
            "intent_sha256": hashlib.sha256(raw).hexdigest(),
        },
        "source_bytes": {
            "source_sha256": report["original_identity"]["source_sha256"],
            "meaning": report["original_identity"]["meaning"],
        },
        "definition_identity": {
            "study_identity": report["canonical_identity"]["study_identity"],
            "study_id": report["canonical_identity"]["study_id"],
            "meaning": report["canonical_identity"]["meaning"],
        },
        "source": "assumed",
        "results": "unknown",
        "scientific_validation": "unvalidated",
        "assumptions": assumptions,
        "invocations_started": 0,
        "pilot_write_approved": False,
        "further_runs_authorized": False,
        "apertures": views,
    }
