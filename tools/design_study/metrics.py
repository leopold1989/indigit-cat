from dataclasses import dataclass
from enum import StrEnum
from typing import Final, assert_never

from .record_types import Artifact, Metric, MetricState, NativeRecording
from .schema import StudyCase, StudyPlan


class Reduction(StrEnum):
    LAST = "last_sample"
    MAX = "sample_maximum"


@dataclass(frozen=True, slots=True)
class MetricSpec:
    name: str
    unit: str
    legacy: str | None
    extended: str | None
    reduction: Reduction = Reduction.LAST
    engine_only: bool = False


METRIC_SPECS: Final = (
    MetricSpec("final_time_s", "s", "time_s", "time_s"),
    MetricSpec("final_position_m", "m", "position_x_m", "position_x_m"),
    MetricSpec("final_speed_mps", "m/s", "speed_x_m_s", "speed_x_m_s"),
    MetricSpec("peak_speed_mps", "m/s", "speed_x_m_s", "speed_x_m_s", Reduction.MAX),
    MetricSpec("peak_acceleration_mps2", "m/s^2", "acceleration_x_m_s2", "acceleration_x_m_s2", Reduction.MAX),
    MetricSpec("final_legacy_work_j", "J", "work_J", None),
    MetricSpec("final_delivered_wheel_work_j", "J", None, "source_work_J"),
    MetricSpec("peak_legacy_mechanical_power_w", "W", "mechanical_W", None, Reduction.MAX),
    MetricSpec("peak_delivered_wheel_power_w", "W", None, "wheel_source_W", Reduction.MAX),
    MetricSpec("final_engine_temperature_k", "K", None, "engine_K", engine_only=True),
)
METRIC_UNITS: Final = tuple((spec.name, spec.unit) for spec in METRIC_SPECS)


def summarize(plan: StudyPlan, case: StudyCase, recording: NativeRecording | None, complete: bool,
              observed_csv: Artifact | None) -> tuple[Metric, ...]:
    results: list[Metric] = []
    grade = dict(case.options)["road-grade"] != 0
    for spec in METRIC_SPECS:
        column = spec.extended if plan.model == "extended" else spec.legacy
        if grade and column is not None:
            column = {"position_x_m": "road_distance_m", "speed_x_m_s": "speed_t_m_s",
                      "acceleration_x_m_s2": "acceleration_t_m_s2"}.get(column, column)
        applicable = column is not None and not (spec.engine_only and plan.powertrain == "electric")
        state, reason = MetricState.UNKNOWN, "record unavailable or invalid"
        value, row_index = None, None
        end_time = recording.rows[-1][0] if recording is not None else None
        csv_hash = observed_csv.sha256 if observed_csv is not None else None
        if not applicable:
            state, reason = MetricState.INAPPLICABLE, "native model/powertrain does not provide this column capability"
        elif recording is not None:
            assert column is not None
            position = recording.columns.index(column)
            match spec.reduction:
                case Reduction.LAST:
                    row_index = len(recording.rows) - 1
                case Reduction.MAX:
                    candidates = [(index, value) for index, row in enumerate(recording.rows) if (value := row[position]) is not None]
                    row_index = max(candidates, key=lambda pair: pair[1])[0]
                case unreachable:
                    assert_never(unreachable)
            value = recording.rows[row_index][position]
            end_time = recording.rows[-1][0]
            csv_hash = recording.csv.sha256
            state = MetricState.AVAILABLE if complete else MetricState.PARTIAL
            reason = "" if complete else "accepted prefix or failed execution; not a complete result"
        frame = ("road_tangent" if grade else "world_X") if spec.unit in {"m", "m/s", "m/s^2"} else "scalar"
        results.append(Metric(spec.name, case.case_id, value, state, column, spec.unit, spec.reduction.value,
                              row_index, end_time, csv_hash, frame, reason))
    return tuple(results)
