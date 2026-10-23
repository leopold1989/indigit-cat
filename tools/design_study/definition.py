from pathlib import Path
from typing import Final

from . import definition_parts as parts
from .errors import ErrorCode, StudyError
from .json_input import canonical, enum_value, fields, identifier, identity, read_json, text
from .parameters import ParameterContext, parse_parameters
from .schema import Model, Powertrain, StudyDefinition

SCHEMA: Final = "longitudinal-design-study-1"
TOP_LEVEL: Final = (
    "schema", "study_id", "title", "model", "powertrain", "baseline", "candidates", "scenarios",
    "comparison_groups", "targets", "objectives", "limits",
)


def load_definition(path: Path) -> StudyDefinition:
    """Parse a bounded UTF-8 definition into immutable values; never run a solver."""
    raw = fields(read_json(path), TOP_LEVEL, "$")
    schema = text(raw["schema"], "$.schema", 64)
    if schema != SCHEMA:
        raise StudyError(ErrorCode.SCHEMA, "$.schema", "supported schema: " + SCHEMA)
    model = enum_value(raw["model"], Model, "$.model")
    candidates = parts.variants(raw["candidates"], ParameterContext("$.candidates", model))
    scenarios = parts.variants(raw["scenarios"], ParameterContext("$.scenarios", model))
    serialized = canonical(raw)
    return StudyDefinition(
        schema=schema, study_id=identifier(raw["study_id"], "$.study_id"), title=text(raw["title"], "$.title"),
        model=model, powertrain=enum_value(raw["powertrain"], Powertrain, "$.powertrain"),
        baseline=parse_parameters(raw["baseline"], ParameterContext("$.baseline", model, complete=True)),
        candidates=candidates, scenarios=scenarios, comparison_groups=parts.groups(raw["comparison_groups"], candidates, scenarios),
        targets=parts.targets(raw["targets"], scenarios), objectives=parts.objectives(raw["objectives"]),
        limits=parts.limits(raw["limits"]), canonical_json=serialized, study_identity=identity(serialized),
    )
