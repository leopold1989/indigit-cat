"""Host binding of precharged native chunks to retained exported log bytes."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_dispatch, task20_native_protocol
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_native_protocol import NativeLogLedger
from tools.cfd.task20_protocol import Deadline, Owner, TighteningDeadline


class NativeExportHostTests(unittest.TestCase):
    def exercise(self, mode: str) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-native-export-') as directory:
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(Path(directory) / 'run', 2_000_000, 10_000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 200_000)
            logs.allocate(150_000)
            started = time.monotonic()
            deadline = Deadline(started + 40, 5)
            budget = dict(job.MAXIMA, wall_s=40, solverWall_s=10, log_bytes=200_000,
                          cumulativeWall_s=0, cumulativeSolverCalls=0)
            roots = {'fixture': 'original-root-binding'}
            root_hash = contracts.digest(contracts.encoded(roots))
            identity = {'pid': 42, 'startTicks': 123, 'uid': 61234, 'bootId': 'fixture-boot',
                        'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 1234,
                        'unitInvocationId': 'fixture-invocation'}
            streams = {
                'snapshot.stdout': b'', 'snapshot.stderr': b'',
                'blockMesh.stdout': b'abcdefg', 'blockMesh.stderr': b'x',
                'checkMesh.stdout': b'qr', 'checkMesh.stderr': b'',
                'simpleFoam.stdout': b'!', 'simpleFoam.stderr': b'',
            }
            chunks = {
                'blockMesh': [('blockMesh.stdout', b'abcde'), ('blockMesh.stderr', b'x'),
                              ('blockMesh.stdout', b'fg')],
                'checkMesh': [('checkMesh.stdout', b'qr')],
                'simpleFoam': [('simpleFoam.stdout', b'!')],
            }
            if mode == 'chunk-order':
                chunks['blockMesh'][0], chunks['blockMesh'][2] = (
                    chunks['blockMesh'][2], chunks['blockMesh'][0])
            if mode == 'different-bytes':
                streams['blockMesh.stdout'] = b'Abcdefg'
            elif mode == 'uncharged-tail':
                streams['blockMesh.stdout'] += b'!'
            elif mode == 'uncharged-stream':
                streams['checkMesh.stderr'] = b'?'
            elif mode == 'snapshot-output':
                streams['snapshot.stdout'] = b'?'

            events = [
                {'event': 'ownership_ready', **owner.frame(), 'nativeOwner': identity},
                {'event': 'seal_origin_precharge', **owner.frame(), 'rootBindingSha256': root_hash,
                 'bytes': 23, 'sha256': 'c' * 64},
                {'event': 'root_binding_saved', **owner.frame(), 'rootBindingSha256': root_hash,
                 'originBytes': 23, 'originSha256': 'c' * 64},
                {'event': 'owner', **owner.frame(), **identity},
            ]
            sequence = 0
            journal_raw = b'journal'
            for raw in (journal_raw[:3], journal_raw[3:]):
                sequence += 1
                events.append({'event': 'log_precharge', **owner.frame(), 'sequence': sequence,
                               'stream': 'native.events.jsonl', 'bytes': len(raw), 'sha256': contracts.digest(raw)})
            for index, name in enumerate(('blockMesh', 'checkMesh', 'simpleFoam')):
                if name == 'simpleFoam':
                    events.append({'event': 'solver_slot_reserved'})
                events.append({'event': 'stage_started', 'name': name, 'pid': 50 + index,
                               'startTicks': 500 + index, 'pgid': 50 + index})
                for stream, raw in chunks[name]:
                    sequence += 1
                    events.append({'event': 'log_precharge', **owner.frame(), 'sequence': sequence,
                                   'stream': stream, 'bytes': len(raw), 'sha256': contracts.digest(raw)})

            files: dict[str, bytes] = {}
            for stream, raw in streams.items():
                parts = [raw[offset:offset + 4] for offset in range(0, len(raw), 4)] or [b'']
                for index, part in enumerate(parts):
                    suffix = '' if index == 0 else '.' + str(index).zfill(8)
                    files['native-logs/' + stream + suffix] = part
            files['native.events.jsonl'] = journal_raw[:4]
            files['native.events.jsonl.00000001'] = journal_raw[4:]
            files['case/output.bin'] = b'not a log'
            if mode == 'missing-segment':
                del files['native-logs/blockMesh.stdout.00000001']
            elif mode == 'segment-gap':
                files['native-logs/blockMesh.stdout.00000002'] = files.pop(
                    'native-logs/blockMesh.stdout.00000001')
            elif mode == 'missing-empty-stream':
                del files['native-logs/checkMesh.stderr']
            elif mode == 'missing-snapshot':
                del files['native-logs/snapshot.stderr']
            elif mode == 'extra-empty-segment':
                files['native-logs/blockMesh.stdout.00000002'] = b''
            elif mode == 'forged-segment-name':
                files['native-logs/blockMesh.stdout.extra'] = b''
            elif mode == 'unregistered-log':
                files['native-logs/unregistered.log'] = b'unprecharged'
            elif mode == 'nested-unregistered-log':
                files['native-logs/nested/unregistered.log'] = b''
            elif mode == 'journal-different-bytes':
                files['native.events.jsonl'] = b'Jour'
            elif mode == 'journal-uncharged-tail':
                files['native.events.jsonl.00000001'] += b'!'
            elif mode == 'journal-missing-segment':
                del files['native.events.jsonl.00000001']
            elif mode == 'journal-segment-gap':
                files['native.events.jsonl.00000002'] = files.pop('native.events.jsonl.00000001')
            elif mode == 'journal-extra-empty-segment':
                files['native.events.jsonl.00000002'] = b''
            elif mode == 'journal-forged-segment-name':
                files['native.events.jsonl.extra'] = b''
            for path, raw in sorted(files.items()):
                if raw:
                    events.append({'event': 'artifact_chunk', 'path': path, 'offset': 0,
                                   'base64': [base64.b64encode(raw).decode('ascii')]})
                events.append({'event': 'artifact_end', 'path': path,
                               'bytes': len(raw), 'sha256': contracts.digest(raw)})
            native_bytes = len(journal_raw) + sum(len(raw) for stage in chunks.values() for _, raw in stage)
            events.extend([
                {'event': 'finished', 'contractExit': 0, 'solverCalls': 1,
                 'log_bytes': native_bytes, 'nativeStageCount': 3},
                {'event': 'payload_exit_precharge', **owner.frame(), 'rootBindingSha256': root_hash,
                 'bytes': 31, 'sha256': 'd' * 64},
                {'event': 'manager_finished', **owner.frame(), 'nativeUnitWaitExit': 0,
                 'managerContractExit': 0, 'payloadExitBytes': 31, 'payloadExitSha256': 'd' * 64},
            ])
            if mode == 'manager-copy-overbudget':
                logs.charge('manager', 150_000 - len(contracts.encoded(events[0])) + 1)

            class FixtureChannel:
                def __init__(self) -> None:
                    self.sent = []
                    self.index = -1

                def send(self, frame, *, pulse=None, **_kwargs) -> None:
                    if pulse is not None:
                        pulse()
                    self.sent.append(frame)

                def receive(self, *, pulse=None):
                    if pulse is not None:
                        pulse()
                    self.index += 1
                    if self.index == 0:
                        return {'event': 'deadline_sample', **owner.frame(),
                                'sampleNonce': self.sent[0]['sampleNonce'], 'guestMonotonic_s': time.monotonic(),
                                'bootId': 'fixture-boot', 'timeNamespaceInode': 1234}
                    event = events[self.index - 1]
                    if mode == 'log-copy-overbudget' and event['event'] == 'artifact_chunk' \
                            and event['path'].startswith('native-logs/'):
                        raw = b''.join(base64.b64decode(part) for part in event['base64'])
                        logs.charge('manager', 150_000 - logs.charged['manager'] - len(raw) + 1)
                    if mode == 'history-overbudget' and event['event'] == 'solver_slot_reserved':
                        record = {'event': 'solver_slot_reserved', 'solverCalls': 1,
                                  'cumulativeSolverCalls': 1}
                        logs.charge('manager', 150_000 - logs.charged['manager']
                                    - len(contracts.encoded(record)) + 1)
                    if mode == 'changed-after-export' and event['event'] == 'finished':
                        target = writer.root / 'native' / 'native-logs' / 'blockMesh.stdout'
                        with target.open('r+b') as stream:
                            stream.write(b'ZZZZ')
                    return event

                def finish(self, *, pulse=None) -> None:
                    if pulse is not None:
                        pulse()
                    if mode == 'inventory-overbudget':
                        logs.charge('manager', 150_000 - logs.charged['manager'] - 1024)

            channel = FixtureChannel()
            inspections = []
            context = SimpleNamespace(
                value={'budget': budget}, binding={'lease_s': 1, 'stopSealReserve_s': 5},
                writer=writer, logs=logs, owner=owner, started=started, deadline=deadline,
                read_deadline=deadline,
                configuration=SimpleNamespace(manager_log_bytes=150_000, clock_error_s=0, file_bytes=4),
                native_owner=None, native_clock=None, native_actors={}, root_binding_hash=None,
                native_finished=False, manager_started=False, solver_slots=0, solver_launches=0,
                cancel_endpoint=SimpleNamespace(poll=lambda: None), _cancel=threading.Event(),
                cancel_deadline=None, caller=SimpleNamespace(check_job=lambda: None),
                check=lambda: deadline.remaining(time.monotonic()), root_bindings=lambda: roots,
                exchange=lambda *_args: channel, inspect_seal_authority=lambda: inspections.append(True))
            with patch('tools.cfd.task20_sealing.seal_run', return_value=(0, {'fixture': True})) as seal:
                if mode == 'matched':
                    self.assertEqual(task20_dispatch.run_started(context), (0, {'fixture': True}))
                    seal.assert_called_once()
                    self.assertEqual(inspections, [True])
                else:
                    with self.assertRaises(contracts.ContractError) as caught:
                        task20_dispatch.run_started(context)
                    reasons = {
                        'different-bytes': ('HashMismatch', 'differ from the precharge'),
                        'uncharged-tail': ('OwnershipOrRecoveryUnknown', 'were not precharged'),
                        'uncharged-stream': ('OwnershipOrRecoveryUnknown', 'were not precharged'),
                        'snapshot-output': ('OwnershipOrRecoveryUnknown', 'segment length differs'),
                        'chunk-order': ('HashMismatch', 'differ from the precharge'),
                        'changed-after-export': ('OwnershipOrRecoveryUnknown', 'changed during readback'),
                        'missing-segment': ('OwnershipOrRecoveryUnknown', 'precharged native log bytes are missing'),
                        'segment-gap': ('OwnershipOrRecoveryUnknown', 'segment order differs'),
                        'missing-empty-stream': ('OwnershipOrRecoveryUnknown', 'inventory is missing'),
                        'missing-snapshot': ('OwnershipOrRecoveryUnknown', 'inventory is missing'),
                        'extra-empty-segment': ('OwnershipOrRecoveryUnknown', 'segment length differs'),
                        'forged-segment-name': ('OwnershipOrRecoveryUnknown', 'Noncanonical native log segment'),
                        'unregistered-log': ('OwnershipOrRecoveryUnknown', 'Unknown native log stream'),
                        'nested-unregistered-log': ('OwnershipOrRecoveryUnknown', 'Unknown native log stream'),
                        'journal-different-bytes': ('HashMismatch', 'differ from the precharge'),
                        'journal-uncharged-tail': ('OwnershipOrRecoveryUnknown', 'were not precharged'),
                        'journal-missing-segment': ('OwnershipOrRecoveryUnknown', 'precharged native log bytes are missing'),
                        'journal-segment-gap': ('OwnershipOrRecoveryUnknown', 'segment order differs'),
                        'journal-extra-empty-segment': ('OwnershipOrRecoveryUnknown', 'segment length differs'),
                        'journal-forged-segment-name': ('OwnershipOrRecoveryUnknown', 'Noncanonical native log segment'),
                        'manager-copy-overbudget': ('LogBudgetExceeded', 'aggregate log grant exhausted'),
                        'log-copy-overbudget': ('LogBudgetExceeded', 'aggregate log grant exhausted'),
                        'history-overbudget': ('LogBudgetExceeded', 'aggregate log grant exhausted'),
                        'inventory-overbudget': ('LogBudgetExceeded', 'aggregate log grant exhausted'),
                    }
                    code, reason = reasons[mode]
                    self.assertEqual(caught.exception.code, code)
                    self.assertIn(reason.lower(), caught.exception.reason.lower())
                    seal.assert_not_called()
                    self.assertEqual(inspections, [])
                    if mode != 'inventory-overbudget':
                        self.assertFalse(context.native_finished)
                        self.assertFalse(any(frame.get('action') == 'payload_exit_precharge_ack'
                                             for frame in channel.sent))
                        self.assertFalse(any(frame.get('action') == 'manager_finish_ack' for frame in channel.sent))
            if mode == 'manager-copy-overbudget':
                self.assertFalse(any(frame.get('action') == 'root_binding' for frame in channel.sent))
                self.assertNotIn('control/native-event-1.json', writer.paths)
            elif mode == 'log-copy-overbudget':
                self.assertNotIn('native/native-logs/blockMesh.stderr', writer.paths)
            elif mode == 'history-overbudget':
                self.assertNotIn('control/block-history.jsonl', writer.paths)
                self.assertEqual(context.solver_slots, 0)
            elif mode == 'inventory-overbudget':
                self.assertNotIn('control/native-export-inventory.json', writer.paths)
            else:
                self.assertEqual(sum(frame.get('action') == 'native_log_precharge_ack'
                                     for frame in channel.sent), sequence)
            recovered = SharedLogs(writer, 200_000).charged
            expected_native = (0 if mode == 'manager-copy-overbudget' else
                               len(journal_raw) + sum(len(raw) for name in ('blockMesh', 'checkMesh')
                                                      for _, raw in chunks[name])
                               if mode == 'history-overbudget' else native_bytes)
            self.assertEqual(recovered['native'], expected_native)
            if mode == 'matched':
                event_copies = sum(len(contracts.encoded(event)) for event in events
                                   if event['event'] != 'artifact_chunk')
                exported_log_copies = sum(len(raw) for path, raw in files.items()
                                          if path.startswith('native-logs/') or path.startswith('native.events.jsonl'))
                control_records = sum(writer.paths[path][0] for path in
                                      ('control/block-history.jsonl', 'control/native-export-inventory.json'))
                self.assertEqual(recovered['manager'], 23 + 31 + event_copies + exported_log_copies + control_records)

    def test_interleaved_precharges_match_exported_bytes_across_segments(self) -> None:
        self.exercise('matched')

    def test_changed_or_unprecharged_export_cannot_reach_seal(self) -> None:
        for mode in ('different-bytes', 'uncharged-tail', 'uncharged-stream',
                     'snapshot-output', 'chunk-order', 'changed-after-export'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_missing_extra_or_noncanonical_segments_cannot_reach_seal(self) -> None:
        for mode in ('missing-segment', 'segment-gap', 'missing-empty-stream', 'missing-snapshot',
                     'extra-empty-segment', 'forged-segment-name'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_unregistered_native_log_names_cannot_reach_seal(self) -> None:
        for mode in ('unregistered-log', 'nested-unregistered-log'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_journal_export_is_bound_to_precharged_segment_bytes(self) -> None:
        for mode in ('journal-different-bytes', 'journal-uncharged-tail', 'journal-missing-segment',
                     'journal-segment-gap', 'journal-extra-empty-segment', 'journal-forged-segment-name'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_manager_event_copy_over_budget_stops_before_root_binding(self) -> None:
        self.exercise('manager-copy-overbudget')

    def test_log_copies_and_control_records_cannot_exceed_manager_grant(self) -> None:
        for mode in ('log-copy-overbudget', 'history-overbudget', 'inventory-overbudget'):
            with self.subTest(mode=mode):
                self.exercise(mode)


class NativeExportReadbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task20-native-readback-')
        self.addCleanup(self.temporary.cleanup)
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.writer = job.LogicalWriter(Path(self.temporary.name) / 'run', 1_000_000, 1_000,
                                        owner.run_id, owner.generation, owner.nonce)
        self.ledger = NativeLogLedger(owner)
        self.exports = {}
        for name in ('snapshot.stdout', 'snapshot.stderr', 'blockMesh.stdout', 'blockMesh.stderr',
                     'checkMesh.stdout', 'checkMesh.stderr', 'simpleFoam.stdout', 'simpleFoam.stderr'):
            path = 'native/native-logs/' + name
            self.writer.write(path, b'')
            self.exports[path] = {'path': path, 'bytes': 0, 'sha256': contracts.digest(b'')}
        path = 'native/native.events.jsonl'
        self.writer.write(path, b'')
        self.exports[path] = {'path': path, 'bytes': 0, 'sha256': contracts.digest(b'')}
        self.deadline = TighteningDeadline(Deadline(time.monotonic() + 10, 0))

    def test_shortened_deadline_while_waiting_for_writer_lock_prevents_open(self) -> None:
        entered = threading.Event()
        errors: list[BaseException] = []

        def verify() -> None:
            try:
                self.ledger.verify_exports(self.writer, self.exports, 4, self.deadline, entered.set)
            except BaseException as exc:
                errors.append(exc)

        with patch.object(task20_native_protocol, 'locked_open') as opened:
            self.writer.mutex.acquire()
            thread = threading.Thread(target=verify)
            try:
                thread.start()
                self.assertTrue(entered.wait(5))
                self.deadline.shorten(Deadline(time.monotonic(), 0))
            finally:
                self.writer.mutex.release()
                thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], contracts.ContractError)
        self.assertEqual(errors[0].code, 'BlockBudgetExceeded')
        opened.assert_not_called()

    def test_shortened_deadline_during_read_prevents_later_file_operations(self) -> None:
        original_open = task20_native_protocol.locked_open
        original_lstat = Path.lstat
        expired = threading.Event()
        late_stats = []
        target = self.writer.root / 'native' / 'native-logs' / 'snapshot.stdout'

        @contextmanager
        def delayed_open(path):
            with original_open(path) as source:
                class Reader:
                    def fileno(self):
                        return source.fileno()

                    def read(self, size):
                        raw = source.read(size)
                        self_deadline.shorten(Deadline(time.monotonic(), 0))
                        expired.set()
                        return raw
                yield Reader()

        def observed_lstat(path):
            if expired.is_set() and path == target:
                late_stats.append(path)
            return original_lstat(path)

        self_deadline = self.deadline
        with patch.object(task20_native_protocol, 'locked_open', delayed_open), \
                patch.object(Path, 'lstat', observed_lstat):
            with self.assertRaises(contracts.ContractError) as caught:
                self.ledger.verify_exports(self.writer, self.exports, 4, self.deadline, lambda: None)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertTrue(expired.is_set())
        self.assertEqual(late_stats, [])

    def test_shortened_deadline_during_fstat_prevents_path_stat(self) -> None:
        original_open = task20_native_protocol.locked_open
        original_fstat, original_lstat = os.fstat, Path.lstat
        expired = False
        observed_fd = None
        late_stats = []
        target = self.writer.root / 'native' / 'native-logs' / 'snapshot.stdout'

        @contextmanager
        def capture_open(path):
            nonlocal observed_fd
            with original_open(path) as source:
                observed_fd = source.fileno()
                yield source

        def fstat(fd):
            nonlocal expired
            result = original_fstat(fd)
            if fd == observed_fd:
                self.deadline.shorten(Deadline(time.monotonic(), 0))
                expired = True
            return result

        def lstat(path):
            if expired and path == target:
                late_stats.append(path)
            return original_lstat(path)

        with patch.object(task20_native_protocol, 'locked_open', capture_open), \
                patch.object(os, 'fstat', fstat), patch.object(Path, 'lstat', lstat):
            with self.assertRaises(contracts.ContractError) as caught:
                self.ledger.verify_exports(self.writer, self.exports, 4, self.deadline, lambda: None)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertTrue(expired)
        self.assertEqual(late_stats, [])


if __name__ == '__main__':
    unittest.main()
