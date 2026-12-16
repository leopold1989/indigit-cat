"""Field classifiers for offline study-definition / plan diffs (no simulation)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from tools.design_study.schema import Parameter, StudyDefinition, StudyPlan

PROVENANCE_ATTRS = ("unit", "source", "range", "calibration_status")
META_TOP = ("study_id", "title")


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


def _labels(study: StudyDefinition) -> dict[tuple[str, str], str]:
    result: dict[tuple[str, str], str] = {}
    for candidate in study.candidates:
        result[("candidate", candidate.id)] = candidate.label
    for scenario in study.scenarios:
        result[("scenario", scenario.id)] = scenario.label
    return result


def _order(study: StudyDefinition) -> dict[str, tuple[str, ...]]:
    return {
        "candidates": tuple(item.id for item in study.candidates),
        "scenarios": tuple(item.id for item in study.scenarios),
    }


def _analysis(study: StudyDefinition) -> dict[str, Any]:
    return {
        "comparison_groups": [asdict(item) for item in study.comparison_groups],
        "targets": [asdict(item) for item in study.targets],
        "objectives": [asdict(item) for item in study.objectives],
        "limits": asdict(study.limits),
        "sensitivities": [asdict(item) for item in study.sensitivities],
    }


def _ref_map(study: StudyDefinition) -> dict[tuple[str, str | None, str], str]:
    return {key: parameter.reference for key, parameter in _param_map(study).items()}


def case_index(plan: StudyPlan) -> dict[tuple[str, str], Any]:
    return {(case.candidate_id, case.scenario_id): case for case in plan.cases}


def side_summary(sha: str, study: StudyDefinition, plan: StudyPlan) -> dict[str, Any]:
    return {
        "file_sha256": sha,
        "study_identity": study.study_identity,
        "study_id": study.study_id,
        "model": study.model.value,
        "powertrain": study.powertrain.value,
        "case_count": len(plan.cases),
    }


def classify_definition(before: StudyDefinition, after: StudyDefinition) -> dict[str, list[dict[str, Any]]]:
    """Split definition deltas into provenance / metadata / analysis buckets."""
    provenance: list[dict[str, Any]] = []
    metadata: list[dict[str, Any]] = []
    analysis: list[dict[str, Any]] = []
    left_params, right_params = _param_map(before), _param_map(after)
    for key in sorted(set(left_params) | set(right_params), key=lambda item: (item[0], item[1] or "", item[2])):
        left, right = left_params.get(key), right_params.get(key)
        if left is None or right is None:
            continue
        if left.value != right.value:
            continue
        for attr in PROVENANCE_ATTRS:
            old, new = getattr(left, attr), getattr(right, attr)
            if old != new:
                provenance.append({
                    "scope": key[0], "owner_id": key[1], "parameter": key[2], "field": attr,
                    "before": list(old) if attr == "range" else (old.value if hasattr(old, "value") else old),
                    "after": list(new) if attr == "range" else (new.value if hasattr(new, "value") else new),
                    "value": left.value, "unit": left.unit,
                })
    for name in META_TOP:
        old, new = getattr(before, name), getattr(after, name)
        if old != new:
            metadata.append({"field": name, "before": old, "after": new})
    left_labels, right_labels = _labels(before), _labels(after)
    for key in sorted(set(left_labels) | set(right_labels)):
        if key not in left_labels or key not in right_labels:
            continue
        if left_labels[key] != right_labels[key]:
            metadata.append({
                "field": "label", "scope": key[0], "id": key[1],
                "before": left_labels[key], "after": right_labels[key],
            })
    left_refs, right_refs = _ref_map(before), _ref_map(after)
    for key in sorted(set(left_refs) | set(right_refs), key=lambda item: (item[0], item[1] or "", item[2])):
        if key not in left_refs or key not in right_refs:
            continue
        if left_refs[key] != right_refs[key]:
            metadata.append({
                "field": "reference", "scope": key[0], "owner_id": key[1], "parameter": key[2],
                "before": left_refs[key], "after": right_refs[key],
            })
    left_order, right_order = _order(before), _order(after)
    for name in ("candidates", "scenarios"):
        if set(left_order[name]) == set(right_order[name]) and left_order[name] != right_order[name]:
            metadata.append({"field": name + "_order", "before": list(left_order[name]), "after": list(right_order[name])})
    left_analysis, right_analysis = _analysis(before), _analysis(after)
    for name in sorted(left_analysis):
        if left_analysis[name] != right_analysis[name]:
            analysis.append({"field": name, "before": left_analysis[name], "after": right_analysis[name]})
    return {"provenance_changes": provenance, "metadata_changes": metadata, "analysis_changes": analysis}


def _unit_lookup(study: StudyDefinition) -> dict[str, str | None]:
    units: dict[str, str | None] = {}
    rows = (study.baseline, *(item.overrides for item in (*study.candidates, *study.scenarios)))
    for parameters in rows:
        for parameter in parameters:
            if parameter.name not in units:
                units[parameter.name] = parameter.unit
            elif units[parameter.name] != parameter.unit:
                units[parameter.name] = None
    return units


def _supplier(study: StudyDefinition, candidate_id: str, scenario_id: str, name: str):
    scenario = next(item for item in study.scenarios if item.id == scenario_id)
    candidate = next(item for item in study.candidates if item.id == candidate_id)
    layers = (
        ("scenario", scenario_id, scenario.overrides),
        ("candidate", candidate_id, candidate.overrides),
        ("baseline", None, study.baseline),
    )
    for scope, owner, parameters in layers:
        for parameter in parameters:
            if parameter.name == name:
                return scope, owner, parameter
    return None


def _origin(left, right, name: str):
    rank = {"baseline": 0, "candidate": 1, "scenario": 2}
    if left is not None and right is not None:
        same = (left[0], left[1]) == (right[0], right[1])
        chosen = left if same or rank[left[0]] > rank[right[0]] else right
    else:
        chosen = right or left
    return None if chosen is None else (chosen[0], chosen[1], name)


def _uniform(cases: list[dict[str, Any]], field: str):
    values = [row[field] for row in cases]
    return values[0] if values and all(value == values[0] for value in values) else None


def independent_physics_changes(
    before: StudyDefinition, after: StudyDefinition, before_plan: StudyPlan, after_plan: StudyPlan,
) -> list[dict[str, Any]]:
    left_cases, right_cases = case_index(before_plan), case_index(after_plan)
    grouped: dict[tuple, list[dict[str, Any]]] = {}
    for case_key in sorted(set(left_cases) & set(right_cases)):
        old_opts, new_opts = dict(left_cases[case_key].options), dict(right_cases[case_key].options)
        for name in sorted(set(old_opts) | set(new_opts)):
            old, new = old_opts.get(name), new_opts.get(name)
            if old == new:
                continue
            origin = _origin(
                _supplier(before, case_key[0], case_key[1], name),
                _supplier(after, case_key[0], case_key[1], name),
                name,
            )
            if origin is None:
                continue
            grouped.setdefault(origin, []).append({
                "candidate_id": case_key[0], "scenario_id": case_key[1], "before": old, "after": new,
            })
    left_params, right_params = _param_map(before), _param_map(after)
    changes: list[dict[str, Any]] = []
    order = sorted(grouped, key=lambda item: (item[0], item[1] or "", item[2]))
    for origin in order:
        affected = grouped[origin]
        left, right = left_params.get(origin), right_params.get(origin)
        chosen = left or right
        disagree = left is not None and right is not None and left.unit != right.unit
        unit = None if disagree or chosen is None else chosen.unit
        changes.append({
            "scope": origin[0], "owner_id": origin[1], "parameter": origin[2], "unit": unit,
            "before": left.value if left is not None else _uniform(affected, "before"),
            "after": right.value if right is not None else _uniform(affected, "after"),
            "affected_cases": affected, "affected_case_count": len(affected),
        })
    return changes


def classify_cases(
    before: StudyPlan,
    after: StudyPlan,
    *,
    before_study: StudyDefinition | None = None,
    after_study: StudyDefinition | None = None,
) -> dict[str, Any]:
    units = {}
    if before_study is not None:
        units.update(_unit_lookup(before_study))
    if after_study is not None:
        units.update(_unit_lookup(after_study))
    left, right = case_index(before), case_index(after)
    added = sorted(set(right) - set(left))
    removed = sorted(set(left) - set(right))
    common_keys = sorted(set(left) & set(right))
    option_contract: list[dict[str, Any]] = []
    common: list[dict[str, Any]] = []
    if before.model != after.model or before.powertrain != after.powertrain:
        option_contract.append({
            "kind": "model_powertrain",
            "before": {"model": before.model.value, "powertrain": before.powertrain.value},
            "after": {"model": after.model.value, "powertrain": after.powertrain.value},
        })
    for key in common_keys:
        left_case, right_case = left[key], right[key]
        left_opts, right_opts = dict(left_case.options), dict(right_case.options)
        left_contract = asdict(left_case.contract)
        right_contract = asdict(right_case.contract)
        options_changed = left_opts != right_opts
        contract_changed = left_contract != right_contract
        case_id_changed = left_case.case_id != right_case.case_id
        row = {
            "candidate_id": key[0], "scenario_id": key[1],
            "before_case_id": left_case.case_id, "after_case_id": right_case.case_id,
            "case_id_changed": case_id_changed,
            "options_changed": options_changed, "contract_changed": contract_changed,
            "physics_input_changed": options_changed or contract_changed,
        }
        common.append(row)
        if options_changed or contract_changed:
            entry: dict[str, Any] = {
                "candidate_id": key[0], "scenario_id": key[1],
                "before_case_id": left_case.case_id, "after_case_id": right_case.case_id,
            }
            if options_changed:
                names = sorted(set(left_opts) | set(right_opts))
                entry["options"] = {
                    name: {
                        "before": left_opts.get(name),
                        "after": right_opts.get(name),
                        "unit": units.get(name),
                    }
                    for name in names if left_opts.get(name) != right_opts.get(name)
                }
            if contract_changed:
                entry["contract"] = {"before": left_contract, "after": right_contract}
            option_contract.append(entry)
    return {
        "added": [
            {"candidate_id": key[0], "scenario_id": key[1], "case_id": right[key].case_id} for key in added
        ],
        "removed": [
            {"candidate_id": key[0], "scenario_id": key[1], "case_id": left[key].case_id} for key in removed
        ],
        "common": common,
        "option_contract_changes": option_contract,
    }


def verdict_for(same_bytes: bool, same_identity: bool, independent_count: int) -> str:
    # Independent inputs, not how many category buckets are non-empty.
    if same_bytes:
        return "identical"
    if same_identity:
        return "serialization_only"
    if independent_count >= 2:
        return "multi_input_change"
    return "controlled_change"
