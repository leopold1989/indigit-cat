from dataclasses import asdict
import errno
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import stat
from typing import Final

from .errors import ErrorCode, StudyError
from .json_input import JsonObject, JsonValue, number, object_at, read_json
from .record_types import Artifact, StudyIndex

MAX_METADATA_BYTES: Final = 16777216
MAX_MANIFEST_BYTES: Final = 1048576


def local_path(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative)
    if (not relative or "\\" in relative or parts.is_absolute() or PureWindowsPath(relative).drive
            or any(part in {"..", "."} for part in relative.split("/"))):
        raise StudyError(ErrorCode.INPUT, relative, "local relative path without traversal required")
    path = root
    for part in parts.parts:
        path = path / part
        try:
            info = path.lstat()
        except OSError as error:
            # Same absence set as Path.exists and Path.is_symlink: ENOENT, ENOTDIR,
            # EBADF, ELOOP, and Windows errors 21, 123, and 1921. Other errors propagate.
            # A no-follow failure in that set is not proof the component is missing.
            # When a following existence check still sees it, re-raise this error and
            # do not open the file. Only a check that also reports absence leaves a
            # genuinely missing new-write target usable.
            absent = (error.errno in (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP)
                      or getattr(error, "winerror", None) in (21, 123, 1921))
            if not absent or path.exists():
                raise
        except ValueError:
            pass
        else:
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise StudyError(ErrorCode.INPUT, relative, "links/reparse points are not local evidence")
    if not path.resolve().is_relative_to(root.resolve()):
        raise StudyError(ErrorCode.INPUT, relative, "path escapes study")
    return path


def artifact_bytes(root: Path, relative: str, maximum: int) -> tuple[Artifact, bytes]:
    """Bind artifact metadata to one bounded read, without retaining a cache."""
    path = local_path(root, relative)
    if path.stat().st_size > maximum:
        raise StudyError(ErrorCode.BUDGET, relative, "artifact byte budget exceeded")
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise StudyError(ErrorCode.BUDGET, relative, "artifact grew beyond byte budget")
    return Artifact(relative, len(data), hashlib.sha256(data).hexdigest()), data


def artifact(root: Path, relative: str, maximum: int) -> Artifact:
    return artifact_bytes(root, relative, maximum)[0]


def document(root: Path, relative: str, maximum: int = MAX_METADATA_BYTES) -> JsonObject:
    return object_at(read_json(local_path(root, relative), max_bytes=maximum, allow_empty_strings=True), relative)


def integer(value: JsonValue, path: str, maximum: int) -> int:
    numeric = number(value, path)
    if not numeric.is_integer() or not 0 <= numeric <= maximum:
        raise StudyError(ErrorCode.INPUT, path, "bounded nonnegative integer required")
    return int(numeric)


def encoded_index(index: StudyIndex) -> bytes:
    return (json.dumps(asdict(index), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def publish(path: Path, data: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
