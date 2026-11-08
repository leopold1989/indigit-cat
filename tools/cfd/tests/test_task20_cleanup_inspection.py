"""Fail-closed cleanup inspection on simulated cgroup and unit readbacks."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import contracts, linux_job
from tools.cfd.task20_protocol import Deadline


class CleanupInspectionTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        run = str(uuid.uuid4())
        nonce = uuid.UUID(run).hex
        self.unit = 'cfdjob' + nonce + '.service'
        self.group_name = '/sys/fs/cgroup/cfdr2' + nonce + '.slice/' + self.unit + '/supervisor'
        self.group = self.local_path(self.group_name)
        self.parent = self.group.parent
        self.group.mkdir(parents=True)
        self.write_cgroup(self.parent)
        self.write_cgroup(self.group)
        boot = self.local_path('/proc/sys/kernel/random/boot_id')
        boot.parent.mkdir(parents=True)
        boot.write_text('fixture-boot', encoding='ascii')
        self.owner = {'event': 'owner', 'jobId': str(uuid.uuid4()), 'runId': run, 'generation': 0,
                      'nonce': str(uuid.uuid4()), 'uid': 61234, 'sessionId': 1, 'pid': 123,
                      'startTicks': 456, 'pgid': 1, 'bootId': 'fixture-boot',
                      'cgroupPath': self.group_name, 'cgroupInode': self.group.stat().st_ino,
                      'unitName': self.unit, 'unitInvocationId': 'fixture-invocation',
                      'storage': {}, 'confinement': {}}
        self.raw = b'InvocationID=fixture-invocation\nActiveState=inactive\nControlGroup=\nLoadState=loaded\n'

    def local_path(self, value: str) -> Path:
        return self.root / str(value).lstrip('/')

    @staticmethod
    def write_cgroup(group: Path, events: str = 'populated 0\nfrozen 0\n') -> None:
        (group / 'cgroup.events').write_text(events, encoding='ascii')
        (group / 'cgroup.procs').write_text('', encoding='ascii')

    def inspect(self, *, raw: bytes | None = None, deadline=None, pulse=None, query=None):
        if deadline is None:
            deadline = Deadline(time.monotonic() + 5, 0)
        if query is None:
            query = lambda _args: self.raw if raw is None else raw
        with patch.object(linux_job, 'Path', side_effect=self.local_path), \
                patch.object(linux_job, 'process_identity', side_effect=FileNotFoundError('original birth gone')):
            return linux_job.inspect_native_cleanup(self.owner, {'nonce': self.owner['nonce']}, self.owner,
                query=query, deadline=deadline, pulse=pulse)

    def test_public_cleanup_fails_before_unbounded_stdin_and_unowned_query(self) -> None:
        job = self.root / 'job.json'
        job.write_bytes(b'{}')
        for arguments in ([], ['--job', str(job)]):
            with self.subTest(arguments=arguments):
                stdin = Mock()
                stdin.buffer.read.side_effect = AssertionError('unbounded stdin read')
                with patch.object(sys, 'argv', ['linux_job.py', 'cleanup', *arguments]), \
                        patch.object(sys, 'stdin', stdin), \
                        patch.object(linux_job, '_emit') as emit, \
                        patch.object(linux_job, 'inspect_native_cleanup') as inspect, \
                        patch('tools.cfd.contracts.parse_document', return_value={}), \
                        patch.object(linux_job, 'runtime_binding', return_value={}), \
                        patch('tools.cfd.task20_authority.read_runtime_policy', return_value={}), \
                        patch('tools.cfd.task20_configuration.load_configuration', return_value={}), \
                        patch('tools.cfd.task20_configuration.verify_dependencies'):
                    result = linux_job.runtime_main()
                self.assertEqual(result, 3)
                self.assertEqual(emit.call_args.args[0]['code'], 'RuntimeBlocked')
                self.assertIn('accounted', emit.call_args.args[0]['reason'])
                stdin.buffer.read.assert_not_called()
                inspect.assert_not_called()

    def test_public_cleanup_exits_while_the_original_input_pipe_remains_open(self) -> None:
        child = subprocess.Popen([sys.executable, str(Path(linux_job.__file__).resolve()), 'cleanup'],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            code = child.wait(timeout=5)
            report = contracts.strict_json(child.stdout.read())
            self.assertEqual((code, report['code']), (3, 'RuntimeBlocked'))
            self.assertIn('accounted', report['reason'])
            self.assertEqual(child.stderr.read(), b'')
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=2)
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None:
                    stream.close()

    def test_empty_original_tree_with_nested_group_is_observed(self) -> None:
        child = self.parent / 'nested'
        child.mkdir()
        self.write_cgroup(child)
        result = self.inspect()
        self.assertTrue(result['controlledEmpty'])
        self.assertTrue(result['groupEmpty'])
        self.assertEqual(result['signalsSent'], 0)

    def test_duplicate_missing_or_malformed_unit_properties_do_not_prove_cleanup(self) -> None:
        cases = (self.raw + b'InvocationID=fixture-invocation\n',
                 self.raw.replace(b'ActiveState=inactive\n', b''),
                 self.raw + b'not-a-property\n',
                 self.raw + b'Unexpected=value\n',
                 self.raw + b'\xff\n',
                 self.raw.replace(b'ControlGroup=\n', b'ControlGroup=/foreign\n'))
        for raw in cases:
            with self.subTest(raw=raw[-40:]):
                with self.assertRaises(contracts.ContractError) as caught:
                    self.inspect(raw=raw)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        missing_invocation = self.raw.replace(b'InvocationID=fixture-invocation\n', b'InvocationID=\n')
        self.assertFalse(self.inspect(raw=missing_invocation)['controlledEmpty'])

    def test_duplicate_missing_or_invalid_populated_does_not_prove_cleanup(self) -> None:
        for events in ('populated 1\npopulated 0\n', 'frozen 0\n', 'populated 2\n',
                       'populated no\n', 'populated 0 extra\n'):
            with self.subTest(events=events):
                (self.group / 'cgroup.events').write_text(events, encoding='ascii')
                with self.assertRaises(contracts.ContractError) as caught:
                    self.inspect()
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_parent_population_must_also_be_empty(self) -> None:
        self.write_cgroup(self.parent, 'populated 1\nfrozen 0\n')
        self.assertFalse(self.inspect()['controlledEmpty'])

    def test_malformed_owner_identity_cannot_authorize_empty_cleanup(self) -> None:
        original = self.owner.copy()
        cases = (('uid', -1), ('uid', True), ('uid', 0xffffffff), ('pid', 0),
                 ('pid', True), ('startTicks', -1), ('startTicks', True),
                 ('cgroupInode', float(original['cgroupInode'])), ('cgroupInode', 0),
                 ('bootId', ''), ('unitInvocationId', ''), ('cgroupPath', None))
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.owner = dict(original, **{key: value})
                with self.assertRaises(contracts.ContractError) as caught:
                    self.inspect()
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.owner = original

    def test_unreadable_original_group_cannot_prove_cleanup(self) -> None:
        original_lstat = Path.lstat

        def lstat(path: Path, *args, **kwargs):
            if path == self.group:
                raise PermissionError('fixture unreadable group')
            return original_lstat(path, *args, **kwargs)

        with patch.object(Path, 'lstat', autospec=True, side_effect=lstat), \
                self.assertRaises(contracts.ContractError) as caught:
            self.inspect()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_replaced_or_disappeared_original_during_events_read_is_not_empty_proof(self) -> None:
        original_read = Path.read_text
        for change in ('parent', 'supervisor', 'disappear'):
            with self.subTest(change=change):
                changed = False
                saved = self.root / ('saved-' + change)

                def read_text(path: Path, *args, **kwargs):
                    nonlocal changed
                    result = original_read(path, *args, **kwargs)
                    if path == self.group / 'cgroup.events' and not changed:
                        changed = True
                        if change == 'parent':
                            self.parent.rename(saved)
                            self.parent.mkdir()
                            self.write_cgroup(self.parent)
                            (saved / 'supervisor').rename(self.group)
                        else:
                            self.group.rename(saved)
                            if change == 'supervisor':
                                self.group.mkdir()
                                self.write_cgroup(self.group)
                    return result

                try:
                    with patch.object(Path, 'read_text', autospec=True, side_effect=read_text), \
                            self.assertRaises(contracts.ContractError) as caught:
                        self.inspect()
                    self.assertTrue(changed)
                    self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                finally:
                    if changed:
                        if change == 'parent':
                            self.group.rename(saved / 'supervisor')
                            self.parent.rename(self.root / 'replaced-parent')
                            saved.rename(self.parent)
                        else:
                            if self.group.exists():
                                self.group.rename(self.root / 'replaced-supervisor')
                            saved.rename(self.group)

    def test_cutoff_crossed_during_events_read_is_not_empty_proof(self) -> None:
        class Cutoff:
            expired = False

            def remaining(self, _now):
                if self.expired:
                    raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture cutoff')
                return 1.0

        cutoff = Cutoff()
        original_read = Path.read_text

        def read_text(path: Path, *args, **kwargs):
            result = original_read(path, *args, **kwargs)
            if path == self.group / 'cgroup.events':
                cutoff.expired = True
            return result

        with patch.object(Path, 'read_text', autospec=True, side_effect=read_text), \
                self.assertRaises(contracts.ContractError) as caught:
            self.inspect(deadline=cutoff)
        self.assertTrue(cutoff.expired)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')

    def test_cancellation_during_events_read_is_not_empty_proof(self) -> None:
        original_read = Path.read_text
        interrupted = False

        def read_text(path: Path, *args, **kwargs):
            nonlocal interrupted
            result = original_read(path, *args, **kwargs)
            if path == self.group / 'cgroup.events':
                interrupted = True
            return result

        def pulse():
            if interrupted:
                raise contracts.ContractError('Cancelled', '', 'fixture cancellation')

        with patch.object(Path, 'read_text', autospec=True, side_effect=read_text), \
                self.assertRaises(contracts.ContractError) as caught:
            self.inspect(pulse=pulse)
        self.assertTrue(interrupted)
        self.assertEqual(caught.exception.code, 'Cancelled')

    def test_cleanup_query_is_admitted_by_the_original_helper_argv_inventory(self) -> None:
        from tools.cfd.task20_helper_protocol import validate_helper_argv
        from tools.cfd.task20_protocol import Owner

        owner = Owner(self.owner['jobId'], self.owner['runId'], self.owner['generation'], self.owner['nonce'])
        calls = []

        def query(argv):
            validate_helper_argv(owner, argv)
            calls.append(argv)
            return self.raw

        self.assertTrue(self.inspect(query=query)['controlledEmpty'])
        self.assertEqual(calls, [[
            '/usr/bin/systemctl', 'show', self.unit, '--property=InvocationID',
            '--property=ActiveState', '--property=ControlGroup', '--property=LoadState',
        ]])

    def test_cutoff_crossed_by_query_is_not_empty_proof(self) -> None:
        class Cutoff:
            expired = False

            def remaining(self, _now):
                if self.expired:
                    raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture cutoff')
                return 1.0

        cutoff = Cutoff()

        def query(_argv):
            cutoff.expired = True
            return self.raw

        with self.assertRaises(contracts.ContractError) as caught:
            self.inspect(deadline=cutoff, query=query)
        self.assertTrue(cutoff.expired)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')

    def test_unaccounted_query_and_missing_original_deadline_are_blocked(self) -> None:
        with patch.object(linux_job, 'Path', side_effect=self.local_path), \
                patch.object(linux_job.subprocess, 'run') as launch:
            with self.assertRaises(contracts.ContractError) as caught:
                linux_job.inspect_native_cleanup(self.owner, {'nonce': self.owner['nonce']}, self.owner,
                                                 deadline=Deadline(time.monotonic() + 5, 0))
            self.assertEqual(caught.exception.code, 'RuntimeBlocked')
            launch.assert_not_called()
            with self.assertRaises(contracts.ContractError) as caught:
                linux_job.inspect_native_cleanup(self.owner, {'nonce': self.owner['nonce']}, self.owner,
                                                 query=lambda _args: self.fail('unbounded query'))
            self.assertEqual(caught.exception.code, 'RuntimeBlocked')


if __name__ == '__main__':
    unittest.main()
