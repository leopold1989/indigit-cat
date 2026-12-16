"""Effective option-scope helpers for study plan diffs (RD72-G23)."""

from __future__ import annotations

from typing import Any

from tools.design_study.schema import Parameter, StudyDefinition, StudyPlan

from tools.qa.study_plan_fields import case_index


def _param_map(study: StudyDefinition) -> dict[tuple[str, str | None, str], Parameter]:
    items: dict[tuple[str, str | None, str], Parameter] = {}
    for parameter in study.baseline:
        items[("baseline", None, parameter.name)] = parameter
    for candidate in study.candidates:
        for parameter in candidate.overrides:
            items[("candidate", candidate.id, parameter.name)] = parameter
    for scenario in study.scenarios:
        for parameter in scenario.overrides:
            items[("scenario", scenario.id, parameter.name)] = parameter
    return items


def _responsible(study: StudyDefinition, candidate_id: str, scenario_id: str, name: str) -> tuple[str, str | None]:
    """Owner that supplies the effective option: candidate override > scenario > baseline."""
    candidate = next((item for item in study.candidates if item.id == candidate_id), None)
    scenario = next((item for item in study.scenarios if item.id == scenario_id), None)
    if candidate is not None:
        for parameter in candidate.overrides:
            if parameter.name == name:
                return "candidate", candidate.id
    if scenario is not None:
        for parameter in scenario.overrides:
            if parameter.name == name:
                return "scenario", scenario.id
    return "baseline", None


def effective_physics_changes(
    before: StudyDefinition,
    after: StudyDefinition,
    before_plan: StudyPlan,
    after_plan: StudyPlan,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (effective_changes, shadowed_definition_changes).

    Effective entries require at least one plan case whose merged options differ
    **and** whose responsible override source matches this definition key.
    Override add/delete is included. Missing units stay null (never invent ``1``).
    """
    left_params, right_params = _param_map(before), _param_map(after)
    left_cases, right_cases = case_index(before_plan), case_index(after_plan)
    effective: list[dict[str, Any]] = []
    shadowed: list[dict[str, Any]] = []
    keys = sorted(set(left_params) | set(right_params), key=lambda item: (item[0], item[1] or "", item[2]))
    for key in keys:
        left, right = left_params.get(key), right_params.get(key)
        if left is None and right is None:
            continue
        if left is not None and right is not None and left.value == right.value:
            continue
        name = key[2]
        unit = None
        if left is not None and left.unit:
            unit = left.unit
        elif right is not None and right.unit:
            unit = right.unit
        affected = []
        for case_key in sorted(set(left_cases) & set(right_cases)):
            left_opts = dict(left_cases[case_key].options)
            right_opts = dict(right_cases[case_key].options)
            if left_opts.get(name) == right_opts.get(name):
                continue
            before_owner = _responsible(before, case_key[0], case_key[1], name)
            after_owner = _responsible(after, case_key[0], case_key[1], name)
            if before_owner == (key[0], key[1]) or after_owner == (key[0], key[1]):
                affected.append({"candidate_id": case_key[0], "scenario_id": case_key[1]})
        entry = {
            "scope": key[0],
            "owner_id": key[1],
            "parameter": name,
            "unit": unit,
            "before": None if left is None else left.value,
            "after": None if right is None else right.value,
            "change_kind": (
                "added" if left is None else "removed" if right is None else "value"
            ),
            "affected_cases": affected,
            "affected_case_count": len(affected),
        }
        if affected:
            effective.append(entry)
        else:
            entry = dict(entry)
            entry["shadowed_reason"] = (
                "definition_value_changed_but_every_common_case_option_unchanged"
            )
            shadowed.append(entry)
    return effective, shadowed
