"""Bounded single-snapshot load for study_plan_diff (stdlib only)."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import cast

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


class _Snapshot:
    """Immutable bytes for ``load_definition``. ``open`` does not touch a path."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self.name = "$input"

    def open(self, mode: str = "rb", *args: object, **kwargs: object):
        if "b" not in mode:
            raise StudyError(ErrorCode.IO, "$input", "snapshot is read as bytes")
        return io.BytesIO(self._data)


def load_side_snapshot(path: Path) -> tuple[str, StudyDefinition, StudyPlan]:
    """Hash and parse one bounded snapshot. No second path read and no temp file."""
    data = read_bounded_bytes(path)
    digest = hashlib.sha256(data).hexdigest()
    study = load_definition(cast(Path, _Snapshot(data)))
    return digest, study, make_plan(study)
