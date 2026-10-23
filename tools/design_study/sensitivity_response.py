from dataclasses import dataclass
import math

from .metrics import METRIC_SPECS
from .record_types import CaseRecord, MetricState, RecordStatus
from .sensitivity_types import LocalResponse, MetricIdentity, SensitivitySample
from .schema import StudyDefinition
from .targets import evaluate_case


@dataclass(frozen=True, slots=True)
class SampleRequest:
    family_id: str
    level: str
    parameter_value: float
    parameter_unit: str
    metric: str
    record: CaseRecord


def make_sample(study: StudyDefinition, request: SampleRequest) -> SensitivitySample:
    record = request.record
    evidence = next((metric for metric in record.metrics if metric.name == request.metric), None)
    spec = next(spec for spec in METRIC_SPECS if spec.name == request.metric)
    complete = (record.status == RecordStatus.COMPLETE and record.execution_status == "completed" and
                record.hash_matches and record.semantic_matches)
    valid = (complete and evidence is not None and evidence.state == MetricState.AVAILABLE and
             evidence.value is not None and math.isfinite(evidence.value) and
             (evidence.unit, evidence.method) == (spec.unit, spec.reduction.value) and
             evidence.case_id == record.case_id and record.csv is not None and evidence.csv_sha256 == record.csv.sha256 and
             evidence.end_time_s == record.end_time_s and record.end_time_s is not None and math.isfinite(record.end_time_s) and
             evidence.row is not None and 0 <= evidence.row < record.row_count and math.isfinite(request.parameter_value))
    identity = (MetricIdentity(study.model, study.powertrain, record.model_version, record.csv_schema, record.scenario_id,
                              record.end_time_s, evidence.name, evidence.column, evidence.unit, evidence.method, evidence.frame)
                if evidence is not None else None)
    return SensitivitySample(request.family_id, request.level, record.candidate_id, record.case_id,
                             request.parameter_value, request.parameter_unit, evidence, identity, record.csv, record.manifest,
                             record.status, record.execution_status, evaluate_case(record, study.targets).feasibility,
                             valid, "" if valid else "complete finite native metric and input evidence required")


def local_response(baseline: SensitivitySample, point: SensitivitySample) -> LocalResponse:
    output_unit = point.evidence.unit if point.evidence is not None else "unknown"
    delta_input = point.parameter_value - baseline.parameter_value
    delta_output, quotient = None, None
    reason = ""
    if not math.isfinite(delta_input):
        delta_input, reason = None, "nonfinite_input_difference"
    elif delta_input == 0:
        reason = "zero_perturbation"
    elif not baseline.valid or not point.valid or baseline.evidence is None or point.evidence is None:
        reason = "record_or_metric_unavailable"
    elif baseline.identity != point.identity or baseline.parameter_unit != point.parameter_unit:
        reason = "incompatible_metric_or_endpoint"
    else:
        assert baseline.evidence.value is not None and point.evidence.value is not None
        delta_output = point.evidence.value - baseline.evidence.value
        if not math.isfinite(delta_output):
            delta_output, reason = None, "nonfinite_output_difference"
        else:
            quotient = delta_output / delta_input
            if not math.isfinite(quotient):
                quotient, reason = None, "nonfinite_quotient"
    return LocalResponse(point.family_id, point.level, baseline, point, point.parameter_unit, output_unit,
                         f"({output_unit})/({point.parameter_unit})", delta_input, delta_output, quotient,
                         "unavailable" if reason else "available", reason)
