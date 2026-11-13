import hashlib
import tempfile
from pathlib import Path

from .errors import LabError


def sealed_stdin(path: Path, directory: Path, expected_sha256: str):
    candidate = path if path.is_absolute() else directory / path
    resolved = candidate.resolve()
    if (
        candidate.is_symlink()
        or not resolved.is_relative_to(directory.resolve())
        or not resolved.is_file()
    ):
        raise LabError("path_forbidden", "stdin path must remain in the run directory")
    raw = resolved.read_bytes()
    if len(raw) > 262144:
        raise LabError("resource_exhausted", "stdin exceeds 256 KiB")
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise LabError("artifact_corrupt", "stdin hash differs")
    stream = tempfile.TemporaryFile()
    stream.write(raw)
    stream.seek(0)
    return stream
