from .definition_parts import metric
from .errors import ErrorCode, StudyError
from .json_input import JsonValue, array, fields, identifier, text
from .parameters import OPTION_NAMES
from .schema import ComparisonGroup, StudyCase, StudyDefinition
from .sensitivity_schema import SensitivityDeclaration, SensitivityFamily


def _families(raw: JsonValue, levels: tuple[str, ...], path: str) -> tuple[SensitivityFamily, ...]:
    result: list[SensitivityFamily] = []
    for index, value in enumerate(array(raw, path)):
        family_path = f"{path}[{index}]"
        record = fields(value, ("id", "candidates"), family_path)
        name = identifier(record["id"], family_path + ".id")
        if any(family.id == name for family in result):
            raise StudyError(ErrorCode.INPUT, family_path + ".id", "duplicate family ID")
        candidates = fields(record["candidates"], levels, family_path + ".candidates")
        mapping = tuple((level, identifier(candidates[level], family_path + ".candidates." + level)) for level in levels)
        result.append(SensitivityFamily(name, mapping))
    if not result:
        raise StudyError(ErrorCode.MISSING, path, "at least one matched design family required")
    return tuple(result)


def declarations(raw: JsonValue, groups: tuple[ComparisonGroup, ...]) -> tuple[SensitivityDeclaration, ...]:
    result: list[SensitivityDeclaration] = []
    for index, value in enumerate(array(raw, "$.sensitivities")):
        path = f"$.sensitivities[{index}]"
        record = fields(value, ("id", "group_id", "parameter", "metric", "baseline_level", "levels", "families"), path)
        name = identifier(record["id"], path + ".id")
        if any(declaration.id == name for declaration in result):
            raise StudyError(ErrorCode.INPUT, path + ".id", "duplicate sensitivity ID")
        group_id = identifier(record["group_id"], path + ".group_id")
        group = next((group for group in groups if group.id == group_id), None)
        if group is None:
            raise StudyError(ErrorCode.INPUT, path + ".group_id", "declared comparison group required")
        parameter = text(record["parameter"], path + ".parameter", 64)
        if parameter not in OPTION_NAMES or parameter not in group.varied_parameters:
            raise StudyError(ErrorCode.INPUT, path + ".parameter", "supported parameter declared in the group varied_parameters required")
        levels = tuple(identifier(item, path + ".levels") for item in array(record["levels"], path + ".levels"))
        baseline = identifier(record["baseline_level"], path + ".baseline_level")
        if len(levels) < 2 or len(set(levels)) != len(levels) or baseline not in levels:
            raise StudyError(ErrorCode.INPUT, path + ".levels", "unique baseline and at least one perturbation level required")
        families = _families(record["families"], levels, path + ".families")
        mapped = tuple(candidate for family in families for _, candidate in family.candidates)
        if len(set(mapped)) != len(mapped) or set(mapped) != set(group.candidate_ids):
            raise StudyError(ErrorCode.INPUT, path + ".families", "complete group candidate mapping exactly once required")
        result.append(SensitivityDeclaration(name, group_id, parameter, metric(record["metric"], path + ".metric"), baseline, levels, families))
    return tuple(result)


def validate_families(study: StudyDefinition, cases: tuple[StudyCase, ...]) -> None:
    indexed = {(case.candidate_id, case.scenario_id): case for case in cases}
    for index, declaration in enumerate(study.sensitivities):
        group = next(group for group in study.comparison_groups if group.id == declaration.group_id)
        for family in declaration.families:
            mapping = dict(family.candidates)
            for scenario in group.scenario_ids:
                reference = dict(indexed[(mapping[declaration.baseline_level], scenario)].options)
                for level, candidate in family.candidates:
                    options = dict(indexed[(candidate, scenario)].options)
                    changed = {name for name in reference if options[name] != reference[name]}
                    if changed.difference((declaration.parameter,)):
                        raise StudyError(ErrorCode.INPUT, f"$.sensitivities[{index}].families.{family.id}.{level}",
                                         "one-factor invariance violated after scenario expansion")
