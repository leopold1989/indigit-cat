from dataclasses import dataclass
import os
from pathlib import Path, PureWindowsPath
import stat
from typing import Final
import unicodedata

from .errors import ErrorCode, StudyError

MAX_TREE_ENTRIES: Final = 8192
MAX_BUNDLE_FILES: Final = 4096
RESERVED_NAMES: Final = frozenset(("CON", "PRN", "AUX", "NUL", *("COM" + str(n) for n in range(1, 10)),
                                 *("LPT" + str(n) for n in range(1, 10))))


@dataclass(frozen=True, slots=True)
class Tree:
    files: tuple[str, ...]
    directories: tuple[str, ...]
    total_bytes: int


def bounded_bytes(path: Path, maximum: int) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise StudyError(ErrorCode.BUDGET, str(path), "artifact exceeds bounded content read")
    return data


def checked_path(path: Path) -> Path:
    """Reject root and ancestor links/reparse points before resolve can erase their identity."""
    if ".." in path.parts:
        raise StudyError(ErrorCode.INPUT, str(path), "path traversal is forbidden")
    absolute = path.absolute()
    for ancestor in (*reversed(absolute.parents), absolute):
        try:
            info = ancestor.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise StudyError(ErrorCode.INPUT, str(ancestor), "links/reparse ancestors are not portable local evidence")
    return absolute.resolve()


def relative_name(value: str) -> str:
    parts = value.split("/")
    if (not value or len(value) > 4096 or "\\" in value or PureWindowsPath(value).drive or
            len(parts) > 16 or any(not part or part in {".", ".."} or ":" in part or part[-1] in " ." or
                                   any(ord(char) < 32 for char in part) or part.split(".")[0].upper() in RESERVED_NAMES for part in parts)):
        raise StudyError(ErrorCode.INPUT, value, "portable relative path without traversal, devices or alternate streams required")
    return value


def distinct_names(names: tuple[str, ...]) -> None:
    keys: set[str] = set()
    for name in names:
        relative_name(name)
        key = unicodedata.normalize("NFC", name).casefold()
        if key in keys:
            raise StudyError(ErrorCode.INPUT, name, "duplicate or case/Unicode-aliased bundle path")
        keys.add(key)


def scan_tree(root: Path, maximum_bytes: int) -> Tree:
    files: list[str] = []
    directories: list[str] = []
    total, count = 0, 0
    pending = [(checked_path(root), "")]
    while pending:
        directory, prefix = pending.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                count += 1
                if count > MAX_TREE_ENTRIES:
                    raise StudyError(ErrorCode.BUDGET, str(root), "bundle tree entry limit exceeded")
                relative = relative_name(prefix + entry.name)
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                    raise StudyError(ErrorCode.INPUT, relative, "bundle links/reparse points forbidden")
                if stat.S_ISDIR(info.st_mode):
                    directories.append(relative)
                    pending.append((Path(entry.path), relative + "/"))
                elif stat.S_ISREG(info.st_mode):
                    files.append(relative)
                    total += info.st_size
                    if total > maximum_bytes or len(files) > MAX_BUNDLE_FILES:
                        raise StudyError(ErrorCode.BUDGET, relative, "bundle file/byte budget exceeded")
                else:
                    raise StudyError(ErrorCode.INPUT, relative, "only regular files and directories are portable")
    distinct_names(tuple(files) + tuple(directories))
    return Tree(tuple(sorted(files)), tuple(sorted(directories)), total)
