from dataclasses import replace
import hashlib
import os
from pathlib import Path
import threading
import time

from .build_receipt import file_sha256
from .errors import ErrorCode, StudyError
from .execution import ENVIRONMENT_KEYS, reserve_budget
from .execution_evidence import ExecutionEvidence, load_evidence
from .integrity import inspect_study, seal_index
from .process import MAX_LOG_BYTES, ProcessBudget, measured_bytes, run_process, utc_now
from .record_io import MAX_METADATA_BYTES, artifact, local_path, publish
from .record_types import CaseRecord, StudyIndex
from .replay_ledger import encode, used_attempts
from .replay_output import parse_replay_output
from .replay_types import AttemptMarker, NumericalOutcome, ReplayAttempt, ReplayReceipt, ReplayState
from .result_types import ExecutionStatus, ProcessReceipt


def _attempt(root: Path, solver: Path, evidence: ExecutionEvidence, index: StudyIndex, index_hash: str,
             case: CaseRecord, sequence: int, wall_s: float, deadline: float, disk_reserve: int,
             cancel: threading.Event | None) -> ReplayAttempt:
    assert case.csv is not None and case.manifest is not None
    directory = local_path(root, f"replays/attempts/{sequence:04d}")
    directory.mkdir()
    scratch = directory / "scratch"
    scratch.mkdir()
    argv = (str(solver), "--replay", str(local_path(root, case.manifest.path)))
    marker = AttemptMarker("longitudinal-replay-attempt-1", sequence, case.case_id, index.execution.sha256,
                           index_hash, case.csv.sha256, case.manifest.sha256, evidence.solver_sha256,
                           wall_s, argv, utc_now())
    publish(directory / "attempt.json", encode(marker))
    environment = dict((name, os.environ[name]) for name in ENVIRONMENT_KEYS if name in os.environ)
    environment.update({name: str(scratch) for name in ("TEMP", "TMP", "TMPDIR")})
    remaining = min(wall_s, deadline - time.monotonic())
    if remaining > 0 and not (cancel is not None and cancel.is_set()):
        process = run_process(argv, directory, tuple(environment.items()),
                              ProcessBudget(remaining, MAX_LOG_BYTES, evidence.plan.limits.max_csv_bytes,
                                            evidence.plan.limits.max_disk_bytes - disk_reserve), root, cancel=cancel)
    else:
        process = ProcessReceipt(argv, str(directory), tuple(environment.items()), ExecutionStatus.NOT_STARTED,
                                 None, utc_now(), utc_now(), 0, None, False, "budget/cancellation after durable marker")
    stdout = directory / "stdout.log"
    outcome = NumericalOutcome(ReplayState.UNKNOWN, reason=process.reason or "native replay process did not complete")
    if process.reaped and process.status in {ExecutionStatus.COMPLETED, ExecutionStatus.FAILED} and stdout.is_file():
        with stdout.open("r", encoding="utf-8", errors="replace") as stream:
            outcome = parse_replay_output(stream.read(MAX_LOG_BYTES), process.exit_code, case.row_count)
    try:
        unchanged = (artifact(root, case.csv.path, evidence.plan.limits.max_csv_bytes) == case.csv and
                     artifact(root, case.manifest.path, 1048576) == case.manifest and
                     artifact(root, "execution.json", MAX_METADATA_BYTES) == index.execution and
                     inspect_study(root) == index and file_sha256(solver) == evidence.solver_sha256)
    except (StudyError, OSError):
        unchanged = False
    if not unchanged:
        outcome = NumericalOutcome(ReplayState.UNKNOWN, reason="input or solver bytes changed during replay")
    scratch_bytes, violation = measured_bytes(scratch, evidence.plan.limits.max_csv_bytes)
    cleanup = "native_removed_temporary_csv"
    try:
        if violation or scratch_bytes or any(scratch.iterdir()):
            cleanup = "retained_native_scratch"
            outcome = replace(outcome, state=ReplayState.UNKNOWN, reason=violation or "native scratch remains; retained for diagnosis")
        else:
            scratch.rmdir()
    except OSError as error:
        cleanup = "retained_native_scratch"
        outcome = replace(outcome, state=ReplayState.UNKNOWN, reason="native scratch cleanup failed: " + str(error))
    result = ReplayAttempt("longitudinal-replay-result-1", sequence, case.case_id, index.execution.sha256,
                           index_hash, case.csv, case.manifest, wall_s, process, outcome,
                           scratch_bytes, cleanup, unchanged)
    publish(directory / "result.json", encode(result))
    return result


def replay_study(root: Path, solver: Path, *, cancel: threading.Event | None = None) -> ReplayReceipt:
    """Spend one durable reserved slot per eligible case; crashes retain the exclusive fail-closed lock."""
    root, solver = root.resolve(), solver.resolve()
    index = inspect_study(root)
    evidence = load_evidence(root)
    if (solver.name.lower() not in {"vehicle_cli", "vehicle_cli.exe"} or not solver.is_file() or
            solver.stat().st_size > 67108864 or file_sha256(solver) != evidence.solver_sha256):
        raise StudyError(ErrorCode.INPUT, "$arguments.--solver", "trusted vehicle_cli bytes must match archived execution SHA256")
    if any(len(os.environ.get(name, "")) > 4096 for name in ENVIRONMENT_KEYS):
        raise StudyError(ErrorCode.BUDGET, "replay.environment", "allowed environment values exceed bounded receipt strings")
    reservation = reserve_budget(evidence.plan)
    directory = local_path(root, "replays")
    directory.mkdir(exist_ok=True)
    lock = local_path(root, "replays/lock")
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise StudyError(ErrorCode.BUDGET, "replays/lock", "replay active or interrupted; automatic lock recovery forbidden") from error
    finished = False
    try:
        used = used_attempts(root, evidence, index, reservation.invocation_timeout_s)
        eligible = tuple(case for case in index.cases if case.semantic_matches and case.case_id not in used)
        if not eligible or len(used) >= reservation.replay_invocations:
            raise StudyError(ErrorCode.BUDGET, "replays/attempts", "no eligible unconsumed replay slots")
        index_path = seal_index(root, index)
        index_hash = index_path.stem
        attempts_dir = local_path(root, "replays/attempts")
        attempts_dir.mkdir(exist_ok=True)
        disk_reserve = 65536 * (len(index.cases) + 1)
        size, violation = measured_bytes(root, evidence.plan.limits.max_csv_bytes)
        if violation or size + disk_reserve >= evidence.plan.limits.max_disk_bytes:
            raise StudyError(ErrorCode.BUDGET, "replays", "insufficient space reserved for durable replay receipts")
        attempts: list[ReplayAttempt] = []
        start = time.monotonic()
        remaining_wall = (reservation.replay_invocations - len(used)) * reservation.invocation_timeout_s
        for case in eligible:
            if len(used) + len(attempts) >= reservation.replay_invocations:
                break
            if cancel is not None and cancel.is_set():
                break
            remaining = remaining_wall - (time.monotonic() - start)
            if remaining <= 0:
                break
            if inspect_study(root) != index or file_sha256(solver) != evidence.solver_sha256:
                raise StudyError(ErrorCode.INPUT, "replays", "evidence or solver changed before native replay")
            result = _attempt(root, solver, evidence, index, index_hash, case, len(used) + len(attempts) + 1,
                              reservation.invocation_timeout_s, start + remaining_wall, disk_reserve, cancel)
            attempts.append(result)
            if result.process.status in {ExecutionStatus.IO_ERROR, ExecutionStatus.RESOURCE_LIMIT, ExecutionStatus.CANCELLED}:
                break
        consumed = len(used) + len(attempts)
        states = tuple(attempt.outcome.state for attempt in attempts)
        state = ReplayState.UNKNOWN
        if ReplayState.MISMATCH in states:
            state = ReplayState.MISMATCH
        elif index.complete and len(attempts) == len(index.cases) and all(s == ReplayState.REPRODUCED for s in states):
            state = ReplayState.REPRODUCED
        receipt = ReplayReceipt("longitudinal-design-replay-1", index.study_identity, index.execution.sha256,
                                index_hash, state, tuple(attempts), consumed,
                                reservation.replay_invocations - consumed, consumed * reservation.invocation_timeout_s,
                                (reservation.replay_invocations - consumed) * reservation.invocation_timeout_s)
        data = encode(receipt)
        size, violation = measured_bytes(root, evidence.plan.limits.max_csv_bytes)
        if violation or size + len(data) > evidence.plan.limits.max_disk_bytes:
            raise StudyError(ErrorCode.BUDGET, "replays", "replay receipt publication exceeds disk budget")
        publish(directory / ("receipt-" + hashlib.sha256(data).hexdigest() + ".json"), data)
        finished = True
        return receipt
    finally:
        if finished:
            lock.rmdir()
