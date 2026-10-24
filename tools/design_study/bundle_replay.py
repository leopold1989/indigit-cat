from dataclasses import asdict, fields as dataclass_fields
import hashlib
from pathlib import Path, PureWindowsPath

from .bundle_archive import diagnostic, strings, validate_process
from .bundle_types import ReplayAccounting
from .errors import ErrorCode, StudyError
from .execution import reserve_budget
from .execution_evidence import ExecutionEvidence
from .json_input import JsonValue, array, boolean, enum_value, fields, number, object_at, text
from .record_io import document, encoded_index, integer
from .record_types import StudyIndex
from .replay_ledger import used_attempts
from .replay_types import NumericalOutcome, ReplayAttempt, ReplayReceipt, ReplayState


def outcome(raw: JsonValue) -> None:
    record = fields(raw, tuple(field.name for field in dataclass_fields(NumericalOutcome)), "replay.outcome")
    enum_value(record["state"], ReplayState, "replay.outcome.state")
    for key in ("hash_matches", "structure_matches"):
        if record[key] is not None:
            boolean(record[key], "replay.outcome." + key)
    if record["rows"] is not None:
        integer(record["rows"], "replay.outcome.rows", 200000)
    if record["max_normalized_difference"] is not None and number(record["max_normalized_difference"], "replay.difference") < 0:
        raise StudyError(ErrorCode.INPUT, "replay.difference", "nonnegative difference required")
    if record["tolerance"] is not None and number(record["tolerance"], "replay.tolerance") != 1e-6:
        raise StudyError(ErrorCode.INPUT, "replay.tolerance", "frozen native reproducibility threshold required")
    if record["worst_column"] is not None:
        text(record["worst_column"], "replay.worst_column")
    diagnostic(record["reason"], "replay.reason")


def replay_accounting(root: Path, evidence: ExecutionEvidence, index: StudyIndex) -> ReplayAccounting:
    reservation = reserve_budget(evidence.plan)
    consumed = used_attempts(root, evidence, index, reservation.invocation_timeout_s)
    index_hash = hashlib.sha256(encoded_index(index)).hexdigest()
    for sequence, case_id in enumerate(consumed, 1):
        prefix = f"replays/attempts/{sequence:04d}/"
        marker = document(root, prefix + "attempt.json", 65536)
        args = strings(marker["argv"], "replay.marker.argv")
        if (len(args) != 3 or args[1] != "--replay" or PureWindowsPath(args[2]).parent.name != case_id or
                PureWindowsPath(args[2]).name != "result.csv.manifest.json"):
            raise StudyError(ErrorCode.INPUT, prefix, "recorded native replay argv required")
        text(marker["created_at"], "replay.marker.created_at")
        result_path = root / prefix / "result.json"
        if result_path.exists():
            result = fields(document(root, prefix + "result.json"),
                            tuple(field.name for field in dataclass_fields(ReplayAttempt)), prefix + "result")
            case = next(item for item in index.cases if item.case_id == case_id)
            assert case.csv is not None and case.manifest is not None
            if (result["schema"] != "longitudinal-replay-result-1" or result["sequence"] != float(sequence) or
                    result["case_id"] != case_id or result["execution_sha256"] != index.execution.sha256 or
                    result["index_sha256"] != index_hash or result["csv"] != asdict(case.csv) or
                    result["manifest"] != asdict(case.manifest) or result["wall_s_charged"] != reservation.invocation_timeout_s):
                raise StudyError(ErrorCode.INPUT, prefix, "replay result association differs from durable marker")
            validate_process(result["process"], prefix + "process", replay=True)
            if object_at(result["process"], prefix + "process")["argv"] != marker["argv"]:
                raise StudyError(ErrorCode.INPUT, prefix, "replay process argv differs from durable marker")
            outcome(result["outcome"])
            boolean(result["inputs_unchanged"], prefix + "inputs_unchanged")
            integer(result["scratch_bytes_after"], prefix + "scratch_bytes_after", 2147483648)
            text(result["scratch_cleanup"], prefix + "scratch_cleanup")
    directory = root / "replays"
    for path in sorted(directory.glob("receipt-*.json")) if directory.exists() else ():
        relative = path.relative_to(root).as_posix()
        receipt = fields(document(root, relative), tuple(field.name for field in dataclass_fields(ReplayReceipt)), relative)
        if (receipt["schema"] != "longitudinal-design-replay-1" or receipt["study_identity"] != index.study_identity or
                receipt["execution_sha256"] != index.execution.sha256 or receipt["index_sha256"] != index_hash or
                receipt["scientific_validation"] != "unvalidated" or receipt["independent_review"] != "not_independently_reviewed"):
            raise StudyError(ErrorCode.INPUT, relative, "untrusted replay receipt identity or claim")
        count = integer(receipt["invocations_consumed"], relative, len(consumed))
        remaining = reservation.replay_invocations - count
        if (receipt["invocations_remaining"] != float(remaining) or
                receipt["wall_s_charged"] != count * reservation.invocation_timeout_s or
                receipt["wall_s_remaining"] != remaining * reservation.invocation_timeout_s):
            raise StudyError(ErrorCode.BUDGET, relative, "replay reservation accounting differs")
        enum_value(receipt["state"], ReplayState, relative + ".state")
        for attempt in array(receipt["attempts"], relative + ".attempts", len(consumed)):
            record = fields(attempt, tuple(field.name for field in dataclass_fields(ReplayAttempt)), relative + ".attempt")
            sequence = integer(record["sequence"], relative, count)
            if sequence < 1 or record != document(root, f"replays/attempts/{sequence:04d}/result.json"):
                raise StudyError(ErrorCode.INPUT, relative, "receipt attempt differs from retained result")
    return ReplayAccounting(len(consumed), reservation.replay_invocations - len(consumed), (root / "replays/lock").is_dir())
