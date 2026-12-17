"""Read initial flat-road resistance power from verified native legacy cases."""

from collections import defaultdict
from dataclasses import replace
import hashlib
import math
from pathlib import Path
from typing import Iterator, Literal, TypedDict

from .definition import load_definition
from .errors import ErrorCode, StudyError
from .integrity import inspect_study
from .json_input import MAX_INPUT_BYTES
from .native_contracts import LEGACY_COLUMNS
from .planning import make_plan
from .record_io import artifact, encoded_index, local_path
from .record_types import CaseRecord, MetricState, RecordStatus
from .records import read_native
from .schema import Model, StudyCase, StudyDefinition, StudyPlan


VARIANTS = {"lighter": "mass-kg", "lower_drag": "drag-area-m2"}
_ROLES = ("baseline", *VARIANTS)
_ROLLING = "rolling-coefficient"


class _EvidencePoint(TypedDict):
    scenario_id: str
    rolling_coefficient: float | None
    preferred: str
    case_ids: dict[str, str | None]


class _MeasurementFinding(TypedDict):
    status: Literal["strict_reversal", "same_direction", "tie_boundary", "mixed_inputs", "insufficient_evidence"]
    reason: str
    comparison_group_id: str | None
    initial_speed_mps: float | None
    differing_inputs: list[str]
    recommended_parameter: str | None
    points: list[_EvidencePoint]


def _initial_power(root: Path, plan: StudyPlan, case: StudyCase, record: CaseRecord) -> dict:
    result = {
        "case_id": case.case_id, "candidate_id": case.candidate_id, "scenario_id": case.scenario_id,
        "record_status": record.status, "status": MetricState.UNKNOWN, "reason": record.reason,
        "speed_mps": None, "rolling_x_N": None, "aero_x_N": None, "power_W": None, "row_index": None,
        "csv_path": record.csv.path if record.csv and record.hash_matches else None,
        "manifest_path": record.manifest.path if record.manifest and record.semantic_matches else None,
        "csv_sha256": record.csv.sha256 if record.csv and record.hash_matches else None,
        "manifest_sha256": record.manifest.sha256 if record.manifest and record.semantic_matches else None,
    }
    if record.status != RecordStatus.COMPLETE:
        if record.status == RecordStatus.PARTIAL:
            result["status"] = MetricState.PARTIAL
        return result
    options = dict(case.options)
    if plan.model != Model.LEGACY:
        return result | {"status": MetricState.INAPPLICABLE, "reason": "initial road load requires legacy"}
    if options["initial-speed"] <= 0 or any(options[name] != 0 for name in ("road-grade", "wind", "throttle", "brake")):
        return result | {"status": MetricState.INAPPLICABLE,
                         "reason": "initial road load requires positive speed, flat road, no wind and zero throttle/brake"}

    assert record.csv is not None and record.manifest is not None
    native = read_native(root, plan, case, record.csv.path, record.manifest.path)
    if native.csv != record.csv or native.manifest != record.manifest:
        raise StudyError(ErrorCode.INPUT, record.csv.path, "record identity changed before initial road-load read")
    if native.columns != LEGACY_COLUMNS:
        return result | {"reason": "initial road load requires native flat legacy columns"}
    initial = dict(zip(native.columns, native.rows[0], strict=True))
    speed, rolling, aero = (initial[name] for name in ("speed_x_m_s", "rolling_x_N", "aero_x_N"))
    assert speed is not None and rolling is not None and aero is not None
    if initial["time_s"] != 0 or speed != options["initial-speed"]:
        return result | {"reason": "row 0 must start at time zero with the planned initial speed"}
    if initial["drive_x_N"] != 0 or initial["brake_x_N"] != 0:
        return result | {"reason": "row 0 drive and brake forces must be zero"}
    if rolling > 0 or aero > 0:
        return result | {"reason": "row 0 rolling and aerodynamic forces must oppose forward motion (+X)"}
    power = -(rolling + aero) * speed
    if not math.isfinite(power):
        return result | {"reason": "initial road-load power is non-finite"}
    return result | {
        "status": MetricState.AVAILABLE, "reason": "verified initial native sample",
        "speed_mps": speed, "rolling_x_N": rolling, "aero_x_N": aero, "power_W": power, "row_index": 0,
    }


def _saving(scenario_id: str, candidate_id: str, execution_status: str,
            planned: dict, cases: dict, declared: bool) -> dict:
    baseline = cases.get(("baseline", scenario_id))
    candidate = cases.get((candidate_id, scenario_id))
    summary = {
        "scenario_id": scenario_id, "candidate_id": candidate_id,
        "baseline_case_id": baseline["case_id"] if baseline else None,
        "case_id": candidate["case_id"] if candidate else None,
        "saving_W": None, "status": MetricState.UNKNOWN,
    }
    if baseline is None or candidate is None:
        return summary | {"reason": "missing planned baseline or candidate case"}
    for case in (baseline, candidate):
        if case["status"] != MetricState.AVAILABLE:
            return summary | {"status": case["status"], "reason": f"{case['candidate_id']}: {case['reason']}"}
    if execution_status != "completed":
        return summary | {"status": MetricState.PARTIAL, "reason": f"study execution is {execution_status}"}
    if not declared:
        return summary | {"status": MetricState.INAPPLICABLE, "reason": "no declared same-scenario comparison with baseline"}
    first = planned["baseline", scenario_id]
    second = planned[candidate_id, scenario_id]
    reference, variant = dict(first.options), dict(second.options)
    varied = VARIANTS[candidate_id]
    differences = {name for name, value in second.options if reference[name] != value}
    if first.contract != second.contract or differences != {varied} or variant[varied] >= reference[varied]:
        return summary | {"status": MetricState.INAPPLICABLE, "reason": f"matched cases must differ only by lower {varied}"}
    return summary | {
        "status": MetricState.AVAILABLE, "reason": "same-scenario baseline power minus candidate power",
        "saving_W": baseline["power_W"] - candidate["power_W"],
    }


def _finding(status, reason, rows, group_id=None, differing_inputs=()) -> _MeasurementFinding:
    return {
        "status": status, "reason": reason, "comparison_group_id": group_id,
        "initial_speed_mps": rows[0]["initial_speed_mps"], "differing_inputs": list(differing_inputs),
        "recommended_parameter": _ROLLING if status == "strict_reversal" else None,
        "points": [{
            "scenario_id": row["scenario_id"], "rolling_coefficient": row["rolling_coefficient"],
            "preferred": row["preferred"], "case_ids": {name: row[name + "_case_id"] for name in _ROLES},
        } for row in sorted(rows, key=lambda row: row["scenario_id"])],
    }


def _controlled_findings(rows, group_id) -> Iterator[_MeasurementFinding]:
    """Classify one frozen set of controls at its distinct sampled coefficients."""
    coefficients = defaultdict(list)
    for row in rows:
        coefficients[row["rolling_coefficient"]].append(row)
    strict, ties = [], []
    for repeated in coefficients.values():
        winners = {row["preferred"] for row in repeated}
        if len(winners) > 1:
            yield _finding("insufficient_evidence", "相同输入的记录给出了互相矛盾的排序。", repeated, group_id)
        elif winners == {"tie"}:
            ties.extend(repeated)
        else:
            strict.extend(repeated)
    if ties:
        yield _finding("tie_boundary", "部分样本的未舍入节省量并列。", ties + strict, group_id)
    if len({row["rolling_coefficient"] for row in strict}) > 1:
        if {row["preferred"] for row in strict} == set(VARIANTS):
            yield _finding("strict_reversal", "只改变滚阻系数时，两项方案的排序反转。", strict, group_id)
        else:
            yield _finding("same_direction", "在本研究给定的滚阻系数下，同一方案节省的初始阻力功率更多。", strict, group_id)
    elif strict and not ties:
        yield _finding("insufficient_evidence", "相同控制变量下只有一个可用的滚阻系数。", strict, group_id)


def _measurement_findings(definition: StudyDefinition, planned, comparisons) -> list[_MeasurementFinding]:
    """Bind rolling-coefficient evidence to declared controls and checked cases."""
    findings, controls = [], {}
    baseline = {parameter.name: parameter for parameter in definition.baseline}
    candidates = {variant.id: baseline | {p.name: p for p in variant.overrides} for variant in definition.candidates}
    scenarios = {variant.id: {p.name: p for p in variant.overrides} for variant in definition.scenarios}
    rows = {row["scenario_id"]: row for row in comparisons}
    for scenario, row in rows.items():
        if row["preferred"] == "unknown":
            findings.append(_finding("insufficient_evidence", row["reason"], [row]))
            continue
        control = {}
        for name in _ROLES:
            case = planned[name, scenario]
            sources = candidates[name] | scenarios[scenario]
            control[f"{name}.model"] = (definition.model, definition.powertrain, case.contract)
            for option, value in case.options:
                metadata = sources[option]
                control[f"{name}.{option}"] = replace(metadata, value=None if option == _ROLLING else value)
        controls[scenario] = control

    declared = set()
    for group in definition.comparison_groups:
        if not (set(_ROLES).issubset(group.candidate_ids) and set(VARIANTS.values()).issubset(group.varied_parameters)):
            continue
        by_speed = defaultdict(lambda: defaultdict(list))
        for scenario in group.scenario_ids:
            if scenario in controls:
                declared.add(scenario)
                by_speed[rows[scenario]["initial_speed_mps"]][tuple(controls[scenario].items())].append(rows[scenario])
        for cohorts in by_speed.values():
            for cohort in cohorts.values():
                findings.extend(_controlled_findings(cohort, group.id))
            points = [row for cohort in cohorts.values() for row in cohort]
            if len(cohorts) > 1 and len({row["rolling_coefficient"] for row in points}) > 1:
                first, *other = cohorts
                changed = {key for signature in other for (key, value), (_, previous) in zip(signature, first, strict=True)
                           if value != previous}
                findings.append(_finding("mixed_inputs", "其他输入或来源也有差异，无法将跨组排序归因于滚阻系数。",
                                         points, group.id, sorted(changed)))
    for scenario in controls.keys() - declared:
        findings.append(_finding("insufficient_evidence", "缺少同时声明两项基准对照的比较组。", [rows[scenario]]))
    return sorted(findings, key=lambda f: (tuple(p["scenario_id"] for p in f["points"]),
                                          f["comparison_group_id"] or "", f["status"]))


def road_load_summary(root: Path) -> dict:
    """Summarize baseline, lighter and lower_drag cases without changing archived evidence."""
    root = root.resolve()
    index = inspect_study(root)
    definition = load_definition(local_path(root, "definition.json"))
    if (definition.study_identity != index.study_identity
            or artifact(root, "definition.json", MAX_INPUT_BYTES) != index.definition):
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition changed after road-load inspection")
    plan = make_plan(definition)
    planned = {(case.candidate_id, case.scenario_id): case for case in plan.cases}
    declared = {
        (candidate, scenario)
        for group in definition.comparison_groups if "baseline" in group.candidate_ids
        for candidate, parameter in VARIANTS.items()
        if candidate in group.candidate_ids and parameter in group.varied_parameters
        for scenario in group.scenario_ids
    }
    records = {record.case_id: record for record in index.cases}
    if len(records) != len(index.cases) or records.keys() != {case.case_id for case in plan.cases}:
        raise StudyError(ErrorCode.INPUT, "index.cases", "missing, duplicate or incorrect inspected case ID")

    cases = {}
    for key, case in planned.items():
        record = records[case.case_id]
        if (record.candidate_id, record.scenario_id, record.model_version, record.csv_schema) != (
                *key, case.contract.model_version, case.contract.csv_schema):
            raise StudyError(ErrorCode.INPUT, case.case_id, "inspected case differs from planned identity")
        cases[key] = _initial_power(root, plan, case, record)

    savings, comparisons = [], []
    for scenario in definition.scenarios:
        light, drag = (
            _saving(scenario.id, candidate, index.execution_status, planned, cases, (candidate, scenario.id) in declared)
            for candidate in VARIANTS
        )
        savings.extend((light, drag))
        baseline = planned.get(("baseline", scenario.id))
        options = dict(baseline.options) if baseline else {}
        light_w, drag_w = light["saving_W"], drag["saving_W"]
        if light_w is None or drag_w is None:
            preferred = "unknown"
            reason = "missing comparable savings: " + "; ".join(
                f"{item['candidate_id']}: {item['reason']}" for item in (light, drag) if item["saving_W"] is None
            )
        else:
            preferred = "lighter" if light_w > drag_w else "lower_drag" if light_w < drag_w else "tie"
            reason = "equal unrounded savings" if preferred == "tie" else f"{preferred} has greater unrounded initial road-load power savings"
        comparisons.append({
            "scenario_id": scenario.id, "initial_speed_mps": options.get("initial-speed"),
            "rolling_coefficient": options.get("rolling-coefficient"),
            "baseline_case_id": baseline.case_id if baseline else None,
            "lighter_case_id": light["case_id"], "lower_drag_case_id": drag["case_id"],
            "preferred": preferred, "reason": reason,
        })

    if inspect_study(root) != index:
        raise StudyError(ErrorCode.INPUT, str(root), "record identity changed during road-load summarization")
    return {
        "study_identity": index.study_identity, "index_sha256": hashlib.sha256(encoded_index(index)).hexdigest(),
        "execution_status": index.execution_status, "record_integrity_complete": index.complete,
        "numerical_reproduction": index.numerical_reproduction, "scientific_validation": index.scientific_validation,
        "cases": list(cases.values()), "savings": savings, "comparisons": comparisons,
        "measurement_findings": _measurement_findings(definition, planned, comparisons),
    }
