import os
import signal
import time
from collections.abc import MutableMapping

from .json_types import JsonObject
from .macos_process_group import live_group_members
from .macos_process_identity import process_identity

TERMINATION_GRACE_S = 5.0


def wait_empty(process_group: int, seconds: float = 5) -> bool:
    deadline = time.monotonic() + seconds
    while live_group_members(process_group):
        if time.monotonic() >= deadline:
            return False
        time.sleep(.02)
    return True


def observe(
    process_group: int,
    identities: MutableMapping[int, tuple[None, JsonObject]],
) -> None:
    for pid in live_group_members(process_group):
        if pid in identities:
            continue
        identity = process_identity(pid)
        if identity is not None:
            identities[pid] = (None, identity)


def terminate_group(process_group: int) -> bool:
    if not live_group_members(process_group):
        return True
    try:
        os.killpg(process_group, signal.SIGTERM)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    deadline = time.monotonic() + TERMINATION_GRACE_S
    while live_group_members(process_group) and time.monotonic() < deadline:
        time.sleep(.02)
    if live_group_members(process_group):
        try:
            os.killpg(process_group, signal.SIGKILL)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False
    deadline = time.monotonic() + 1
    while live_group_members(process_group) and time.monotonic() < deadline:
        time.sleep(.01)
    return not live_group_members(process_group)


def exit_confirmed(identity: JsonObject) -> bool:
    actual = process_identity(identity["pid"])
    return actual is None or (
        actual["creationFileTime"] != identity["creationFileTime"]
        or actual["executableHash"] != identity["executableHash"]
    )


def controlled_identities(
    identities: MutableMapping[int, tuple[None, JsonObject]],
    root_pid: int | None,
    root_exit_code: int | None,
) -> list[JsonObject]:
    return [
        identity | {
            "exitConfirmed": exit_confirmed(identity),
            "exitCode": (
                root_exit_code
                if root_pid is not None and identity["pid"] == root_pid
                else None
            ),
        }
        for _, identity in identities.values()
    ]
