from typing import Final

from .errors import ErrorCode, StudyError
from .json_input import JsonValue, array, boolean, enum_value, fields, identifier, number, text
from .parameters import OPTION_NAMES, ParameterContext, parse_parameters
from .schema import ComparisonGroup, Direction, Identifier, Limits, Objective, Operator, Target, Variant

METRICS: Final = (
    ("final_time_s", "s"), ("final_position_m", "m"), ("final_speed_mps", "m/s"),
    ("peak_speed_mps", "m/s"), ("peak_acceleration_mps2", "m/s^2"),
)
LIMIT_BOUNDS: Final = (
    ("max_cases", 400), ("max_invocations", 400), ("case_timeout_s", 120),
    ("total_timeout_s", 1800), ("max_csv_bytes", 67108864), ("max_disk_bytes", 2147483648),
)


def variants(raw: JsonValue, context: ParameterContext) -> tuple[Variant, ...]:
    items = array(raw, context.path)
    if not items:
        raise StudyError(ErrorCode.MISSING, context.path, "at least one entry required")
    result: list[Variant] = []
    seen: set[Identifier] = set()
    for index, value in enumerate(items):
        path = f"{context.path}[{index}]"
        record = fields(value, ("id", "label", "overrides"), path)
        name = identifier(record["id"], path + ".id")
        if name in seen:
            raise StudyError(ErrorCode.INPUT, path + ".id", "duplicate ID")
        seen.add(name)
        result.append(Variant(name, text(record["label"], path + ".label"),
                              parse_parameters(record["overrides"], ParameterContext(path + ".overrides", context.model))))
    return tuple(result)


def references(raw: JsonValue, allowed: tuple[Identifier, ...], path: str) -> tuple[Identifier, ...]:
    result = tuple(identifier(value, path) for value in array(raw, path))
    if not result or len(set(result)) != len(result) or any(value not in allowed for value in result):
        raise StudyError(ErrorCode.INPUT, path, "nonempty unique IDs from the referenced collection required")
    return result


def groups(raw: JsonValue, candidates: tuple[Variant, ...], scenarios: tuple[Variant, ...]) -> tuple[ComparisonGroup, ...]:
    result: list[ComparisonGroup] = []
    for index, value in enumerate(array(raw, "$.comparison_groups")):
        path = f"$.comparison_groups[{index}]"
        record = fields(value, ("id", "candidate_ids", "scenario_ids", "varied_parameters"), path)
        name = identifier(record["id"], path + ".id")
        if any(group.id == name for group in result):
            raise StudyError(ErrorCode.INPUT, path + ".id", "duplicate ID")
        varied = tuple(text(item, path + ".varied_parameters", 64)
                       for item in array(record["varied_parameters"], path + ".varied_parameters"))
        if len(set(varied)) != len(varied) or any(item not in OPTION_NAMES for item in varied):
            raise StudyError(ErrorCode.INPUT, path + ".varied_parameters", "unique supported parameter names required")
        result.append(ComparisonGroup(
            name, references(record["candidate_ids"], tuple(item.id for item in candidates), path + ".candidate_ids"),
            references(record["scenario_ids"], tuple(item.id for item in scenarios), path + ".scenario_ids"), varied,
        ))
    return tuple(result)


def metric(raw: JsonValue, path: str) -> str:
    name = text(raw, path, 64)
    if name not in dict(METRICS):
        raise StudyError(ErrorCode.INPUT, path, "unsupported metric")
    return name


def targets(raw: JsonValue, scenarios: tuple[Variant, ...]) -> tuple[Target, ...]:
    result: list[Target] = []
    for index, value in enumerate(array(raw, "$.targets", 64)):
        path = f"$.targets[{index}]"
        record = fields(value, ("id", "metric", "unit", "operator", "threshold", "required", "scenario_ids"), path)
        name = identifier(record["id"], path + ".id")
        if any(target.id == name for target in result):
            raise StudyError(ErrorCode.INPUT, path + ".id", "duplicate ID")
        metric_name = metric(record["metric"], path + ".metric")
        unit = text(record["unit"], path + ".unit", 32)
        if unit != dict(METRICS)[metric_name]:
            raise StudyError(ErrorCode.INPUT, path + ".unit", "metric unit mismatch")
        result.append(Target(
            name, metric_name, unit, enum_value(record["operator"], Operator, path + ".operator"),
            number(record["threshold"], path + ".threshold"), boolean(record["required"], path + ".required"),
            references(record["scenario_ids"], tuple(item.id for item in scenarios), path + ".scenario_ids"),
        ))
    return tuple(result)


def objectives(raw: JsonValue) -> tuple[Objective, ...]:
    result: list[Objective] = []
    for index, value in enumerate(array(raw, "$.objectives", len(METRICS))):
        path = f"$.objectives[{index}]"
        record = fields(value, ("metric", "direction"), path)
        name = metric(record["metric"], path + ".metric")
        if any(item.metric == name for item in result):
            raise StudyError(ErrorCode.INPUT, path + ".metric", "duplicate objective metric")
        result.append(Objective(name, enum_value(record["direction"], Direction, path + ".direction")))
    return tuple(result)


def limits(raw: JsonValue) -> Limits:
    record = fields(raw, tuple(name for name, _ in LIMIT_BOUNDS), "$.limits")
    values: dict[str, float] = {}
    for name, maximum in LIMIT_BOUNDS:
        path = "$.limits." + name
        value = number(record[name], path)
        if not 0 < value <= maximum:
            raise StudyError(ErrorCode.BUDGET, path, f"positive value at most {maximum} required")
        if name not in ("case_timeout_s", "total_timeout_s") and not value.is_integer():
            raise StudyError(ErrorCode.INPUT, path, "integer required")
        values[name] = value
    return Limits(int(values["max_cases"]), int(values["max_invocations"]), values["case_timeout_s"],
                  values["total_timeout_s"], int(values["max_csv_bytes"]), int(values["max_disk_bytes"]))
