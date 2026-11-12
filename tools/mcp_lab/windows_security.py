import hashlib
import os
import threading
from pathlib import Path

if os.name == "nt":
    import pywintypes
    import win32api
    import win32con
    import win32event
    import win32security
else:
    import fcntl

from .errors import LabError

_held_by_thread = threading.local()


def security_attributes(*, directory: bool = False):
    if os.name != "nt":
        raise LabError("platform_unsupported", "Windows security attributes are unavailable")
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        sid = win32security.ConvertSidToStringSid(win32security.GetTokenInformation(token, win32security.TokenUser)[0])
    finally:
        token.Close()
    inherit = "OICI" if directory else ""
    descriptor = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        f"D:P(A;{inherit};GA;;;SY)(A;{inherit};GA;;;{sid})", win32security.SDDL_REVISION_1)
    attributes = pywintypes.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR = descriptor
    attributes.bInheritHandle = False
    return attributes


def protect_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise LabError("path_forbidden", "protected directory cannot be a link")
    if os.name != "nt":
        path.chmod(0o700)
        return
    descriptor = security_attributes(directory=True).SECURITY_DESCRIPTOR
    win32security.SetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
        win32security.DACL_SECURITY_INFORMATION | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
        None, None, descriptor.GetSecurityDescriptorDacl(), None)


class ServiceMutex:
    def __init__(self, root: Path):
        digest = hashlib.sha256(str(root.resolve()).casefold().encode("utf-8")).hexdigest()
        self.name = ("Global\\VehicleMcpLab-" + digest) if os.name == "nt" else digest
        self.path = root / ".vehicle-mcp-lab.lock"
        self.handle = None

    def __enter__(self):
        held = getattr(_held_by_thread, 'names', None)
        if self.handle is not None or (held is not None and self.name in held):
            raise LabError('backend_campaign_mismatch', 'laboratory service mutex is already held by this object or thread')
        if os.name != "nt":
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(handle)
                raise LabError("backend_campaign_mismatch",
                               "another backend holds the laboratory service mutex")
        else:
            handle = win32event.CreateMutex(security_attributes(), False, self.name)
            try:
                status = win32event.WaitForSingleObject(handle, 0)
            except win32api.error:
                handle.Close()
                raise
            if status not in {win32con.WAIT_OBJECT_0, win32con.WAIT_ABANDONED}:
                handle.Close()
                raise LabError("backend_campaign_mismatch",
                               "another backend holds the laboratory service mutex")
        if held is None:
            held = set()
            _held_by_thread.names = held
        held.add(self.name)
        self.handle = handle
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if self.handle is not None:
            if os.name != "nt":
                fcntl.flock(self.handle, fcntl.LOCK_UN)
                os.close(self.handle)
            else:
                win32event.ReleaseMutex(self.handle)
                self.handle.Close()
            self.handle = None
            _held_by_thread.names.remove(self.name)
