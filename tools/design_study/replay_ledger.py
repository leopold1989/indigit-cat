from dataclasses import asdict
import hashlib
import json
from pathlib import Path

from .errors import ErrorCode, StudyError
from .execution_evidence import ExecutionEvidence
from .json_input import fields, number, text
from .record_io import document, encoded_index, integer, local_path
from .record_types import StudyIndex
from .replay_types import AttemptMarker, ReplayAttempt, ReplayReceipt


def encode(value: ReplayAttempt | ReplayReceipt | AttemptMarker) -> bytes:
    return (json.dumps(asdict(value), sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode()


def used_attempts(root: Path, evidence: ExecutionEvidence, index: StudyIndex, wall_s: float) -> tuple[str, ...]:
    directory = local_path(root, "replays/attempts")
    entries = sorted(directory.iterdir()) if directory.exists() else []
    if len(entries) > len(evidence.plan.cases):
        raise StudyError(ErrorCode.BUDGET, "replays/attempts", "attempt reservation exceeded")
    consumed: list[str] = []
    valid_cases = {case.case_id: case for case in index.cases}
    for sequence, entry in enumerate(entries, 1):
        relative = "replays/attempts/" + f"{sequence:04d}"
        if entry != local_path(root, relative) or not entry.is_dir():
            raise StudyError(ErrorCode.INPUT, relative, "unrecognized attempt entry; budget fails closed")
        marker = fields(document(root, relative + "/attempt.json", 65536),
                        ("schema", "sequence", "case_id", "execution_sha256", "index_sha256", "csv_sha256",
                         "manifest_sha256", "solver_sha256", "wall_s_charged", "argv", "created_at"), relative)
        case_id = text(marker["case_id"], relative + ".case_id")
        case = valid_cases.get(case_id)
        if (marker["schema"] != "longitudinal-replay-attempt-1" or
                integer(marker["sequence"], relative, len(index.cases)) != sequence or
                marker["execution_sha256"] != index.execution.sha256 or
                marker["index_sha256"] != hashlib.sha256(encoded_index(index)).hexdigest() or
                marker["solver_sha256"] != evidence.solver_sha256 or
                number(marker["wall_s_charged"], relative) != wall_s or case is None or case_id in consumed):
            raise StudyError(ErrorCode.INPUT, relative, "untrusted/incomplete attempt accounting; budget fails closed")
        if (case.csv is None or case.manifest is None or marker["csv_sha256"] != case.csv.sha256 or
                marker["manifest_sha256"] != case.manifest.sha256):
            raise StudyError(ErrorCode.INPUT, relative, "record bytes differ from consumed attempt")
        consumed.append(case_id)
    return tuple(consumed)
