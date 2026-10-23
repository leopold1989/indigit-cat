from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from typing import Final, assert_never

from .comparison import compare_points
from .comparison_types import Comparison, ComparisonPoint, ComparisonScope, ComparisonStatus
from .definition import load_definition
from .errors import ErrorCode, StudyError
from .integrity import inspect_study
from .json_input import MAX_INPUT_BYTES, text
from .planning import make_plan
from .record_io import MAX_METADATA_BYTES, artifact, document, encoded_index, local_path
from .record_types import RecordStatus, StudyIndex
from .report_data import ReportProvenance, ReportSnapshot, ReportStatuses
from .schema import StudyDefinition
from .sensitivity import analyze_sensitivity
from .target_types import Evaluation
from .targets import evaluate_case, summarize_candidate

MAX_SNAPSHOT_BYTES: Final = MAX_METADATA_BYTES


def _evaluation(definition: StudyDefinition, index: StudyIndex, index_hash: str) -> Evaluation:
    cases = tuple(evaluate_case(case, definition.targets) for case in index.cases)
    candidates = tuple(summarize_candidate(candidate.id, tuple(case for case in cases if case.candidate_id == candidate.id))
                       for candidate in definition.candidates)
    required = sum(target.required for target in definition.targets)
    declaration_status = "required_targets" if required else "optional_only" if definition.targets else "no_targets"
    return Evaluation("longitudinal-design-evaluation-1", index.study_identity, index.definition, index.execution,
                      index_hash, index.complete, index.execution_status, len(definition.targets), required,
                      declaration_status, cases, candidates, index.numerical_reproduction, index.scientific_validation)


def _comparison(definition: StudyDefinition, index: StudyIndex, evaluation: Evaluation) -> Comparison:
    feasibility = {case.case_id: case.feasibility for case in evaluation.cases}
    points = tuple(ComparisonPoint(index.model, index.powertrain, case, feasibility[case.case_id]) for case in index.cases)
    comparisons = tuple(compare_points(ComparisonScope(group.id, scenario, group.candidate_ids, group.varied_parameters),
                                      definition.objectives, tuple(point for point in points if point.record.scenario_id == scenario
                                                                  and point.record.candidate_id in group.candidate_ids))
                        for group in sorted(definition.comparison_groups, key=lambda group: group.id)
                        for scenario in sorted(group.scenario_ids))
    if not definition.comparison_groups:
        status = "no_groups"
    elif not definition.objectives:
        status = "no_objectives"
    else:
        status = "compared" if comparisons and all(item.status == ComparisonStatus.COMPARED for item in comparisons) else "not_compared"
    return Comparison("longitudinal-design-comparison-1", index.study_identity, index.definition, index.plan, index.execution,
                      evaluation.index_sha256, definition.objectives, index.complete, index.execution_status, status,
                      comparisons, index.numerical_reproduction, index.scientific_validation)


def _provenance(root: Path, index: StudyIndex) -> ReportProvenance:
    execution = document(root, index.execution.path)
    build = document(root, index.build_receipt.path)
    if build.get("schema") != "vehicle-cli-build-receipt-1":
        raise StudyError(ErrorCode.SCHEMA, index.build_receipt.path, "unsupported archived build receipt schema")
    for binding in (index.execution, index.build_receipt):
        if artifact(root, binding.path, MAX_METADATA_BYTES) != binding:
            raise StudyError(ErrorCode.INPUT, binding.path, "source metadata changed during report composition")
    return ReportProvenance(text(build.get("source_root"), "build.source_root", 4096),
                            text(build.get("build_directory"), "build.build_directory", 4096),
                            text(execution.get("source_commit"), "execution.source_commit"),
                            text(execution.get("source_tree"), "execution.source_tree"),
                            text(execution.get("source_association"), "execution.source_association", 4096),
                            text(execution.get("solver"), "execution.solver", 4096),
                            text(execution.get("solver_sha256"), "execution.solver_sha256"),
                            text(build.get("provenance"), "build.provenance", 4096))


def compose_report_snapshot(root: Path) -> ReportSnapshot:
    """Compose current verified local evidence only; no renderer, publication, cached sections or external path activation."""
    root = root.resolve()
    definition = load_definition(local_path(root, "definition.json"))
    index = inspect_study(root)
    if index.schema != "longitudinal-design-index-1":
        raise StudyError(ErrorCode.SCHEMA, "index.schema", "unsupported inspected record schema")
    if definition.study_identity != index.study_identity:
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition changed while inspecting report sources")
    for case in index.cases:
        match case.status:
            case RecordStatus.INVALID:
                raise StudyError(ErrorCode.INPUT, case.csv.path if case.csv is not None else case.case_id,
                                 "invalid native report source: " + case.reason)
            case RecordStatus.COMPLETE | RecordStatus.PARTIAL | RecordStatus.MISSING:
                pass
            case unreachable:
                assert_never(unreachable)
    index_hash = hashlib.sha256(encoded_index(index)).hexdigest()
    evaluation = _evaluation(definition, index, index_hash)
    comparison = _comparison(definition, index, evaluation)
    sensitivities = tuple(analyze_sensitivity(definition, index, declaration)
                          for declaration in sorted(definition.sensitivities, key=lambda declaration: declaration.id))
    sensitivity_status = ("no_declarations" if not sensitivities else "analyzed" if
                          all(item.state == "analyzed" for item in sensitivities) else "undetermined")
    snapshot = ReportSnapshot("longitudinal-design-report-snapshot-1", definition, make_plan(definition), index, index_hash,
                              evaluation, comparison, sensitivities, sensitivity_status, _provenance(root, index),
                              ReportStatuses(index.execution_status, "complete" if index.complete else "incomplete",
                                             index.numerical_reproduction, index.scientific_validation))
    if len(json.dumps(asdict(snapshot), ensure_ascii=True, sort_keys=True, allow_nan=False).encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise StudyError(ErrorCode.BUDGET, "report_snapshot", "composed snapshot exceeds 16 MiB metadata bound")
    if artifact(root, "definition.json", MAX_INPUT_BYTES) != index.definition:
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition bytes changed during report composition")
    if inspect_study(root) != index:
        raise StudyError(ErrorCode.INPUT, str(root), "record sources changed during report composition")
    return snapshot
