from dataclasses import dataclass
from typing import Final, assert_never

from .errors import ErrorCode, StudyError
from .json_input import JsonValue, array, enum_value, fields, number, object_at, text
from .schema import Model, Parameter, Source


@dataclass(frozen=True, slots=True)
class Option:
    name: str
    unit: str
    legacy_min: float | None
    legacy_max: float | None
    positive: bool
    extended_min: float
    extended_max: float


OPTIONS: Final = (
    Option("mass-kg", "kg", 0, None, True, 100, 20000),
    Option("wheel-radius-m", "m", 0, None, True, 0.1, 1),
    Option("drag-area-m2", "m^2", 0, None, False, 0, 20),
    Option("rolling-coefficient", "1", 0, None, False, 0, 0.2),
    Option("friction-coefficient", "1", 0, None, True, 0.01, 2),
    Option("air-density-kg-m3", "kg/m^3", 0, None, True, 0.05, 5),
    Option("initial-speed", "m/s", 0, None, False, 0, 100),
    Option("duration", "s", 0, 3600, True, float.fromhex("0x1p-1022"), 3600),
    Option("step-s", "s", 0.0001, 0.01, False, 0.0001, 0.01),
    Option("throttle", "1", 0, 1, False, 0, 1),
    Option("brake", "1", 0, 1, False, 0, 1),
    Option("wind", "m/s", None, None, False, -100, 100),
    Option("road-grade", "1", -0.3, 0.3, False, -0.3, 0.3),
)
OPTION_NAMES: Final = tuple(option.name for option in OPTIONS)
PARAMETER_FIELDS: Final = ("value", "unit", "source", "reference", "range", "calibration_status")


@dataclass(frozen=True, slots=True)
class ParameterContext:
    path: str
    model: Model
    complete: bool = False


def _domain(value: float, option: Option, context: ParameterContext) -> None:
    match context.model:
        case Model.LEGACY:
            lower, upper = option.legacy_min, option.legacy_max
            valid = not (option.positive and value <= 0)
        case Model.EXTENDED:
            lower, upper = option.extended_min, option.extended_max
            valid = True
        case unreachable:
            assert_never(unreachable)
    if not valid or (lower is not None and value < lower) or (upper is not None and value > upper):
        raise StudyError(ErrorCode.DOMAIN, context.path, "outside native model option domain")


def parse_parameters(raw: JsonValue, context: ParameterContext) -> tuple[Parameter, ...]:
    record = object_at(raw, context.path)
    for name in sorted(record):
        if name not in OPTION_NAMES:
            raise StudyError(ErrorCode.INPUT, f"{context.path}.{name}", "unsupported longitudinal option")
    if context.complete:
        for name in OPTION_NAMES:
            if name not in record:
                raise StudyError(ErrorCode.MISSING, f"{context.path}.{name}", "explicit baseline value required")
    result: list[Parameter] = []
    for option in sorted(OPTIONS, key=lambda item: item.name):
        if option.name not in record:
            continue
        path = f"{context.path}.{option.name}"
        item = fields(record[option.name], PARAMETER_FIELDS, path)
        value = None if item["value"] is None else number(item["value"], path + ".value")
        if value is not None:
            _domain(value, option, ParameterContext(path + ".value", context.model))
        unit = text(item["unit"], path + ".unit", 32)
        if unit != option.unit:
            raise StudyError(ErrorCode.INPUT, path + ".unit", "exact SI unit required: " + option.unit)
        bounds = array(item["range"], path + ".range", 2)
        if len(bounds) != 2:
            raise StudyError(ErrorCode.INPUT, path + ".range", "two finite SI bounds required")
        lower, upper = (number(bound, f"{path}.range[{index}]") for index, bound in enumerate(bounds))
        for index, bound in enumerate((lower, upper)):
            _domain(bound, option, ParameterContext(f"{path}.range[{index}]", context.model))
        if lower > upper:
            raise StudyError(ErrorCode.DOMAIN, path + ".range", "range must be ordered")
        if value is not None and not lower <= value <= upper:
            raise StudyError(ErrorCode.DOMAIN, path + ".value", "value outside declared range")
        result.append(Parameter(
            name=option.name, value=value, unit=unit,
            source=enum_value(item["source"], Source, path + ".source"),
            reference=text(item["reference"], path + ".reference", 2048),
            range=(lower, upper), calibration_status=text(item["calibration_status"], path + ".calibration_status", 128),
        ))
    return tuple(result)
