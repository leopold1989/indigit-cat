import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .contracts import canonical
from .errors import LabError
from .files import seal
from .posix_process_input import sealed_stdin


@dataclass(frozen=True, slots=True)
class ChildProcessIO:
    stdin: int | BinaryIO
    stdout: BinaryIO
    stderr: BinaryIO
    owned_streams: tuple[BinaryIO, ...]
    inherited_label: str

    def close(self) -> None:
        for stream in self.owned_streams:
            stream.close()


def prepare_child_io(
    directory: Path,
    label: str,
    stdin_path: Path | None,
    stdin_sha256: str | None,
) -> ChildProcessIO:
    stdout = (directory / f"{label}.stdout").open("xb")
    try:
        stderr = (directory / f"{label}.stderr").open("xb")
    except OSError:
        stdout.close()
        raise
    streams = [stdout, stderr]
    if stdin_path is None:
        return ChildProcessIO(
            subprocess.DEVNULL,
            stdout,
            stderr,
            (stdout, stderr),
            "NUL-stdin",
        )
    if stdin_sha256 is None:
        raise LabError("config_invalid", "stdin hash is required")
    try:
        input_stream = sealed_stdin(stdin_path, directory, stdin_sha256)
    except LabError:
        for stream in streams:
            stream.close()
        raise
    return ChildProcessIO(
        input_stream,
        stdout,
        stderr,
        (stdout, stderr, input_stream),
        "file-stdin",
    )


def seal_spawn_intent(
    directory: Path,
    label: str,
    argv: list[str],
    nonce: str,
    group_name: str,
) -> None:
    seal(
        directory / f"{label}.spawn-intent.json",
        canonical({
            "argv": argv,
            "processNonce": nonce,
            "processGroupName": group_name,
            "atomicAssignment": "POSIX_START_NEW_SESSION",
            "createdSuspended": False,
        }),
    )
