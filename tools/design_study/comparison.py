from dataclasses import replace
import hashlib
import math
from pathlib import Path
from typing import assert_never

from .comparison_types import (Comparison, ComparisonEntry, ComparisonPoint, ComparisonScope,
                               ComparisonStatus, Disposition, ExclusionReason, ScenarioComparison)
from .definition import load_definition
from .errors import ErrorCode, StudyError
from .integrity import inspect_study
from .json_input import MAX_INPUT_BYTES
from .metrics import METRIC_SPECS
from .record_io import artifact, encoded_index, local_path
from .record_types import Metric, MetricState, RecordStatus
from .schema import Direction, Objective
from .targets import evaluate_case


def _evidence_issue(point: ComparisonPoint, metric: Metric) -> ExclusionReason | None:
    record = point.record
    spec = next((item for item in METRIC_SPECS if item.name == metric.name), None)
    if spec is None:
        return ExclusionReason("objective_missing", "objective is not registered")
    if metric.state != MetricState.AVAILABLE or metric.value is None or not math.isfinite(metric.value):
        return ExclusionReason("objective_unavailable", metric.name + ": " + (metric.reason or "finite complete metric required"))
    column = spec.extended if point.model == "extended" else spec.legacy
    grade = "grade" in record.csv_schema
    if grade:
        column = {"position_x_m": "road_distance_m", "speed_x_m_s": "speed_t_m_s",
                  "acceleration_x_m_s2": "acceleration_t_m_s2"}.get(column, column)
    frame = ("road_tangent" if grade else "world_X") if spec.unit in {"m", "m/s", "m/s^2"} else "scalar"
    if (point.model not in {"legacy", "extended"} or column is None or
            (spec.engine_only and point.powertrain == "electric") or
            (metric.unit, metric.method, metric.column, metric.frame) != (spec.unit, spec.reduction.value, column, frame) or
            metric.case_id != record.case_id or record.csv is None or metric.csv_sha256 != record.csv.sha256 or
            record.end_time_s is None or not math.isfinite(record.end_time_s) or metric.end_time_s != record.end_time_s or
            metric.row is None or not 0 <= metric.row < record.row_count):
        return ExclusionReason("objective_evidence_mismatch", metric.name + ": registry semantics or native row/hash/endpoint lineage mismatch")
    return None


def _entry(scope: ComparisonScope, objectives: tuple[Objective, ...], point: ComparisonPoint) -> ComparisonEntry:
    record = point.record
    reasons: list[ExclusionReason] = []
    evidence: list[Metric] = []
    if not point.feasibility.feasible:
        reasons.append(ExclusionReason("not_feasible", point.feasibility.reason_code + ": " + point.feasibility.reason))
    if (record.status != RecordStatus.COMPLETE or record.execution_status != "completed" or
            not record.hash_matches or not record.semantic_matches):
        reasons.append(ExclusionReason("record_not_complete", record.reason or "complete verified native execution required"))
    if record.scenario_id != scope.scenario_id or record.candidate_id not in scope.candidate_ids:
        reasons.append(ExclusionReason("outside_scope", "case does not belong to the declared group/scenario"))
    if not objectives:
        reasons.append(ExclusionReason("no_objectives", "no objective declarations frozen before execution"))
    for objective in objectives:
        metric = next((metric for metric in record.metrics if metric.name == objective.metric), None)
        if metric is None:
            reasons.append(ExclusionReason("objective_missing", objective.metric + ": native metric evidence missing"))
        else:
            evidence.append(metric)
            issue = _evidence_issue(point, metric)
            if issue is not None:
                reasons.append(issue)
    return ComparisonEntry(record.case_id, record.candidate_id, record.scenario_id, point.model, point.powertrain,
                           record.model_version, record.csv_schema, record.end_time_s, record.status, record.execution_status,
                           record.csv, record.manifest, point.feasibility, tuple(evidence), Disposition.EXCLUDED, tuple(reasons))


def _incompatible_fields(entries: tuple[ComparisonEntry, ...]) -> tuple[str, ...]:
    fields = ("model", "powertrain", "model_version", "csv_schema", "scenario_id", "actual_endpoint_s")
    differing = [field for field in fields if len({getattr(entry, field) for entry in entries}) > 1]
    semantics = {tuple((metric.name, metric.column, metric.unit, metric.method, metric.frame)
                       for metric in entry.objective_evidence) for entry in entries}
    if len(semantics) > 1:
        differing.append("objective_semantics")
    return tuple(differing)


def _dominates(left: ComparisonEntry, right: ComparisonEntry, objectives: tuple[Objective, ...]) -> bool:
    strict = False
    for objective, a, b in zip(objectives, left.objective_evidence, right.objective_evidence, strict=True):
        assert a.value is not None and b.value is not None
        match objective.direction:
            case Direction.MINIMIZE:
                if a.value > b.value:
                    return False
                strict |= a.value < b.value
            case Direction.MAXIMIZE:
                if a.value < b.value:
                    return False
                strict |= a.value > b.value
            case unreachable:
                assert_never(unreachable)
    return strict


def compare_points(scope: ComparisonScope, objectives: tuple[Objective, ...], points: tuple[ComparisonPoint, ...]) -> ScenarioComparison:
    """Internal composition over verified typed records, not an archive deserialization entry point."""
    scope = replace(scope, candidate_ids=tuple(sorted(scope.candidate_ids)), varied_parameters=tuple(sorted(scope.varied_parameters)))
    entries = tuple(_entry(scope, objectives, point) for point in sorted(points, key=lambda point: point.record.case_id))
    eligible = tuple(entry for entry in entries if not entry.reasons)
    fields = _incompatible_fields(eligible)
    if not objectives:
        status, reason = ComparisonStatus.NO_OBJECTIVES, "no objectives declared; no ranking inferred"
    elif not entries:
        status, reason = ComparisonStatus.EMPTY, "no candidate cases in this declared group/scenario"
    elif not eligible:
        status = ComparisonStatus.NO_COMPARABLE if any(entry.feasibility.feasible for entry in entries) else ComparisonStatus.NO_FEASIBLE
        reason = "no complete finite feasible comparable candidates; see every candidate's exclusion reasons"
    elif fields:
        status, reason = ComparisonStatus.INCOMPATIBLE, "whole group rejected; incompatible fields: " + ", ".join(fields)
        entries = tuple(replace(entry, reasons=(ExclusionReason("incompatible_group", reason),)) if not entry.reasons else entry
                        for entry in entries)
    else:
        status, reason = ComparisonStatus.COMPARED, "strict finite Pareto dominance; exact ties retained; only this group/scenario"
        compared: list[ComparisonEntry] = []
        for entry in entries:
            if entry.reasons:
                compared.append(entry)
                continue
            dominators = tuple(other.case_id for other in eligible if _dominates(other, entry, objectives))
            compared.append(replace(entry, disposition=Disposition.DOMINATED if dominators else Disposition.FRONTIER,
                                    dominated_by=dominators))
        entries = tuple(compared)
    frontier = tuple(entry.case_id for entry in entries if entry.disposition == Disposition.FRONTIER)
    return ScenarioComparison(scope, status, reason, fields, frontier, entries)


def compare_study(root: Path) -> Comparison:
    """Read current local evidence once; feasibility and objectives share each inspected CaseRecord."""
    root = root.resolve()
    definition = load_definition(local_path(root, "definition.json"))
    index = inspect_study(root)
    if definition.study_identity != index.study_identity:
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition changed while inspecting records")
    points = tuple(ComparisonPoint(index.model, index.powertrain, case, evaluate_case(case, definition.targets).feasibility)
                   for case in index.cases)
    comparisons = tuple(compare_points(ComparisonScope(group.id, scenario_id, group.candidate_ids, group.varied_parameters),
                                      definition.objectives, tuple(point for point in points if point.record.scenario_id == scenario_id
                                                                  and point.record.candidate_id in group.candidate_ids))
                        for group in sorted(definition.comparison_groups, key=lambda group: group.id)
                        for scenario_id in sorted(group.scenario_ids))
    if artifact(root, "definition.json", MAX_INPUT_BYTES) != index.definition:
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition bytes changed during comparison")
    if not definition.comparison_groups:
        status = "no_groups"
    elif not definition.objectives:
        status = "no_objectives"
    else:
        status = "compared" if comparisons and all(result.status == ComparisonStatus.COMPARED for result in comparisons) else "not_compared"
    return Comparison("longitudinal-design-comparison-1", index.study_identity, index.definition, index.plan, index.execution,
                      hashlib.sha256(encoded_index(index)).hexdigest(), definition.objectives, index.complete, index.execution_status,
                      status, comparisons, index.numerical_reproduction, index.scientific_validation)
