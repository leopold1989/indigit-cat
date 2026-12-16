"""Prove road-grade / wind / throttle / brake conditions for RD72-G17."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.planning import make_plan


def _param_value(parameters, name: str) -> Any | None:
    for item in parameters:
        if item.name == name:
            return item.value
    return None


def resolved_option(study, candidate_id: str, scenario_id: str, name: str) -> Any | None:
    """Merge baseline → scenario → candidate overrides for one option name."""
    value = _param_value(study.baseline, name)
    scenario = next((item for item in study.scenarios if item.id == scenario_id), None)
    candidate = next((item for item in study.candidates if item.id == candidate_id), None)
    if scenario is None or candidate is None:
        return None
    override = _param_value(scenario.overrides, name)
    if override is not None:
        value = override
    override = _param_value(candidate.overrides, name)
    if override is not None:
        value = override
    return value


def condition_status(root: Path, candidate_id: str, scenario_id: str) -> tuple[str, str] | None:
    """Return (data_status, reason) when domain conditions block savings; else None.

    `non_zero_grade` only when archived definition proves road-grade != 0 for both
    baseline and candidate of this scenario. Shared 'flat road' text is never enough.
    """
    try:
        study = load_definition(root / "definition.json")
        plan = make_plan(study)
    except (StudyError, OSError):
        return "inapplicable", "cannot verify scenario conditions from archived definition"
    if study.study_identity != plan.study_identity:
        return "inapplicable", "definition/plan identity mismatch while checking conditions"
    if candidate_id not in {item.id for item in study.candidates}:
        return "unknown_id", f"candidate_id missing from definition: {candidate_id}"
    if scenario_id not in {item.id for item in study.scenarios}:
        return "unknown_id", f"scenario_id missing from definition: {scenario_id}"

    fields = ("road-grade", "wind", "throttle", "brake", "initial-speed")
    values: dict[str, list[Any]] = {name: [] for name in fields}
    for cid in ("baseline", candidate_id):
        for name in fields:
            value = resolved_option(study, cid, scenario_id, name)
            if value is None:
                return "inapplicable", "incomplete condition fields for requested pair"
            values[name].append(value)

    if any(float(value) != 0 for value in values["road-grade"]):
        return "non_zero_grade", "checked road-grade is non-zero for this scenario pair"
    if any(float(value) <= 0 for value in values["initial-speed"]):
        return "inapplicable", "initial-speed is not positive for this scenario pair"
    if any(float(value) != 0 for value in values["wind"]):
        return "inapplicable", "wind is non-zero on flat road for this scenario pair"
    if any(float(value) != 0 for value in values["throttle"]):
        return "inapplicable", "throttle is non-zero for this scenario pair"
    if any(float(value) != 0 for value in values["brake"]):
        return "inapplicable", "brake is non-zero for this scenario pair"
    return None
