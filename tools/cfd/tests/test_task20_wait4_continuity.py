"""Pre-reap continuity comparisons that do not require Linux wait4."""
from __future__ import annotations

import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.cfd import task20_wait4
from tools.cfd.contracts import ContractError
from tools.cfd.task20_protocol import Deadline
from tools.cfd.task20_wait4 import DirectChildWait4, reap_continuity


class ReapContinuityTests(unittest.TestCase):
    def birth(self) -> dict:
        return {'startTicks': 7, 'cgroupInode': 9, 'executableSha256': 'a' * 64}

    def test_matching_sample_is_unchanged(self) -> None:
        observed = reap_continuity(self.birth(), {
            'startTicks': 7, 'cgroupInode': 9, 'executableSha256': 'a' * 64})
        self.assertEqual(observed, {
            'birthContinuity': 'unchanged', 'cgroupContinuity': 'unchanged',
            'executableContinuity': 'unchanged'})

    def test_absent_proc_is_unavailable(self) -> None:
        self.assertEqual(reap_continuity(self.birth(), None), {
            'birthContinuity': 'unavailable', 'cgroupContinuity': 'unavailable',
            'executableContinuity': 'unavailable'})

    def test_missing_reading_is_not_a_match_or_a_change(self) -> None:
        observed = reap_continuity(self.birth(), {
            'startTicks': 7, 'cgroupInode': None, 'executableSha256': 'b' * 64})
        self.assertEqual(observed['birthContinuity'], 'unchanged')
        self.assertEqual(observed['cgroupContinuity'], 'unavailable')
        self.assertEqual(observed['executableContinuity'], 'changed')

    def test_bool_does_not_count_as_the_same_integer(self) -> None:
        birth = self.birth()
        birth['startTicks'] = 1
        birth['cgroupInode'] = 1
        observed = reap_continuity(birth, {
            'startTicks': True, 'cgroupInode': True, 'executableSha256': 'a' * 64})
        self.assertEqual(observed['birthContinuity'], 'changed')
        self.assertEqual(observed['cgroupContinuity'], 'changed')
        self.assertEqual(observed['executableContinuity'], 'unchanged')


class WaitIdStateTests(unittest.TestCase):
    def flags(self):
        return (patch.object(task20_wait4.os, 'WEXITED', 1, create=True),
                patch.object(task20_wait4.os, 'WNOHANG', 1, create=True),
                patch.object(task20_wait4.os, 'WNOWAIT', 1, create=True),
                patch.object(task20_wait4.os, 'P_PID', 1, create=True))

    def test_unreaped_exit_does_not_need_proc(self) -> None:
        def proc(_pid: int) -> str:
            raise AssertionError('proc was read after waitid already saw the exit')

        flags = self.flags()
        with flags[0], flags[1], flags[2], flags[3], \
                patch.object(task20_wait4.os, 'waitid', return_value=object(), create=True), \
                patch.object(task20_wait4, '_proc_state', side_effect=proc):
            self.assertEqual(task20_wait4._child_state(42), 'zombie')

    def test_running_waitid_uses_proc_state(self) -> None:
        flags = self.flags()
        with flags[0], flags[1], flags[2], flags[3], \
                patch.object(task20_wait4.os, 'waitid', return_value=None, create=True), \
                patch.object(task20_wait4, '_proc_state', return_value='alive'):
            self.assertEqual(task20_wait4._child_state(42), 'alive')

    def test_waitid_child_error_is_gone(self) -> None:
        def waitid(*_args):
            raise ChildProcessError('fixture')

        flags = self.flags()
        with flags[0], flags[1], flags[2], flags[3], \
                patch.object(task20_wait4.os, 'waitid', side_effect=waitid, create=True):
            self.assertEqual(task20_wait4._child_state(42), 'gone')

    def test_missing_waitid_uses_proc_state(self) -> None:
        with patch.object(task20_wait4.os, 'waitid', None, create=True), \
                patch.object(task20_wait4, '_proc_state', return_value='zombie'):
            self.assertEqual(task20_wait4._child_state(42), 'zombie')


class PreReapPollTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sha = 'a' * 64
        self.observed = DirectChildWait4.__new__(DirectChildWait4)
        self.observed.deadline = Deadline(time.monotonic() + 30, 0)
        self.observed.child = SimpleNamespace(args=['fixture'], pid=42, returncode=None)
        self.observed._birth = {
            'pid': 42, 'startTicks': 7, 'bootId': 'boot', 'uid': 1, 'parentPid': 2,
            'cgroupPath': '/sys/fs/cgroup/fixture', 'cgroupInode': 9,
            'cgroupScope': 'sampled-at-bind', 'executableSha256': self.sha,
            'executableScope': 'sampled-at-bind',
        }
        self.observed._receipt = None
        self.observed._failure = None
        self.observed._continuity = None
        self.sample_calls = 0
        self.state_calls = 0

    def run_poll(self, state: str, sample: dict | None, *, reaped: bool = True):
        usage = SimpleNamespace(ru_utime=.1, ru_stime=.2)
        result = (42, 0, usage) if reaped else (0, 0, None)

        def child_state(_pid: int) -> str:
            self.state_calls += 1
            return state

        def read_sample(*_args):
            self.sample_calls += 1
            return sample

        with patch.object(task20_wait4, '_child_state', side_effect=child_state), \
                patch.object(task20_wait4, '_read_reap_sample', side_effect=read_sample), \
                patch.object(task20_wait4.os, 'WNOHANG', 1, create=True), \
                patch.object(task20_wait4.os, 'wait4', return_value=result, create=True) as wait4, \
                patch.object(task20_wait4.os, 'waitstatus_to_exitcode', return_value=0, create=True):
            self.wait4 = wait4
            try:
                return self.observed.poll()
            except ContractError as error:
                return error

    def test_cgroup_change_is_reaped_without_a_receipt(self) -> None:
        error = self.run_poll('zombie', {
            'startTicks': 7, 'cgroupInode': 10, 'executableSha256': self.sha})
        self.assertIsInstance(error, ContractError)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(error.reason, 'Native child cgroup inode changed before reap')
        self.wait4.assert_called_once()
        self.assertEqual(self.sample_calls, 1)
        self.assertEqual(self.observed.child.returncode, 0)
        self.assertIsNone(self.observed._receipt)
        with self.assertRaises(ContractError):
            self.observed.receipt()
        self.assertEqual(self.observed.continuity()['cgroupContinuity'], 'changed')
        self.assertEqual(self.observed.continuity()['executableContinuity'], 'unchanged')

    def test_birth_change_rejects_without_a_receipt(self) -> None:
        error = self.run_poll('zombie', {
            'startTicks': 8, 'cgroupInode': 9, 'executableSha256': self.sha})
        self.assertIsInstance(error, ContractError)
        self.assertEqual(error.reason, 'Native child birth changed before reap')
        self.assertIsNone(self.observed._receipt)
        self.assertEqual(self.observed.child.returncode, 0)

    def test_executable_change_keeps_the_bind_hash(self) -> None:
        code = self.run_poll('zombie', {
            'startTicks': 7, 'cgroupInode': 9, 'executableSha256': 'b' * 64})
        self.assertEqual(code, 0)
        receipt = self.observed.receipt()
        self.assertEqual(receipt['executableSha256'], self.sha)
        self.assertEqual(receipt['executableScope'], 'sampled-at-bind')
        self.assertEqual(receipt['cgroupScope'], 'sampled-at-bind')
        self.assertNotIn('executableContinuity', receipt)
        self.assertNotIn('cgroupContinuity', receipt)
        self.assertEqual(self.observed.continuity(), {
            'birthContinuity': 'unchanged', 'cgroupContinuity': 'unchanged',
            'executableContinuity': 'changed'})
        self.assertEqual(self.observed.poll(), 0)
        self.assertEqual(self.state_calls, 1)

    def test_unreadable_zombie_fields_are_unavailable(self) -> None:
        code = self.run_poll('zombie', {
            'startTicks': 7, 'cgroupInode': None, 'executableSha256': None})
        self.assertEqual(code, 0)
        self.assertEqual(self.observed.continuity(), {
            'birthContinuity': 'unchanged', 'cgroupContinuity': 'unavailable',
            'executableContinuity': 'unavailable'})
        self.assertEqual(self.observed.receipt()['executableSha256'], self.sha)

    def test_proc_already_gone_does_not_read_a_sample(self) -> None:
        code = self.run_poll('gone', None)
        self.assertEqual(code, 0)
        self.assertEqual(self.sample_calls, 0)
        self.assertEqual(self.observed.continuity(), {
            'birthContinuity': 'unavailable', 'cgroupContinuity': 'unavailable',
            'executableContinuity': 'unavailable'})

    def test_live_child_is_not_sampled(self) -> None:
        code = self.run_poll('alive', {
            'startTicks': 7, 'cgroupInode': 99, 'executableSha256': 'b' * 64}, reaped=False)
        self.assertIsNone(code)
        self.assertEqual(self.sample_calls, 0)
        self.assertIsNone(self.observed.child.returncode)
        with self.assertRaises(ContractError) as caught:
            self.observed.continuity()
        self.assertEqual(caught.exception.reason, 'Native direct child continuity has not been sampled')

    def test_unbound_receipt_does_not_sample(self) -> None:
        self.observed._birth = {'pid': 42}
        code = self.run_poll('zombie', {'startTicks': 8, 'cgroupInode': 10, 'executableSha256': 'b' * 64})
        self.assertEqual(code, 0)
        self.assertEqual(self.state_calls, 0)
        self.assertEqual(self.sample_calls, 0)
        self.assertEqual(self.observed.receipt()['pid'], 42)
        self.assertNotIn('executableContinuity', self.observed.receipt())
