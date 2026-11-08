"""Single-owner Linux wait4 observation for one original direct child."""
from __future__ import annotations

import hashlib
import math
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time

from tools.cfd.contracts import ContractError, Record
from tools.cfd.task20_protocol import DeadlineGuard, TighteningDeadline


class DirectChildWait4:
    """Own one child's wait4; never also use Popen.poll/wait.

    The executable and cgroup are sampled only at bind.
    """

    def __init__(self, child: subprocess.Popen, expected_sha256: str, deadline: DeadlineGuard):
        if sys.platform != 'linux' or not hasattr(os, 'wait4') or not hasattr(os, 'pidfd_open'):
            raise ContractError('RuntimeBlocked', '', 'Linux wait4 and pidfd are required for native child accounting')
        if child.returncode is not None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native child was already reaped')
        if not isinstance(expected_sha256, str) or re.fullmatch('[0-9a-f]{64}', expected_sha256) is None:
            raise ContractError('InvalidType', '', 'Pinned native child executable SHA256 required')
        from tools.cfd.linux_job import process_identity

        self.child = child
        self.deadline = deadline
        self._receipt: Record | None = None
        self._failure: ContractError | None = None
        deadline.remaining(time.monotonic())
        try:
            self._pidfd = os.pidfd_open(child.pid)
        except OSError as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cannot pin native direct child') from exc
        try:
            before = process_identity(child.pid)
            proc = Path('/proc') / str(child.pid)
            raw_stat = (proc / 'stat').read_text(encoding='ascii')
            fields = raw_stat[raw_stat.rindex(')') + 2:].split()
            if int(fields[1]) != os.getpid():
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native child is not owned by this parent')
            hasher = hashlib.sha256()
            with (proc / 'exe').open('rb') as executable:
                opened = os.fstat(executable.fileno())
                while chunk := executable.read(131072):
                    deadline.remaining(time.monotonic())
                    hasher.update(chunk)
                after = os.fstat(executable.fileno())
            named = (proc / 'exe').stat()
            deadline.remaining(time.monotonic())
            if (before != process_identity(child.pid)
                    or (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns)
                       != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                    or (opened.st_dev, opened.st_ino) != (named.st_dev, named.st_ino)
                    or hasher.hexdigest() != expected_sha256):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native child birth or executable changed')
            self._birth = {
                'pid': before.pid, 'startTicks': before.start_ticks, 'bootId': before.boot_id,
                'uid': before.uid, 'parentPid': os.getpid(), 'cgroupPath': before.cgroup_path,
                'cgroupInode': before.cgroup_inode, 'cgroupScope': 'sampled-at-bind',
                'executableSha256': expected_sha256, 'executableScope': 'sampled-at-bind',
            }
        except (OSError, ValueError, ContractError) as exc:
            os.close(self._pidfd)
            if isinstance(exc, ContractError):
                raise
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cannot bind native child birth and executable') from exc

    def __enter__(self) -> DirectChildWait4:
        return self

    def identity(self) -> Record:
        """Return the identity and executable sampled when the child was bound."""
        return dict(self._birth)

    def poll(self) -> int | None:
        if self._failure is not None:
            raise self._failure
        self.deadline.remaining(time.monotonic())
        if self._receipt is not None:
            return self.child.returncode
        if self.child.returncode is not None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native child was reaped outside its wait4 owner')
        try:
            pid, status, usage = os.wait4(self.child.pid, os.WNOHANG)
        except ChildProcessError as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native child wait4 is unavailable') from exc
        if pid == 0:
            self.deadline.remaining(time.monotonic())
            return None
        if pid != self.child.pid:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native wait4 returned a different child')
        self.child.returncode = os.waitstatus_to_exitcode(status)
        user_s, system_s = usage.ru_utime, usage.ru_stime
        if (any(not math.isfinite(number) or number < 0 for number in (user_s, system_s))
                or not math.isfinite(user_s + system_s)):
            self._failure = ContractError('QualityOrResourceIncomplete', '', 'Invalid native wait4 CPU usage')
            raise self._failure
        self._receipt = {
            'kind': 'linux-wait4-direct-child', **self._birth,
            'exit': self.child.returncode, 'user_s': user_s, 'system_s': system_s,
            'total_s': user_s + system_s, 'cpuScope': 'child-and-waited-descendants',
        }
        self.deadline.remaining(time.monotonic())
        return self.child.returncode

    def signal_owned(self, signum: int, cutoff: DeadlineGuard) -> bool:
        """Signal only the pidfd-bound direct child; this does not prove descendant cleanup."""
        if not isinstance(signum, int) or isinstance(signum, bool) or signum not in (signal.SIGTERM, signal.SIGKILL):
            raise ContractError('InvalidType', '', 'Only the original helper TERM/KILL signals are allowed')
        if self._pidfd < 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original helper pidfd is closed')
        if not hasattr(signal, 'pidfd_send_signal'):
            raise ContractError('RuntimeBlocked', '', 'Pidfd-bound helper signaling is unavailable')
        def check() -> None:
            now = time.monotonic()
            self.deadline.remaining(now)
            cutoff.remaining(now)

        check()
        code = self.poll()
        check()
        if code is not None:
            return False
        try:
            signal.pidfd_send_signal(self._pidfd, signum)
        except ProcessLookupError:
            code = self.poll()
            check()
            if code is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original helper disappeared before wait4')
            return False
        except OSError as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cannot signal the original pidfd-bound helper') from exc
        check()
        return True

    def wait(self, timeout: float) -> int:
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout < 0:
            raise ContractError('InvalidType', '', 'Finite nonnegative native child wait required')
        now = time.monotonic()
        self.deadline.remaining(now)
        end = now + timeout
        while True:
            self.deadline.remaining(time.monotonic())
            code = self.poll()
            now = time.monotonic()
            original_remaining = self.deadline.remaining(now)
            if code is not None:
                if timeout > 0 and now >= end:
                    raise subprocess.TimeoutExpired(self.child.args, timeout)
                return code
            remaining = min(end - now, original_remaining)
            if remaining <= 0:
                raise subprocess.TimeoutExpired(self.child.args, timeout)
            if isinstance(self.deadline, TighteningDeadline):
                remaining = min(.05, remaining)
            select.select([self._pidfd], [], [], remaining)

    def receipt(self) -> Record:
        if self._failure is not None:
            raise self._failure
        if self._receipt is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native direct child has not been reaped')
        return dict(self._receipt)

    def __exit__(self, *_args) -> None:
        os.close(self._pidfd)
        self._pidfd = -1
