import ctypes
import threading
import time
from ctypes import wintypes
from pathlib import Path

import win32api
import win32con
import win32event
import win32file
import win32job
import win32pipe
import win32process

from .contracts import canonical
from .errors import LabError
from .files import seal
from .guard_wire import private_reflected, strict
from .native_process import observe
from .process_identity import process_identity
from .store_types import uid
from .windows_security import security_attributes
from .windows_spawn import create_suspended

METHODS = frozenset({'initialize', 'config/read', 'thread/start', 'mcpServerStatus/list', 'mcpServer/tool/call'})
NOTIFICATIONS = frozenset({'thread/started', 'mcpServer/startupStatus/updated',
    'mcpServer/event/stream/notification', 'mcpServer/oauthLogin/completed', 'account/gatewayOAuth/changed',
    'account/login/completed', 'account/rateLimits/updated', 'account/updated', 'configWarning', 'warning',
    'deprecationNotice', 'skills/changed', 'thread/status/changed', 'windows/worldWritableWarning',
    'remoteControl/status/changed'})


class NativeRpc:
    def __init__(self, argv, directory: Path, environment, tick, *, private=(), wall_s=120):
        self.argv, self.directory, self.environment, self.tick = argv, directory, environment, tick
        if not 6 <= wall_s <= 120:
            raise LabError('config_invalid', 'native RPC total wall bound must be 6..120 seconds')
        self.private, self.deadline = private, time.monotonic() + wall_s - 5
        self.job = self.process = self.thread = self.stdin = self.stdout = self.stderr = None
        self.handles, self.writers, self.identities, self.records = [], [], {}, []
        self.pending, self.errors = bytearray(), bytearray()
        self.read_bytes = self.sent_bytes = self.counter = 0
        self.current_method = None
        self.receipt = {'jobObjectName': 'Local\\VehicleLabRPC-' + uid(), 'createdSuspended': True,
                        'assignedBeforeResume': False, 'turnStartRequests': 0, 'complete': False}

    def __enter__(self):
        self.directory.mkdir(parents=True, exist_ok=False)
        try:
            self.job = win32job.CreateJobObject(security_attributes(), self.receipt['jobObjectName'])
            limits = win32job.QueryInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation)
            limits['BasicLimitInformation']['LimitFlags'] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
            limits['JobMemoryLimit'] = 2147483648
            win32job.SetInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation, limits)
            attributes = security_attributes()
            attributes.bInheritHandle = True
            self.stdout, out = win32pipe.CreatePipe(attributes, 262144)
            self.handles.extend([self.stdout, out])
            self.stderr, err = win32pipe.CreatePipe(attributes, 262144)
            self.handles.extend([self.stderr, err])
            inp, self.stdin = win32pipe.CreatePipe(attributes, 262144)
            self.handles.extend([inp, self.stdin])
            for handle in (self.stdout, self.stderr, self.stdin):
                win32api.SetHandleInformation(handle, win32con.HANDLE_FLAG_INHERIT, 0)
            seal(self.directory / 'app-server.spawn-intent.json', canonical(self.receipt | {'argv': self.argv}))
            self.process, self.thread, pid = create_suspended(self.argv, str(Path.cwd()), [out, err, inp],
                                                            self.job, environment=self.environment)
            if not win32job.IsProcessInJob(self.process, self.job):
                raise LabError('job_object_unavailable', 'interactive child is outside owned Job')
            self.receipt.update(process_identity(pid, int(self.process)))
            self.receipt.update(assignedBeforeResume=True, inheritedHandles=['stdout-pipe', 'stderr-pipe', 'stdin-pipe'],
                                jobMemoryBytes=2147483648)
            for handle in (out, err, inp):
                handle.Close()
                self.handles.remove(handle)
            observe(self.job, self.identities)
            self.tick()
            win32process.ResumeThread(self.thread)
            return self
        except (LabError, OSError, win32api.error) as error:
            self.__exit__(type(error), error, error.__traceback__)
            raise

    def check(self):
        self.tick()
        observe(self.job, self.identities)
        if time.monotonic() >= self.deadline:
            raise LabError('deadline_exceeded', 'native RPC wall deadline reached')

    def send(self, message):
        self.check()
        if 'method' in message and message['method'] not in METHODS | {'initialized'}:
            raise LabError('auth_forbidden', 'native RPC outbound method denied')
        if private_reflected(message, self.private):
            raise LabError('auth_forbidden', 'native RPC credential in outbound message')
        raw = canonical(message)
        self.sent_bytes += len(raw)
        if self.sent_bytes > 262144:
            raise LabError('resource_exhausted', 'native RPC stdin exceeds 256 KiB')
        failures = []
        pipe = self.stdin
        def write():
            try:
                if win32file.WriteFile(pipe, raw)[1] != len(raw):
                    failures.append('short-write')
            except win32api.error:
                failures.append('pipe-write-failed')
        writer = threading.Thread(target=write, name='vehicle-native-rpc-write')
        writer.start()
        self.writers.append(writer)
        writer.join(min(5, max(0, self.deadline - time.monotonic())))
        if writer.is_alive() or failures:
            raise LabError('recording_failed', 'native RPC bounded pipe write failed')
        self.records.append({'direction': 'sent', 'message': message})

    def drain(self, handle, *, max_bytes=65536):
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
            ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        available = wintypes.DWORD()
        if not kernel.PeekNamedPipe(int(handle), None, 0, None, ctypes.byref(available), None):
            if ctypes.get_last_error() == 109:
                return b''
            raise ctypes.WinError(ctypes.get_last_error())
        return win32file.ReadFile(handle, min(available.value, max_bytes))[1] if available.value else b''

    def message(self):
        while True:
            self.check()
            self.errors.extend(self.drain(self.stderr))
            if len(self.errors) > 1048576:
                raise LabError('resource_exhausted', 'native RPC stderr exceeds 1 MiB')
            if b'\n' in self.pending:
                line, _, remainder = self.pending.partition(b'\n')
                self.pending = bytearray(remainder)
                message = strict(bytes(line))
                if self.current_method == 'config/read' and 'method' not in message:
                    from .host_origin import project
                    message = ({'id': message.get('id'), 'result': project(message['result'])}
                               if 'result' in message else {'id': message.get('id'), 'error': {'message': 'config/read failed'}})
                if private_reflected(message, self.private):
                    raise LabError('auth_forbidden', 'native RPC credential reflection')
                record = message
                if 'method' in message:
                    from .host_rpc_notifications import projection
                    record = projection(message)
                self.records.append({'direction': 'received', 'message': record})
                return message
            chunk = self.drain(self.stdout)
            self.read_bytes += len(chunk)
            self.pending.extend(chunk)
            if self.read_bytes > 4194304 or len(self.pending) > 1048576:
                raise LabError('resource_exhausted', 'native RPC frame or total byte limit reached')
            if not chunk:
                if win32event.WaitForSingleObject(self.process, 0) == win32con.WAIT_OBJECT_0:
                    raise LabError('host_incompatible', 'native RPC exited before response')
                time.sleep(.01)

    def request(self, method: str, params):
        if method not in METHODS:
            raise LabError('auth_forbidden', 'native RPC method is outside no-turn control allowlist')
        self.counter += 1
        self.current_method = method
        self.send({'id': self.counter, 'method': method, 'params': params})
        for _ in range(256):
            message = self.message()
            if 'method' in message:
                if 'id' in message:
                    self.send({'id': message['id'], 'error': {'code': -32601, 'message': 'server request denied'}})
                    raise LabError('host_incompatible', 'native RPC requested an unapproved server action')
                if message['method'] not in NOTIFICATIONS:
                    raise LabError('host_incompatible', 'native RPC emitted an unregistered notification')
                from .host_rpc_notifications import projection, require_control
                require_control(projection(message))
                continue
            if type(message.get('id')) is not int or message['id'] != self.counter:
                raise LabError('host_incompatible', 'native RPC response id mismatch')
            if 'error' in message or 'result' not in message:
                raise LabError('host_incompatible', 'native RPC returned an error; original control receipt retained')
            return message['result']
        raise LabError('resource_exhausted', 'native RPC notification limit reached')

    def __exit__(self, _kind, error, _traceback):
        from .native_rpc_cleanup import close
        close(self, error)
