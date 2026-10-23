import math
from typing import Final, assert_never

from .errors import ErrorCode, StudyError
from .json_input import canonical, identity
from .schema import Model, ModelContract, Parameter, StudyCase, StudyDefinition, StudyPlan
from .sensitivity_definition import validate_families

NATIVE_ROW_LIMIT: Final = 200000


def _contract(model: Model, grade: bool) -> ModelContract:
    match (model, grade):
        case (Model.LEGACY, False):
            return ModelContract("assumed-1d-v0.1", "longitudinal-demo-1")
        case (Model.LEGACY, True):
            return ModelContract("assumed-1d-grade-v0.1", "longitudinal-grade-demo-1")
        case (Model.EXTENDED, False):
            return ModelContract("assumed-fixed-split-slip-thermal-v0.8", "longitudinal-slip-thermal-8")
        case (Model.EXTENDED, True):
            return ModelContract("assumed-fixed-split-grade-slip-thermal-v0.5", "longitudinal-grade-slip-thermal-5")
        case unreachable:
            assert_never(unreachable)


def _values(parameters: tuple[Parameter, ...], path: str) -> tuple[tuple[str, float], ...]:
    result: list[tuple[str, float]] = []
    for parameter in parameters:
        if parameter.value is None:
            raise StudyError(ErrorCode.MISSING, f"{path}.{parameter.name}.value", "physical input is missing (null)")
        result.append((parameter.name, parameter.value))
    return tuple(result)


def _rows(duration: float, step: float, path: str) -> int:
    count = math.ceil(duration / step)
    if count >= NATIVE_ROW_LIMIT:
        raise StudyError(ErrorCode.BUDGET, path, "native replay row limit 200000 includes initialization")
    while count and (count - 1) * step >= duration:
        count -= 1
    while count * step < duration:
        count += 1
    if count >= NATIVE_ROW_LIMIT:
        raise StudyError(ErrorCode.BUDGET, path, "native replay row limit 200000 includes initialization")
    return count + 1


def make_plan(study: StudyDefinition) -> StudyPlan:
    """Expand candidate × scenario, reserve run/replay calls, and enforce native row admission."""
    count = len(study.candidates) * len(study.scenarios)
    if count > study.limits.max_cases:
        raise StudyError(ErrorCode.BUDGET, "$.limits.max_cases", "expanded case count exceeds limit")
    if count * 2 > study.limits.max_invocations:
        raise StudyError(ErrorCode.BUDGET, "$.limits.max_invocations", "each case reserves a native run and replay")
    baseline = dict(_values(study.baseline, "$.baseline"))
    candidate_options = {
        candidate.id: baseline | dict(_values(candidate.overrides, f"$.candidates[{index}].overrides"))
        for index, candidate in enumerate(study.candidates)
    }
    for index, group in enumerate(study.comparison_groups):
        reference = candidate_options[group.candidate_ids[0]]
        for name in group.candidate_ids[1:]:
            changed = {key for key in baseline if reference[key] != candidate_options[name][key]}
            if changed.difference(group.varied_parameters):
                raise StudyError(ErrorCode.INPUT, f"$.comparison_groups[{index}].varied_parameters", "undeclared candidate difference")
    cases: list[StudyCase] = []
    for candidate in study.candidates:
        for index, scenario in enumerate(study.scenarios):
            path = f"$.cases.{candidate.id}.{scenario.id}"
            collision = {item.name for item in candidate.overrides} & {item.name for item in scenario.overrides}
            if collision:
                raise StudyError(ErrorCode.INPUT, path + ".overrides." + min(collision), "candidate and scenario both override this field")
            options = candidate_options[candidate.id] | dict(_values(scenario.overrides, f"$.scenarios[{index}].overrides"))
            contract = _contract(study.model, options["road-grade"] != 0)
            case_identity = identity(canonical({
                "schema": study.schema, "model": study.model, "powertrain": study.powertrain,
                "model_version": contract.model_version, "csv_schema": contract.csv_schema,
                "candidate_id": candidate.id, "scenario_id": scenario.id, "options": dict(options),
            }))
            cases.append(StudyCase(case_identity, candidate.id, scenario.id, tuple(sorted(options.items())),
                                   contract, _rows(options["duration"], options["step-s"], path + ".expected_rows")))
    validate_families(study, tuple(cases))
    return StudyPlan(study.study_identity, study.study_id, study.model, study.powertrain,
                     tuple(cases), sum(case.expected_rows for case in cases), count * 2, study.limits)
