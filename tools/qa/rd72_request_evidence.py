"""Read existing checked evidence and bind optional sealed indexes; never publish."""

import hashlib
from pathlib import Path
import re

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.bundle_replay import ReplayArchive
from tools.design_study.integrity import inspect_study
from tools.design_study.paths import bounded_bytes, checked_path
from tools.design_study.record_io import MAX_METADATA_BYTES, encoded_index, local_path
from tools.design_study.road_load_brief import _checked_inputs


def read_evidence(study: Path) -> tuple[dict, ReplayArchive]:
    root = checked_path(study)
    summary, archive = _checked_inputs(root)
    index = inspect_study(root)
    expected = encoded_index(index)
    if hashlib.sha256(expected).hexdigest() != summary["index_sha256"]:
        raise StudyError(ErrorCode.INPUT, "$study", "current index changed")
    directory = local_path(root, "indexes")
    if directory.exists():
        for path in directory.iterdir():
            if re.fullmatch(r"[0-9a-f]{64}\.json", path.name) is None:
                raise StudyError(ErrorCode.INPUT, "indexes", "invalid sealed index name")
            path = local_path(root, "indexes/" + path.name)
            data = bounded_bytes(path, MAX_METADATA_BYTES)
            if data != expected or hashlib.sha256(data).hexdigest() != path.stem:
                raise StudyError(ErrorCode.INPUT, "indexes", "sealed index differs from current records")
    if inspect_study(root) != index:
        raise StudyError(ErrorCode.INPUT, "$study", "current index changed")
    return summary, archive
