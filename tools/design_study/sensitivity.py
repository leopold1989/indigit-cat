import hashlib
from pathlib import Path

from .comparison import compare_points
from .comparison_types import ComparisonPoint, ComparisonScope, ComparisonStatus
from .definition import load_definition
from .errors import ErrorCode, StudyError
from .integrity import inspect_study
from .json_input import MAX_INPUT_BYTES
from .planning import make_plan
from .record_io import artifact, encoded_index, local_path
from .record_types import StudyIndex
from .schema import StudyDefinition
from .sensitivity_ranking import rank_families
from .sensitivity_response import SampleRequest, local_response, make_sample
from .sensitivity_schema import SensitivityDeclaration
from .sensitivity_types import (LevelFront, SensitivityAnalysis, SensitivityReport, SensitivityScenario,
                                SensitivitySelection)


def select_declaration(study: StudyDefinition, selection: SensitivitySelection) -> SensitivityDeclaration:
    matches = tuple(item for item in study.sensitivities
                    if (item.group_id, item.parameter, item.metric) == (selection.group_id, selection.parameter, selection.metric)
                    and (selection.declaration_id is None or item.id == selection.declaration_id))
    if len(matches) != 1:
        raise StudyError(ErrorCode.INPUT, "$arguments", "exactly one frozen sensitivity declaration required; use --declaration for ambiguity")
    return matches[0]


def analyze_sensitivity(study: StudyDefinition, index: StudyIndex, declaration: SensitivityDeclaration) -> SensitivityAnalysis:
    """Internal typed composition; archive callers must use sensitivity_study to validate current evidence."""
    plan = make_plan(study)
    cases = {(case.candidate_id, case.scenario_id): case for case in plan.cases}
    records = {(case.candidate_id, case.scenario_id): case for case in index.cases}
    group = next(group for group in study.comparison_groups if group.id == declaration.group_id)
    parameter_unit = next(parameter.unit for parameter in study.baseline if parameter.name == declaration.parameter)
    direction = next((objective.direction for objective in study.objectives if objective.metric == declaration.metric), None)
    scenarios: list[SensitivityScenario] = []
    for scenario in sorted(group.scenario_ids):
        samples = []
        for family in sorted(declaration.families, key=lambda family: family.id):
            for level, candidate in family.candidates:
                key = (candidate, scenario)
                if key not in records:
                    raise StudyError(ErrorCode.MISSING, candidate + "." + scenario, "declared sensitivity case record missing")
                value = dict(cases[key].options)[declaration.parameter]
                samples.append(make_sample(study, SampleRequest(family.id, level, value, parameter_unit, declaration.metric, records[key])))
        baselines = {sample.family_id: sample for sample in samples if sample.level == declaration.baseline_level}
        responses = tuple(local_response(baselines[sample.family_id], sample) for sample in samples if sample.level != declaration.baseline_level)
        fronts: list[LevelFront] = []
        for level in declaration.levels:
            selected = tuple(sample for sample in samples if sample.level == level)
            points = tuple(ComparisonPoint(index.model, index.powertrain, records[(sample.candidate_id, scenario)], sample.feasibility)
                           for sample in selected)
            comparison = compare_points(ComparisonScope(group.id, scenario, tuple(sample.candidate_id for sample in selected), group.varied_parameters),
                                        study.objectives, points)
            front = tuple(sorted(sample.family_id for sample in selected if sample.case_id in comparison.frontier))
            fronts.append(LevelFront(level, comparison, front))
        trustworthy = (all(sample.valid for sample in samples) and len({sample.identity for sample in samples}) == 1 and
                       all(front.comparison.status == ComparisonStatus.COMPARED for front in fronts))
        frontier_state = ("undetermined" if not trustworthy else "changed" if len({front.frontier_families for front in fronts}) > 1 else "unchanged")
        scenarios.append(SensitivityScenario(scenario, tuple(samples), responses, rank_families(tuple(samples), declaration.levels, direction),
                                             tuple(fronts), frontier_state))
    available = bool(scenarios) and all(response.state == "available" for scenario in scenarios for response in scenario.responses)
    state = "analyzed" if available and all(scenario.ranking.state != "undetermined" and scenario.frontier_state != "undetermined"
                                          for scenario in scenarios) else "undetermined"
    return SensitivityAnalysis(declaration, tuple(scenarios), state)


def sensitivity_study(root: Path, selection: SensitivitySelection) -> SensitivityReport:
    """Read a pre-run declaration and one fresh index; never infer families or execute extra cases."""
    root = root.resolve()
    definition = load_definition(local_path(root, "definition.json"))
    declaration = select_declaration(definition, selection)
    index = inspect_study(root)
    if definition.study_identity != index.study_identity:
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition changed while inspecting records")
    analysis = analyze_sensitivity(definition, index, declaration)
    if artifact(root, "definition.json", MAX_INPUT_BYTES) != index.definition:
        raise StudyError(ErrorCode.INPUT, "definition.json", "definition bytes changed during sensitivity analysis")
    return SensitivityReport("longitudinal-design-sensitivity-1", index.study_identity, index.definition, index.plan, index.execution,
                             hashlib.sha256(encoded_index(index)).hexdigest(), definition.objectives, analysis, index.complete, index.execution_status,
                             index.numerical_reproduction, index.scientific_validation)
