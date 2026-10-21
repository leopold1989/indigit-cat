import hashlib
import os
from pathlib import Path

from .errors import LabError


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def seal(path: Path, raw: bytes) -> None:
    partial = path.with_name(path.name + ".partial")
    if path.exists():
        raise LabError("idempotency_conflict", f"immutable artifact already exists: {path.name}")
    with partial.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.rename(partial, path)
