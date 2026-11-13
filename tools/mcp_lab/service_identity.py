import json
import os
import re
import sys
from pathlib import Path

from .errors import LabError
from .json_types import JsonObject

if os.name == "nt":  # noqa: IF_VARIANT_OK
    import win32api
    import win32con
    import win32event

    from .process_identity import process_identity
elif sys.platform == "darwin":  # noqa: IF_VARIANT_OK
    from .macos_process_identity import process_identity as macos_process_identity


def current_identity() -> JsonObject:
    if os.name != "nt":
        if sys.platform != "darwin":
            raise LabError("platform_unsupported", "process identity is unsupported on this platform")
        identity = macos_process_identity(os.getpid())
        if identity is None:
            raise LabError("identity_mismatch", "current process identity is unavailable")
        return identity
    return process_identity(os.getpid(), int(win32api.GetCurrentProcess()))


def alive(identity: JsonObject) -> bool:
    if os.name != "nt":
        if sys.platform != "darwin":
            raise LabError("platform_unsupported", "process liveness is unsupported on this platform")
        actual = macos_process_identity(identity["pid"])
        return actual is not None and all(
            actual[key] == identity[key]
            for key in ("creationFileTime", "executableHash")
        )
    try:
        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE,
                                     False, identity['pid'])
    except win32api.error as error:
        if error.winerror == 87:
            return False
        raise LabError('identity_mismatch', str(error)) from error
    try:
        if win32event.WaitForSingleObject(handle, 0) == win32con.WAIT_OBJECT_0:
            return False
        actual = process_identity(identity['pid'], int(handle))
        return all(actual[key] == identity[key] for key in ('creationFileTime', 'executableHash'))
    finally:
        handle.Close()


def active_service(store):
    with store.connect() as db:
        row = db.execute("SELECT bodyJson FROM events WHERE type='service_online' ORDER BY seq DESC LIMIT 1").fetchone()
        if not row:
            return None
        data = json.loads(row[0])
        ended = db.execute("SELECT 1 FROM events WHERE entityId=? AND type='service_offline'", (data['backendId'],)).fetchone()
    if ended or not alive(data['processIdentity']):
        return None
    data['_campaignDirectory'] = str(store.path.parent.resolve())
    validate_descriptor(data)
    return data


def validate_descriptor(data) -> None:
    port = data.get('port')
    if type(port) is not int or not 1 <= port <= 65535 or data.get('url') != f'http://127.0.0.1:{port}/mcp':
        raise LabError('path_forbidden', 'service URL must be the exact loopback MCP endpoint')
    root = Path(data['_campaignDirectory'])
    if root.absolute() != root.resolve():
        raise LabError('path_forbidden', 'campaign credential root contains a link')
    allowed = {root / 'credentials', root / 'service-credentials'}
    for name in data['credentialFiles']:
        path = Path(name)
        if (not path.is_absolute() or path.parent not in allowed or path.is_symlink() or path.is_junction()
                or path.parent.is_symlink() or path.parent.is_junction() or path.absolute() != path.resolve()
                or not re.fullmatch(r'[0-9a-f-]{36}\.json', path.name)):
            raise LabError('path_forbidden', 'credential file is outside this campaign credential directories')


def credentials(data, role: str):
    validate_descriptor(data)
    for name in data['credentialFiles']:
        path = Path(name)
        if path.stat().st_size > 16384:
            raise LabError('resource_exhausted', 'credential file too large')
        body = json.loads(path.read_bytes())
        if body['campaignId'] == data['campaignId'] and body['role'] == role:
            return body['token']
    raise LabError('auth_forbidden', 'active service has no credential for requested role')


def cleanup_stale_credentials(store) -> None:
    with store.connect() as db:
        descriptors = [json.loads(row[0]) for row in db.execute("SELECT bodyJson FROM events WHERE type='service_online'")]
    root = store.path.parent.resolve()
    for descriptor in descriptors:
        if alive(descriptor['processIdentity']):
            continue
        descriptor['_campaignDirectory'] = str(root)
        validate_descriptor(descriptor)
        for name in descriptor['credentialFiles']:
            path = Path(name)
            if path.parent == root / 'service-credentials':
                path.unlink(missing_ok=True)
