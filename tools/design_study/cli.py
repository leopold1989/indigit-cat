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
from .templates import write_template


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
    parser = ArgumentParser(description="Create, plan, execute or verify a bounded local uncalibrated longitudinal study.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "plan"):
        subcommand = commands.add_parser(command, allow_abbrev=False)
        subcommand.add_argument("--input", required=True, type=Path, help="UTF-8 longitudinal-design-study-1 JSON (at most 256 KiB)")
    template = commands.add_parser("template", allow_abbrev=False)
    template.add_argument("--name", required=True, help="legacy-ice, legacy-ev, extended-ice or extended-ev (assumed/unvalidated v1)")
    template.add_argument("--output", required=True, type=Path, help="new JSON file; existing paths are never overwritten")
    run = commands.add_parser("run", allow_abbrev=False, help="execute a trusted native vehicle_cli sequentially")
    run.add_argument("--input", required=True, type=Path)
    run.add_argument("--solver", required=True, type=Path, help="explicit trusted native vehicle_cli executable")
    run.add_argument("--output", required=True, type=Path, help="new exclusive study directory")
    run.add_argument("--build-receipt", required=True, type=Path, help="vehicle-cli-build-receipt-1 operator evidence JSON")
    inspect = commands.add_parser("inspect", allow_abbrev=False, help="read local evidence and native metrics without original build paths")
    inspect.add_argument("--study", required=True, type=Path)
    inspect.add_argument("--seal", action="store_true", help="explicitly publish a new content-addressed immutable index")
    replay = commands.add_parser("replay", allow_abbrev=False, help="consume durable reserved native numerical replay slots")
    replay.add_argument("--study", required=True, type=Path)
    replay.add_argument("--solver", required=True, type=Path, help="explicit trusted vehicle_cli matching archived SHA256")
    evaluate = commands.add_parser("evaluate", allow_abbrev=False, help="evaluate pre-run engineering targets without native launches")
    evaluate.add_argument("--study", required=True, type=Path)
    compare = commands.add_parser("compare", allow_abbrev=False, help="compare finite feasible tradeoffs per declared group/scenario")
    compare.add_argument("--study", required=True, type=Path)
    sensitivity = commands.add_parser("sensitivity", allow_abbrev=False, help="analyze frozen matched-family one-factor cases without new runs")
    sensitivity.add_argument("--study", required=True, type=Path)
    sensitivity.add_argument("--group", required=True)
    sensitivity.add_argument("--parameter", required=True)
    sensitivity.add_argument("--metric", required=True)
    sensitivity.add_argument("--declaration", help="explicit frozen sensitivity ID when selectors match multiple declarations")
    report = commands.add_parser("report", allow_abbrev=False, help="create a bounded offline HTML from current verified records")
    report.add_argument("--study", required=True, type=Path)
    report.add_argument("--output", required=True, type=Path,
                        help="NEW direct-child .html file inside --study; no overwrite, outside path or parent creation")
    bundle = commands.add_parser("bundle", allow_abbrev=False, help="copy explicitly licensed artifacts into a new bounded portable bundle")
    bundle.add_argument("--study", required=True, type=Path)
    bundle.add_argument("--output", required=True, type=Path)
    bundle.add_argument("--rights", required=True, type=Path, help="longitudinal-design-rights-1 content-bound operator grants")
    verify = commands.add_parser("verify", allow_abbrev=False, help="verify portable bundle bytes and structure without executing archived commands")
    verify.add_argument("--bundle", required=True, type=Path)
    io_path = "$stdout"
    input_path = "$"
    try:
        args = parser.parse_args()
        match args.command:
            case "bundle":
                from .bundle import create_bundle
                io_path, input_path = str(args.output), str(args.rights)
                result = create_bundle(args.study, args.output, args.rights)
                print(json.dumps(asdict(result), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2))
                return 0
            case "verify":
                from .bundle_verify import verify_bundle
                io_path, input_path = str(args.bundle), str(args.bundle / "bundle.json")
                result = verify_bundle(args.bundle)
                print(json.dumps(asdict(result), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2))
                return 0
            case "report":
                from .report import write_report
                io_path = str(args.output)
                input_path = str(args.study / "definition.json")
                result = write_report(args.study, args.output)
                print(json.dumps(asdict(result), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2))
                return 0
            case "sensitivity":
                from .record_io import MAX_METADATA_BYTES
                from .sensitivity import SensitivitySelection, sensitivity_study
                io_path = str(args.study)
                input_path = str(args.study / "definition.json")
                result = sensitivity_study(args.study, SensitivitySelection(args.group, args.parameter, args.metric, args.declaration))
                payload = json.dumps(asdict(result), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)
                if len(payload.encode("utf-8")) > MAX_METADATA_BYTES:
                    raise StudyError(ErrorCode.BUDGET, "$stdout", "sensitivity exceeds bounded metadata output")
                print(payload)
                return 0 if result.analysis.state == "analyzed" else 1
            case "compare":
                from .comparison import compare_study
                from .record_io import MAX_METADATA_BYTES
                io_path = str(args.study)
                input_path = str(args.study / "definition.json")
                result = compare_study(args.study)
                payload = json.dumps(asdict(result), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)
                if len(payload.encode("utf-8")) > MAX_METADATA_BYTES:
                    raise StudyError(ErrorCode.BUDGET, "$stdout", "comparison exceeds bounded metadata output")
                print(payload)
                return 0 if result.status == "compared" else 1
            case "evaluate":
                from .record_io import MAX_METADATA_BYTES
                from .targets import evaluate_study
                io_path = str(args.study)
                input_path = str(args.study / "definition.json")
                result = evaluate_study(args.study)
                payload = json.dumps(asdict(result), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)
                if len(payload.encode("utf-8")) > MAX_METADATA_BYTES:
                    raise StudyError(ErrorCode.BUDGET, "$stdout", "evaluation exceeds bounded metadata output")
                print(payload)
                return 0 if result.candidates and all(candidate.feasibility.feasible for candidate in result.candidates) else 1
            case "inspect":
                from .integrity import inspect_study, seal_index
                io_path = str(args.study)
                result = inspect_study(args.study)
                if args.seal:
                    seal_index(args.study.resolve(), result)
                print(json.dumps(asdict(result), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2))
                return 0 if result.complete else 1
            case "replay":
                from .replay import replay_study
                io_path = str(args.study)
                result = replay_study(args.study, args.solver)
                print(json.dumps(asdict(result), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2))
                return 0 if result.state == "reproduced" else 1
            case "run":
                from .execution import run_study
                io_path = str(args.output)
                input_path = str(args.input)
                result = run_study(args.input, args.solver, args.output, args.build_receipt)
                if result.status != "completed":
                    print(json.dumps({"error": {"code": "execution_failed", "path": str(args.output),
                                              "reason": result.status, "receipt": "execution.json"}}, sort_keys=True), file=sys.stderr)
                    return 1
                io_path = "$stdout"
                print(json.dumps({"status": result.status, "output": str(args.output),
                                  "study_identity": result.study_identity, "invocations_started": result.invocations_started,
                                  "scientific_validation": result.scientific_validation}, sort_keys=True))
            case "template":
                io_path = str(args.output)
                study = write_template(args.name, args.output)
                io_path = "$stdout"
                print(json.dumps({"status": "created", "output": str(args.output),
                                  "study_id": study.study_id, "study_identity": study.study_identity}, sort_keys=True))
            case "validate" | "plan":
                input_path = str(args.input)
                plan = make_plan(load_definition(args.input))
                match args.command:
                    case "validate":
                        print(json.dumps({"status": "valid", "study_id": plan.study_id,
                                          "study_identity": plan.study_identity, "case_count": len(plan.cases)}, sort_keys=True))
                    case "plan":
                        print(plan_document(plan))
                    case unreachable:
                        assert_never(unreachable)
            case unreachable:
                assert_never(unreachable)
    except StudyError as error:
        error_path = input_path if error.code == ErrorCode.IO and error.path == "$" and input_path != "$" else error.path
        print(json.dumps({"error": {"code": error.code, "path": error_path, "reason": error.reason}},
                         ensure_ascii=True, sort_keys=True), file=sys.stderr)
        return 2
    except OSError as error:
        print(json.dumps({"error": {"code": "output_io", "path": io_path, "reason": str(error)}}, sort_keys=True), file=sys.stderr)
        return 1
    return 0
