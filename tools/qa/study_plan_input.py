"""Bounded single-snapshot load for study_plan_diff (stdlib only)."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.design_study.schema import StudyDefinition, StudyPlan

INPUT_LIMIT = 262_144  # 256 KiB — matches design_study MAX_INPUT_BYTES


def read_bounded_bytes(path: Path, *, limit: int = INPUT_LIMIT) -> bytes:
    try:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except OSError as error:
        raise StudyError(ErrorCode.IO, "$input", f"cannot read definition: {path.name}") from error
    if len(data) > limit:
        raise StudyError(ErrorCode.BUDGET, "$input", "input exceeds 256 KiB")
    return data


def load_side_snapshot(path: Path) -> tuple[str, StudyDefinition, StudyPlan]:
    """Hash and parse the same bounded byte snapshot (no second unbounded read)."""
    data = read_bounded_bytes(path)
    digest = hashlib.sha256(data).hexdigest()
    fd, raw_name = tempfile.mkstemp(prefix="plan-diff-", suffix=".json")
    tmp = Path(raw_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        study = load_definition(tmp)
        plan = make_plan(study)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return digest, study, plan
