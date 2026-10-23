import hashlib
from pathlib import Path
from typing import assert_never

from .definition import load_definition
from .errors import ErrorCode, StudyError
from .integrity import inspect_study
from .json_input import MAX_INPUT_BYTES
from .metrics import METRIC_SPECS
from .record_io import artifact, encoded_index, local_path
from .record_types import CaseRecord, MetricState, RecordStatus
from .schema import Operator, Target
from .target_types import (CandidateEvaluation, CaseEvaluation, Evaluation, Feasibility,
                           FeasibilityStatus, TargetResult, TargetStatus)


def _target(case: CaseRecord, target: Target) -> TargetResult:
    spec = next((spec for spec in METRIC_SPECS if spec.name == target.metric), None)
    evidence = next((metric for metric in case.metrics if metric.name == target.metric), None)
    if spec is None or evidence is None:
        raise StudyError(ErrorCode.MISSING, target.id, "registered metric evidence required")
    if target.unit != spec.unit or evidence.unit != spec.unit or evidence.method != spec.reduction.value:
        raise StudyError(ErrorCode.INPUT, target.id, "target/evidence unit or fixed reduction mismatch")
    status, code, reason = TargetStatus.UNKNOWN, "record_not_complete", case.reason or "record is not complete and valid"
    if case.status == RecordStatus.COMPLETE and case.execution_status == "completed":
        match evidence.state:
            case MetricState.AVAILABLE:
                if evidence.value is not None:
                    match target.operator:
                        case Operator.AT_LEAST:
                            passed = evidence.value >= target.threshold
                        case Operator.AT_MOST:
                            passed = evidence.value <= target.threshold
                        case unreachable:
                            assert_never(unreachable)
                    status = TargetStatus.PASS if passed else TargetStatus.FAIL
                    code = "threshold_satisfied" if passed else "threshold_violated"
                    reason = "registered metric satisfies the explicit target" if passed else "registered metric violates the explicit target"
                else:
                    code, reason = "metric_unavailable", "available metric has no numeric value"
            case MetricState.INAPPLICABLE:
                status, code, reason = TargetStatus.INAPPLICABLE, "capability_inapplicable", evidence.reason
            case MetricState.PARTIAL | MetricState.UNKNOWN:
                code, reason = "metric_unavailable", evidence.reason or "complete metric unavailable"
            case unreachable:
                assert_never(unreachable)
    return TargetResult(target, spec.reduction.value, status, evidence, code, reason)


def evaluate_case(case: CaseRecord, targets: tuple[Target, ...]) -> CaseEvaluation:
    results = tuple(_target(case, target) for target in targets if case.scenario_id in target.scenario_ids)
    required = tuple(result for result in results if result.target.required)
    complete = case.status == RecordStatus.COMPLETE and case.execution_status == "completed"
    feasible = bool(required) and complete and all(result.status == TargetStatus.PASS for result in required)
    if not required:
        feasibility = Feasibility(FeasibilityStatus.NOT_ASSESSED, False, 0,
                                  "no_required_targets", "no required target declarations for this candidate/scenario")
    elif feasible:
        feasibility = Feasibility(FeasibilityStatus.FEASIBLE, True, len(required),
                                  "all_required_passed", "complete valid record and every explicit required target passes")
    else:
        feasibility = Feasibility(FeasibilityStatus.INFEASIBLE, False, len(required),
                                  "required_nonpass", "record is incomplete/invalid or a required target is not pass")
    return CaseEvaluation(case.case_id, case.candidate_id, case.scenario_id, case.status, case.execution_status,
                          case.csv, case.manifest, results, feasibility)


def summarize_candidate(candidate_id: str, cases: tuple[CaseEvaluation, ...]) -> CandidateEvaluation:
    required_count = sum(case.feasibility.required_count for case in cases)
    if not required_count:
        feasibility = Feasibility(FeasibilityStatus.NOT_ASSESSED, False, 0,
                                  "no_required_targets", "no required targets anywhere in the evaluated scenario set")
    elif cases and all(case.feasibility.feasible for case in cases):
        feasibility = Feasibility(FeasibilityStatus.FEASIBLE, True, required_count,
                                  "all_scenarios_feasible", "every scenario in the explicit set is assessed and feasible")
    else:
        failure = any(case.feasibility.status == FeasibilityStatus.INFEASIBLE for case in cases)
        feasibility = Feasibility(FeasibilityStatus.INFEASIBLE if failure else FeasibilityStatus.NOT_ASSESSED,
                                  False, required_count, "scenario_nonpass" if failure else "scenario_not_assessed",
                                  "full-scenario feasibility blocked by an assessed failure" if failure else
                                  "full-scenario feasibility not assessed: a scenario has no required targets")
    return CandidateEvaluation(candidate_id, tuple(case.scenario_id for case in cases),
                               tuple(case.case_id for case in cases), feasibility)


def evaluate_study(root: Path) -> Evaluation:
    """Evaluate only the current frozen definition and freshly inspected local records; never cached indexes."""
    root = root.resolve()
    definition = load_definition(local_path(root, "definition.json"))
    index = inspect_study(root)
    if definition.study_identity != index.study_identity:
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition changed while inspecting records")
    cases = tuple(evaluate_case(case, definition.targets) for case in index.cases)
    candidates = tuple(summarize_candidate(candidate.id, tuple(case for case in cases if case.candidate_id == candidate.id))
                       for candidate in definition.candidates)
    if artifact(root, "definition.json", MAX_INPUT_BYTES) != index.definition:
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition bytes changed during evaluation")
    required_count = sum(target.required for target in definition.targets)
    declaration_status = "required_targets" if required_count else "optional_only" if definition.targets else "no_targets"
    return Evaluation("longitudinal-design-evaluation-1", index.study_identity, index.definition, index.execution,
                      hashlib.sha256(encoded_index(index)).hexdigest(), index.complete, index.execution_status,
                      len(definition.targets), required_count, declaration_status, cases, candidates,
                      index.numerical_reproduction, index.scientific_validation)
