"""Seal-origin accounting checks; root ownership is simulated on temporary files."""
from __future__ import annotations

from pathlib import Path
import os
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.cfd import contracts, task20_manager as manager
from tools.cfd.task20_protocol import Deadline


def origin(observed_at: float) -> bytes:
    return contracts.encoded({
        'jobId': 'fixture-job', 'runId': 'fixture-run', 'generation': 0, 'nonce': 'fixture-nonce',
        'bootId': 'fixture-boot', 'timeNamespaceInode': 12, 'guestDeadline_s': 1000000.0,
        'sourceManifestSha256': 'a' * 64, 'rootBindingSha256': 'b' * 64,
        'nativeOwner': {'pid': 42, 'startTicks': 123, 'unitInvocationId': 'fixture-invocation'},
        'fdAdmission': {'stdio': {'0': 'pipe:[1]', '1': 'pipe:[2]', '2': 'pipe:[3]'},
                        'mountNamespaceInode': 34, 'unitReadback': {'MainPID': '42'},
                        'rootParent': '/fixture', 'payloadDevice': 56, 'readAt_s': observed_at},
    })


class SealOriginIdentityTests(unittest.TestCase):
    def test_owner_change_is_rejected_by_real_observation_builder(self) -> None:
        owner = {'pid': 42, 'startTicks': 123, 'uid': 61234, 'bootId': 'fixture-boot',
                 'cgroupPath': '/fixture/supervisor', 'cgroupInode': 34,
                 'unitInvocationId': 'fixture-invocation'}
        for key in owner:
            with self.subTest(field=key):
                observed = dict(owner, **{key: 'different'})
                with patch.object(manager, 'unit_identity', return_value=observed):
                    with self.assertRaises(contracts.ContractError) as caught:
                        manager.seal_origin_bytes(None, {}, {}, owner, 'b' * 64,
                                                  Deadline(time.monotonic() + 10, 0))
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')


@unittest.skipUnless(sys.platform == 'linux', 'Linux file descriptors and flags are required')
class SealOriginPersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='task20-seal-origin-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)
        self.config = SimpleNamespace(parent=str(self.root), external_bytes=100000, file_bytes=100000,
                                      manager_log_bytes=100000, directory_bytes=16384, block_bytes=4096)
        self.deadline = Deadline(time.monotonic() + 10, 0)

    def persist(self, prepared: bytes, observed: bytes) -> int:
        real_lstat = Path.lstat

        def fixture_lstat(path, *args, **kwargs):
            entry = real_lstat(path, *args, **kwargs)
            if path == self.root:
                return SimpleNamespace(st_uid=0, st_mode=entry.st_mode, st_size=entry.st_size)
            return entry

        with patch.object(Path, 'lstat', fixture_lstat), \
                patch.object(os, 'getuid', return_value=0), \
                patch.object(manager, 'seal_origin_bytes', return_value=observed) as recheck:
            written = manager.persist_seal_origin(
                self.config, {}, {}, {}, 'b' * 64, self.deadline, precharged_origin=prepared)
        recheck.assert_called_once()
        return written

    def persist_payload(self, body: dict, prepared: bytes) -> int:
        real_lstat = Path.lstat

        def fixture_lstat(path, *args, **kwargs):
            entry = real_lstat(path, *args, **kwargs)
            return SimpleNamespace(st_uid=0, st_mode=entry.st_mode, st_size=entry.st_size) if path == self.root else entry

        with patch.object(Path, 'lstat', fixture_lstat), patch.object(os, 'getuid', return_value=0):
            return manager.persist_payload_exit(self.config, body, self.deadline,
                                                precharged_payload=prepared)

    def append_stderr(self, raw: bytes, previous: dict | None = None, *, final_stat_delay: float = 0) -> dict:
        real_lstat, real_fstat = Path.lstat, os.fstat
        stats = 0

        def fixture_lstat(path, *args, **kwargs):
            entry = real_lstat(path, *args, **kwargs)
            return SimpleNamespace(st_uid=0, st_mode=entry.st_mode, st_size=entry.st_size) if path == self.root else entry

        def fixture_fstat(fd):
            nonlocal stats
            entry = real_fstat(fd)
            stats += 1
            if stats == 2 and final_stat_delay:
                time.sleep(final_stat_delay)
            return SimpleNamespace(st_uid=0, st_mode=entry.st_mode, st_nlink=entry.st_nlink,
                                   st_size=entry.st_size, st_dev=entry.st_dev, st_ino=entry.st_ino)

        with patch.object(Path, 'lstat', fixture_lstat), patch.object(os, 'getuid', return_value=0), \
                patch.object(os, 'fstat', side_effect=fixture_fstat):
            return manager.append_manager_stderr(self.config, raw, self.deadline, previous=previous)

    def test_persists_exact_precharged_bytes_after_later_observation(self) -> None:
        prepared, observed = origin(9.9), origin(10.0)
        self.assertNotEqual(len(prepared), len(observed))
        written = self.persist(prepared, observed)
        self.assertEqual(written, len(prepared))
        self.assertEqual((self.root / 'seal-origin.json').read_bytes(), prepared)

    def test_late_origin_fsync_is_not_reported_as_success(self) -> None:
        outer = self.root
        prepared = origin(9.9)
        original_fsync = os.fsync
        for expire_at in (1, 2):
            with self.subTest(expire_at=expire_at):
                self.root = outer / str(expire_at)
                self.root.mkdir(mode=0o700)
                self.config.parent = str(self.root)
                self.deadline = Deadline(15.0, 0)
                now, calls = [10.0], []

                def fsync(fd):
                    original_fsync(fd)
                    calls.append(fd)
                    if len(calls) == expire_at:
                        now[0] = 15.0

                with patch.object(manager.time, 'monotonic', side_effect=lambda: now[0]), \
                        patch.object(manager.os, 'fsync', side_effect=fsync):
                    with self.assertRaises(contracts.ContractError) as caught:
                        self.persist(prepared, origin(10.0))
                self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                self.assertEqual(len(calls), expire_at)
                self.assertEqual((self.root / 'seal-origin.json').read_bytes(), prepared)

    def test_external_writes_do_not_begin_after_late_directory_open(self) -> None:
        outer = self.root
        prepared = origin(9.9)
        body = {'event': 'fixture'}
        for name, operation in (
                ('seal-origin.json', lambda: self.persist(prepared, origin(10.0))),
                ('native-payload-exit.json', lambda: self.persist_payload(body, contracts.encoded(body))),
                ('manager.stderr', lambda: self.append_stderr(b'next'))):
            with self.subTest(path=name):
                self.root = outer / name
                self.root.mkdir(mode=0o700)
                self.config.parent = str(self.root)
                self.deadline = Deadline(15.0, 0)
                now = [10.0]
                original_open = os.open

                def open_directory_late(path, flags, *args, **kwargs):
                    fd = original_open(path, flags, *args, **kwargs)
                    if path == self.root:
                        now[0] = 15.0
                    return fd

                with patch.object(manager.time, 'monotonic', side_effect=lambda: now[0]), \
                        patch.object(manager.os, 'open', side_effect=open_directory_late):
                    with self.assertRaises(contracts.ContractError) as caught:
                        operation()
                self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                self.assertFalse((self.root / name).exists())

    def test_late_external_write_does_not_start_fsync(self) -> None:
        outer = self.root
        prepared = origin(9.9)
        body = {'event': 'fixture'}
        for name, raw, operation in (
                ('seal-origin.json', prepared, lambda: self.persist(prepared, origin(10.0))),
                ('native-payload-exit.json', contracts.encoded(body),
                 lambda: self.persist_payload(body, contracts.encoded(body))),
                ('manager.stderr', b'next', lambda: self.append_stderr(b'next'))):
            with self.subTest(path=name):
                self.root = outer / name
                self.root.mkdir(mode=0o700)
                self.config.parent = str(self.root)
                self.deadline = Deadline(15.0, 0)
                now = [10.0]
                original_write = os.write

                def write_late(fd, data):
                    written = original_write(fd, data)
                    now[0] = 15.0
                    return written

                with patch.object(manager.time, 'monotonic', side_effect=lambda: now[0]), \
                        patch.object(manager.os, 'write', side_effect=write_late), \
                        patch.object(manager.os, 'fsync') as fsync:
                    with self.assertRaises(contracts.ContractError) as caught:
                        operation()
                self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                fsync.assert_not_called()
                self.assertEqual((self.root / name).read_bytes(), raw)

    def test_late_external_close_is_not_reported_as_success(self) -> None:
        outer = self.root
        prepared = origin(9.9)
        body = {'event': 'fixture'}
        for name, raw, operation in (
                ('seal-origin.json', prepared, lambda: self.persist(prepared, origin(10.0))),
                ('native-payload-exit.json', contracts.encoded(body),
                 lambda: self.persist_payload(body, contracts.encoded(body))),
                ('manager.stderr', b'next', lambda: self.append_stderr(b'next'))):
            with self.subTest(path=name):
                self.root = outer / name
                self.root.mkdir(mode=0o700)
                self.config.parent = str(self.root)
                self.deadline = Deadline(15.0, 0)
                now, closed = [10.0], []
                original_close = os.close

                def close_late(fd):
                    original_close(fd)
                    closed.append(fd)
                    now[0] = 15.0

                with patch.object(manager.time, 'monotonic', side_effect=lambda: now[0]), \
                        patch.object(manager.os, 'close', side_effect=close_late):
                    with self.assertRaises(contracts.ContractError) as caught:
                        operation()
                self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                self.assertEqual(len(closed), 2)
                self.assertEqual((self.root / name).read_bytes(), raw)

    def test_rejects_changed_identity_or_admission_before_writing(self) -> None:
        prepared = origin(9.9)
        for label, path, replacement in (
                ('unit', ('nativeOwner', 'unitInvocationId'), 'replacement'),
                ('boot', ('bootId',), 'replacement'),
                ('clock namespace', ('timeNamespaceInode',), 99),
                ('descriptor', ('fdAdmission', 'stdio', '0'), 'pipe:[99]'),
                ('unit readback', ('fdAdmission', 'unitReadback', 'MainPID'), '99'),
                ('mount namespace', ('fdAdmission', 'mountNamespaceInode'), 99),
                ('payload device', ('fdAdmission', 'payloadDevice'), 99),
                ('root binding', ('rootBindingSha256',), 'c' * 64)):
            with self.subTest(field=label):
                current = contracts.strict_json(origin(10.0))
                node = current
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = replacement
                with self.assertRaises(contracts.ContractError) as caught:
                    self.persist(prepared, contracts.encoded(current))
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertFalse((self.root / 'seal-origin.json').exists())

    def test_rejects_observation_time_going_backwards(self) -> None:
        with self.assertRaises(contracts.ContractError) as caught:
            self.persist(origin(10.0), origin(9.9))
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertFalse((self.root / 'seal-origin.json').exists())

    def test_recheck_failure_does_not_create_origin(self) -> None:
        real_lstat = Path.lstat

        def fixture_lstat(path, *args, **kwargs):
            entry = real_lstat(path, *args, **kwargs)
            return SimpleNamespace(st_uid=0, st_mode=entry.st_mode, st_size=entry.st_size) if path == self.root else entry

        failure = contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture unit disappeared')
        with patch.object(Path, 'lstat', fixture_lstat), \
                patch.object(os, 'getuid', return_value=0), \
                patch.object(manager, 'seal_origin_bytes', side_effect=failure):
            with self.assertRaises(contracts.ContractError) as caught:
                manager.persist_seal_origin(self.config, {}, {}, {}, 'b' * 64, self.deadline,
                                            precharged_origin=origin(9.9))
        self.assertIs(caught.exception, failure)
        self.assertFalse((self.root / 'seal-origin.json').exists())

    def test_rejects_precharged_bytes_over_external_partition(self) -> None:
        prepared = origin(9.9)
        self.config.external_bytes = len(prepared) - 1
        with self.assertRaises(contracts.ContractError) as caught:
            self.persist(prepared, origin(10.0))
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertFalse((self.root / 'seal-origin.json').exists())

    def test_rejects_external_inventory_overflow(self) -> None:
        prepared = origin(9.9)
        (self.root / 'existing').write_bytes(b'x' * 20)
        self.config.external_bytes = len(prepared) + 19
        with self.assertRaises(contracts.ContractError) as caught:
            self.persist(prepared, origin(10.0))
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertFalse((self.root / 'seal-origin.json').exists())

    def test_payload_exit_rejects_external_inventory_overflow(self) -> None:
        body = {'event': 'fixture'}
        (self.root / 'existing').write_bytes(b'x' * 20)
        self.config.external_bytes = len(contracts.encoded(body)) + 19
        with self.assertRaises(contracts.ContractError) as caught:
            self.persist_payload(body, contracts.encoded(body))
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertFalse((self.root / 'native-payload-exit.json').exists())

    def test_payload_exit_counts_external_parent_directory(self) -> None:
        body = {'event': 'fixture'}
        prepared = contracts.encoded(body)
        self.config.external_bytes = self.root.lstat().st_size + len(prepared) - 1
        with self.assertRaises(contracts.ContractError) as caught:
            self.persist_payload(body, prepared)
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertFalse((self.root / 'native-payload-exit.json').exists())

    def test_payload_exit_rechecks_inventory_after_creating_original(self) -> None:
        body = {'event': 'fixture'}
        prepared = contracts.encoded(body)
        capacity = self.config.external_bytes
        with patch.object(manager, '_external_owned_bytes',
                          side_effect=[capacity - len(prepared), capacity - len(prepared) + 1]):
            with self.assertRaises(contracts.ContractError) as caught:
                self.persist_payload(body, prepared)
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertEqual((self.root / 'native-payload-exit.json').read_bytes(), b'')

    def test_seal_origin_rechecks_inventory_after_creating_original(self) -> None:
        prepared = origin(9.9)
        capacity = self.config.external_bytes
        with patch.object(manager, '_external_owned_bytes',
                          side_effect=[capacity - len(prepared), capacity - len(prepared) + 1]):
            with self.assertRaises(contracts.ContractError) as caught:
                self.persist(prepared, origin(10.0))
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertEqual((self.root / 'seal-origin.json').read_bytes(), b'')

    def test_payload_exit_persists_exact_precharged_bytes(self) -> None:
        body = {'event': 'fixture', 'managerExitPending': True}
        prepared = contracts.encoded(body)
        self.assertEqual(self.persist_payload(body, prepared), len(prepared))
        self.assertEqual((self.root / 'native-payload-exit.json').read_bytes(), prepared)

    def test_payload_exit_rejects_changed_precharged_bytes(self) -> None:
        body = {'event': 'fixture'}
        for prepared in (b'changed\n', bytearray(contracts.encoded(body))):
            with self.subTest(prepared=prepared):
                with self.assertRaises(contracts.ContractError) as caught:
                    self.persist_payload(body, prepared)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertFalse((self.root / 'native-payload-exit.json').exists())

    def test_payload_exit_rejects_alias_in_external_inventory(self) -> None:
        body = {'event': 'fixture'}
        (self.root / 'alias').symlink_to(self.root / 'target')
        with self.assertRaises(contracts.ContractError) as caught:
            self.persist_payload(body, contracts.encoded(body))
        self.assertEqual(caught.exception.code, 'UnsafePath')
        self.assertFalse((self.root / 'native-payload-exit.json').exists())

    def test_payload_exit_does_not_replace_existing_original(self) -> None:
        body = {'event': 'fixture'}
        path = self.root / 'native-payload-exit.json'
        path.write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            self.persist_payload(body, contracts.encoded(body))
        self.assertEqual(path.read_bytes(), b'original')

    def test_payload_exit_does_not_ignore_inventory_walk_errors(self) -> None:
        body = {'event': 'fixture'}
        with patch.object(manager.os, 'walk', side_effect=PermissionError('fixture unreadable inventory')):
            with self.assertRaisesRegex(PermissionError, 'fixture unreadable inventory'):
                self.persist_payload(body, contracts.encoded(body))
        self.assertFalse((self.root / 'native-payload-exit.json').exists())

    def test_payload_exit_respects_original_deadline(self) -> None:
        self.deadline = Deadline(time.monotonic() - 0.1, 0)
        body = {'event': 'fixture'}
        with self.assertRaises(contracts.ContractError) as caught:
            self.persist_payload(body, contracts.encoded(body))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertFalse((self.root / 'native-payload-exit.json').exists())

    def test_manager_stderr_appends_to_the_same_original_inode(self) -> None:
        first = self.append_stderr(b'first')
        second = self.append_stderr(b'second', first)
        self.assertEqual((self.root / 'manager.stderr').read_bytes(), b'firstsecond')
        self.assertEqual((second['device'], second['inode']), (first['device'], first['inode']))
        self.assertEqual((first['bytes'], second['bytes']), (5, 11))

    def test_manager_stderr_segments_across_the_original_file_limit(self) -> None:
        self.config.file_bytes = 16
        self.config.manager_log_bytes = 128
        first = self.append_stderr(b'first bytes')
        second = self.append_stderr(b'0123456789' * 3, first)
        paths = [self.root / name for name in
                 ('manager.stderr', 'manager.stderr.00000001', 'manager.stderr.00000002')]
        self.assertEqual(b''.join(path.read_bytes() for path in paths), b'first bytes' + b'0123456789' * 3)
        self.assertEqual([path.stat().st_size for path in paths], [16, 16, 9])
        self.assertEqual([part['segmentIndex'] for part in second['segments']], [0, 1, 2])

    def test_manager_stderr_rejects_external_capacity_overflow(self) -> None:
        self.config.external_bytes = self.root.lstat().st_size + 2
        with self.assertRaises(contracts.ContractError) as caught:
            self.append_stderr(b'abc')
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertFalse((self.root / 'manager.stderr').exists())

    def test_manager_stderr_rechecks_capacity_after_creating_original(self) -> None:
        with patch.object(manager, '_external_owned_bytes',
                          side_effect=[self.config.external_bytes - 3, self.config.external_bytes - 2]):
            with self.assertRaises(contracts.ContractError) as caught:
                self.append_stderr(b'abc')
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertEqual((self.root / 'manager.stderr').read_bytes(), b'')

    def test_manager_stderr_rejects_changed_original_size(self) -> None:
        first = self.append_stderr(b'first')
        path = self.root / 'manager.stderr'
        with path.open('ab') as stream:
            stream.write(b'external')
        with self.assertRaises(contracts.ContractError) as caught:
            self.append_stderr(b'next', first)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(path.read_bytes(), b'firstexternal')

    def test_manager_stderr_rejects_replaced_original_inode(self) -> None:
        first = self.append_stderr(b'first')
        path = self.root / 'manager.stderr'
        path.rename(self.root / 'displaced.stderr')
        path.write_bytes(b'other')
        with self.assertRaises(contracts.ContractError) as caught:
            self.append_stderr(b'next', first)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(path.read_bytes(), b'other')
        self.assertEqual((self.root / 'displaced.stderr').read_bytes(), b'first')

    def test_manager_stderr_does_not_adopt_an_existing_original(self) -> None:
        path = self.root / 'manager.stderr'
        path.write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            self.append_stderr(b'next')
        self.assertEqual(path.read_bytes(), b'original')

    def test_manager_stderr_rejects_aliases(self) -> None:
        (self.root / 'manager.stderr').symlink_to(self.root / 'foreign')
        with self.assertRaises(contracts.ContractError) as caught:
            self.append_stderr(b'next')
        self.assertEqual(caught.exception.code, 'UnsafePath')

    def test_manager_stderr_rejects_hardlinked_original(self) -> None:
        target = self.root / 'other'
        target.write_bytes(b'other')
        os.link(target, self.root / 'manager.stderr')
        with self.assertRaises(contracts.ContractError) as caught:
            self.append_stderr(b'next')
        self.assertEqual(caught.exception.code, 'UnsafePath')
        self.assertEqual(target.read_bytes(), b'other')

    def test_manager_stderr_does_not_start_after_deadline(self) -> None:
        self.deadline = Deadline(time.monotonic() - 0.1, 0)
        with self.assertRaises(contracts.ContractError) as caught:
            self.append_stderr(b'next')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertFalse((self.root / 'manager.stderr').exists())

    def test_manager_stderr_rejects_late_final_identity_check_without_removing_bytes(self) -> None:
        self.deadline = Deadline(time.monotonic() + 0.3, 0)
        with self.assertRaises(contracts.ContractError) as caught:
            self.append_stderr(b'next', final_stat_delay=0.45)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual((self.root / 'manager.stderr').read_bytes(), b'next')

    def test_manager_stderr_surfaces_fsync_failure_without_removing_bytes(self) -> None:
        with patch.object(manager.os, 'fsync', side_effect=OSError('fixture fsync failed')):
            with self.assertRaisesRegex(OSError, 'fixture fsync failed'):
                self.append_stderr(b'next')
        self.assertEqual((self.root / 'manager.stderr').read_bytes(), b'next')

    def test_manager_stderr_surfaces_partial_write_failure_without_removing_bytes(self) -> None:
        actual_write = os.write
        writes = 0

        def partial_write(fd, raw):
            nonlocal writes
            writes += 1
            if writes == 1:
                return actual_write(fd, raw[:1])
            raise OSError('fixture second write failed')

        with patch.object(manager.os, 'write', side_effect=partial_write):
            with self.assertRaisesRegex(OSError, 'fixture second write failed'):
                self.append_stderr(b'next')
        self.assertEqual((self.root / 'manager.stderr').read_bytes(), b'n')

    def test_does_not_replace_an_existing_origin(self) -> None:
        path = self.root / 'seal-origin.json'
        path.write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            self.persist(origin(9.9), origin(10.0))
        self.assertEqual(path.read_bytes(), b'original')

    def test_exhausted_original_deadline_does_not_write(self) -> None:
        self.deadline = Deadline(time.monotonic() - 0.1, 0)
        with self.assertRaises(contracts.ContractError) as caught:
            self.persist(origin(9.9), origin(10.0))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertFalse((self.root / 'seal-origin.json').exists())


if __name__ == '__main__':
    unittest.main()
