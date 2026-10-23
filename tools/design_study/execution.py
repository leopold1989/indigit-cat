from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import threading
import time
from typing import Final

from .build_receipt import file_sha256, load_build_receipt
from .definition import load_definition
from .errors import ErrorCode, StudyError
from .planning import make_plan
from .process import MAX_LOG_BYTES, ProcessBudget, measured_bytes, run_process, utc_now
from .result_types import CaseExecution, ExecutionReceipt, ExecutionStatus, InvocationReservation
from .schema import StudyCase, StudyPlan

ENVIRONMENT_KEYS: Final = ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP", "GCC_EXEC_PREFIX", "LANG", "LC_ALL")


def reserve_budget(plan: StudyPlan) -> InvocationReservation:
    count = len(plan.cases)
    if 2 * count > plan.limits.max_invocations:
        raise StudyError(ErrorCode.BUDGET, "$.limits.max_invocations", "run and replay reservations exceed invocation budget")
    per_call = min(plan.limits.case_timeout_s, plan.limits.total_timeout_s / (2 * count))
    return InvocationReservation(count, count, per_call, count * per_call, count * per_call)


def _argv(solver: Path, plan: StudyPlan, case: StudyCase) -> tuple[str, ...]:
    args = [str(solver), "--model", plan.model.value, "--powertrain", plan.powertrain.value]
    for name, value in case.options:
        args.extend(("--" + name, format(value, ".17g")))
    return (*args, "--output", "result.csv")


def _json(value: ExecutionReceipt | CaseExecution) -> bytes:
    return (json.dumps(asdict(value), sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def _publish(path: Path, data: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _case(case: StudyCase, status: ExecutionStatus, reason: str) -> CaseExecution:
    base = "cases/" + case.case_id + "/"
    return CaseExecution(case.case_id, status, base + "result.csv", base + "result.csv.manifest.json",
                         base + "stdout.log", base + "stderr.log", None, reason)


def run_study(input_path: Path, solver: Path, output: Path, build_receipt: Path, *,
              cancel: threading.Event | None = None) -> ExecutionReceipt:
    """Publish a new owned execution; completed means process/output presence, not record/replay validation."""
    from .cli import plan_document

    if output.exists() or output.is_symlink():
        raise FileExistsError("output directory already exists: " + str(output))
    study = load_definition(input_path)
    plan = make_plan(study)
    reservation = reserve_budget(plan)
    solver = solver.resolve()
    build = load_build_receipt(build_receipt, solver)
    environment = tuple((name, os.environ[name]) for name in ENVIRONMENT_KEYS if name in os.environ)
    definition_data = (study.canonical_json + "\n").encode("utf-8")
    plan_data = (plan_document(plan) + "\n").encode("utf-8")
    metadata_reserve = len(definition_data) + len(plan_data) + len(build.canonical_receipt) + 131072 + len(plan.cases) * 32768
    if metadata_reserve >= plan.limits.max_disk_bytes:
        raise StudyError(ErrorCode.BUDGET, "$.limits.max_disk_bytes", "insufficient reserved space for execution diagnostics")
    output = output.absolute()
    output.mkdir()
    started, start = utc_now(), time.monotonic()
    cases: list[CaseExecution] = []
    started_count = 0
    stop_reason = ""
    overall = ExecutionStatus.COMPLETED
    try:
        _publish(output / "definition.json", definition_data)
        _publish(output / "plan.json", plan_data)
        _publish(output / "build-receipt.json", build.canonical_receipt.encode("utf-8"))
        _publish(output / "execution-start.json", json.dumps({
            "schema": "longitudinal-execution-start-1", "study_identity": study.study_identity,
            "started_at": started, "reservation": asdict(reservation), "environment": dict(environment),
            "solver": str(solver), "solver_sha256": build.solver_sha256,
            "metadata_reserve_bytes": metadata_reserve, "max_log_bytes_per_invocation": MAX_LOG_BYTES,
            "limits": asdict(plan.limits), "scientific_validation": "unvalidated",
        }, sort_keys=True, indent=2).encode("utf-8"))
        (output / "cases").mkdir()
        for case in plan.cases:
            if stop_reason:
                cases.append(_case(case, ExecutionStatus.NOT_STARTED, stop_reason))
                continue
            remaining = reservation.run_wall_s - (time.monotonic() - start)
            if (cancel is not None and cancel.is_set()) or remaining <= 0:
                overall = ExecutionStatus.CANCELLED if cancel is not None and cancel.is_set() else ExecutionStatus.TIMEOUT
                stop_reason = "cancelled before invocation" if overall == ExecutionStatus.CANCELLED else "reserved run wall budget exhausted"
                cases.append(_case(case, ExecutionStatus.NOT_STARTED, stop_reason))
                continue
            if file_sha256(solver) != build.solver_sha256:
                overall, stop_reason = ExecutionStatus.FAILED, "solver bytes changed after admission"
                cases.append(_case(case, ExecutionStatus.NOT_STARTED, stop_reason))
                continue
            directory = output / "cases" / case.case_id
            directory.mkdir()
            argv = _argv(solver, plan, case)
            _publish(directory / "intent.json", json.dumps({"case_id": case.case_id, "argv": argv,
                     "cwd": str(directory), "wall_s": min(remaining, reservation.invocation_timeout_s)}, sort_keys=True).encode("utf-8"))
            remaining = reservation.run_wall_s - (time.monotonic() - start)
            if (cancel is not None and cancel.is_set()) or remaining <= 0:
                overall = ExecutionStatus.CANCELLED if cancel is not None and cancel.is_set() else ExecutionStatus.TIMEOUT
                stop_reason = "cancelled while publishing intent" if overall == ExecutionStatus.CANCELLED else "reserved run wall budget exhausted while publishing intent"
                cases.append(_case(case, ExecutionStatus.NOT_STARTED, stop_reason))
                continue
            process = run_process(argv, directory, environment,
                                  ProcessBudget(min(remaining, reservation.invocation_timeout_s), MAX_LOG_BYTES,
                                                plan.limits.max_csv_bytes, plan.limits.max_disk_bytes - metadata_reserve),
                                  output, cancel=cancel)
            started_count += int(process.pid is not None)
            item = replace(_case(case, process.status, process.reason), process=process)
            if process.status == ExecutionStatus.COMPLETED:
                for name in ("result.csv", "result.csv.manifest.json"):
                    if not (directory / name).is_file() or (directory / name).stat().st_size == 0:
                        item = replace(item, status=ExecutionStatus.FAILED, reason="native output missing or empty: " + name)
            cases.append(item)
            _publish(directory / "execution.json", _json(item))
            if item.status != ExecutionStatus.COMPLETED:
                overall = item.status
            if item.status in {ExecutionStatus.CANCELLED, ExecutionStatus.RESOURCE_LIMIT, ExecutionStatus.IO_ERROR}:
                stop_reason = item.reason
    except KeyboardInterrupt:
        overall, stop_reason = ExecutionStatus.CANCELLED, "keyboard interruption between invocations"
    except OSError as error:
        overall, stop_reason = ExecutionStatus.IO_ERROR, str(error)
    for case in plan.cases[len(cases):]:
        cases.append(_case(case, ExecutionStatus.NOT_STARTED, stop_reason))
    result = ExecutionReceipt("longitudinal-design-execution-1", study.study_identity, overall, str(solver),
                              build.solver_sha256, build.receipt_sha256, build.source_commit, build.source_tree,
                              "local_git_native_diff_and_hashed_build_artifacts_operator_record_not_attestation",
                              started, utc_now(), time.monotonic() - start, reservation, started_count,
                              reservation.replay_invocations, reservation.replay_wall_s, tuple(cases))
    size, violation = measured_bytes(output, plan.limits.max_csv_bytes)
    if violation or size + len(_json(result)) > plan.limits.max_disk_bytes:
        result = replace(result, status=ExecutionStatus.RESOURCE_LIMIT)
    _publish(output / "execution.json", _json(result))
    return result
