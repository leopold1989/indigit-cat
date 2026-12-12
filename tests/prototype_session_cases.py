"""Malformed session inputs shared by the CLI checks and the two-build comparison."""

import hashlib
import json
import sys
from enum import Enum
from pathlib import Path
from typing import NoReturn


class Rejection(Enum):
    MISSING = "missing_field"
    TYPE = "wrong_type"
    UNKNOWN = "unknown_field"
    SOC = "illegal_soc"
    TEMPERATURE = "illegal_temperature"
    TOLERANCE = "nonpositive_tolerance"
    EMPTY_TORQUE = "empty_torque_time"
    DC_PORT = "missing_dc_port"
    DEFINITION_HASH = "definition_hash"
    SOURCE_HASH = "source_hash"
    UNITS = "wrong_units"


def unhandled_case(case: NoReturn) -> NoReturn:
    raise AssertionError(f"unhandled rejection case: {case!r}")


def write_case(case: Rejection, data: Path, destination: Path) -> None:
    base = json.loads((data / "mechanical-electrical.json").read_text(encoding="utf-8"))
    definition = data / "definition-ev.json"
    match case:
        case Rejection.MISSING:
            del base["battery"]["capacityC"]
        case Rejection.TYPE:
            base["battery"]["initial"]["soc"] = "half"
        case Rejection.UNKNOWN:
            base["battery"]["notAField"] = 1
        case Rejection.SOC:
            base["battery"]["initial"]["soc"] = 1.2
        case Rejection.TEMPERATURE:
            base["batteryTemperatureK"] = 0
        case Rejection.TOLERANCE:
            base["jointSolver"]["relativeTolerance"] = 0
        case Rejection.EMPTY_TORQUE:
            base["powertrain"]["requestedTorqueNm"]["timeS"] = []
        case Rejection.DC_PORT:
            ev = json.loads((data / "ev-assumed.json").read_text(encoding="utf-8"))
            ev.update(
                battery=base["battery"],
                batteryTemperatureK=300,
                jointSolver=base["jointSolver"],
            )
            base = ev
        case Rejection.DEFINITION_HASH:
            base["definitionSha256"] = "0" * 64
        case Rejection.SOURCE_HASH:
            base["battery"]["sourceBytes"] += "changed"
        case Rejection.UNITS:
            body = json.loads(definition.read_bytes())
            body["models"][0]["parameters"]["massKg"]["unit"] = "m"
            definition = destination.with_suffix(".definition.json")
            definition.write_bytes(json.dumps(body).encode("utf-8"))
            base["definitionSha256"] = hashlib.sha256(definition.read_bytes()).hexdigest()
        case unreachable:
            unhandled_case(unreachable)
    base["definitionPath"] = str(definition)
    destination.write_text(json.dumps(base) + "\n", encoding="utf-8")


if __name__ == "__main__":
    label, directory, output = sys.argv[1:]
    write_case(Rejection(label), Path(directory), Path(output))
