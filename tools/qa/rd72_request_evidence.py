"""Read existing checked evidence and bind optional sealed indexes; never publish."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.definition import load_definition
from tools.design_study.bundle_replay import ReplayArchive
from tools.design_study.integrity import inspect_study
from tools.design_study.paths import bounded_bytes, checked_path, scan_tree
from tools.design_study.record_io import MAX_METADATA_BYTES, encoded_index, local_path
from tools.design_study.road_load_brief import _checked_inputs


def _study_stamp(root: Path, tree, limit: int, answer_path: Path | None) -> tuple:
    """Bounded byte identities, including index/replay files and tree membership."""
    files = []
    total = 0
    for name in tree.files:
        path = local_path(root, name)
        parts = Path(name).parts
        controlled = parts[0].lower() in {"cases", "indexes", "replays"} or (
            len(parts) == 1 and parts[0].lower() in {
                "definition.json", "plan.json", "execution.json", "build-receipt.json", "execution-start.json"})
        # Only an independent answer has one bounded read; selecting a controlled
        # evidence path must never exempt that evidence from byte checks.
        # None means this invocation has no answer file, so nothing is exempt.
        if answer_path is not None and path == answer_path and not controlled:
            continue
        digest, size = hashlib.sha256(), 0
        with path.open("rb") as stream:
            while data := stream.read(min(1048576, limit - total + 1)):
                size += len(data)
                total += len(data)
                if total > limit:
                    raise StudyError(ErrorCode.BUDGET, "$study", "study grew beyond byte budget")
                digest.update(data)
        files.append((name, size, digest.hexdigest()))
    return tuple(files)


@contextmanager
def _bound_snapshot(root: Path, limit: int, answer_path: Path | None):
    """Stamp the tree and raw bytes around one read_evidence call.

    The trailing stamp runs only when the caller finishes without raising, matching
    the original review context manager. A match does not prove the bytes were
    unchanged between the two stamps.
    """
    tree = scan_tree(root, limit)
    before = _study_stamp(root, tree, limit, answer_path)
    yield read_evidence(root)
    if scan_tree(root, limit) != tree or _study_stamp(root, tree, limit, answer_path) != before:
        raise StudyError(ErrorCode.INPUT, "$study", "study changed during answer review")


@contextmanager
def _review_evidence(study: Path, answer_path: Path):
    """One invocation owns checked data; changed files cannot publish a verdict."""
    root = checked_path(study)
    limit = load_definition(local_path(root, "definition.json")).limits.max_disk_bytes
    with _bound_snapshot(root, limit, Path(os.path.abspath(answer_path))) as loaded:
        yield loaded


@contextmanager
def _snapshot_evidence(study: Path):
    """One request-set read. No answer path exists, so no file is exempt."""
    root = checked_path(study)
    limit = load_definition(local_path(root, "definition.json")).limits.max_disk_bytes
    with _bound_snapshot(root, limit, None) as loaded:
        yield loaded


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
