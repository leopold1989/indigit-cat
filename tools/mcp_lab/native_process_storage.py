import os
from pathlib import Path
from stat import S_ISDIR, S_ISLNK, S_ISREG

from .errors import LabError


def _scan_bytes(root: Path) -> int:
    total = 0
    pending = [os.fspath(root)]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                st = os.stat(entry.path)
                if S_ISREG(st.st_mode):
                    total += st.st_size
                elif S_ISDIR(st.st_mode):
                    link_mode = os.lstat(entry.path).st_mode
                    if S_ISDIR(link_mode):
                        pending.append(entry.path)
                    elif not S_ISLNK(link_mode):
                        raise FileNotFoundError(
                            "storage entry changed type during scan",
                            entry.path,
                        )
    return total


def stored_bytes(root: Path) -> int:
    for _ in range(3):
        try:
            return _scan_bytes(root)
        except FileNotFoundError:
            continue
    raise LabError(
        "resource_exhausted",
        "storage accounting scan did not settle: path missing or entry changed during scan",
    )
