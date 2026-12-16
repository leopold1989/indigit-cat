import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import assert_never

from .definition import load_definition
from .errors import ErrorCode, StudyError
from .planning import make_plan
from .schema import StudyDefinition, StudyPlan
from .templates import write_template


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise StudyError(ErrorCode.INPUT, "$arguments", message)


def _pretty_json(payload) -> str:
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)


class _StdoutError(OSError):
    pass


def _write_stdout(payload: str | bytes) -> None:
    stream = sys.stdout.buffer if isinstance(payload, bytes) else sys.stdout
    if stream is None:
        raise _StdoutError("stdout stream is unavailable")
    try:
        offset = 0
        while offset < len(payload):
            count = stream.write(payload[offset:])
            if not isinstance(count, int) or isinstance(count, bool) or not 0 < count <= len(payload) - offset:
                raise OSError("stdout.write returned an invalid or non-progressing count")
            offset += count
        stream.flush()
    except (OSError, UnicodeEncodeError) as error:
        raise _StdoutError(str(error)) from error
    except ValueError as error:
        if not getattr(stream, "closed", False):
            raise
        raise _StdoutError(str(error)) from error


def _print_bounded(payload: str, command: str) -> None:
    from .record_io import MAX_METADATA_BYTES
    if len(payload.encode("utf-8")) > MAX_METADATA_BYTES:
        raise StudyError(ErrorCode.BUDGET, "$stdout", f"{command} exceeds bounded metadata output")
    _write_stdout(payload + "\n")


def _plan_payload(plan: StudyPlan) -> dict:
    payload = asdict(plan)
    payload["cases"] = [asdict(case) | {"options": dict(case.options)} for case in plan.cases]
    return payload


def plan_document(plan: StudyPlan) -> str:
    payload = _plan_payload(plan)
    payload["schema"] = "longitudinal-design-plan-1"
    payload["native_defaults_reference"] = {
        "source": "assumed", "reference": "src/simulation.cpp; include/vehicle/extended.hpp; src/extended.cpp assumedExtendedDemo",
        "binding": "each case's model_version; unselected native options are not wrapper parameters",
        "limitations": "extended air-density-kg-m3 is compatibility input; native ambient/altitude atmosphere replaces it",
    }
    return _pretty_json(payload)


def preview_document(study: StudyDefinition, plan: StudyPlan) -> str:
    cases = {(case.candidate_id, case.scenario_id): case for case in plan.cases}
    units = {parameter.name: parameter.unit for parameter in study.baseline}
    comparisons = []
    for group in study.comparison_groups:
        reference_id = "baseline" if "baseline" in group.candidate_ids else group.candidate_ids[0]
        candidate_ids = [name for name in group.candidate_ids if name != reference_id]
        for scenario_id in group.scenario_ids:
            reference = cases[reference_id, scenario_id]
            reference_options = dict(reference.options)
            for candidate_id in candidate_ids:
                candidate = cases[candidate_id, scenario_id]
                changed = {
                    name: {"baseline": reference_options[name], "candidate": value, "unit": units[name]}
                    for name, value in candidate.options if value != reference_options[name]
                }
                comparisons.append({
                    "group_id": group.id, "scenario_id": scenario_id,
                    "baseline_candidate_id": reference_id, "baseline_case_id": reference.case_id,
                    "candidate_id": candidate_id, "case_id": candidate.case_id,
                    "changed_parameters": changed,
                    "controlled_parameters": {
                        name: {"value": value, "unit": units[name]}
                        for name, value in candidate.options if name not in changed
                    },
                    "single_variable": len(changed) == 1,
                    "reason": (
                        "exactly one expanded parameter differs" if len(changed) == 1
                        else "multiple expanded parameters differ" if changed
                        else "no expanded parameter differs"
                    ),
                })
    return _pretty_json(_plan_payload(plan) | {
        "schema": "longitudinal-design-preview-1",
        "scientific_validation": "unvalidated",
        "baseline": [asdict(parameter) for parameter in study.baseline],
        "candidates": [asdict(candidate) for candidate in study.candidates],
        "scenarios": [asdict(scenario) for scenario in study.scenarios],
        "comparison_groups": [asdict(group) for group in study.comparison_groups],
        "comparison_scope": "Compare to baseline within each declared scenario, using the first group member when baseline is absent.",
        "comparisons": comparisons,
        "estimated_runs": len(plan.cases),
        "estimated_replays": len(plan.cases),
        "invocations_started": 0,
    })


def main() -> int:
    parser = ArgumentParser(description="Create, plan, execute or verify a bounded local uncalibrated longitudinal study.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "plan", "preview"):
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
    road_load = commands.add_parser("road-load", allow_abbrev=False, help="compare initial road-load power from verified native records")
    road_load.add_argument("--study", required=True, type=Path)
    road_load.add_argument("--format", choices=("json", "html", "brief"), default="json", help="write to stdout only (default: json)")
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
                print(_pretty_json(asdict(result)))
                return 0
            case "verify":
                from .bundle_verify import verify_bundle
                io_path, input_path = str(args.bundle), str(args.bundle / "bundle.json")
                result = verify_bundle(args.bundle)
                print(_pretty_json(asdict(result)))
                return 0
            case "report":
                from .report import write_report
                io_path = str(args.output)
                input_path = str(args.study / "definition.json")
                result = write_report(args.study, args.output)
                print(_pretty_json(asdict(result)))
                return 0
            case "sensitivity":
                from .sensitivity import SensitivitySelection, sensitivity_study
                io_path = str(args.study)
                input_path = str(args.study / "definition.json")
                result = sensitivity_study(args.study, SensitivitySelection(args.group, args.parameter, args.metric, args.declaration))
                _print_bounded(_pretty_json(asdict(result)), args.command)
                return 0 if result.analysis.state == "analyzed" else 1
            case "compare":
                from .comparison import compare_study
                io_path = str(args.study)
                input_path = str(args.study / "definition.json")
                result = compare_study(args.study)
                _print_bounded(_pretty_json(asdict(result)), "comparison")
                return 0 if result.status == "compared" else 1
            case "evaluate":
                from .targets import evaluate_study
                io_path = str(args.study)
                input_path = str(args.study / "definition.json")
                result = evaluate_study(args.study)
                _print_bounded(_pretty_json(asdict(result)), "evaluation")
                return 0 if result.candidates and all(candidate.feasibility.feasible for candidate in result.candidates) else 1
            case "road-load":
                if args.format == "brief":
                    from .road_load_brief import print_road_load_brief
                    return print_road_load_brief(args.study, _print_bounded)
                from .record_types import RecordStatus
                from .road_load import road_load_summary
                input_path = str(args.study / "definition.json")
                try:
                    summary = road_load_summary(args.study)
                except OSError as error:
                    raise StudyError(ErrorCode.IO, str(error.filename or args.study), str(error)) from error
                for case in summary["cases"]:
                    if case["record_status"] == RecordStatus.INVALID:
                        raise StudyError(ErrorCode.INPUT, case["case_id"], case["reason"])
                if args.format == "html":
                    from .road_load_report import render_road_load
                    payload = render_road_load(summary)
                    # Redirected Windows stdout may use a code page unlike the document's UTF-8 charset.
                    if hasattr(sys.stdout, "buffer"):
                        _write_stdout(payload.encode("utf-8"))
                    else:
                        _write_stdout(payload)
                else:
                    _print_bounded(_pretty_json(summary), args.command)
                comparable = all(row["preferred"] != "unknown" for row in summary["comparisons"])
                return 0 if summary["record_integrity_complete"] and comparable else 1
            case "inspect":
                from .integrity import inspect_study, seal_index
                io_path = str(args.study)
                result = inspect_study(args.study)
                if args.seal:
                    seal_index(args.study.resolve(), result)
                print(_pretty_json(asdict(result)))
                return 0 if result.complete else 1
            case "replay":
                from .replay import replay_study
                io_path = str(args.study)
                result = replay_study(args.study, args.solver)
                print(_pretty_json(asdict(result)))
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
            case "validate" | "plan" | "preview":
                input_path = str(args.input)
                study = load_definition(args.input)
                plan = make_plan(study)
                match args.command:
                    case "validate":
                        _write_stdout(json.dumps({"status": "valid", "study_id": plan.study_id,
                                                 "study_identity": plan.study_identity, "case_count": len(plan.cases)}, sort_keys=True) + "\n")
                    case "plan":
                        _write_stdout(plan_document(plan) + "\n")
                    case "preview":
                        _print_bounded(preview_document(study, plan), args.command)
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
        print(json.dumps({"error": {"code": "output_io", "path": "$stdout" if isinstance(error, _StdoutError) else io_path,
                                  "reason": str(error)}}, sort_keys=True), file=sys.stderr)
        return 1
    return 0
