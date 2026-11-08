"""Non-root pipe/child fixtures for the inspector helper transaction."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

from tools.cfd import contracts, job
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_helper_protocol import InspectorHelperLedger, spool_segment_name
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner


INSPECTOR = r"""
import hashlib, json, os, sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from tools.cfd import contracts, linux_job, task20_initialization as initialization, task20_native_seal as seal
from tools.cfd.task20_protocol import Owner
from tools.cfd.task20_wait4 import DirectChildWait4
from tools.cfd.tests.test_task20_helper_protocol import fixture_root_identity

owner = Owner(*json.loads(sys.argv[2]))
end, parent = float(sys.argv[3]), Path(sys.argv[4])
nonce = owner.run_id.replace('-', '')
group = '/sys/fs/cgroup/cfdr2' + nonce + '.slice/cfdinspect' + nonce + '.service'
clock = {'bootId': 'fixture-boot', 'timeNamespaceInode': 1}
reader = {**clock, 'pid': 42, 'startTicks': 123, 'uid': 0, 'gid': 0,
          'sessionId': 42, 'pgid': 42, 'cgroupPath': group, 'cgroupInode': 456}
limits = {'cpu.max': '100000 100000', 'memory.max': '268435456',
          'memory.swap.max': '0', 'memory.oom.group': '1'}
python = str(Path(sys.executable).resolve())
program_sha = hashlib.sha256(Path(python).read_bytes()).hexdigest()
helper = SimpleNamespace(path='/usr/bin/systemctl', resolved=python,
                         size=Path(python).stat().st_size, sha256=program_sha)
config = SimpleNamespace(parent=str(parent), file_bytes=65536, manager_log_bytes=150000,
                         external_bytes=500000, directory_bytes=16384, block_bytes=4096,
                         manager_helper=helper)
value = {**owner.frame(), 'budget': {'cpuWorkers': 1, 'memory_bytes': 268435456}}
binding = {'nonce': owner.nonce}
original = {'guestDeadline_s': end, **clock}
unit = 'cfdjob' + nonce + '.service'
argv = ['/usr/bin/systemctl', 'show', unit,
        '--property=InvocationID', '--property=ActiveState',
        '--property=ControlGroup', '--property=LoadState']
actual_identity = linux_job.process_identity
actual_text = Path.read_text
actual_launcher = initialization.bounded_launcher
actual_birth, actual_receipt = DirectChildWait4.identity, DirectChildWait4.receipt
actual_signal, actual_poll = DirectChildWait4.signal_owned, DirectChildWait4.poll

def process_identity(pid):
    if pid == os.getpid():
        return SimpleNamespace(uid=0, cgroup_path=group)
    return actual_identity(pid)

def read_text(path, *args, **kwargs):
    if str(path).startswith('/sys/fs/cgroup/') and path.name in limits:
        return limits[path.name]
    return actual_text(path, *args, **kwargs)

def reported_birth(self):
    return {**actual_birth(self), 'bootId': clock['bootId'], 'uid': 0, 'parentPid': 42,
            'cgroupPath': group, 'cgroupInode': 456}

def reported_receipt(self):
    return {**actual_receipt(self), 'bootId': clock['bootId'], 'uid': 0, 'parentPid': 42,
            'cgroupPath': group, 'cgroupInode': 456}

def reported_signal(self, signum, cutoff):
    result = actual_signal(self, signum, cutoff)
    print('DIRECT_SIGNAL=' + str(signum) + ':' + str(result), file=sys.stderr, flush=True)
    return result

def reported_poll(self):
    result = actual_poll(self)
    if result is not None:
        print('DIRECT_WAIT=' + str(result), file=sys.stderr, flush=True)
    return result

@contextmanager
def fixture_launcher(_argv, deadline, *, environment=None, stop_deadline=None):
    mode = sys.argv[5] if len(sys.argv) > 5 else 'short'
    if mode == 'ignore-term':
        code = ('import pathlib, signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); '
                'pathlib.Path(' + repr(str(parent / 'term-ready')) + ').touch(); time.sleep(30)')
    else:
        duration = '30' if mode == 'long' else '.6'
        code = 'import time; time.sleep(' + duration + '); print("fixture-output", flush=True)'
    command = [python, '-I', '-S', '-B', '-u', '-c', code]
    with actual_launcher(command, deadline, environment=environment, stop_deadline=stop_deadline) as child:
        yield child

def payload(*args, query, pulse):
    pulse()
    return {'event': 'fixture-originals', 'output': query(argv).decode()}

def reply(*args, query, pulse):
    pulse()
    return {'event': 'fixture-reply', 'output': query(argv).decode()}

print('ACTUAL_UID=' + str(os.getuid()), file=sys.stderr, flush=True)
with ExitStack() as stack:
    stack.enter_context(fixture_root_identity(parent))
    stack.enter_context(patch.dict(os.environ, {'INVOCATION_ID': 'fixture'}))
    stack.enter_context(patch.object(linux_job, 'process_identity', side_effect=process_identity))
    stack.enter_context(patch.object(seal, 'read_origin', return_value=original))
    stack.enter_context(patch.object(seal, 'load_configuration', return_value=config))
    stack.enter_context(patch.object(seal, 'verify_loaded_closure'))
    stack.enter_context(patch.object(seal, 'reader_identity', return_value=reader))
    stack.enter_context(patch.object(seal, 'clock_identity', return_value=clock))
    stack.enter_context(patch.object(Path, 'read_text', new=read_text))
    stack.enter_context(patch.object(initialization, 'verify_target_dependencies'))
    stack.enter_context(patch.object(initialization, 'bounded_launcher', fixture_launcher))
    stack.enter_context(patch.object(DirectChildWait4, 'identity', reported_birth))
    stack.enter_context(patch.object(DirectChildWait4, 'receipt', reported_receipt))
    stack.enter_context(patch.object(DirectChildWait4, 'signal_owned', reported_signal))
    stack.enter_context(patch.object(DirectChildWait4, 'poll', reported_poll))
    stack.enter_context(patch.object(seal, 'native_payload_originals', side_effect=payload))
    stack.enter_context(patch.object(seal, 'native_seal_reply', side_effect=reply))
    try:
        result = seal.serve_private_inspection(value, binding, Path('.'))
    except contracts.ContractError as exc:
        print('CONTROL_ERROR=' + exc.code, file=sys.stderr, flush=True)
        sys.exit(4 if exc.code == 'Cancelled' else 8)
    sys.exit(result)
"""


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires an ordinary non-root Linux process, pipes, pidfd and wait4')
class InspectorLiveHelperTests(unittest.TestCase):
    def test_two_accounted_queries_over_real_pipes_and_owned_children(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-inspector-live-') as directory:
            root = Path(directory)
            guest = root / 'guest'
            guest.mkdir(mode=0o700)
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
            deadline = Deadline(time.monotonic() + 30, 0)
            program_sha = hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest()
            writer = job.LogicalWriter(root / 'host', 2_000_000, 10_000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 200_000)
            logs.allocate(150_000)
            child = subprocess.Popen(
                [sys.executable, '-I', '-S', '-B', '-c', INSPECTOR, str(Path.cwd()),
                 json.dumps([owner.job_id, owner.run_id, owner.generation, owner.nonce]),
                 str(deadline.end), str(guest)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            channel = FdChannel(child.stdout.fileno(), child.stdin.fileno(), deadline)
            channel.max_bytes = 1048576
            frames = []
            try:
                channel.send({'action': 'deadline_sample_request', **owner.frame(), 'sampleNonce': 'fixture'})
                sample = channel.receive()
                self.assertEqual(sample['event'], 'deadline_sample')
                ledger = InspectorHelperLedger(owner, program_sha,
                    {'bootId': sample['bootId'], 'timeNamespaceInode': sample['timeNamespaceInode']},
                    65536, sample['readerIdentity'])
                channel.send({'action': 'deadline_grant', **owner.frame(), 'sampleNonce': 'fixture',
                              'guestDeadline_s': deadline.end})
                channel.send({'action': 'seal_authority_check', **owner.frame()})
                while True:
                    frame = channel.receive()
                    raw = contracts.encoded(frame)
                    logs.append('manager', 'control/pipe-stdout.raw', raw, deadline=deadline)
                    if frame['event'] == 'fixture-originals':
                        originals = frame
                        break
                    frames.append(frame)
                    if frame['event'] == 'manager_helper_precharge':
                        ack = ledger.precharge(frame, logs, deadline)
                    else:
                        self.assertEqual(frame['event'], 'manager_helper_commit')
                        name = spool_segment_name('inspector-helper.' + frame['stream'], frame['segmentIndex'])
                        info = (guest / name).stat()
                        self.assertEqual((info.st_dev, info.st_ino, info.st_size),
                                         (frame['device'], frame['inode'], frame['spoolBytes']))
                        ack = ledger.commit(frame, deadline)
                    logs.append('manager', 'control/helper-events.jsonl', raw, deadline=deadline)
                    logs.append('manager', 'control/pipe-stdin.raw', contracts.encoded(ack), deadline=deadline)
                    channel.send(ack)
                reply = channel.receive()
                ledger.require_complete()
                self.assertEqual(len(ledger.receipts), 2)
                self.assertTrue(all(row['exit'] == 0 for row in ledger.receipts))
                self.assertEqual(originals['output'], 'fixture-output\n')
                self.assertEqual(reply, {'event': 'fixture-reply', 'output': 'fixture-output\n'})
                self.assertEqual((guest / 'inspector-helper.stdout').read_bytes(), b'fixture-output\n' * 2)
                self.assertFalse((guest / 'manager-helper.stdout').exists())
                original_events = (guest / 'inspector-helper.events').read_bytes().splitlines()
                self.assertEqual([contracts.strict_json(row)['event'] for row in original_events],
                                 ['created', 'exited', 'created', 'exited'])
                self.assertEqual(sum(row['event'] == 'manager_helper_precharge' for row in frames), 6)
                self.assertEqual(sum(row['event'] == 'manager_helper_commit' for row in frames), 6)
                self.assertGreater(logs.charged['manager'],
                                   sum(row['bytes'] for row in frames if row['event'] == 'manager_helper_precharge'))
                child.stdin.close()
                code = child.wait(timeout=5)
                stderr = child.stderr.read()
                self.assertIn(b'ACTUAL_UID=', stderr)
                self.assertNotIn(b'ACTUAL_UID=0\n', stderr)
                self.assertEqual(code, 0, stderr.decode('utf-8', errors='replace'))
                self.assertEqual(child.stdout.read(), b'')
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=5)
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream is not None and not stream.closed:
                        stream.close()

    def test_cancel_or_aliased_ack_cannot_complete_a_live_helper_transaction(self) -> None:
        for mode, expected_exit in (('cancel', 8), ('aliased-ack', 8), ('eof', 8), ('cancel-deadline', 8),
                                    ('tightened-deadline', 8), ('ignore-term-stop', 8)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='task20-inspector-stop-') as directory:
                root = Path(directory)
                guest = root / 'guest'
                guest.mkdir(mode=0o700)
                owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
                deadline = Deadline(time.monotonic() + 20, 0)
                sha = hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest()
                writer = job.LogicalWriter(root / 'host', 2_000_000, 10_000,
                                           owner.run_id, owner.generation, owner.nonce)
                logs = SharedLogs(writer, 200_000)
                logs.allocate(150_000)
                child = subprocess.Popen(
                    [sys.executable, '-I', '-S', '-B', '-c', INSPECTOR, str(Path.cwd()),
                     json.dumps([owner.job_id, owner.run_id, owner.generation, owner.nonce]),
                     str(deadline.end), str(guest),
                     'ignore-term' if mode in ('tightened-deadline', 'ignore-term-stop')
                     else 'long' if mode in ('cancel', 'aliased-ack', 'eof', 'cancel-deadline') else 'short'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                channel = FdChannel(child.stdout.fileno(), child.stdin.fileno(), deadline)
                channel.max_bytes = 1048576
                pidfd = None
                try:
                    channel.send({'action': 'deadline_sample_request', **owner.frame(), 'sampleNonce': 'fixture'})
                    sample = channel.receive()
                    ledger = InspectorHelperLedger(owner, sha,
                        {'bootId': sample['bootId'], 'timeNamespaceInode': sample['timeNamespaceInode']},
                        65536, sample['readerIdentity'])
                    channel.send({'action': 'deadline_grant', **owner.frame(), 'sampleNonce': 'fixture',
                                  'guestDeadline_s': deadline.end})
                    channel.send({'action': 'seal_authority_check', **owner.frame()})
                    frame = channel.receive()
                    self.assertEqual(frame['event'], 'manager_helper_precharge')
                    birth = contracts.strict_json(b''.join(base64.b64decode(part) for part in frame['data']))
                    self.assertEqual(birth['event'], 'created')
                    pidfd = os.pidfd_open(birth['pid'])
                    stat = (Path('/proc') / str(birth['pid']) / 'stat').read_text()
                    fields = stat[stat.rindex(')') + 2:].split()
                    self.assertEqual((int(fields[1]), int(fields[19])),
                                     (child.pid, birth['startTicks']))
                    ack = ledger.precharge(frame, logs, deadline)
                    logs.append('manager', 'control/helper-events.jsonl', contracts.encoded(frame), deadline=deadline)
                    if mode == 'cancel':
                        channel.send({'action': 'cancel', **owner.frame()})
                    elif mode == 'eof':
                        child.stdin.close()
                    elif mode == 'cancel-deadline':
                        channel.send({'action': 'cancel_deadline', **owner.frame(),
                                      'guestDeadline_s': time.monotonic() + 2})
                    elif mode in ('tightened-deadline', 'ignore-term-stop'):
                        until = time.monotonic() + 3
                        while not (guest / 'term-ready').exists() and time.monotonic() < until:
                            time.sleep(.01)
                        self.assertTrue((guest / 'term-ready').exists())
                        started = time.monotonic()
                        channel.send({'action': 'cancel_deadline', **owner.frame(),
                                      'guestDeadline_s': started + 3})
                        if mode == 'tightened-deadline':
                            channel.send({'action': 'cancel_deadline', **owner.frame(),
                                          'guestDeadline_s': started + .2})
                    else:
                        channel.send(dict(ack, sequence=True))
                    code = child.wait(timeout=1.5 if mode == 'ignore-term-stop' else 5)
                    stderr = child.stderr.read()
                    remaining = child.stdout.read()
                    if mode in ('cancel', 'aliased-ack', 'eof', 'cancel-deadline'):
                        self.assertTrue(select.select([pidfd], [], [], 0)[0],
                                        'inspector exited while its original helper was still running')
                        self.assertIn(b'CONTROL_ERROR=OwnershipOrRecoveryUnknown', stderr)
                    if mode == 'tightened-deadline':
                        self.assertLess(time.monotonic() - started, 2)
                    if mode == 'ignore-term-stop':
                        self.assertTrue(select.select([pidfd], [], [], 0)[0])
                        self.assertIn(b'DIRECT_SIGNAL=9:True', stderr)
                        self.assertIn(b'DIRECT_WAIT=-9', stderr)
                        self.assertIn(b'CONTROL_ERROR=OwnershipOrRecoveryUnknown', stderr)
                    self.assertEqual(code, expected_exit, stderr.decode('utf-8', errors='replace'))
                    self.assertIn(b'ACTUAL_UID=', stderr)
                    self.assertNotIn(b'ACTUAL_UID=0\n', stderr)
                    self.assertNotIn(b'fixture-originals', remaining)
                    self.assertNotIn(b'fixture-reply', remaining)
                    self.assertEqual(logs.charged['manager'], frame['bytes'] + len(contracts.encoded(frame)))
                    with self.assertRaises(contracts.ContractError):
                        ledger.require_complete()
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=5)
                    if pidfd is not None:
                        if not select.select([pidfd], [], [], 3)[0]:
                            signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                            select.select([pidfd], [], [], 2)
                        os.close(pidfd)
                    for stream in (child.stdin, child.stdout, child.stderr):
                        if stream is not None and not stream.closed:
                            stream.close()
