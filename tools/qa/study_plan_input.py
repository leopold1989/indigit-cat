"""One bounded byte snapshot per definition. Parse uses those bytes only."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.design_study.schema import StudyDefinition, StudyPlan

INPUT_LIMIT = 262_144


def read_bounded_bytes(path: Path, *, limit: int = INPUT_LIMIT) -> bytes:
    """Read at most limit bytes once. Oversize and torn reads carry no digest."""
    try:
        size = path.stat().st_size
    except OSError:
        raise StudyError(ErrorCode.IO, "$", "definition file could not be read") from None
    if size > limit:
        raise StudyError(ErrorCode.BUDGET, "$", "input exceeds 256 KiB") from None
    try:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except OSError:
        raise StudyError(ErrorCode.IO, "$", "definition file could not be read") from None
    if len(data) > limit:
        raise StudyError(ErrorCode.BUDGET, "$", "input exceeds 256 KiB") from None
    if len(data) != size:
        raise StudyError(ErrorCode.IO, "$", "definition changed while reading") from None
    return data


def load_side_snapshot(path: Path) -> tuple[str, StudyDefinition, StudyPlan]:
    """Hash and strict-load one private copy of the same in-limit bytes."""
    data = read_bounded_bytes(path)
    digest = hashlib.sha256(data).hexdigest()
    descriptor, raw_name = tempfile.mkstemp(prefix="plan-diff-", suffix=".json")
    os.close(descriptor)
    temporary = Path(raw_name)
    try:
        temporary.write_bytes(data)
        try:
            study = load_definition(temporary)
            plan = make_plan(study)
        except StudyError as error:
            error.snapshot_sha256 = digest
            raise
        except OSError:
            failure = StudyError(ErrorCode.IO, "$", "definition snapshot could not be read")
            failure.snapshot_sha256 = digest
            raise failure from None
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return digest, study, plan
