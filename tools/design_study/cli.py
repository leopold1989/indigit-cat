import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import assert_never

from .definition import load_definition
from .errors import ErrorCode, StudyError
from .planning import make_plan
from .schema import StudyPlan


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise StudyError(ErrorCode.INPUT, "$arguments", message)


def plan_document(plan: StudyPlan) -> str:
    payload = asdict(plan)
    payload["schema"] = "longitudinal-design-plan-1"
    payload["cases"] = [asdict(case) | {"options": dict(case.options)} for case in plan.cases]
    payload["native_defaults_reference"] = {
        "source": "assumed", "reference": "src/simulation.cpp; include/vehicle/extended.hpp; src/extended.cpp assumedExtendedDemo",
        "binding": "each case's model_version; unselected native options are not wrapper parameters",
        "limitations": "extended air-density-kg-m3 is compatibility input; native ambient/altitude atmosphere replaces it",
    }
    return json.dumps(payload, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2)


def main() -> int:
    parser = ArgumentParser(description="Validate or plan a local uncalibrated longitudinal study. Never executes a solver.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "plan"):
        subcommand = commands.add_parser(command, allow_abbrev=False)
        subcommand.add_argument("--input", required=True, type=Path, help="UTF-8 longitudinal-design-study-1 JSON (at most 256 KiB)")
    try:
        args = parser.parse_args()
        plan = make_plan(load_definition(args.input))
        match args.command:
            case "validate":
                print(json.dumps({"status": "valid", "study_id": plan.study_id,
                                  "study_identity": plan.study_identity, "case_count": len(plan.cases)}, sort_keys=True))
            case "plan":
                print(plan_document(plan))
            case unreachable:
                assert_never(unreachable)
    except StudyError as error:
        print(json.dumps({"error": {"code": error.code, "path": error.path, "reason": error.reason}},
                         ensure_ascii=True, sort_keys=True), file=sys.stderr)
        return 2
    except OSError as error:
        print(json.dumps({"error": {"code": "output_io", "path": "$stdout", "reason": str(error)}}, sort_keys=True), file=sys.stderr)
        return 1
    return 0
