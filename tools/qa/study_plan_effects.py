"""Effective override scopes for offline study plan diffs (no simulation)."""

from __future__ import annotations

from typing import Any

from tools.design_study.schema import Parameter, StudyDefinition, StudyPlan
from tools.qa.study_plan_fields import case_index

Key = tuple[str, str | None, str]


def declared_unit(parameter: Parameter | None) -> str | None:
    """Return a declared unit. Empty or missing stays null — never invent ``1``."""
    if parameter is None or not parameter.unit:
        return None
    return parameter.unit


def _param_map(study: StudyDefinition) -> dict[Key, Parameter]:
    items: dict[Key, Parameter] = {}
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
    """Match make_plan: scenario override, else candidate override, else baseline."""
    scenario = next((item for item in study.scenarios if item.id == scenario_id), None)
    if scenario is not None:
        for parameter in scenario.overrides:
            if parameter.name == name:
                return "scenario", scenario.id
    candidate = next((item for item in study.candidates if item.id == candidate_id), None)
    if candidate is not None:
        for parameter in candidate.overrides:
            if parameter.name == name:
                return "candidate", candidate.id
    return "baseline", None


def _kind(left: Parameter | None, right: Parameter | None) -> str:
    if left is None:
        return "added"
    if right is None:
        return "removed"
    return "value"


def _inactive_reason(kind: str) -> str:
    if kind == "added":
        return "override_added_no_effective_change"
    if kind == "removed":
        return "override_removed_no_effective_change"
    return "overridden"


def _applies_to_common(key: Key, common: set[tuple[str, str]]) -> bool:
    scope, owner, _name = key
    if not common:
        return False
    if scope == "baseline":
        return True
    if scope == "candidate":
        return any(item[0] == owner for item in common)
    return any(item[1] == owner for item in common)


def effective_physics_changes(
    before: StudyDefinition,
    after: StudyDefinition,
    before_plan: StudyPlan,
    after_plan: StudyPlan,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return ``(effective, shadowed)``.

    A definition site affects a common case only when that site is the effective
    owner on at least one side and the merged option value changes. The same
    parameter name on another candidate or scenario stays on its own entry.
    """
    left_params, right_params = _param_map(before), _param_map(after)
    left_cases, right_cases = case_index(before_plan), case_index(after_plan)
    common = set(left_cases) & set(right_cases)
    effective: list[dict[str, Any]] = []
    shadowed: list[dict[str, Any]] = []
    order = sorted(set(left_params) | set(right_params), key=lambda item: (item[0], item[1] or "", item[2]))
    for key in order:
        left, right = left_params.get(key), right_params.get(key)
        if left is not None and right is not None and left.value == right.value:
            continue
        name, kind = key[2], _kind(left, right)
        affected: list[dict[str, str]] = []
        for case_key in sorted(common):
            left_opts = dict(left_cases[case_key].options)
            right_opts = dict(right_cases[case_key].options)
            if left_opts.get(name) == right_opts.get(name):
                continue
            before_owner = _responsible(before, case_key[0], case_key[1], name)
            after_owner = _responsible(after, case_key[0], case_key[1], name)
            if (key[0], key[1]) in {before_owner, after_owner}:
                affected.append({"candidate_id": case_key[0], "scenario_id": case_key[1]})
        entry: dict[str, Any] = {
            "scope": key[0],
            "owner_id": key[1],
            "parameter": name,
            "unit": declared_unit(right) or declared_unit(left),
            "before": None if left is None else left.value,
            "after": None if right is None else right.value,
            "change_kind": kind,
            "affected_cases": affected,
            "affected_case_count": len(affected),
        }
        if affected:
            effective.append(entry)
        elif _applies_to_common(key, common):
            entry["reason"] = _inactive_reason(kind)
            shadowed.append(entry)
    return effective, shadowed
