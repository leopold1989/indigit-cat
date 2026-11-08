"""Helper grant, spool and wait4 protocol without production authority."""
from __future__ import annotations

import base64
from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import (contracts, job, task20_context, task20_dispatch, task20_helper_protocol,
                       task20_initialization, task20_manager)
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_helper_protocol import (HelperLedger, HelperSpoolClient, UNIT_IDENTITY_FIELDS,
                                               spool_segment_name)
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner, TighteningDeadline


class _HelperProtocolFixture:
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='task20-helper-protocol-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.sha = 'a' * 64
        self.boot = 'fixture-boot'
        self.deadline = Deadline(time.monotonic() + 20, 0)
        self.writer = job.LogicalWriter(self.root / 'journal', 2_000_000, 10_000,
                                        self.owner.run_id, self.owner.generation, self.owner.nonce)
        self.logs = SharedLogs(self.writer, 200_000)
        self.logs.allocate(150_000)
        self.file_bytes = 65536
        self.ledger = HelperLedger(self.owner, self.sha, self.boot, self.file_bytes)
        self.frames: list[dict] = []
        self.birth = {'event': 'created', 'argv': ['/usr/bin/systemctl', 'show', self.ledger.unit,
                      *('--property=' + field for field in UNIT_IDENTITY_FIELDS)],
                      'pid': 321, 'startTicks': 654, 'bootId': self.boot,
                      'cgroupPath': self.ledger.manager_group, 'cgroupInode': 987,
                      'programSha256': self.sha}
        self.receipt = {'kind': 'linux-wait4-direct-child', 'pid': 321, 'startTicks': 654,
                        'bootId': self.boot, 'uid': 0, 'parentPid': 123,
                        'cgroupPath': self.ledger.manager_group, 'cgroupInode': 987,
                        'cgroupScope': 'sampled-at-bind', 'executableSha256': self.sha,
                        'executableScope': 'sampled-at-bind', 'exit': 0,
                        'user_s': .125, 'system_s': .25, 'total_s': .375,
                        'cpuScope': 'child-and-waited-descendants'}
        self.exited = {'event': 'exited', 'argv': self.birth['argv'], 'pid': 321,
                       'startTicks': 654, 'bootId': self.boot, 'exit': 0, 'wait4': self.receipt}
        self.client = HelperSpoolClient(self.owner, self.exchange, self.spool, self.file_bytes)

    def exchange(self, frame, expected, deadline):
        frame = contracts.strict_json(contracts.encoded(frame))
        self.frames.append(deepcopy(frame))
        if frame['event'] == 'manager_helper_precharge':
            ack = self.ledger.precharge(frame, self.logs, deadline)
        else:
            ack = self.ledger.commit(frame, deadline)
        deadline.remaining(time.monotonic())
        self.writer.write(f'control/helper-protocol-{len(self.frames)}.json',
                          contracts.encoded(frame), deadline=deadline)
        deadline.remaining(time.monotonic())
        self.assertEqual(ack, expected)
        return ack

    def spool(self, name, raw, deadline, previous):
        deadline.remaining(time.monotonic())
        index = previous['segment'] if previous else 0
        size = previous['bytes'] if previous else 0
        identities = deepcopy(previous['identities']) if previous else []
        total = previous['total'] if previous else 0
        parts = []
        offset = 0
        while offset < len(raw):
            create = previous is None or size == self.file_bytes
            if previous is not None and size == self.file_bytes:
                index += 1
                size = 0
            filename = 'original-' + name + ('' if index == 0 else '.' + str(index).zfill(8))
            path = self.root / filename
            chunk = raw[offset:offset + min(self.file_bytes - size, len(raw) - offset)]
            with path.open('xb' if create else 'ab') as stream:
                stream.write(chunk)
                stream.flush()
                node = path.stat()
            if create:
                identities.append([node.st_dev, node.st_ino])
            size = node.st_size
            parts.append({'segmentIndex': index, 'device': node.st_dev, 'inode': node.st_ino,
                          'spoolBytes': size})
            previous = True
            offset += len(chunk)
        deadline.remaining(time.monotonic())
        return {'device': node.st_dev, 'inode': node.st_ino, 'bytes': size, 'segment': index,
                'total': total + len(raw), 'segments': parts, 'identities': identities}

    def append(self, target: str, raw: bytes) -> None:
        self.client.append('manager', target, raw, deadline=self.deadline)

    def frame(self, raw: bytes, *, sequence=1, stream='events', **changes):
        result = {'event': 'manager_helper_precharge', **self.owner.frame(), 'sequence': sequence,
                  'stream': stream, 'bytes': len(raw), 'sha256': contracts.digest(raw),
                  'data': [base64.b64encode(raw[index:index + 3072]).decode('ascii')
                           for index in range(0, len(raw), 3072)]}
        result.update(changes)
        return result

    def commit(self, frame, **changes):
        result = {'event': 'manager_helper_commit', **self.owner.frame(),
                  **{key: frame[key] for key in ('sequence', 'stream', 'bytes', 'sha256')},
                  'segmentIndex': 0, 'device': 10, 'inode': 20, 'spoolBytes': frame['bytes']}
        result.update(changes)
        return result


class HelperProtocolTests(_HelperProtocolFixture, unittest.TestCase):
    def test_complete_helper_records_charged_spools_and_bound_wait4(self) -> None:
        created, exited = contracts.encoded(self.birth), contracts.encoded(self.exited)
        self.append('control/helper-events.jsonl', created)
        self.append('control/initialization.stdout', b'out\n')
        self.append('control/initialization.stderr', b'err\n')
        self.append('control/helper-events.jsonl', exited)
        self.ledger.require_complete()
        self.assertEqual((self.root / 'original-events').read_bytes(), created + exited)
        self.assertEqual((self.root / 'original-stdout').read_bytes(), b'out\n')
        self.assertEqual((self.root / 'original-stderr').read_bytes(), b'err\n')
        self.assertEqual(self.ledger.receipts, [self.receipt])
        self.assertEqual(self.logs.charged['manager'], len(created) + len(exited) + 8)
        self.assertEqual(self.client.sequence, 4)
        self.assertTrue(self.client.usable)
        for index in range(1, 9):
            self.assertIn(f'control/helper-protocol-{index}.json', self.writer.paths)

    def test_cleanup_query_uses_the_same_precharge_spool_and_wait4_ledger(self) -> None:
        argv = ['/usr/bin/systemctl', 'show', self.ledger.unit,
                '--property=InvocationID', '--property=ActiveState',
                '--property=ControlGroup', '--property=LoadState']
        birth = dict(self.birth, argv=argv)
        exited = dict(self.exited, argv=argv)
        output = b'InvocationID=fixture\nActiveState=inactive\nControlGroup=\nLoadState=loaded\n'
        created, final = contracts.encoded(birth), contracts.encoded(exited)
        self.append('control/helper-events.jsonl', created)
        self.append('control/initialization.stdout', output)
        self.append('control/helper-events.jsonl', final)
        self.ledger.require_complete()
        self.assertEqual((self.root / 'original-events').read_bytes(), created + final)
        self.assertEqual((self.root / 'original-stdout').read_bytes(), output)
        self.assertEqual(self.ledger.receipts, [self.receipt])
        self.assertEqual(self.logs.charged['manager'], len(created) + len(output) + len(final))

    def test_cleanup_query_rejects_changed_unit_fields_and_options(self) -> None:
        argv = ['/usr/bin/systemctl', 'show', self.ledger.unit,
                '--property=InvocationID', '--property=ActiveState',
                '--property=ControlGroup', '--property=LoadState']
        variants = (argv[:-1], argv + ['--property=MainPID'],
                    argv[:3] + [argv[4], argv[3], *argv[5:]],
                    argv[:2] + ['foreign.service'] + argv[3:],
                    argv + ['--no-pager'])
        for variant in variants:
            with self.subTest(argv=variant), self.assertRaises(contracts.ContractError):
                self.ledger.precharge(self.frame(contracts.encoded(dict(self.birth, argv=variant))),
                                      self.logs, self.deadline)
        self.assertEqual(self.logs.charged['manager'], 0)
        self.assertIsNone(self.ledger.pending)

    def test_precharge_requires_exact_original_bytes_and_owner(self) -> None:
        raw = contracts.encoded(self.birth)
        cases = (
            {'nonce': str(uuid.uuid4())}, {'sequence': 2}, {'sequence': True},
            {'bytes': True}, {'bytes': len(raw) + 1}, {'sha256': 'A' * 64},
            {'sha256': 'b' * 64}, {'data': 'not-base64!'}, {'data': ['not-base64!']}, {'stream': 'other'},
            {'extra': 1},
        )
        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(contracts.ContractError):
                    self.ledger.precharge(self.frame(raw, **changes), self.logs, self.deadline)
                self.assertEqual(self.logs.charged['manager'], 0)
                self.assertIsNone(self.ledger.pending)

    def test_birth_requires_reviewed_program_original_unit_and_scope(self) -> None:
        changes = (
            {'pid': True}, {'startTicks': 0}, {'bootId': 'other'},
            {'programSha256': 'b' * 64}, {'cgroupPath': '/foreign'}, {'cgroupInode': 0},
            {'argv': ['/usr/bin/systemctl', 'show', 'unrelated.service']},
            {'argv': ['/usr/bin/systemctl', 'kill', '--kill-whom=all', '--signal=SIGSTOP', self.ledger.unit]},
        )
        for change in changes:
            with self.subTest(change=change):
                birth = dict(self.birth, **change)
                with self.assertRaises(contracts.ContractError):
                    self.ledger.precharge(self.frame(contracts.encoded(birth)), self.logs, self.deadline)
                self.assertEqual(self.logs.charged['manager'], 0)

    def test_stdout_requires_committed_birth_and_is_bounded_per_helper(self) -> None:
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(self.frame(b'output', stream='stdout'), self.logs, self.deadline)
        self.append('control/helper-events.jsonl', contracts.encoded(self.birth))
        self.append('control/initialization.stdout', b'x' * 32768)
        with self.assertRaises(contracts.ContractError) as caught:
            self.append('control/initialization.stdout', b'x')
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        self.assertFalse(self.client.usable)
        with self.assertRaises(contracts.ContractError):
            self.ledger.require_complete()

    def test_precharge_and_commit_replay_do_not_regrant(self) -> None:
        frame = self.frame(contracts.encoded(self.birth))
        self.ledger.precharge(frame, self.logs, self.deadline)
        charged = self.logs.charged['manager']
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(frame, self.logs, self.deadline)
        commit = self.commit(frame)
        self.ledger.commit(commit, self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.ledger.commit(commit, self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(frame, self.logs, self.deadline)
        self.assertEqual(self.logs.charged['manager'], charged)

    def test_commit_rejects_aliases_changed_inode_and_wrong_size(self) -> None:
        first = self.frame(contracts.encoded(self.birth))
        self.ledger.precharge(first, self.logs, self.deadline)
        for changes in ({'sequence': True}, {'bytes': float(first['bytes'])},
                        {'inode': True}, {'spoolBytes': first['bytes'] + 1}):
            with self.subTest(changes=changes), self.assertRaises(contracts.ContractError):
                self.ledger.commit(self.commit(first, **changes), self.deadline)
        self.ledger.commit(self.commit(first), self.deadline)
        second = self.frame(b'output', sequence=2, stream='stdout')
        self.ledger.precharge(second, self.logs, self.deadline)
        self.ledger.commit(self.commit(second, inode=30), self.deadline)
        third = self.frame(b'more', sequence=3, stream='stdout')
        self.ledger.precharge(third, self.logs, self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.ledger.commit(self.commit(third, inode=31, spoolBytes=len(b'outputmore')), self.deadline)
        self.assertIsNotNone(self.ledger.pending)

    def test_segmented_commit_rejects_replay_gap_and_inode_reuse_before_birth(self) -> None:
        self.ledger = HelperLedger(self.owner, self.sha, self.boot, 64)
        raw = contracts.encoded(self.birth)
        self.assertGreater(len(raw), 64)
        frame = self.frame(raw)
        self.ledger.precharge(frame, self.logs, self.deadline)
        first = self.commit(frame, spoolBytes=64)
        self.ledger.commit(first, self.deadline)
        self.assertIsNone(self.ledger.active)
        self.assertEqual(self.ledger.sequence, 0)
        for changes in ({'segmentIndex': 0, 'inode': 20, 'spoolBytes': 64},
                        {'segmentIndex': 2, 'inode': 22, 'spoolBytes': 64},
                        {'segmentIndex': 1, 'inode': 20, 'spoolBytes': 64},
                        {'segmentIndex': 1, 'inode': 21, 'spoolBytes': 63}):
            with self.subTest(changes=changes), self.assertRaises(contracts.ContractError):
                self.ledger.commit(self.commit(frame, **changes), self.deadline)
        for index, offset in enumerate(range(64, len(raw), 64), start=1):
            self.ledger.commit(self.commit(frame, segmentIndex=index, inode=20 + index,
                                           spoolBytes=min(64, len(raw) - offset)), self.deadline)
        self.assertEqual(self.ledger.active['birth'], self.birth)
        self.assertEqual(self.ledger.sequence, 1)
        self.assertIsNone(self.ledger.pending)

    def test_segmented_client_commits_exact_originals_and_wait4(self) -> None:
        self.file_bytes = 64
        self.ledger = HelperLedger(self.owner, self.sha, self.boot, self.file_bytes)
        self.client = HelperSpoolClient(self.owner, self.exchange, self.spool, self.file_bytes)
        created, exited = contracts.encoded(self.birth), contracts.encoded(self.exited)
        output = b'output-' * 31
        self.append('control/helper-events.jsonl', created)
        self.append('control/initialization.stdout', output)
        self.append('control/helper-events.jsonl', exited)
        self.ledger.require_complete()
        for name, expected in (('events', created + exited), ('stdout', output)):
            paths = sorted(self.root.glob('original-' + name + '*'))
            self.assertEqual(b''.join(path.read_bytes() for path in paths), expected)
            self.assertTrue(all(0 < path.stat().st_size <= self.file_bytes for path in paths))
        commits = [frame for frame in self.frames if frame['event'] == 'manager_helper_commit']
        self.assertGreater(len(commits), 3)
        self.assertEqual(self.ledger.receipts, [self.receipt])
        self.assertEqual(self.logs.charged['manager'], len(created) + len(output) + len(exited))

    def test_lost_later_segment_ack_keeps_full_precharge_and_partial_host_state(self) -> None:
        self.file_bytes = 64
        self.ledger = HelperLedger(self.owner, self.sha, self.boot, self.file_bytes)
        self.client = HelperSpoolClient(self.owner, self.exchange, self.spool, self.file_bytes)
        actual_exchange = self.client.exchange

        def lose_second_segment(frame, expected, deadline):
            if frame['event'] == 'manager_helper_commit' and frame['segmentIndex'] == 1:
                raise OSError('fixture later segment acknowledgement lost')
            return actual_exchange(frame, expected, deadline)

        self.client.exchange = lose_second_segment
        raw = contracts.encoded(self.birth)
        with self.assertRaisesRegex(OSError, 'fixture later segment acknowledgement lost'):
            self.append('control/helper-events.jsonl', raw)
        paths = sorted(self.root.glob('original-events*'))
        self.assertEqual(b''.join(path.read_bytes() for path in paths), raw)
        self.assertEqual(self.logs.charged['manager'], len(raw))
        self.assertIsNone(self.ledger.active)
        self.assertIsNotNone(self.ledger.pending)
        self.assertFalse(self.client.usable)
        with self.assertRaises(contracts.ContractError):
            self.ledger.require_complete()

    def test_bad_segment_history_never_sends_a_commit(self) -> None:
        actual_spool = self.client.spool

        def malformed(name, raw, deadline, previous):
            local = actual_spool(name, raw, deadline, previous)
            local['identities'] = [[local['device'], local['inode'] + 1]]
            return local

        self.client.spool = malformed
        raw = contracts.encoded(self.birth)
        with self.assertRaises(contracts.ContractError):
            self.append('control/helper-events.jsonl', raw)
        self.assertEqual(self.logs.charged['manager'], len(raw))
        self.assertEqual([frame['event'] for frame in self.frames], ['manager_helper_precharge'])
        self.assertEqual((self.root / 'original-events').read_bytes(), raw)
        self.assertFalse(self.client.usable)
        self.assertIsNotNone(self.ledger.pending)

    def test_wait4_requires_matching_birth_and_finite_cpu(self) -> None:
        self.append('control/helper-events.jsonl', contracts.encoded(self.birth))
        cases = ({'pid': 322}, {'uid': True}, {'parentPid': 0},
                 {'cgroupInode': 988}, {'executableSha256': 'b' * 64},
                 {'exit': 1}, {'user_s': -1}, {'total_s': .4},
                 {'cpuScope': 'all-processes'}, {'executableScope': 'continuous'},
                 {'system_s': 10 ** 400})
        before = self.logs.charged['manager']
        for changes in cases:
            with self.subTest(changes=changes):
                receipt = dict(self.receipt, **changes)
                exited = dict(self.exited, wait4=receipt)
                frame = self.frame(contracts.encoded(exited), sequence=2)
                with self.assertRaises(contracts.ContractError):
                    self.ledger.precharge(frame, self.logs, self.deadline)
                self.assertEqual(self.logs.charged['manager'], before)
        with self.assertRaises(contracts.ContractError):
            self.ledger.require_complete()

    def test_lost_commit_ack_preserves_original_and_forbids_replay(self) -> None:
        actual_exchange = self.client.exchange

        def lose_commit(frame, expected, deadline):
            if frame['event'] == 'manager_helper_commit':
                raise OSError('fixture commit transport failure')
            return actual_exchange(frame, expected, deadline)

        self.client.exchange = lose_commit
        raw = contracts.encoded(self.birth)
        with self.assertRaisesRegex(OSError, 'fixture commit transport failure'):
            self.append('control/helper-events.jsonl', raw)
        self.assertEqual((self.root / 'original-events').read_bytes(), raw)
        self.assertEqual(self.logs.charged['manager'], len(raw))
        self.assertFalse(self.client.usable)
        self.assertIsNotNone(self.ledger.pending)
        with self.assertRaises(contracts.ContractError):
            self.append('control/helper-events.jsonl', raw)

    def test_late_durable_precharge_keeps_charge_and_cannot_write_spool(self) -> None:
        raw = contracts.encoded(self.birth)
        self.deadline = TighteningDeadline(Deadline(time.monotonic() + 20, 0))
        original_event = self.logs._event

        def delay(kind, stream, count, *, deadline=None):
            original_event(kind, stream, count, deadline=deadline)
            if kind == 'charge':
                self.deadline.shorten(Deadline(time.monotonic(), 0))

        with patch.object(self.logs, '_event', side_effect=delay):
            with self.assertRaises(contracts.ContractError) as caught:
                self.append('control/helper-events.jsonl', raw)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(SharedLogs(self.writer, 200_000).charged['manager'], len(raw))
        self.assertFalse((self.root / 'original-events').exists())
        self.assertFalse(self.ledger.usable)
        self.assertFalse(self.client.usable)
        with self.assertRaises(contracts.ContractError):
            self.ledger.require_complete()

    def test_deadline_before_durable_precharge_preserves_unresolved_journal(self) -> None:
        raw = contracts.encoded(self.birth)
        self.deadline = TighteningDeadline(Deadline(time.monotonic() + 20, 0))
        original_open = self.writer._open_file

        @contextmanager
        def expire_before_reservation(path, *, create, bootstrap=False, deadline=None):
            if Path(path).name == 'journal.jsonl' and self.writer.poisoned:
                self.deadline.shorten(Deadline(time.monotonic(), 0))
            with original_open(path, create=create, bootstrap=bootstrap, deadline=deadline) as stream:
                yield stream

        with patch.object(self.writer, '_open_file', side_effect=expire_before_reservation):
            with self.assertRaises(contracts.ContractError) as caught:
                self.append('control/helper-events.jsonl', raw)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending, 0)
        with self.assertRaises(contracts.ContractError) as replay:
            SharedLogs(self.writer, 200_000)
        self.assertEqual(replay.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertFalse((self.root / 'original-events').exists())
        self.assertFalse(self.client.usable)

    def test_unmatched_ack_never_starts_local_spool(self) -> None:
        def wrong_ack(frame, expected, deadline):
            actual = self.exchange(frame, expected, deadline)
            return dict(actual, sequence=99)

        self.client.exchange = wrong_ack
        raw = contracts.encoded(self.birth)
        with self.assertRaises(contracts.ContractError):
            self.append('control/helper-events.jsonl', raw)
        self.assertFalse((self.root / 'original-events').exists())
        self.assertEqual(self.logs.charged['manager'], len(raw))
        self.assertIsNotNone(self.ledger.pending)
        self.assertFalse(self.client.usable)


class _InspectorHelperFixture(_HelperProtocolFixture):
    def setUp(self) -> None:
        super().setUp()
        nonce = uuid.UUID(self.owner.run_id).hex
        group = f'/sys/fs/cgroup/cfdr2{nonce}.slice/cfdinspect{nonce}.service'
        self.inspector = {'bootId': self.boot, 'pid': 42, 'startTicks': 123, 'uid': 0, 'gid': 0,
                          'sessionId': 42, 'pgid': 42, 'cgroupPath': group,
                          'cgroupInode': 987, 'timeNamespaceInode': 4321}
        self.clock = {'bootId': self.boot, 'timeNamespaceInode': 4321}
        argv = ['/usr/bin/systemctl', 'show', self.ledger.unit,
                '--property=InvocationID', '--property=ActiveState',
                '--property=ControlGroup', '--property=LoadState']
        self.birth = dict(self.birth, argv=argv, cgroupPath=group, cgroupInode=987)
        self.receipt = dict(self.receipt, parentPid=42, cgroupPath=group, cgroupInode=987)
        self.exited = dict(self.exited, argv=argv, wait4=self.receipt)


class InspectorHelperLedgerTests(_InspectorHelperFixture, unittest.TestCase):
    def inspector_ledger(self, identity=None):
        return task20_helper_protocol.InspectorHelperLedger(
            self.owner, self.sha, self.clock, self.file_bytes,
            self.inspector if identity is None else identity)

    def test_inspector_helper_accepts_bound_cleanup_and_accounts_originals(self) -> None:
        self.ledger = self.inspector_ledger()
        created, exited = contracts.encoded(self.birth), contracts.encoded(self.exited)
        self.append('control/helper-events.jsonl', created)
        self.append('control/initialization.stdout', b'output\n')
        self.append('control/helper-events.jsonl', exited)
        self.ledger.require_complete()
        self.assertEqual(self.ledger.receipts, [self.receipt])
        self.assertEqual((self.root / 'original-events').read_bytes(), created + exited)
        self.assertEqual(self.logs.charged['manager'], len(created) + len(exited) + 7)

    def test_inspector_helper_rejects_invalid_sample_identity(self) -> None:
        cases = ({'uid': 1000}, {'uid': False}, {'pid': 0}, {'cgroupInode': True},
                 {'cgroupPath': self.ledger.manager_group}, {'bootId': 'other'},
                 {'timeNamespaceInode': 4321.0}, {'extra': 1})
        for change in cases:
            with self.subTest(change=change), self.assertRaises(contracts.ContractError):
                self.inspector_ledger(dict(self.inspector, **change))
        missing = dict(self.inspector)
        del missing['startTicks']
        with self.assertRaises(contracts.ContractError):
            self.inspector_ledger(missing)
        self.assertEqual(self.logs.charged['manager'], 0)

    def test_inspector_helper_rejects_wrong_scope_or_unit_client(self) -> None:
        self.ledger = self.inspector_ledger()
        cases = ({'cgroupPath': '/foreign'},
                 {'cgroupPath': self.inspector['cgroupPath'].replace('/cfdinspect', '/cfdmgr')},
                 {'cgroupInode': 988}, {'cgroupInode': True}, {'bootId': 'other'},
                 {'programSha256': 'b' * 64},
                 {'argv': ['/usr/bin/systemctl', 'kill', '--kill-whom=all', '--signal=SIGTERM',
                           self.ledger.unit]},
                 {'argv': ['/usr/bin/systemctl', 'show', self.ledger.unit,
                           *('--property=' + field for field in UNIT_IDENTITY_FIELDS)]},
                 {'argv': self.birth['argv'] + ['--no-pager']})
        for change in cases:
            with self.subTest(change=change), self.assertRaises(contracts.ContractError):
                self.ledger.precharge(self.frame(contracts.encoded(dict(self.birth, **change))),
                                      self.logs, self.deadline)
        self.assertEqual(self.logs.charged['manager'], 0)
        self.assertIsNone(self.ledger.pending)

    def test_inspector_helper_wait4_requires_sampled_parent_and_scope(self) -> None:
        self.ledger = self.inspector_ledger()
        self.append('control/helper-events.jsonl', contracts.encoded(self.birth))
        charged = self.logs.charged['manager']
        cases = ({'parentPid': 43}, {'parentPid': True}, {'cgroupInode': 988},
                 {'cgroupPath': '/foreign'}, {'uid': False}, {'startTicks': 655})
        for change in cases:
            receipt = dict(self.receipt, **change)
            exited = dict(self.exited, wait4=receipt)
            with self.subTest(change=change), self.assertRaises(contracts.ContractError):
                self.ledger.precharge(self.frame(contracts.encoded(exited), sequence=2),
                                      self.logs, self.deadline)
        self.assertEqual(self.logs.charged['manager'], charged)
        self.assertIsNone(self.ledger.pending)

    def test_inspector_helper_rejects_a_third_query_before_precharge(self) -> None:
        self.ledger = self.inspector_ledger()
        for index in range(2):
            pid, ticks = 321 + index, 654 + index
            birth = dict(self.birth, pid=pid, startTicks=ticks)
            receipt = dict(self.receipt, pid=pid, startTicks=ticks)
            exited = dict(self.exited, pid=pid, startTicks=ticks, wait4=receipt)
            self.append('control/helper-events.jsonl', contracts.encoded(birth))
            self.append('control/helper-events.jsonl', contracts.encoded(exited))
        self.ledger.require_complete()
        charged = self.logs.charged['manager']
        birth = dict(self.birth, pid=323, startTicks=656)
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(self.frame(contracts.encoded(birth), sequence=5),
                                  self.logs, self.deadline)
        self.assertEqual(self.logs.charged['manager'], charged)


class InspectorHelperHostTests(_InspectorHelperFixture, unittest.TestCase):
    def run_inspection(self, events: list[dict], *, mode: str = 'success'):
        policy = self.root / 'policy.json'
        policy.write_bytes(contracts.encoded({'inputInventoryHash': '5' * 64}))
        context = task20_context.RunContext.__new__(task20_context.RunContext)
        context.state = task20_context.SealState.UNCHECKED
        context.native_clock = {**self.clock, 'guestDeadline_s': 120.0}
        context.root_binding_hash = '7' * 64
        context.owner, context.sequence = self.owner, 0
        context.original_raw = b'fixture request'
        context.job_path = self.root / 'job.json'
        context.binding = {'approvalRef': 'approval'}
        context.value = {'outputArtifacts': [{'role': 'budget_policy', 'path': 'policy.json',
                                               'sha256': '4' * 64}],
            'inputArtifacts': [{'id': 'binding', 'role': 'service_runtime_binding', 'sha256': '2' * 64},
                               {'id': 'approval', 'sha256': '3' * 64}]}
        helper = None if mode == 'no-pin' else SimpleNamespace(sha256=self.sha)
        context.configuration = SimpleNamespace(dependencies=[], clock_error_s=0.0,
                                                manager_helper=helper, file_bytes=self.file_bytes)
        context.deadline = self.deadline
        context.read_deadline = TighteningDeadline(self.deadline)
        context.cancel_deadline = None
        context.logs = self.logs
        test = self
        cancelled = False

        def check():
            if cancelled:
                raise contracts.ContractError('Cancelled', '', 'fixture cancellation')

        def cleanup_check():
            if not cancelled or context.cancel_deadline is None:
                raise contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture cleanup is not authorized')
            context.cancel_deadline.remaining(time.monotonic())
            if mode == 'cancel-cleanup-check-fails':
                raise contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture original claim changed')

        def cancel():
            nonlocal cancelled
            cancelled = True
            context.cancel_deadline = Deadline(time.monotonic() + (-1 if mode == 'cancel-cutoff-expired' else 2), 0)

        class Channel:
            def __init__(self):
                self.sent = []
                self.events = list(events)
                self.copied = []
                self.request = None
                self.last_event = None
                self.finished = False
                self.index = 0
                self.cancel_attempts = 0
                self.failure = None

            def send(self, frame, *, pulse=None, **_kwargs):
                if pulse is not None:
                    pulse()
                if frame['action'] == 'seal_authority_check':
                    self.request = frame
                if frame['action'] == 'cancel_deadline':
                    self.cancel_attempts += 1
                    test.assertIs(_kwargs['deadline'], context.cancel_deadline)
                    test.assertIs(_kwargs['stop_deadline'](), context.cancel_deadline)
                    if mode == 'cancel-send-fails':
                        raise OSError('fixture cancellation delivery failed')
                if frame['action'] in ('manager_helper_precharge_ack', 'manager_helper_commit_ack'):
                    if mode == 'cancel-during-ack':
                        cancel()
                        raise contracts.ContractError('Cancelled', '', 'fixture ACK delivery is uncertain')
                    if mode == 'ack-fails':
                        raise OSError('fixture inspector helper ACK failed')
                    self.copied.append(self.last_event)
                    path = (test.writer.root / 'control'
                            / ('seal-authority-' + self.request['operationId']) / 'helper-events.jsonl')
                    test.assertEqual(path.read_bytes(), b''.join(contracts.encoded(row) for row in self.copied))
                    test.assertGreater(test.logs.charged['manager'], 0)
                self.sent.append(frame)

            def receive(self, *, pulse=None):
                if pulse is not None:
                    pulse()
                self.index += 1
                if self.index == 1:
                    return {'event': 'deadline_sample', **test.owner.frame(),
                            'sampleNonce': self.sent[0]['sampleNonce'], 'guestMonotonic_s': 100.0,
                            **test.clock, 'readerIdentity': dict(test.inspector)}
                if self.events:
                    self.last_event = self.events.pop(0)
                    return self.last_event
                common = {key: self.request[key] for key in ('jobId', 'runId', 'generation', 'nonce',
                                                               'operationId', 'sequence', 'challenge')}
                if self.index == len(events) + 2:
                    return {'event': 'seal_native_originals', **common,
                            'nativeInspectorPending': dict(test.inspector),
                            'finalCounterTarget': {'group': test.inspector['cgroupPath'].rsplit('/', 1)[0],
                                                   'inode': 123, **test.clock}}
                return {**{key: value for key, value in self.request.items() if key != 'action'},
                        'event': 'seal_authority_checked', 'readerIdentity': dict(test.inspector),
                        'authority': {'configId': 'fixture', 'registrySha256': 'a' * 64, 'entryIndex': 0,
                                      **{key: self.request[key] for key in ('jobId', 'runId', 'generation',
                                          'bindingSha256', 'approvalSha256')}, 'evidence': []}}

            def finish(self, *, pulse=None):
                if pulse is not None:
                    pulse()
                self.finished = True

        channel = Channel()
        context.exchange = lambda *_args, **_kwargs: channel
        context.check = check
        context.check_cancel_cleanup = cleanup_check
        original_append = self.logs.append
        original_charge = self.logs.charge

        def append(stream, path, raw, *, deadline=None):
            nonlocal cancelled
            if mode == 'copy-fails' and path.endswith('/helper-events.jsonl'):
                raise OSError('fixture inspector helper copy failed')
            result = original_append(stream, path, raw, deadline=deadline)
            if mode in ('cancel-after-copy', 'cancel-send-fails', 'cancel-cutoff-expired',
                        'cancel-cleanup-check-fails') and path.endswith('/helper-events.jsonl'):
                cancel()
            return result

        def charge(stream, count, *, deadline=None):
            nonlocal cancelled
            result = original_charge(stream, count, deadline=deadline)
            if mode == 'cancel-before-copy':
                cancel()
            return result

        with patch.object(self.logs, 'append', side_effect=append), \
                patch.object(self.logs, 'charge', side_effect=charge), \
                patch('tools.cfd.task20_authority.match_entry') as match:
            if mode == 'success':
                context.inspect_seal_authority()
                self.assertEqual(context.state, task20_context.SealState.NATIVE_CHECKED)
                self.assertTrue(channel.finished)
                match.assert_called_once()
            else:
                with self.assertRaises((contracts.ContractError, OSError)) as caught:
                    context.inspect_seal_authority()
                channel.failure = caught.exception
                if mode == 'no-pin':
                    self.assertIn('helper', str(caught.exception).lower())
                self.assertEqual(context.state, task20_context.SealState.INVALID)
                self.assertFalse(channel.finished)
                match.assert_not_called()
        return channel

    def successful_frames(self, exits=(0, 0)) -> list[dict]:
        frames = []
        sizes = {'events': 0, 'stdout': 0}
        sequence = 0
        for index, code in enumerate(exits):
            pid, ticks = 321 + index, 654 + index
            birth = dict(self.birth, pid=pid, startTicks=ticks)
            receipt = dict(self.receipt, pid=pid, startTicks=ticks, exit=code)
            exited = dict(self.exited, pid=pid, startTicks=ticks, exit=code, wait4=receipt)
            for name, raw in (('events', contracts.encoded(birth)), ('stdout', b'output'),
                              ('events', contracts.encoded(exited))):
                sequence += 1
                frame = self.frame(raw, sequence=sequence, stream=name)
                sizes[name] += len(raw)
                frames.extend((frame, self.commit(frame, inode=20 if name == 'events' else 30,
                                                   spoolBytes=sizes[name])))
        return frames

    def test_inspector_host_records_helper_originals_before_each_ack(self) -> None:
        events = self.successful_frames()
        channel = self.run_inspection(events)
        acks = [frame['action'] for frame in channel.sent if frame['action'].startswith('manager_helper_')]
        self.assertEqual(acks, ['manager_helper_precharge_ack', 'manager_helper_commit_ack'] * 6)
        originals = sum(row['bytes'] for row in events if row['event'] == 'manager_helper_precharge')
        self.assertEqual(self.logs.charged['manager'],
                         originals + sum(len(contracts.encoded(row)) for row in events))

    def test_inspector_host_rejects_missing_pin_before_helper_ack(self) -> None:
        channel = self.run_inspection(self.successful_frames()[:1], mode='no-pin')
        self.assertFalse(any(row['action'].startswith('manager_helper_') for row in channel.sent))
        self.assertEqual(self.logs.charged['manager'], 0)

    def test_inspector_host_refuses_unfinished_helper_before_originals(self) -> None:
        events = self.successful_frames()[:2]
        channel = self.run_inspection(events, mode='incomplete')
        self.assertEqual([row['action'] for row in channel.sent if row['action'].startswith('manager_helper_')],
                         ['manager_helper_precharge_ack', 'manager_helper_commit_ack'])

    def test_inspector_host_refuses_originals_without_helper_queries(self) -> None:
        channel = self.run_inspection([], mode='no-helper')
        self.assertFalse(any(row['action'].startswith('manager_helper_') for row in channel.sent))

    def test_inspector_host_refuses_originals_after_only_one_query(self) -> None:
        channel = self.run_inspection(self.successful_frames()[:6], mode='one-helper')
        self.assertEqual(len([row for row in channel.sent if row['action'].startswith('manager_helper_')]), 6)

    def test_inspector_host_refuses_originals_after_failed_query(self) -> None:
        channel = self.run_inspection(self.successful_frames(exits=(0, 1)), mode='failed-helper')
        self.assertEqual(len([row for row in channel.sent if row['action'].startswith('manager_helper_')]), 12)

    def test_inspector_host_rejects_wrong_parent_before_exit_ack(self) -> None:
        birth = self.frame(contracts.encoded(self.birth))
        birth_commit = self.commit(birth)
        exited = self.frame(contracts.encoded(dict(self.exited, wait4=dict(self.receipt, parentPid=43))),
                            sequence=2)
        channel = self.run_inspection([birth, birth_commit, exited], mode='wrong-parent')
        self.assertEqual([row['action'] for row in channel.sent if row['action'].startswith('manager_helper_')],
                         ['manager_helper_precharge_ack', 'manager_helper_commit_ack'])

    def test_inspector_host_retains_precharge_when_copy_or_ack_fails(self) -> None:
        for mode in ('copy-fails', 'ack-fails'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='task20-inspector-helper-') as directory:
                self.writer = job.LogicalWriter(Path(directory) / 'journal', 2_000_000, 10_000,
                                                self.owner.run_id, self.owner.generation, self.owner.nonce)
                self.logs = SharedLogs(self.writer, 200_000)
                self.logs.allocate(150_000)
                event = self.successful_frames()[0]
                channel = self.run_inspection([event], mode=mode)
                self.assertFalse(any(row['action'].startswith('manager_helper_') for row in channel.sent))
                expected = event['bytes'] + (len(contracts.encoded(event)) if mode == 'ack-fails' else 0)
                self.assertEqual(self.logs.charged['manager'], expected)

    def test_inspector_host_retains_charges_and_sends_no_ack_after_cancel(self) -> None:
        for mode in ('cancel-before-copy', 'cancel-after-copy'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='task20-inspector-helper-') as directory:
                self.writer = job.LogicalWriter(Path(directory) / 'journal', 2_000_000, 10_000,
                                                self.owner.run_id, self.owner.generation, self.owner.nonce)
                self.logs = SharedLogs(self.writer, 200_000)
                self.logs.allocate(150_000)
                event = self.successful_frames()[0]
                channel = self.run_inspection([event], mode=mode)
                self.assertFalse(any(row['action'].startswith('manager_helper_') for row in channel.sent))
                expected = event['bytes'] + (len(contracts.encoded(event)) if mode == 'cancel-after-copy' else 0)
                self.assertEqual(self.logs.charged['manager'], expected)

    def test_inspector_host_forwards_original_cancel_deadline_without_ack(self) -> None:
        for mode in ('cancel-before-copy', 'cancel-after-copy'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='task20-inspector-helper-') as directory:
                self.writer = job.LogicalWriter(Path(directory) / 'journal', 2_000_000, 10_000,
                                                self.owner.run_id, self.owner.generation, self.owner.nonce)
                self.logs = SharedLogs(self.writer, 200_000)
                self.logs.allocate(150_000)
                channel = self.run_inspection(self.successful_frames()[:1], mode=mode)
                self.assertEqual(channel.cancel_attempts, 1)
                sent = [row for row in channel.sent if row['action'] == 'cancel_deadline']
                self.assertEqual(len(sent), 1)
                self.owner.require(sent[0])
                self.assertGreater(sent[0]['guestDeadline_s'], 100.0)
                self.assertLessEqual(sent[0]['guestDeadline_s'], 120.0)
                self.assertFalse(any(row['action'].startswith('manager_helper_') for row in channel.sent))
                self.assertEqual(channel.failure.code, 'OwnershipOrRecoveryUnknown')
                self.assertIn('cleanup', channel.failure.reason)

    def test_inspector_host_refuses_success_when_cancel_delivery_or_claim_is_unknown(self) -> None:
        for mode in ('cancel-send-fails', 'cancel-cutoff-expired', 'cancel-cleanup-check-fails'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='task20-inspector-helper-') as directory:
                self.writer = job.LogicalWriter(Path(directory) / 'journal', 2_000_000, 10_000,
                                                self.owner.run_id, self.owner.generation, self.owner.nonce)
                self.logs = SharedLogs(self.writer, 200_000)
                self.logs.allocate(150_000)
                channel = self.run_inspection(self.successful_frames()[:1], mode=mode)
                self.assertEqual(channel.cancel_attempts, int(mode == 'cancel-send-fails'))
                self.assertFalse(any(row['action'] == 'cancel_deadline' for row in channel.sent))
                self.assertFalse(any(row['action'].startswith('manager_helper_') for row in channel.sent))
                self.assertEqual(channel.failure.code, 'OwnershipOrRecoveryUnknown')
                self.assertIn('unconfirmed', channel.failure.reason)

    def test_inspector_host_does_not_send_cancel_after_uncertain_ack(self) -> None:
        event = self.successful_frames()[0]
        channel = self.run_inspection([event], mode='cancel-during-ack')
        self.assertEqual(channel.cancel_attempts, 0)
        self.assertFalse(any(row['action'] == 'cancel_deadline' for row in channel.sent))
        self.assertFalse(any(row['action'].startswith('manager_helper_') for row in channel.sent))
        self.assertEqual(channel.failure.code, 'OwnershipOrRecoveryUnknown')
        self.assertIn('ACK delivery is unconfirmed', channel.failure.reason)
        self.assertEqual(self.logs.charged['manager'], event['bytes'] + len(contracts.encoded(event)))


class _FixtureComplete(Exception):
    pass


class HelperDispatchTests(_HelperProtocolFixture, unittest.TestCase):
    def run_dispatch(self, frames, *, mode='success'):
        started = time.monotonic()
        deadline = Deadline(started + 30, 5)
        budget = dict(job.MAXIMA, wall_s=30, solverWall_s=10, log_bytes=200_000,
                      cumulativeWall_s=0, cumulativeSolverCalls=0)
        test = self

        class Channel:
            def __init__(self):
                self.sent = []
                self.index = 0

            def send(self, frame, *, pulse=None, **_kwargs):
                if pulse is not None:
                    pulse()
                if frame['action'] in ('manager_helper_precharge_ack', 'manager_helper_commit_ack'):
                    event = frames[self.index - 2]
                    target = test.writer.root / 'control' / f'native-event-{self.index - 1}.json'
                    test.assertEqual(contracts.strict_json(target.read_bytes()), event)
                    test.assertGreater(test.logs.charged['manager'], 0)
                self.sent.append(frame)

            def receive(self, *, pulse=None):
                if pulse is not None:
                    pulse()
                self.index += 1
                if self.index == 1:
                    return {'event': 'deadline_sample', **test.owner.frame(),
                            'sampleNonce': self.sent[0]['sampleNonce'], 'guestMonotonic_s': time.monotonic(),
                            'bootId': test.boot, 'timeNamespaceInode': 1234}
                if self.index - 2 < len(frames):
                    return frames[self.index - 2]
                raise _FixtureComplete()

        channel = Channel()
        helper = None if mode == 'no-pin' else SimpleNamespace(sha256=self.sha)
        context = SimpleNamespace(
            value={'budget': budget}, binding={'lease_s': 1, 'stopSealReserve_s': 5},
            writer=self.writer, logs=self.logs, owner=self.owner, started=started, deadline=deadline,
            read_deadline=TighteningDeadline(deadline),
            configuration=SimpleNamespace(manager_log_bytes=self.logs.capacities['manager'],
                                          clock_error_s=0, manager_helper=helper, file_bytes=self.file_bytes),
            native_owner=None, native_clock=None, native_actors={}, root_binding_hash=None,
            native_finished=False, manager_started=False, solver_slots=0, solver_launches=0,
            cancel_endpoint=SimpleNamespace(poll=lambda: None), _cancel=threading.Event(),
            caller=SimpleNamespace(check_job=lambda: None), exchange=lambda *_args: channel)

        def check():
            if mode == 'cancel-before-ack' and 'control/native-event-1.json' in self.writer.paths:
                raise contracts.ContractError('Cancelled', '', 'fixture cancellation before helper ack')

        context.check = check
        original_write = self.writer.write
        original_event = self.logs._event

        def failing_write(relative, raw, **kwargs):
            if ((mode == 'write-failure' and relative == 'control/native-event-1.json')
                    or (mode == 'commit-write-failure' and relative == 'control/native-event-2.json')):
                raise OSError('fixture helper event persistence failed')
            return original_write(relative, raw, **kwargs)

        def shorten_after_charge(kind, stream, count, *, deadline=None):
            original_event(kind, stream, count, deadline=deadline)
            if (kind == 'charge' and stream == 'manager'
                    and ((mode == 'late-precharge' and count == frames[0]['bytes'])
                         or (mode == 'late-copy' and count == len(contracts.encoded(frames[0]))))):
                context.read_deadline.shorten(Deadline(time.monotonic() - .01, 0))

        with patch('tools.cfd.task20_helper_protocol.HelperLedger', return_value=self.ledger), \
                patch.object(self.writer, 'write', side_effect=failing_write), \
                patch.object(self.logs, '_event', side_effect=shorten_after_charge):
            if mode == 'success':
                with self.assertRaises(_FixtureComplete):
                    task20_dispatch.run_started(context)
            elif mode in ('write-failure', 'commit-write-failure'):
                with self.assertRaisesRegex(OSError, 'fixture helper event persistence failed'):
                    task20_dispatch.run_started(context)
            else:
                with self.assertRaises(contracts.ContractError):
                    task20_dispatch.run_started(context)
        return channel

    def test_host_records_precharge_and_commit_before_each_ack(self) -> None:
        birth = self.frame(contracts.encoded(self.birth))
        birth_commit = self.commit(birth)
        output = self.frame(b'output', sequence=2, stream='stdout')
        output_commit = self.commit(output, inode=30)
        exited = self.frame(contracts.encoded(self.exited), sequence=3)
        exited_commit = self.commit(exited, spoolBytes=birth['bytes'] + exited['bytes'])
        channel = self.run_dispatch([birth, birth_commit, output, output_commit, exited, exited_commit])
        acks = [frame['action'] for frame in channel.sent if frame['action'].startswith('manager_helper_')]
        self.assertEqual(acks, ['manager_helper_precharge_ack', 'manager_helper_commit_ack'] * 3)
        frames = [birth, birth_commit, output, output_commit, exited, exited_commit]
        self.assertEqual(self.logs.charged['manager'], birth['bytes'] + output['bytes'] + exited['bytes']
                         + sum(len(contracts.encoded(frame)) for frame in frames))

    def test_host_rejects_missing_pin_before_helper_ack(self) -> None:
        channel = self.run_dispatch([self.frame(contracts.encoded(self.birth))], mode='no-pin')
        self.assertFalse(any(frame['action'].startswith('manager_helper_') for frame in channel.sent))
        self.assertEqual(self.logs.charged['manager'], 0)

    def test_host_does_not_ack_failed_persistence_or_cancellation(self) -> None:
        for mode in ('write-failure', 'cancel-before-ack'):
            with self.subTest(mode=mode):
                with tempfile.TemporaryDirectory(prefix='task20-helper-dispatch-') as directory:
                    self.writer = job.LogicalWriter(Path(directory) / 'journal', 2_000_000, 10_000,
                                                    self.owner.run_id, self.owner.generation, self.owner.nonce)
                    self.logs = SharedLogs(self.writer, 200_000)
                    self.logs.allocate(150_000)
                    self.ledger = HelperLedger(self.owner, self.sha, self.boot, self.file_bytes)
                    frame = self.frame(contracts.encoded(self.birth))
                    channel = self.run_dispatch([frame], mode=mode)
                    self.assertFalse(any(item['action'].startswith('manager_helper_') for item in channel.sent))
                    self.assertEqual(self.logs.charged['manager'], frame['bytes'] + len(contracts.encoded(frame)))
                    self.assertFalse(self.ledger.usable)
                    with self.assertRaises(contracts.ContractError):
                        self.ledger.require_complete()

    def test_failed_commit_copy_cannot_ack_or_reuse_transition(self) -> None:
        birth = self.frame(contracts.encoded(self.birth))
        commit = self.commit(birth)
        channel = self.run_dispatch([birth, commit], mode='commit-write-failure')
        acks = [item['action'] for item in channel.sent if item['action'].startswith('manager_helper_')]
        self.assertEqual(acks, ['manager_helper_precharge_ack'])
        self.assertEqual(self.logs.charged['manager'], birth['bytes'] + len(contracts.encoded(birth))
                         + len(contracts.encoded(commit)))
        self.assertFalse(self.ledger.usable)
        with self.assertRaises(contracts.ContractError):
            self.ledger.require_complete()
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(self.frame(contracts.encoded(self.birth), sequence=2),
                                  self.logs, self.deadline)

    def test_host_copy_must_fit_same_remaining_manager_grant(self) -> None:
        frame = self.frame(contracts.encoded(self.birth))
        # Use a fresh journal because grant splits cannot be replaced or refunded.
        with tempfile.TemporaryDirectory(prefix='task20-helper-copy-budget-') as directory:
            self.writer = job.LogicalWriter(Path(directory) / 'journal', 2_000_000, 10_000,
                                            self.owner.run_id, self.owner.generation, self.owner.nonce)
            self.logs = SharedLogs(self.writer, 200_000)
            self.logs.allocate(frame['bytes'] + len(contracts.encoded(frame)) - 1)
            self.ledger = HelperLedger(self.owner, self.sha, self.boot, self.file_bytes)
            channel = self.run_dispatch([frame], mode='copy-budget')
            self.assertFalse(any(item['action'].startswith('manager_helper_') for item in channel.sent))
            self.assertEqual(self.logs.charged['manager'], frame['bytes'])
            self.assertNotIn('control/native-event-1.json', self.writer.paths)
            self.assertFalse(self.ledger.usable)

    def test_shortened_host_deadline_retains_debits_without_copy_or_ack(self) -> None:
        for mode in ('late-precharge', 'late-copy'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='task20-helper-host-cutoff-') as directory:
                self.writer = job.LogicalWriter(Path(directory) / 'journal', 2_000_000, 10_000,
                                                self.owner.run_id, self.owner.generation, self.owner.nonce)
                self.logs = SharedLogs(self.writer, 200_000)
                self.logs.allocate(150_000)
                self.ledger = HelperLedger(self.owner, self.sha, self.boot, self.file_bytes)
                frame = self.frame(contracts.encoded(self.birth))
                channel = self.run_dispatch([frame], mode=mode)
                self.assertFalse(any(item['action'].startswith('manager_helper_') for item in channel.sent))
                expected = frame['bytes'] + (len(contracts.encoded(frame)) if mode == 'late-copy' else 0)
                self.assertEqual(SharedLogs(self.writer, 200_000).charged['manager'], expected)
                self.assertNotIn('control/native-event-1.json', self.writer.paths)
                self.assertFalse(self.ledger.usable)


@contextmanager
def fixture_root_identity(root: Path):
    """Only simulate ownership; descriptors, filesystem and child remain non-root."""
    lstat, fstat = Path.lstat, os.fstat

    class RootStat:
        def __init__(self, original):
            self.original = original

        def __getattr__(self, name):
            return 0 if name == 'st_uid' else getattr(self.original, name)

    def fake_lstat(path, *args, **kwargs):
        entry = lstat(path, *args, **kwargs)
        return RootStat(entry) if path == root else entry

    def fake_fstat(fd):
        entry = fstat(fd)
        try:
            target = os.readlink('/proc/self/fd/' + str(fd))
        except OSError:
            return entry
        return RootStat(entry) if target == str(root) or target.startswith(str(root) + '/') else entry

    with patch.object(Path, 'lstat', fake_lstat), patch.object(os, 'getuid', return_value=0), \
            patch.object(os, 'fstat', side_effect=fake_fstat):
        yield


@unittest.skipUnless(sys.platform == 'linux', 'requires Linux directory and spool descriptors')
class HelperSpoolLinuxTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='task20-helper-local-spool-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)
        self.config = SimpleNamespace(parent=str(self.root), external_bytes=100_000, file_bytes=16,
                                      manager_log_bytes=128, directory_bytes=32768, block_bytes=4096)
        self.deadline = Deadline(time.monotonic() + 10, 0)

    def root_identity(self):
        return fixture_root_identity(self.root)

    def test_exact_streams_use_distinct_original_inodes(self) -> None:
        with self.root_identity():
            first = task20_manager.append_manager_helper(self.config, 'stdout', b'first',
                                                         self.deadline, previous=None)
            second = task20_manager.append_manager_helper(self.config, 'stdout', b'second',
                                                          self.deadline, previous=first)
            events = task20_manager.append_manager_helper(self.config, 'events', b'event',
                                                          self.deadline, previous=None)
            stderr = task20_manager.append_manager_helper(self.config, 'stderr', b'err',
                                                          self.deadline, previous=None)
        self.assertEqual((self.root / 'manager-helper.stdout').read_bytes(), b'firstsecond')
        self.assertEqual((self.root / 'manager-helper.events').read_bytes(), b'event')
        self.assertEqual((self.root / 'manager-helper.stderr').read_bytes(), b'err')
        self.assertEqual((first['device'], first['inode']), (second['device'], second['inode']))
        self.assertEqual(len({first['inode'], events['inode'], stderr['inode']}), 3)

    def test_inspector_spools_are_disjoint_from_manager_and_do_not_adopt_its_cursor(self) -> None:
        with self.root_identity():
            manager = task20_manager.append_manager_helper(self.config, 'stdout', b'manager',
                                                           self.deadline, previous=None)
            inspector = task20_manager.append_inspector_helper(self.config, 'stdout', b'inspector',
                                                               self.deadline, previous=None)
            with self.assertRaises(contracts.ContractError):
                task20_manager.append_inspector_helper(self.config, 'stdout', b'foreign',
                                                      self.deadline, previous=manager)
            with self.assertRaises(FileExistsError):
                task20_manager.append_inspector_helper(self.config, 'stdout', b'replay',
                                                      self.deadline, previous=None)
        self.assertNotEqual((manager['device'], manager['inode']),
                            (inspector['device'], inspector['inode']))
        self.assertEqual((self.root / 'manager-helper.stdout').read_bytes(), b'manager')
        self.assertEqual((self.root / 'inspector-helper.stdout').read_bytes(), b'inspector')

    def test_inspector_spool_rejects_an_under_reserved_directory(self) -> None:
        self.config.directory_bytes = 4096
        with self.root_identity(), self.assertRaises(contracts.ContractError) as caught:
            task20_manager.append_inspector_helper(self.config, 'events', b'event',
                                                   self.deadline, previous=None)
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertEqual(list(self.root.iterdir()), [])

    def test_segment_rotation_and_changed_original_retain_existing_bytes(self) -> None:
        with self.root_identity():
            first = task20_manager.append_manager_helper(self.config, 'stdout', b'1234567890',
                                                         self.deadline, previous=None)
            second = task20_manager.append_manager_helper(self.config, 'stdout', b'1234567',
                                                          self.deadline, previous=first)
        self.assertEqual((self.root / 'manager-helper.stdout').read_bytes(), b'1234567890123456')
        path = self.root / 'manager-helper.stdout.00000001'
        self.assertEqual(path.read_bytes(), b'7')
        with path.open('ab') as stream:
            stream.write(b'x')
        with self.root_identity(), self.assertRaises(contracts.ContractError) as caught:
            task20_manager.append_manager_helper(self.config, 'stdout', b'next',
                                                 self.deadline, previous=second)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(path.read_bytes(), b'7x')

    def test_invalid_chunk_and_unknown_stream_create_no_file(self) -> None:
        with self.root_identity():
            for name, raw in (('stdout', b'x' * 32769), ('foreign', b'x')):
                with self.subTest(name=name), self.assertRaises(contracts.ContractError):
                    task20_manager.append_manager_helper(self.config, name, raw,
                                                         self.deadline, previous=None)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_one_chunk_crosses_multiple_contiguous_segments(self) -> None:
        raw = bytes(range(40))
        with self.root_identity():
            result = task20_manager.append_manager_helper(self.config, 'stdout', raw,
                                                          self.deadline, previous=None)
            result = task20_manager.append_manager_helper(self.config, 'stdout', b'1234567890',
                                                          self.deadline, previous=result)
        paths = [self.root / spool_segment_name('manager-helper.stdout', index) for index in range(4)]
        self.assertEqual(b''.join(path.read_bytes() for path in paths), raw + b'1234567890')
        self.assertEqual([path.stat().st_size for path in paths], [16, 16, 16, 2])
        self.assertEqual(result['total'], 50)
        self.assertEqual([part['segmentIndex'] for part in result['segments']], [2, 3])
        self.assertEqual(len({tuple(pair) for pair in result['identities']}), 4)

    def test_rotation_rechecks_full_previous_inode_and_never_adopts_next(self) -> None:
        with self.root_identity():
            first = task20_manager.append_manager_helper(self.config, 'stdout', b'x' * 16,
                                                          self.deadline, previous=None)
        path = self.root / 'manager-helper.stdout'
        path.rename(self.root / 'displaced')
        path.write_bytes(b'x' * 16)
        with self.root_identity(), self.assertRaises(contracts.ContractError) as caught:
            task20_manager.append_manager_helper(self.config, 'stdout', b'y',
                                                 self.deadline, previous=first)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertFalse((self.root / 'manager-helper.stdout.00000001').exists())
        self.assertEqual((self.root / 'displaced').read_bytes(), b'x' * 16)

    def test_directory_inventory_and_stream_grant_are_enforced(self) -> None:
        self.config.directory_bytes = 4096
        with self.root_identity(), self.assertRaises(contracts.ContractError) as caught:
            task20_manager.append_manager_helper(self.config, 'stdout', b'x',
                                                 self.deadline, previous=None)
        self.assertEqual(caught.exception.code, 'StorageFailure')
        self.assertEqual(list(self.root.iterdir()), [])
        self.config.directory_bytes = 32768
        with self.root_identity():
            result = task20_manager.append_manager_helper(self.config, 'stdout', b'x' * 128,
                                                           self.deadline, previous=None)
            with self.assertRaises(contracts.ContractError) as caught:
                task20_manager.append_manager_helper(self.config, 'stdout', b'y',
                                                     self.deadline, previous=result)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        self.assertEqual(sum(path.stat().st_size for path in self.root.iterdir()), 128)

    def test_second_segment_write_failure_preserves_first_and_partial_original(self) -> None:
        actual_write = os.write
        writes = 0

        def fail_second_segment(fd, raw):
            nonlocal writes
            writes += 1
            if writes == 1:
                return actual_write(fd, raw)
            if writes == 2:
                return actual_write(fd, raw[:2])
            raise OSError('fixture second segment write failed')

        with self.root_identity(), patch.object(os, 'write', side_effect=fail_second_segment):
            with self.assertRaisesRegex(OSError, 'fixture second segment write failed'):
                task20_manager.append_manager_helper(self.config, 'stdout', b'x' * 24,
                                                     self.deadline, previous=None)
        self.assertEqual((self.root / 'manager-helper.stdout').read_bytes(), b'x' * 16)
        self.assertEqual((self.root / 'manager-helper.stdout.00000001').read_bytes(), b'x' * 2)

    def test_late_fsync_preserves_bytes_but_is_not_success(self) -> None:
        deadline = Deadline(time.monotonic() + .2, 0)
        actual_fsync = os.fsync
        calls = []

        def late_fsync(fd):
            calls.append(fd)
            actual_fsync(fd)
            time.sleep(max(0, deadline.end - time.monotonic()) + .02)

        with self.root_identity(), patch.object(os, 'fsync', side_effect=late_fsync):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_manager.append_manager_helper(self.config, 'events', b'event',
                                                     deadline, previous=None)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(len(calls), 1)
        self.assertEqual((self.root / 'manager-helper.events').read_bytes(), b'event')


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires non-root Linux pipes, pidfd and wait4')
class HelperRealPipeTests(unittest.TestCase):
    def exercise(self, *, drop_commit: bool, segmented: bool = False) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-helper-real-pipe-') as directory:
            base = Path(directory)
            guest_root = base / 'guest'
            guest_root.mkdir(mode=0o700)
            config = SimpleNamespace(parent=str(guest_root), external_bytes=5_000_000,
                                     file_bytes=256 if segmented else 100_000,
                                     manager_log_bytes=300_000, directory_bytes=2_097_152, block_bytes=4096)
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(base / 'host', 4_000_000, 10_000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 400_000)
            logs.allocate(300_000)
            deadline = Deadline(time.monotonic() + (90 if segmented else 45), 0)
            program_path = str(Path(sys.executable).resolve())
            resolved, count, sha = task20_initialization.target_file(program_path)
            program = {'path': program_path, 'resolved': resolved, 'bytes': count, 'sha256': sha}
            actual_uid = os.geteuid()
            host_read, guest_write = os.pipe()
            guest_read, host_write = os.pipe()
            host, guest = FdChannel(host_read, host_write, deadline), FdChannel(guest_read, guest_write, deadline)
            host.max_bytes = guest.max_bytes = 1048576
            frames, acknowledgements, failures = [], [], []

            def peer() -> None:
                pending = None
                cursors = {}
                try:
                    while True:
                        frame = host.receive()
                        if frame.get('event') == 'fixture_shutdown':
                            return
                        owner.require(frame)
                        frames.append(frame)
                        encoded_frame = contracts.encoded(frame)
                        logs.append('manager', 'control/fixture-transport.raw', encoded_frame,
                                    deadline=deadline)
                        identity = {key: frame[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}
                        if frame['event'] == 'manager_helper_precharge':
                            self.assertIsNone(pending)
                            raw = b''.join(base64.b64decode(part, validate=True) for part in frame['data'])
                            self.assertEqual((len(raw), contracts.digest(raw)),
                                             (frame['bytes'], frame['sha256']))
                            logs.charge('manager', len(raw), deadline=deadline)
                            pending = (identity, raw, 0)
                            ack = {'action': 'manager_helper_precharge_ack', **owner.frame(), **identity}
                        else:
                            self.assertEqual(frame['event'], 'manager_helper_commit')
                            self.assertIsNotNone(pending)
                            self.assertEqual(identity, pending[0])
                            previous = cursors.get(frame['stream'])
                            new_segment = previous is None or previous['spoolBytes'] == config.file_bytes
                            index = 0 if previous is None else previous['segmentIndex'] + int(new_segment)
                            before = 0 if new_segment else previous['spoolBytes']
                            count = min(len(pending[1]) - pending[2], config.file_bytes - before)
                            self.assertEqual(frame['segmentIndex'], index)
                            self.assertEqual(frame['spoolBytes'], before + count)
                            if not new_segment:
                                self.assertEqual((frame['device'], frame['inode']),
                                                 (previous['device'], previous['inode']))
                            path = guest_root / spool_segment_name('manager-helper.' + frame['stream'],
                                                                   frame['segmentIndex'])
                            node = path.stat()
                            self.assertEqual((node.st_dev, node.st_ino, node.st_size),
                                             (frame['device'], frame['inode'], frame['spoolBytes']))
                            self.assertTrue(path.read_bytes().endswith(pending[1][pending[2]:pending[2] + count]))
                            cursors[frame['stream']] = {key: frame[key]
                                for key in ('segmentIndex', 'device', 'inode', 'spoolBytes')}
                            pending = (pending[0], pending[1], pending[2] + count)
                            if pending[2] == len(pending[1]):
                                pending = None
                            ack = {'action': 'manager_helper_commit_ack', **owner.frame(), **identity,
                                   **{key: frame[key] for key in ('segmentIndex', 'device', 'inode', 'spoolBytes')}}
                        logs.append('manager', f'control/fixture-event-{len(frames)}.json',
                                    encoded_frame, deadline=deadline)
                        if drop_commit and frame['event'] == 'manager_helper_commit':
                            return
                        acknowledgements.append(ack)
                        logs.append('manager', 'control/fixture-acks.raw', contracts.encoded(ack),
                                    deadline=deadline)
                        host.send(ack)
                except BaseException as exc:
                    failures.append(exc)
                finally:
                    os.close(host_read)
                    os.close(host_write)

            thread = threading.Thread(target=peer, name='task20-helper-fixture-peer')
            thread.start()

            def exchange(frame, expected, _deadline):
                guest.send(frame)
                return guest.receive()

            client = HelperSpoolClient(owner, exchange,
                lambda stream, raw, end, previous: task20_manager.append_manager_helper(
                    config, stream, raw, end, previous=previous), config.file_bytes)
            code = ("import sys,time; time.sleep(2)" if drop_commit else
                    "import sys,time; time.sleep(.2); print(" + ("'x'*600" if segmented else "'out'")
                    + ",flush=True); print('err',file=sys.stderr,flush=True)")
            expected_stdout = (b'x' * 600 + b'\n') if segmented else b'out\n'
            argv = [program_path, '-I', '-S', '-B', '-u', '-c', code]
            try:
                with fixture_root_identity(guest_root):
                    if drop_commit:
                        with self.assertRaises(contracts.ContractError):
                            task20_initialization.run_helper(argv, client, deadline, program=program)
                    else:
                        self.assertEqual(task20_initialization.run_helper(argv, client, deadline,
                                                                         program=program), expected_stdout)
                if not drop_commit:
                    guest.send({'event': 'fixture_shutdown'})
            finally:
                os.close(guest_write)
                thread.join(timeout=5)
                os.close(guest_read)
            self.assertFalse(thread.is_alive())
            self.assertEqual(failures, [])
            event_paths = sorted(guest_root.glob('manager-helper.events*'))
            original_events = b''.join(path.read_bytes() for path in event_paths)
            events = [contracts.strict_json(line) for line in original_events.splitlines()]
            if drop_commit:
                self.assertEqual([event['event'] for event in events], ['created'])
                self.assertFalse(client.usable)
                self.assertEqual([frame['event'] for frame in frames],
                                 ['manager_helper_precharge', 'manager_helper_commit'])
            else:
                self.assertEqual([event['event'] for event in events], ['created', 'exited'])
                receipt = events[1]['wait4']
                self.assertEqual(receipt['uid'], actual_uid)
                self.assertEqual(receipt['parentPid'], os.getpid())
                self.assertEqual(receipt['executableSha256'], sha)
                self.assertEqual(receipt['cpuScope'], 'child-and-waited-descendants')
                self.assertEqual(receipt['total_s'], receipt['user_s'] + receipt['system_s'])
                stdout_paths = sorted(guest_root.glob('manager-helper.stdout*'))
                self.assertEqual(b''.join(path.read_bytes() for path in stdout_paths), expected_stdout)
                self.assertEqual((guest_root / 'manager-helper.stderr').read_bytes(), b'err\n')
                self.assertTrue(all(path.stat().st_size <= config.file_bytes
                                    for path in [*event_paths, *stdout_paths]))
                if segmented:
                    self.assertGreater(len(stdout_paths), 1)
                    self.assertGreater(len(event_paths), 1)
                self.assertTrue(client.usable)
            originals = sum(frame['bytes'] for frame in frames
                            if frame['event'] == 'manager_helper_precharge')
            transport_and_copies = 2 * sum(len(contracts.encoded(frame)) for frame in frames)
            ack_bytes = sum(len(contracts.encoded(frame)) for frame in acknowledgements)
            self.assertEqual(logs.charged['manager'], originals + transport_and_copies + ack_bytes)

    def test_real_child_pipe_spool_and_wait4_with_fixture_ownership(self) -> None:
        self.exercise(drop_commit=False)

    def test_lost_commit_ack_preserves_local_original_and_charge(self) -> None:
        self.exercise(drop_commit=True)

    def test_real_child_pipe_with_segmented_events_and_large_output(self) -> None:
        self.exercise(drop_commit=False, segmented=True)


if __name__ == '__main__':
    unittest.main()
