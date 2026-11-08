"""Local private-pipe protocol checks; no native manager or CFD execution."""
from __future__ import annotations

from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import contracts, job, task20_dispatch
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_protocol import Deadline, Owner


PEER = r"""
import base64, hashlib, json, queue, sys, threading, time
from pathlib import Path

mode = sys.argv[1]
def send(value):
    print(json.dumps(value, separators=(',', ':')), flush=True)
def read():
    return json.loads(sys.stdin.buffer.readline())

sample_request = read()
owner = {k: sample_request[k] for k in ('jobId', 'runId', 'generation', 'nonce')}
send({'event': 'deadline_sample', **owner, 'sampleNonce': sample_request['sampleNonce'],
      'guestMonotonic_s': time.monotonic(), 'bootId': 'fixture-boot', 'timeNamespaceInode': 1234})
read()
identity = {'pid': 42, 'startTicks': 123, 'uid': 61234, 'bootId': 'fixture-boot',
            'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 456,
            'unitInvocationId': 'fixture-unit'}
if mode == 'origin-before-owner':
    send({'event': 'seal_origin_precharge', **owner, 'rootBindingSha256': 'b' * 64,
          'bytes': 23, 'sha256': 'c' * 64})
send({'event': 'ownership_ready', **owner, 'nativeOwner': identity})
binding = read()
origin = {'event': 'seal_origin_precharge', **owner, 'rootBindingSha256': binding['rootBindingSha256'],
          'bytes': 23, 'sha256': 'c' * 64}
if mode == 'origin-wrong-owner':
    origin['nonce'] = 'wrong'
elif mode == 'origin-wrong-root':
    origin['rootBindingSha256'] = '0' * 64
elif mode == 'origin-zero':
    origin['bytes'] = 0
elif mode == 'origin-bytes-alias':
    origin['bytes'] = 23.0
elif mode == 'origin-bad-hash':
    origin['sha256'] = 'bad'
elif mode == 'origin-uppercase-hash':
    origin['sha256'] = 'C' * 64
elif mode == 'origin-over-budget':
    origin['bytes'] = 150001
if mode != 'origin-no-precharge':
    send(origin)
    ack = read()
    expected = {'action': 'seal_origin_precharge_ack', **owner,
                'rootBindingSha256': binding['rootBindingSha256'], 'bytes': 23, 'sha256': 'c' * 64}
    if ack != expected:
        sys.exit(31)
    Path(sys.argv[2]).with_name('origin-ack-received').touch()
    if mode == 'origin-duplicate':
        send(origin)
saved = {'event': 'root_binding_saved', **owner, 'rootBindingSha256': binding['rootBindingSha256'],
         'originBytes': 23, 'originSha256': 'c' * 64}
if mode == 'origin-saved-bytes':
    saved['originBytes'] += 1
elif mode == 'origin-saved-bytes-alias':
    saved['originBytes'] = 23.0
elif mode == 'origin-saved-hash':
    saved['originSha256'] = '0' * 64
send(saved)
if mode != 'buffered-pulse' and read()['action'] != 'lease':
    sys.exit(9)
native_owner = {'event': 'owner', **owner, **identity}
if mode == 'alias-owner':
    native_owner['pid'] = 42.0
stages = [{'event': 'stage_started', 'name': name, 'pid': 50 + index, 'startTicks': 500 + index,
           'pgid': 50 + index, 'argv': ['/fixture/' + name, '-case', '/job/case']}
          for index, name in enumerate(('blockMesh', 'checkMesh', 'simpleFoam'))]
if mode == 'reordered-stages':
    stages[0], stages[1] = stages[1], stages[0]
if mode == 'missing-stage':
    stages.pop(1)
if mode == 'actor-pid-alias':
    stages[0]['pid'] = 50.0
if mode == 'actor-birth-alias':
    stages[0]['startTicks'] = 500.0
if mode == 'actor-pgid-alias':
    stages[0]['pgid'] = 50.0
if mode == 'stage-before-owner':
    send(stages.pop(0))
send(native_owner)
journal = b'journal'
journal_hash = hashlib.sha256(journal).hexdigest()
send({'event': 'log_precharge', **owner, 'sequence': 1, 'stream': 'native.events.jsonl',
      'bytes': len(journal), 'sha256': journal_hash})
while True:
    frame = read()
    if frame['action'] == 'lease':
        continue
    expected = {'action': 'native_log_precharge_ack', **owner, 'sequence': 1,
                'stream': 'native.events.jsonl', 'bytes': len(journal), 'sha256': journal_hash}
    if frame != expected:
        sys.exit(41)
    break
Path(sys.argv[2]).with_name('native-journal-ack-received').touch()
for stage in stages:
    if stage['name'] == 'simpleFoam' and mode != 'solver-before-reservation':
        send({'event': 'solver_slot_reserved'})
    send(stage)
if mode == 'solver-before-reservation':
    send({'event': 'solver_slot_reserved'})
native_hash = hashlib.sha256(b'abc').hexdigest()
native_log = {'event': 'log_precharge', **owner, 'sequence': 2, 'stream': 'simpleFoam.stdout',
              'bytes': 3, 'sha256': native_hash}
send(native_log)
while True:
    frame = read()
    if frame['action'] == 'lease':
        continue
    expected = {'action': 'native_log_precharge_ack', **owner, 'sequence': 2,
                'stream': 'simpleFoam.stdout', 'bytes': 3, 'sha256': native_hash}
    if frame != expected:
        sys.exit(40)
    break
Path(sys.argv[2]).with_name('native-log-ack-received').touch()
for stream in ('snapshot.stderr', 'snapshot.stdout', 'blockMesh.stderr', 'blockMesh.stdout',
               'checkMesh.stderr', 'checkMesh.stdout', 'simpleFoam.stderr', 'simpleFoam.stdout'):
    if mode == 'native-log-missing' and stream == 'simpleFoam.stdout':
        continue
    data = b'abc' if stream == 'simpleFoam.stdout' else b''
    if stream == 'simpleFoam.stdout' and mode == 'native-log-unmatched':
        data = b'xyz'
    if stream == 'simpleFoam.stdout' and mode == 'native-log-unmetered':
        data += b'x'
    path = 'native-logs/' + stream
    if data:
        send({'event': 'artifact_chunk', 'path': path, 'offset': 0,
              'base64': [base64.b64encode(data).decode('ascii')]})
    send({'event': 'artifact_end', 'path': path, 'bytes': len(data),
          'sha256': hashlib.sha256(data).hexdigest()})
if mode != 'native-journal-missing':
    data = b'Journal' if mode == 'native-journal-unmatched' else journal
    if mode == 'native-journal-unmetered':
        data += b'x'
    send({'event': 'artifact_chunk', 'path': 'native.events.jsonl', 'offset': 0,
          'base64': [base64.b64encode(data).decode('ascii')]})
    send({'event': 'artifact_end', 'path': 'native.events.jsonl', 'bytes': len(data),
          'sha256': hashlib.sha256(data).hexdigest()})
terminal = {'event': 'manager_finished', **owner, 'nativeUnitWaitExit': 0,
            'managerContractExit': 0, 'payloadExitBytes': 12, 'payloadExitSha256': 'a' * 64}
if mode == 'premature':
    send(terminal)
else:
    finished = {'event': 'finished', 'contractExit': 0, 'solverCalls': 1, 'log_bytes': 3 + len(journal),
                'nativeStageCount': 3}
    if mode == 'native-failure':
        finished['contractExit'] = 7
        terminal.update(nativeUnitWaitExit=7, managerContractExit=7)
    if mode == 'alias-count':
        finished['solverCalls'] = 1.0
    if mode == 'wrong-stage-count':
        finished['nativeStageCount'] = 2
    if mode == 'alias-stage-count':
        finished['nativeStageCount'] = 3.0
    if mode == 'stderr-before-finished':
        stderr = {'event': 'manager_log_precharge', **owner, 'sequence': 1,
                  'bytes': 17, 'sha256': 'd' * 64}
        send(stderr)
        while True:
            frame = read()
            if frame['action'] == 'lease':
                continue
            expected = {'action': 'manager_log_precharge_ack', **owner, 'sequence': 1,
                        'bytes': 17, 'sha256': 'd' * 64}
            if frame != expected:
                sys.exit(36)
            break
        part = {'segmentIndex': 0, 'device': 10, 'inode': 11, 'spoolBytes': 17}
        commit = {'event': 'manager_log_commit', **owner, 'sequence': 1,
                  'bytes': 17, 'sha256': 'd' * 64, **part}
        send(commit)
        while True:
            frame = read()
            if frame['action'] == 'lease':
                continue
            expected = {'action': 'manager_log_commit_ack', **owner, 'sequence': 1,
                        'bytes': 17, 'sha256': 'd' * 64, **part}
            if frame != expected:
                sys.exit(38)
            break
        Path(sys.argv[2]).with_name('stderr-ack-received').touch()
    if mode == 'buffered-pulse':
        time.sleep(.6)
    send(finished)
    if mode in ('post-finish-lease', 'buffered-pulse'):
        received = queue.Queue()
        threading.Thread(target=lambda: received.put(read()), daemon=True).start()
        try:
            frame = received.get(timeout=1.5)
        except queue.Empty:
            sys.exit(24)
        if frame != {'action': 'lease', **owner}:
            sys.exit(25)
    if mode == 'duplicate-finished':
        send(finished)
    if mode != 'missing-precharge':
        tail_bytes = 150001 if mode == 'over-budget' else 0 if mode == 'zero-precharge' else 12
        payload = {'event': 'payload_exit_precharge', **owner, 'rootBindingSha256': binding['rootBindingSha256'],
                   'bytes': tail_bytes, 'sha256': 'a' * 64}
        send(payload)
        while True:
            frame = read()
            if frame['action'] == 'lease':
                continue
            expected = {'action': 'payload_exit_precharge_ack', **owner,
                        'rootBindingSha256': binding['rootBindingSha256'],
                        'bytes': 12, 'sha256': 'a' * 64}
            if frame != expected:
                sys.exit(33)
            break
        Path(sys.argv[2]).with_name('payload-ack-received').touch()
    if mode == 'duplicate-precharge':
        send(payload)
    if mode == 'wrong-owner':
        terminal['generation'] = False
    if mode == 'wrong-count':
        terminal['payloadExitBytes'] = 13
    if mode == 'alias-terminal-count':
        terminal['payloadExitBytes'] = 12.0
    if mode == 'wrong-native-exit':
        terminal['nativeUnitWaitExit'] = 1
    if mode == 'wrong-contract-exit':
        terminal['managerContractExit'] = 4
    if mode == 'missing-hash':
        del terminal['payloadExitSha256']
    if mode == 'short-hash':
        terminal['payloadExitSha256'] = 'a' * 63
    if mode == 'uppercase-hash':
        terminal['payloadExitSha256'] = 'A' * 64
    if mode == 'numeric-hash':
        terminal['payloadExitSha256'] = 0
    if mode != 'missing-terminal':
        send(terminal)
    if mode == 'extra':
        send({'event': 'unexpected-after-manager-finished'})
if mode == 'missing-terminal':
    target = Path(sys.argv[2])
    until = time.monotonic() + 5
    while not target.exists() and time.monotonic() < until:
        time.sleep(.01)
    sys.exit(0 if target.exists() else 12)
while True:
    raw = sys.stdin.buffer.readline()
    if not raw:
        sys.exit(10)
    frame = json.loads(raw)
    if frame['action'] == 'lease':
        continue
    expected = {'action': 'manager_finish_ack', **owner, 'payloadExitBytes': 12,
                'payloadExitSha256': 'a' * 64}
    if frame != expected:
        sys.exit(11)
    Path(sys.argv[2]).with_name('finish-ack-received').touch()
    break
sys.stdin.buffer.read()
"""


def _reap_peer(child) -> None:
    try:
        if child.poll() is None:
            child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
    finally:
        for stream in (child.stdin, child.stdout, child.stderr):
            stream.close()


class ManagerTailTests(unittest.TestCase):
    def test_exchange_constructor_timeout_kills_owned_child_and_closes_pipes(self) -> None:
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired('fixture-peer', 5), 0]
        original = contracts.ContractError('RuntimeBlocked', '', 'injected binding failure')
        with patch.object(subprocess, 'Popen', return_value=child), \
                patch(__name__ + '.OwnedExchange', side_effect=original):
            with self.assertRaises(contracts.ContractError) as caught:
                self.run_peer('normal')
        self.assertIs(caught.exception, original)
        child.terminate.assert_called_once()
        child.kill.assert_called_once()
        self.assertEqual(child.wait.call_count, 2)
        for stream in (child.stdin, child.stdout, child.stderr):
            stream.close.assert_called_once()

    def test_log_check_waits_for_active_writer_transaction(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-log-transaction-') as directory:
            writer = job.LogicalWriter(Path(directory) / 'run', 1000000, 1000,
                                       str(uuid.uuid4()), 0, str(uuid.uuid4()))
            logs = SharedLogs(writer, 200000)
            logs.allocate(150000)
            checking = threading.Event()
            completed = threading.Event()
            failures = []

            def check_logs():
                checking.set()
                try:
                    logs.charge('manager', 12)
                except BaseException as exc:
                    failures.append(exc)
                finally:
                    completed.set()

            with writer.mutex:
                writer.poisoned = True
                thread = threading.Thread(target=check_logs)
                thread.start()
                try:
                    self.assertTrue(checking.wait(5))
                    self.assertFalse(completed.wait(.1))
                finally:
                    writer.poisoned = False
            thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(failures, [])
            self.assertEqual(logs.charged['manager'], 12)
            with writer.mutex:
                writer.poisoned = True
            with self.assertRaises(contracts.ContractError) as caught:
                logs.charge('manager', 1)
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_log_check_during_real_writer_commit(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-real-write-') as directory:
            writer = job.LogicalWriter(Path(directory) / 'run', 1000000, 1000,
                                       str(uuid.uuid4()), 0, str(uuid.uuid4()))
            logs = SharedLogs(writer, 200000)
            logs.allocate(150000)
            reserved = threading.Event()
            release = threading.Event()
            checking = threading.Event()
            completed = threading.Event()
            failures = []
            actual_write = writer._checked_write

            def paused_write(stream, raw):
                if threading.current_thread().name == 'real-writer' and writer.poisoned:
                    reserved.set()
                    if not release.wait(5):
                        raise TimeoutError('test did not release real writer')
                return actual_write(stream, raw)

            def write_payload():
                try:
                    writer.write('payload.txt', b'actual committed payload')
                except BaseException as exc:
                    failures.append(exc)

            def charge_log():
                checking.set()
                try:
                    logs.charge('manager', 12)
                except BaseException as exc:
                    failures.append(exc)
                finally:
                    completed.set()

            with patch.object(writer, '_checked_write', side_effect=paused_write):
                producer = threading.Thread(target=write_payload, name='real-writer')
                consumer = threading.Thread(target=charge_log)
                producer.start()
                try:
                    self.assertTrue(reserved.wait(5))
                    self.assertTrue(writer.poisoned)
                    consumer.start()
                    self.assertTrue(checking.wait(5))
                    self.assertFalse(completed.wait(.1))
                finally:
                    release.set()
                    producer.join(5)
                    if consumer.ident is not None:
                        consumer.join(5)
            self.assertFalse(producer.is_alive())
            self.assertFalse(consumer.is_alive())
            self.assertEqual(failures, [])
            self.assertFalse(writer.poisoned)
            self.assertEqual((writer.root / 'payload.txt').read_bytes(), b'actual committed payload')
            self.assertEqual(logs.charged['manager'], 12)

    def run_peer(self, mode: str) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-manager-tail-') as directory:
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(Path(directory) / 'run', 1000000, 1000,
                                       owner.run_id, owner.generation, owner.nonce)
            marker = Path(directory) / 'tail-precharge-consumed'
            origin_ack_marker = marker.with_name('origin-ack-received')
            payload_ack_marker = marker.with_name('payload-ack-received')
            finish_ack_marker = marker.with_name('finish-ack-received')
            stderr_ack_marker = marker.with_name('stderr-ack-received')
            native_ack_marker = marker.with_name('native-log-ack-received')
            journal_ack_marker = marker.with_name('native-journal-ack-received')
            class MarkerLogs(SharedLogs):
                def charge(self, stream, count, *, deadline=None):
                    super().charge(stream, count, deadline=deadline)
                    if stream == 'manager' and count == 12:
                        marker.touch()
            logs = MarkerLogs(writer, 200000)
            logs.allocate(150000)
            started = time.monotonic()
            deadline = Deadline(started + 25, 5)
            budget = dict(job.MAXIMA, wall_s=30, solverWall_s=10, log_bytes=200000,
                          cumulativeWall_s=0, cumulativeSolverCalls=0)
            child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', PEER, mode, str(marker),
                                      str(writer.root)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                exchange = OwnedExchange(child, deadline, logs, 'control/local-private')
            except BaseException:
                _reap_peer(child)
                raise
            actual_send = exchange.send
            def verify_host_ack(frame, **kwargs):
                actions = {
                    'seal_origin_precharge_ack': ('seal_origin_precharge', 'manager'),
                    'payload_exit_precharge_ack': ('payload_exit_precharge', 'manager'),
                    'manager_log_precharge_ack': ('manager_log_precharge', 'manager'),
                    'manager_log_commit_ack': ('manager_log_commit', None),
                    'native_log_precharge_ack': ('log_precharge', 'native'),
                    'manager_finish_ack': ('manager_finished', None),
                }
                action = frame.get('action')
                if action in actions:
                    name, charged = actions[action]
                    expected = {'event': name, **{key: value for key, value in frame.items() if key != 'action'}}
                    if action == 'manager_finish_ack':
                        exit_code = 7 if mode == 'native-failure' else 0
                        expected.update(nativeUnitWaitExit=exit_code, managerContractExit=exit_code)
                    event_raw = contracts.encoded(expected)
                    with writer.mutex:
                        matching = [path for path, meta in writer.paths.items()
                                    if path.startswith('control/native-event-')
                                    and meta == (len(event_raw), contracts.digest(event_raw))]
                        self.assertEqual(len(matching), 1)
                        self.assertEqual((writer.root / matching[0]).read_bytes(), event_raw)
                        if charged is not None:
                            rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                            self.assertTrue(any(row['event'] == 'charge' and row['stream'] == charged
                                                and row['bytes'] == frame['bytes'] for row in rows))
                return actual_send(frame, **kwargs)
            exchange.send = verify_host_ack
            if mode == 'buffered-pulse':
                receive = exchange.receive
                exchange.receive = lambda *, pulse=None: receive()
            inspections = []
            context = SimpleNamespace(
                value={'budget': budget}, binding={'lease_s': 1, 'stopSealReserve_s': 5},
                writer=writer, logs=logs, owner=owner, started=started, deadline=deadline,
                read_deadline=deadline,
                configuration=SimpleNamespace(manager_log_bytes=150000, clock_error_s=0, file_bytes=65536),
                native_owner=None, native_clock=None, native_actors={}, root_binding_hash=None,
                native_finished=False, manager_started=False, solver_slots=0, solver_launches=0,
                cancel_endpoint=SimpleNamespace(poll=lambda: None), _cancel=threading.Event(),
                caller=SimpleNamespace(check_job=lambda: None), check=lambda: None,
                root_bindings=lambda: {'fixture': 'review-only'},
                exchange=lambda *_args: exchange,
                inspect_seal_authority=lambda: inspections.append('called'))
            event_persisted = {'payload': False, 'finish': False}
            if mode in ('origin-ack-cancelled', 'payload-ack-cancelled', 'finish-ack-cancelled'):
                def check():
                    if ((mode == 'origin-ack-cancelled' and 'control/native-event-2.json' in writer.paths)
                            or (mode == 'payload-ack-cancelled' and event_persisted['payload'])
                            or (mode == 'finish-ack-cancelled' and event_persisted['finish'])):
                        raise contracts.ContractError('Cancelled', '', 'fixture cancellation before acknowledgement')
                context.check = check
            actual_write = writer.write
            def failing_write(relative, raw, **kwargs):
                event = (contracts.strict_json(raw).get('event')
                         if relative.startswith('control/native-event-') else None)
                if mode == 'origin-event-write-failure' and relative == 'control/native-event-2.json':
                    raise OSError('fixture origin event persistence failed')
                if ((mode == 'payload-event-write-failure' and event == 'payload_exit_precharge')
                        or (mode == 'finish-event-write-failure' and event == 'manager_finished')):
                    raise OSError('fixture payload event persistence failed')
                result = actual_write(relative, raw, **kwargs)
                if event == 'payload_exit_precharge':
                    event_persisted['payload'] = True
                elif event == 'manager_finished':
                    event_persisted['finish'] = True
                return result
            write_failure = (patch.object(writer, 'write', side_effect=failing_write)
                             if mode in ('origin-event-write-failure', 'payload-event-write-failure',
                                         'finish-event-write-failure', 'payload-ack-cancelled',
                                         'finish-ack-cancelled') else nullcontext())
            try:
                with write_failure, patch('tools.cfd.task20_sealing.seal_run', return_value=(0, {'fixture': True})) as seal:
                    if mode in ('normal', 'stderr-before-finished', 'post-finish-lease', 'buffered-pulse'):
                        result = task20_dispatch.run_started(context)
                        self.assertEqual(result, (0, {'fixture': True}))
                        self.assertEqual(inspections, ['called'])
                        seal.assert_called_once()
                        self.assertEqual(logs.charged['native'], 10)
                        self.assertTrue(journal_ack_marker.exists())
                        self.assertTrue(native_ack_marker.exists())
                        self.assertEqual(context.native_payload_identity, {'bytes': 12, 'sha256': 'a' * 64})
                        self.assertEqual([actor['name'] for actor in context.native_actors.values()],
                                         ['blockMesh', 'checkMesh', 'simpleFoam'])
                        rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                        self.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                            and row['bytes'] == 12 for row in rows))
                        if mode == 'stderr-before-finished':
                            self.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                                and row['bytes'] == 17 for row in rows))
                            self.assertTrue(stderr_ack_marker.exists())
                        self.assertEqual(exchange.observation.read()['exitCodeUnsigned'], 0)
                        self.assertTrue(payload_ack_marker.exists())
                        self.assertTrue(finish_ack_marker.exists())
                    elif mode in ('origin-event-write-failure', 'origin-ack-cancelled'):
                        if mode == 'origin-event-write-failure':
                            with self.assertRaisesRegex(OSError, 'fixture origin event persistence failed'):
                                task20_dispatch.run_started(context)
                        else:
                            with self.assertRaises(contracts.ContractError) as caught:
                                task20_dispatch.run_started(context)
                            self.assertEqual(caught.exception.code, 'Cancelled')
                        rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                        self.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                            and row['bytes'] == 23 for row in rows))
                        self.assertFalse(origin_ack_marker.exists())
                        self.assertEqual(inspections, [])
                        seal.assert_not_called()
                    elif mode in ('payload-event-write-failure', 'finish-event-write-failure',
                                  'payload-ack-cancelled', 'finish-ack-cancelled'):
                        if mode.endswith('event-write-failure'):
                            with self.assertRaisesRegex(OSError, 'fixture payload event persistence failed'):
                                task20_dispatch.run_started(context)
                        else:
                            with self.assertRaises(contracts.ContractError) as caught:
                                task20_dispatch.run_started(context)
                            self.assertEqual(caught.exception.code, 'Cancelled')
                        rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                        self.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                            and row['bytes'] == 12 for row in rows))
                        if mode.startswith('payload-'):
                            self.assertFalse(payload_ack_marker.exists())
                        else:
                            self.assertTrue(payload_ack_marker.exists())
                            self.assertFalse(finish_ack_marker.exists())
                        self.assertEqual(inspections, [])
                        seal.assert_not_called()
                    elif mode == 'native-failure':
                        with self.assertRaises(contracts.ContractError) as caught:
                            task20_dispatch.run_started(context)
                        self.assertEqual(caught.exception.code, 'StageFailure')
                        inventory = json.loads((writer.root / 'control' / 'native-export-inventory.json').read_bytes())
                        self.assertEqual(inventory['nativeFinished']['contractExit'], 7)
                        self.assertEqual(inventory['nativeUnitWaitExit'], 7)
                        self.assertEqual(inspections, [])
                        seal.assert_not_called()
                    else:
                        with self.assertRaises(contracts.ContractError) as caught:
                            task20_dispatch.run_started(context)
                        if mode in ('over-budget', 'origin-over-budget'):
                            self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
                        elif mode == 'missing-hash':
                            self.assertEqual(caught.exception.code, 'MissingField')
                        elif mode in ('native-log-unmatched', 'native-journal-unmatched'):
                            self.assertEqual(caught.exception.code, 'HashMismatch')
                        else:
                            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                        if mode == 'missing-terminal':
                            self.assertTrue(context.native_finished)
                            self.assertTrue(marker.exists())
                        if mode.startswith(('native-log-', 'native-journal-')):
                            self.assertTrue(journal_ack_marker.exists())
                            self.assertTrue(native_ack_marker.exists())
                            self.assertFalse(payload_ack_marker.exists())
                            self.assertFalse(finish_ack_marker.exists())
                            self.assertEqual(logs.charged['native'], 10)
                        self.assertEqual(inspections, [])
                        seal.assert_not_called()
            finally:
                try:
                    exchange.close()
                finally:
                    _reap_peer(child)

    def test_tail_precharge_is_consumed_before_real_pipe_closure(self) -> None:
        self.run_peer('normal')

    def test_origin_precharge_is_durable_before_the_original_ack(self) -> None:
        self.run_peer('normal')

    def test_unbound_replayed_or_mismatched_origin_precharge_is_rejected(self) -> None:
        for mode in ('origin-before-owner', 'origin-no-precharge', 'origin-wrong-owner',
                     'origin-wrong-root', 'origin-zero', 'origin-bytes-alias', 'origin-bad-hash',
                     'origin-uppercase-hash', 'origin-over-budget', 'origin-duplicate', 'origin-saved-bytes',
                     'origin-saved-bytes-alias', 'origin-saved-hash'):
            with self.subTest(mode=mode):
                self.run_peer(mode)

    def test_origin_precharge_write_failure_never_receives_ack(self) -> None:
        self.run_peer('origin-event-write-failure')

    def test_cancellation_after_origin_precharge_never_receives_ack(self) -> None:
        self.run_peer('origin-ack-cancelled')

    def test_payload_and_finish_write_failure_never_receive_ack(self) -> None:
        for mode in ('payload-event-write-failure', 'finish-event-write-failure'):
            with self.subTest(mode=mode):
                self.run_peer(mode)

    def test_cancellation_after_payload_or_finish_event_never_receives_ack(self) -> None:
        for mode in ('payload-ack-cancelled', 'finish-ack-cancelled'):
            with self.subTest(mode=mode):
                self.run_peer(mode)

    def test_manager_stderr_precharge_before_finish_does_not_replace_payload_tail(self) -> None:
        self.run_peer('stderr-before-finished')

    def test_host_keeps_original_lease_after_native_finish_until_manager_finish(self) -> None:
        self.run_peer('post-finish-lease')

    def test_host_pulses_even_when_receive_does_not_wait(self) -> None:
        self.run_peer('buffered-pulse')

    def test_original_native_failure_is_retained_with_unit_exit(self) -> None:
        self.run_peer('native-failure')

    def test_native_export_mismatch_never_reaches_the_seal(self) -> None:
        for mode in ('native-log-unmatched', 'native-log-unmetered', 'native-log-missing',
                     'native-journal-unmatched', 'native-journal-unmetered', 'native-journal-missing'):
            with self.subTest(mode=mode):
                self.run_peer(mode)

    def test_missing_replayed_or_mismatched_tail_cannot_reach_seal(self) -> None:
        for mode in ('missing-terminal', 'missing-precharge', 'zero-precharge', 'over-budget', 'duplicate-precharge',
                     'duplicate-finished', 'premature', 'wrong-owner', 'wrong-count',
                     'wrong-native-exit', 'wrong-contract-exit', 'alias-count', 'alias-terminal-count',
                     'alias-owner', 'extra', 'missing-hash', 'short-hash', 'uppercase-hash', 'numeric-hash',
                     'stage-before-owner', 'missing-stage', 'reordered-stages', 'wrong-stage-count',
                     'alias-stage-count', 'actor-pid-alias', 'actor-birth-alias', 'actor-pgid-alias',
                     'solver-before-reservation'):
            with self.subTest(mode=mode):
                self.run_peer(mode)


if __name__ == '__main__':
    unittest.main()
