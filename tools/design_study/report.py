from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
from typing import Final

from .errors import ErrorCode, StudyError
from .integrity import inspect_study
from .process import measured_bytes
from .record_io import local_path
from .record_types import Artifact
from .report_data import ReportSnapshot
from .report_render import render_report
from .report_snapshot import compose_report_snapshot

MAX_HTML_BYTES: Final = 16777216


@dataclass(frozen=True, slots=True)
class ReportReceipt:
    schema: str
    study_identity: str
    index_sha256: str
    artifact: Artifact
    scientific_validation: str = "unvalidated"
    numerical_reproduction: str = "not_checked"


def _destination(root: Path, output: Path) -> Path:
    if ".." in output.parts or output.suffix != ".html" or output.absolute().parent != root:
        raise StudyError(ErrorCode.INPUT, str(output), "report requires a new direct-child .html file inside the verified study directory")
    path = local_path(root, output.name)
    if path.exists():
        raise FileExistsError("report destination already exists: " + str(path))
    return path


def _check_current(root: Path, snapshot: ReportSnapshot) -> None:
    if inspect_study(root) != snapshot.records:
        raise StudyError(ErrorCode.INPUT, str(root), "report source bindings changed before publication completed")


def _disk_budget(root: Path, snapshot: ReportSnapshot, additional_bytes: int) -> None:
    size, violation = measured_bytes(root, snapshot.definition.limits.max_csv_bytes)
    if violation or size + additional_bytes > snapshot.definition.limits.max_disk_bytes:
        raise StudyError(ErrorCode.BUDGET, str(root), violation or "report would exceed frozen study disk byte budget")


def write_report(study: Path, output: Path) -> ReportReceipt:
    """Publish one new local HTML from one verified snapshot; never replace an existing path or activate archived paths."""
    root = study.resolve()
    path = _destination(root, output)
    snapshot = compose_report_snapshot(root)
    data = render_report(snapshot)
    if len(data) > MAX_HTML_BYTES:
        raise StudyError(ErrorCode.BUDGET, str(path), "HTML exceeds 16 MiB report byte bound")
    _check_current(root, snapshot)
    _disk_budget(root, snapshot, len(data))
    created = False
    try:
        with path.open("xb") as stream:
            created = True
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        _check_current(root, snapshot)
        _disk_budget(root, snapshot, 0)
    except (OSError, StudyError, KeyboardInterrupt):
        if created:
            path.unlink()
        raise
    return ReportReceipt("longitudinal-design-html-report-1", snapshot.records.study_identity, snapshot.index_sha256,
                         Artifact(path.name, len(data), hashlib.sha256(data).hexdigest()))
