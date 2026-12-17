from dataclasses import asdict, dataclass, fields as dataclass_fields, replace
import hashlib
from pathlib import Path, PurePosixPath, PureWindowsPath

from .bundle_archive import diagnostic, strings, validate_process
from .bundle_types import ReplayAccounting
from .errors import ErrorCode, StudyError
from .execution import reserve_budget
from .execution_evidence import ExecutionEvidence, load_evidence
from .integrity import inspect_study
from .json_input import JsonObject, array, boolean, canonical, enum_value, fields, number, object_at, text
from .paths import bounded_bytes, checked_path, scan_tree
from .process import MAX_LOG_BYTES, measured_bytes
from .record_io import MAX_METADATA_BYTES, artifact, document, encoded_index, integer, local_path
from .record_types import Artifact, CaseRecord, StudyIndex
from .replay_ledger import used_attempts
from .replay_output import parse_replay_output
from .replay_types import NumericalOutcome, ReplayAttempt, ReplayReceipt, ReplayState
from .result_types import ExecutionStatus, InvocationReservation

STOP_STATUSES = {ExecutionStatus.IO_ERROR, ExecutionStatus.RESOURCE_LIMIT, ExecutionStatus.CANCELLED}


@dataclass(frozen=True, slots=True)
class VerifiedReplayReceipt:
    artifact: Artifact
    state: ReplayState
    sequences: tuple[int, ...]
    invocations_consumed: int


@dataclass(frozen=True, slots=True)
class ReplayArchive:
    study_identity: str
    execution_sha256: str
    index_sha256: str
    accounting: ReplayAccounting
    receipts: tuple[VerifiedReplayReceipt, ...]
    unreceipted_sequences: tuple[int, ...]
    missing_result_sequences: tuple[int, ...]


def _check_outcome(root: Path, prefix: str, result: JsonObject, process: JsonObject, rows: int, csv_limit: int) -> None:
    path = prefix + "outcome"
    recorded = fields(result["outcome"], tuple(field.name for field in dataclass_fields(NumericalOutcome)), path)
    for key in ("hash_matches", "structure_matches"):
        if recorded[key] is not None:
            boolean(recorded[key], path + "." + key)
    for key in ("rows", "max_normalized_difference", "tolerance"):
        if recorded[key] is not None:
            number(recorded[key], path + "." + key)
    expected = NumericalOutcome(ReplayState.UNKNOWN, reason=diagnostic(process["reason"], prefix + "process.reason")
                                or "native replay process did not complete")
    stdout = local_path(root, prefix + "stdout.log")
    if process["reaped"] and process["status"] in {ExecutionStatus.COMPLETED, ExecutionStatus.FAILED} and stdout.exists():
        exit_code = int(number(process["exit_code"], prefix + "process.exit_code"))
        expected = parse_replay_output(bounded_bytes(stdout, MAX_LOG_BYTES).decode("utf-8", errors="replace"),
                                       exit_code, rows)
    if not boolean(result["inputs_unchanged"], prefix + "inputs_unchanged"):
        expected = NumericalOutcome(ReplayState.UNKNOWN, reason="input or solver bytes changed during replay")
    scratch_bytes = integer(result["scratch_bytes_after"], prefix + "scratch_bytes_after", 2147483648)
    scratch = local_path(root, prefix + "scratch")
    match result["scratch_cleanup"]:
        case "native_removed_temporary_csv":
            if scratch_bytes or scratch.exists():
                raise StudyError(ErrorCode.INPUT, prefix + "scratch", "scratch conflicts with recorded cleanup")
        case "retained_native_scratch":
            reason = diagnostic(recorded["reason"], path + ".reason")
            cleanup_failed = reason.startswith("native scratch cleanup failed: ")
            if scratch.is_dir():
                retained_bytes, violation = measured_bytes(scratch, csv_limit)
                if scratch_bytes != retained_bytes or (not cleanup_failed and
                        (not (violation or retained_bytes or any(scratch.iterdir())) or
                         reason != (violation or "native scratch remains; retained for diagnosis"))):
                    raise StudyError(ErrorCode.INPUT, path, "retained scratch differs from recorded diagnostic or byte count")
            elif not cleanup_failed or scratch_bytes:
                raise StudyError(ErrorCode.MISSING, prefix + "scratch", "recorded retained native scratch is missing")
            expected = replace(expected, state=ReplayState.UNKNOWN, reason=reason)
        case _:
            raise StudyError(ErrorCode.INPUT, prefix + "scratch_cleanup", "unknown native scratch cleanup status")
    if recorded != asdict(expected):
        raise StudyError(ErrorCode.INPUT, path, "recorded outcome differs from process, stdout or input/scratch state")


def _check_process(process: JsonObject, args: tuple[str, ...], cwd: PureWindowsPath, prefix: str) -> None:
    path = prefix + "process"
    validate_process(process, path, replay=True)
    if strings(process["argv"], path + ".argv") != args or PureWindowsPath(text(process["cwd"], path + ".cwd", 4096)) != cwd:
        raise StudyError(ErrorCode.INPUT, path, "replay process argv or cwd differs from durable marker")
    environment = dict(array(value, path + ".environment", 2)
                       for value in array(process["environment"], path + ".environment", 9))
    for name in ("TEMP", "TMP", "TMPDIR"):
        if PureWindowsPath(text(environment.get(name), path + "." + name, 4096)) != cwd / "scratch":
            raise StudyError(ErrorCode.INPUT, path + "." + name, "replay temporary directory differs from attempt scratch")

    status = enum_value(process["status"], ExecutionStatus, path + ".status")
    exit_code = process["exit_code"]
    if exit_code is not None and not number(exit_code, path + ".exit_code").is_integer():
        raise StudyError(ErrorCode.INPUT, path, "integral native process exit code required")
    started = process["pid"] is not None
    if (started != (exit_code is not None) or started != process["reaped"] or process["pid"] == 0 or
            (not started and status not in {ExecutionStatus.IO_ERROR, ExecutionStatus.NOT_STARTED}) or
            (started and status == ExecutionStatus.NOT_STARTED) or
            (status == ExecutionStatus.COMPLETED and exit_code != 0) or
            (status == ExecutionStatus.FAILED and exit_code == 0)):
        raise StudyError(ErrorCode.INPUT, path, "native process status conflicts with exit code, PID or reap state")


def _check_attempt(root: Path, sequence: int, case: CaseRecord, index: StudyIndex, index_hash: str,
                   timeout_s: float, csv_limit: int) -> JsonObject | None:
    prefix = f"replays/attempts/{sequence:04d}/"
    marker = document(root, prefix + "attempt.json", 65536)
    args = strings(marker["argv"], prefix + "marker.argv")
    assert case.csv is not None and case.manifest is not None
    manifest = PureWindowsPath(args[2]) if len(args) == 3 else PureWindowsPath()
    expected_suffix = PurePosixPath(case.manifest.path).parts
    if (len(args) != 3 or args[1] != "--replay" or PureWindowsPath(args[0]).name.lower() not in {"vehicle_cli", "vehicle_cli.exe"}
            or manifest.parts[-3:] != expected_suffix
            or not all(PureWindowsPath(arg).is_absolute() or PurePosixPath(arg).is_absolute() for arg in (args[0], args[2]))):
        raise StudyError(ErrorCode.INPUT, prefix, "recorded native replay argv must identify the original case manifest")
    text(marker["created_at"], prefix + "marker.created_at")
    if not local_path(root, prefix + "result.json").exists():
        return None
    result = fields(document(root, prefix + "result.json"),
                    tuple(field.name for field in dataclass_fields(ReplayAttempt)), prefix + "result")
    if (result["schema"] != "longitudinal-replay-result-1" or
            integer(result["sequence"], prefix + "sequence", len(index.cases)) != sequence or
            result["case_id"] != case.case_id or result["execution_sha256"] != index.execution.sha256 or
            result["index_sha256"] != index_hash or result["csv"] != asdict(case.csv) or
            result["manifest"] != asdict(case.manifest) or number(result["wall_s_charged"], prefix + "wall_s") != timeout_s):
        raise StudyError(ErrorCode.INPUT, prefix, "replay result association differs from durable marker or original inputs")
    for name in ("csv", "manifest"):
        number(object_at(result[name], prefix + name).get("size_bytes"), prefix + name + ".size_bytes")
    process = object_at(result["process"], prefix + "process")
    cwd = manifest.parents[2] / PureWindowsPath(prefix)
    _check_process(process, args, cwd, prefix)
    _check_outcome(root, prefix, result, process, case.row_count, csv_limit)
    return result


def _check_receipt(root: Path, relative: str, index: StudyIndex, index_hash: str, reservation: InvocationReservation,
                   results: list[JsonObject | None], eligible_count: int) -> VerifiedReplayReceipt:
    identity = artifact(root, relative, MAX_METADATA_BYTES)
    if Path(relative).stem != "receipt-" + identity.sha256:
        raise StudyError(ErrorCode.INPUT, relative, "immutable replay receipt filename/hash mismatch")
    receipt = fields(document(root, relative), tuple(field.name for field in dataclass_fields(ReplayReceipt)), relative)
    if artifact(root, relative, MAX_METADATA_BYTES) != identity:
        raise StudyError(ErrorCode.INPUT, relative, "replay receipt changed during verification")
    if (receipt["schema"] != "longitudinal-design-replay-1" or receipt["study_identity"] != index.study_identity or
            receipt["execution_sha256"] != index.execution.sha256 or receipt["index_sha256"] != index_hash or
            receipt["scientific_validation"] != "unvalidated" or receipt["independent_review"] != "not_independently_reviewed"):
        raise StudyError(ErrorCode.INPUT, relative, "untrusted replay receipt identity or claim")
    count = integer(receipt["invocations_consumed"], relative + ".invocations_consumed", len(results))
    remaining = reservation.replay_invocations - count
    timeout_s = reservation.invocation_timeout_s
    if (number(receipt["invocations_remaining"], relative + ".invocations_remaining") != remaining or
            number(receipt["wall_s_charged"], relative + ".wall_s_charged") != count * timeout_s or
            number(receipt["wall_s_remaining"], relative + ".wall_s_remaining") != remaining * timeout_s):
        raise StudyError(ErrorCode.BUDGET, relative, "replay reservation accounting differs")

    attempts = array(receipt["attempts"], relative + ".attempts", count)
    sequences = tuple(range(count - len(attempts) + 1, count + 1))
    if not sequences and count >= eligible_count:
        raise StudyError(ErrorCode.INPUT, relative, "empty replay request had no eligible unconsumed cases")
    states: list[ReplayState] = []
    for sequence, attempt in zip(sequences, attempts, strict=True):
        entry = object_at(attempt, relative + ".attempts")
        if integer(entry.get("sequence"), relative + ".attempts.sequence", count) != sequence:
            raise StudyError(ErrorCode.INPUT, relative, "receipt attempts must be the ordered contiguous suffix of consumed slots")
        retained = results[sequence - 1]
        if retained is None:
            raise StudyError(ErrorCode.MISSING, relative, f"receipt attempt {sequence:04d} has no retained result")
        if canonical(entry) != canonical(retained):
            raise StudyError(ErrorCode.INPUT, relative, f"receipt attempt {sequence:04d} differs from retained result")
        process = object_at(retained["process"], relative + ".process")
        if sequence != count and process["status"] in STOP_STATUSES:
            raise StudyError(ErrorCode.INPUT, relative, "receipt continues after a process status that ends the request")
        outcome = object_at(retained["outcome"], relative + ".outcome")
        states.append(enum_value(outcome["state"], ReplayState, relative + ".outcome.state"))
    expected = ReplayState.UNKNOWN
    if ReplayState.MISMATCH in states:
        expected = ReplayState.MISMATCH
    elif index.complete and len(states) == len(index.cases) and all(state == ReplayState.REPRODUCED for state in states):
        expected = ReplayState.REPRODUCED
    if enum_value(receipt["state"], ReplayState, relative + ".state") != expected:
        raise StudyError(ErrorCode.INPUT, relative, f"receipt summary conflicts with this request; expected {expected.value}")
    return VerifiedReplayReceipt(identity, expected, sequences, count)


def _archive(root: Path, evidence: ExecutionEvidence, index: StudyIndex) -> ReplayArchive:
    reservation = reserve_budget(evidence.plan)
    consumed = used_attempts(root, evidence, index, reservation.invocation_timeout_s)
    index_hash = hashlib.sha256(encoded_index(index)).hexdigest()
    eligible = tuple(case for case in index.cases if case.semantic_matches)
    if consumed != tuple(case.case_id for case in eligible[:len(consumed)]):
        raise StudyError(ErrorCode.INPUT, "replays/attempts", "consumed cases differ from eligible plan order")
    results = [_check_attempt(root, sequence, case, index, index_hash, reservation.invocation_timeout_s,
                              evidence.plan.limits.max_csv_bytes)
               for sequence, case in enumerate(eligible[:len(consumed)], 1)]
    directory = local_path(root, "replays")
    files = sorted(directory.glob("receipt-*.json")) if directory.exists() else ()
    receipts = tuple(_check_receipt(root, file.relative_to(root).as_posix(), index, index_hash, reservation, results,
                                    len(eligible)) for file in files)
    covered: set[int] = set()
    internal_boundaries: set[int] = set()
    for receipt in receipts:
        if covered.intersection(receipt.sequences):
            raise StudyError(ErrorCode.INPUT, receipt.artifact.path, "different replay receipts overlap consumed slots")
        covered.update(receipt.sequences)
        internal_boundaries.update(receipt.sequences[:-1])
    for receipt in receipts:
        if not receipt.sequences and receipt.invocations_consumed in internal_boundaries:
            raise StudyError(ErrorCode.INPUT, receipt.artifact.path, "empty request falls inside another replay request")
    lock = local_path(root, "replays/lock")
    if lock.exists() and not lock.is_dir():
        raise StudyError(ErrorCode.INPUT, "replays/lock", "replay lock must be a directory")
    accounting = ReplayAccounting(len(consumed), reservation.replay_invocations - len(consumed), lock.is_dir())
    return ReplayArchive(index.study_identity, index.execution.sha256, index_hash, accounting, receipts,
                         tuple(sequence for sequence in range(1, len(consumed) + 1) if sequence not in covered),
                         tuple(sequence for sequence, result in enumerate(results, 1) if result is None))


def replay_accounting(root: Path, evidence: ExecutionEvidence, index: StudyIndex) -> ReplayAccounting:
    return _archive(root, evidence, index).accounting


def _replay_stamp(root: Path, limit: int) -> tuple[tuple[str, int, int, int], ...]:
    directory = local_path(root, "replays")
    if not directory.exists():
        return ()
    tree = scan_tree(directory, limit)
    entries = []
    for name in ("", *tree.directories, *tree.files):
        info = (directory / name).stat()
        entries.append((name, info.st_size, info.st_mtime_ns, info.st_ino))
    return tuple(entries)


def validate_replay_archive(root: Path) -> ReplayArchive:
    """Read local evidence only. Unreceipted or missing attempts do not establish any replay outcome."""
    root = checked_path(root)
    evidence = load_evidence(root)
    limit = evidence.plan.limits.max_disk_bytes
    stamp = _replay_stamp(root, limit)
    index = inspect_study(root)
    archive = _archive(root, evidence, index)
    if (evidence.execution_file != index.execution or evidence.plan_file != index.plan or
            inspect_study(root) != index or _replay_stamp(root, limit) != stamp):
        raise StudyError(ErrorCode.INPUT, "replays", "study or replay archive changed during verification")
    return archive
