"""Prove road-grade / wind / throttle / brake conditions with study-identity bind."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.planning import make_plan
from tools.design_study.schema import StudyDefinition, StudyPlan


def _param_value(parameters, name: str) -> Any | None:
    for item in parameters:
        if item.name == name:
            return item.value
    return None


def resolved_option(study: StudyDefinition, candidate_id: str, scenario_id: str, name: str) -> Any | None:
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


def condition_status(
    root: Path,
    candidate_id: str,
    scenario_id: str,
    *,
    expected_identity: str | None = None,
    expected_index_sha256: str | None = None,
    study: StudyDefinition | None = None,
    plan: StudyPlan | None = None,
) -> tuple[str, str] | None:
    """Return (data_status, reason) when domain conditions block savings; else None.

    When ``expected_identity`` is set, a second read that does not match the
    inspected summary identity is refused — never emit B's grade reason for A's
    numbers. ``non_zero_grade`` only when proven road-grade != 0 for the pair.
    """
    try:
        if study is None:
            study = load_definition(root / "definition.json")
        if plan is None:
            plan = make_plan(study)
    except (StudyError, OSError):
        return "unavailable", "cannot verify scenario conditions from archived definition"
    if expected_identity is not None and study.study_identity != expected_identity:
        return "unavailable", "condition read identity does not match inspected summary"
    if study.study_identity != plan.study_identity:
        return "unavailable", "definition/plan identity mismatch while checking conditions"
    if candidate_id not in {item.id for item in study.candidates}:
        return "unknown_id", "candidate_id missing from definition"
    if scenario_id not in {item.id for item in study.scenarios}:
        return "unknown_id", "scenario_id missing from definition"
    # Bind to plan case ids present for this identity (no homemade merge).
    plan_keys = {(case.candidate_id, case.scenario_id) for case in plan.cases}
    if ("baseline", scenario_id) not in plan_keys or (candidate_id, scenario_id) not in plan_keys:
        return "unknown_id", "requested pair not present in bound plan cases"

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
