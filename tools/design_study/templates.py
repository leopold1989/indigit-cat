from pathlib import Path
from typing import Final

from .definition import load_definition
from .errors import ErrorCode, StudyError
from .planning import make_plan
from .schema import Model, Powertrain, StudyDefinition

TEMPLATES: Final = (
    ("legacy-ice", Model.LEGACY, Powertrain.COMBUSTION),
    ("legacy-ev", Model.LEGACY, Powertrain.ELECTRIC),
    ("extended-ice", Model.EXTENDED, Powertrain.COMBUSTION),
    ("extended-ev", Model.EXTENDED, Powertrain.ELECTRIC),
)


def load_template(name: str) -> StudyDefinition:
    """Load a registered assumed example through the shared strict study boundary."""
    for registered, model, powertrain in TEMPLATES:
        if registered == name:
            path = Path(__file__).with_name("examples") / (registered + ".json")
            try:
                study = load_definition(path)
            except StudyError as error:
                error_path = {ErrorCode.IO: str(path)}.get(error.code, error.path)
                raise StudyError(error.code, error_path, error.reason) from error
            if study.model != model:
                raise StudyError(ErrorCode.INPUT, "$.model", "template model differs from registered name")
            if study.powertrain != powertrain:
                raise StudyError(ErrorCode.INPUT, "$.powertrain", "template powertrain differs from registered name")
            make_plan(study)
            return study
    raise StudyError(ErrorCode.INPUT, "$arguments.--name", "supported templates: " + ", ".join(item[0] for item in TEMPLATES))


def write_template(name: str, output: Path) -> StudyDefinition:
    """Validate before exclusive creation; existing files are never opened for writing."""
    study = load_template(name)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(study.canonical_json + "\n")
    return study
