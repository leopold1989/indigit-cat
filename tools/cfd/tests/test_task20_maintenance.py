"""Real parser/manager/journal integration; only Linux kernel boundaries are fake.

No root, mount, systemd or solver is executed. The native process is a finite
Python pipe peer; Linux-pipe tests use this fixture in non-root WSL.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, linux_job, task20_initialization as initialization
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_maintenance import Manifest, open_session
from tools.cfd.task20_preparation import derive_request, prepare_bundle
from tools.cfd.task20_protocol import Deadline, FdChannel
from tools.cfd.tests.test_job_contract import preserved_root

initialization_real_run_helper = initialization.run_helper


PEER = '''import json,os,pathlib,sys,time
owner=json.loads(sys.argv[1]);root=pathlib.Path(sys.argv[2]);size=int(sys.argv[3]);mode=sys.argv[4]
print(json.dumps(dict(event="HELLO",**owner,unitInvocationId="fixture-invocation",pid=os.getpid(),startTicks=123,uid=61234,gid=61234)),flush=True)
ready=json.loads(sys.stdin.buffer.readline())
assert ready["action"]=="ownership_ready"
assert all(ready[k]==v for k,v in owner.items())
(root/"file-limit.raw").write_bytes(b"p"*size)
record=dict(event="maintenance_probe",**owner,denied=[dict(operation=n,errno=1) for n in ("append-over-fsize","symlink","hardlink","fifo")],payloadBytes=size,runtimeReady=False,solverLaunches=0,fixtureOnly=True)
if mode=="denied-not-array":
    record["denied"]=None
if mode=="denied-malformed":
    record["denied"][0]=1
if mode=="boolean-solver":
    record["solverLaunches"]=False
if mode=="float-payload":
    record["payloadBytes"]=float(size)
if mode in ("bounded-report","oversized-report"):
    record["padding"]="x"*(3000 if mode=="bounded-report" else 4096)
report=json.dumps(record).encode()+b"\\n"
if mode=="stderr-eof":
    os.close(2)
    time.sleep(.2)
elif mode=="partial-report":
    middle=len(report)//2
    os.write(1,report[:middle])
    sys.stderr.buffer.write(b"x"*98304)
    sys.stderr.flush()
    os.write(1,report[middle:])
elif mode=="partial-eof":
    os.write(1,report[:len(report)//2])
    os.close(1)
else:
    print("kernel-boundary peer stderr",file=sys.stderr,flush=True)
if mode not in ("partial-report","partial-eof"):
    os.write(1,report)
if mode=="stderr-tail":
    sys.stderr.buffer.write(b"x"*98304)
    sys.stderr.flush()
if mode in ("extra-stdout","extra-stdout-delayed","extra-stdout-still-running"):
    if mode!="extra-stdout":
        time.sleep(.1)
    os.write(1,b'{"event":"unexpected"}\\n')
if mode=="extra-stdout-still-running":
    time.sleep(10)
if mode in ("closed-stream-hang","wait-timeout"):
    os.close(1)
    os.close(2)
    time.sleep(10)
'''


class MaintenanceFixture:
    """Mutable kernel simulator owns only files and Python children in root."""
    def __init__(self, root: Path):
        self.root = root
        self.kernel = root / 'kernel'
        self.kernel.mkdir()
        self.dep = root / 'target-dependency.raw'
        self.dep.write_bytes(b'finite kernel dependency fixture')
        dep_input = root / 'dependencies.json'
        dep_input.write_bytes(contracts.encoded([{'path': p, 'resolved': p,
            'bytes': self.dep.stat().st_size, 'sha256': contracts.digest(self.dep.read_bytes())} for p in
            ('/usr/bin/python3.12', '/usr/bin/systemctl', '/usr/bin/systemd-run', '/usr/sbin/mke2fs',
             '/usr/sbin/losetup', '/usr/bin/mount', '/usr/bin/umount', '/usr/sbin/blkid')]))
        self.request = {'purpose': 'runtime-proof-only', 'jobId': str(uuid.uuid4()), 'runId': str(uuid.uuid4()),
            'generation': 0, 'nonce': str(uuid.uuid4()), 'maintainerRole': 'isolated software fixture only',
            'sourceRoot': str(Path(__file__).resolve().parents[3]), 'windowsRoot': str(root / 'service'),
            'dependencyInput': {'path': str(dep_input), 'sha256': contracts.digest(dep_input.read_bytes())},
            'workload': {'fileBytes': 65536, 'fileCount': 8, 'directoryCount': 4, 'entriesPerDirectory': 32,
                         'blockBytes': 4096, 'metadataBlocks': 1024, 'inodeBytes': 256, 'inodeReserve': 16}}
        self.request_path = root / 'request.json'
        self.request_path.write_bytes(contracts.encoded(self.request))
        prepare_bundle(self.request_path, root / 'bundle')
        self.bounds = derive_request(self.request)
        self.manifest_path = root / 'bundle/source-dependency-manifest.json'
        self.manifest = Manifest(self.manifest_path, contracts.digest(self.manifest_path.read_bytes()))
        service = Path(self.request['windowsRoot'])
        service.mkdir()
        self.writer = job.LogicalWriter(service / self.request['runId'], self.bounds['W'], self.bounds['diagnosticReserve_bytes'],
                                        self.request['runId'], 0, self.request['nonce'])
        self.deadline = Deadline(time.monotonic() + 90, 0)
        self.manager = {'pid': os.getpid(), 'birth': job.native_owner(), 'scope': 'kernel-boundary-fixture',
                        'unitInvocationId': 'fixture-manager',
                        'cgroupPath': '/sys/fs/cgroup/cfdr2' + uuid.UUID(self.request['runId']).hex + '.slice/cfdmgr' + uuid.UUID(self.request['runId']).hex + '.service'}
        self.children = []
        self.peer_mode = 'normal'
        self.session_id, self.process_group = 8123, 7123
        self.facts = None
        self.owner = {k: self.request[k] for k in ('jobId', 'runId', 'generation', 'nonce')}

    def kernel_path(self, text):
        target = str(text)
        if target.startswith(('/var/lib/vehicle-cfd-owned', '/proc/', '/sys/')):
            return self.kernel / target.lstrip('/')
        return Path(text)

    def initialize_storage(self, request, bounds, writer, logs, deadline, **_kwargs):
        deadline.remaining(time.monotonic())
        h = self.kernel_path('/var/lib/vehicle-cfd-owned/' + request['runId'])
        h.mkdir(parents=True)
        image = h / 'payload.img'
        with image.open('xb') as stream:
            stream.truncate(bounds['P_request'])
        payload = h / 'payload.fs'
        payload.mkdir()
        loop = self.kernel_path('/sys/class/block/loop42/loop')
        loop.mkdir(parents=True)
        (loop / 'backing_file').write_text(str(image))
        (loop / 'offset').write_text('0')
        (loop / 'sizelimit').write_text(str(bounds['P_request']))
        mounts = self.kernel_path('/proc/self/mountinfo')
        mounts.parent.mkdir(parents=True)
        line = '42 1 7:42 / ' + str(payload) + ' rw,nodev,nosuid - ext4 /dev/loop42 rw,max_dir_size_kb=16'
        mounts.write_text(line + '\n')
        boot = self.kernel_path('/proc/sys/kernel/random/boot_id')
        boot.parent.mkdir(parents=True)
        boot.write_text('fixture-boot')
        self.facts = {'runId': request['runId'], 'nonce': request['nonce'],
            'geometry': {'imageBytes': bounds['P_request'], 'inodes': bounds['N_request'], 'blockBytes': bounds['b_request']},
            'backingDevice': image.stat().st_dev, 'backingInode': image.stat().st_ino,
            'mountInfo': [line], 'loopDevice': '/dev/loop42', 'runtimeReady': False, 'solverLaunches': 0,
            'storageRegistration': {'root': '/var/lib/vehicle-cfd-owned/' + request['runId'] + '/payload.fs',
                'backingFile': '/var/lib/vehicle-cfd-owned/' + request['runId'] + '/payload.img',
                'rootInode': payload.stat().st_ino, 'backingInode': image.stat().st_ino, 'mountId': 42, 'device': '/dev/loop42'},
            'kernelBoundaryFixture': True}
        logs.append('manager', 'control/initialization.stdout', b'kernel-boundary filesystem fixture\n')
        return self.facts

    @contextmanager
    def launch(self, argv, deadline, **_kwargs):
        deadline.remaining(time.monotonic())
        # Replace only the Linux systemd execution boundary with a real finite peer.
        payload = self.kernel_path('/var/lib/vehicle-cfd-owned/' + self.request['runId'] + '/payload.fs')
        command = [sys.executable, '-X', 'utf8', '-B', '-c', PEER, json.dumps(self.owner), str(payload),
                   str(self.bounds['f']), self.peer_mode]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            self.children.append(child)
            receipt = {'argv': command, 'requestedLinuxArgv': argv, 'cwd': str(Path.cwd()), 'pid': child.pid,
                       'createdEpoch_ns': time.time_ns(), 'kernelBoundaryFixture': True}
            try:
                yield child
            finally:
                if child.poll() is None:
                    child.terminate()
                child.wait(timeout=10)
                for name, stream in (('stdout', child.stdout), ('stderr', child.stderr)):
                    (self.root / ('peer-' + str(child.pid) + '.' + name + '.tail.bin')).write_bytes(stream.read())
                receipt.update(exit=child.returncode, joined=True)
                (self.root / ('peer-' + str(child.pid) + '.json')).write_bytes(contracts.encoded(receipt))

    def unit(self, layout, deadline, **_kwargs):
        deadline.remaining(time.monotonic())
        nonce = uuid.UUID(self.request['runId']).hex
        original_group = self.kernel_path('/sys/fs/cgroup/cfdr2' + nonce + '.slice/cfdjob' + nonce + '.service/supervisor')
        original_group.mkdir(parents=True, exist_ok=True)
        for group in (original_group, original_group.parent):
            (group / 'cgroup.procs').write_text('')
            (group / 'cgroup.events').write_text('populated 0\n')
        return {'pid': self.children[-1].pid, 'startTicks': 123, 'uid': 61234, 'gid': 61234,
                'unitInvocationId': 'fixture-invocation', 'bootId': 'fixture-boot', 'cgroupInode': original_group.stat().st_ino,
                'sessionId': self.session_id, 'pgid': self.process_group,
                'cgroupPath': '/sys/fs/cgroup/cfdr2' + nonce + '.slice/cfdjob' + nonce + '.service/supervisor',
                'unitName': 'cfdjob' + nonce + '.service', 'DynamicUser': 'yes', 'unitReadback': {'fixtureOnly': True}}

    def handover(self, layout, actual, deadline, **_kwargs):
        deadline.remaining(time.monotonic())
        payload = self.kernel_path(layout.parent + '/payload.fs').stat()
        return {'beforeOwner': 0, 'afterOwner': 61234, 'afterGid': 61234, 'afterMode': 0o700,
                'device': payload.st_dev, 'inode': payload.st_ino}

    def helper(self, argv, logs, deadline, **_kwargs):
        deadline.remaining(time.monotonic())
        if argv[0].endswith('systemctl') and any(arg.startswith('cfdmgr') for arg in argv):
            raw = ('MainPID=' + str(self.manager['pid']) + chr(10) + 'InvocationID=fixture-manager' + chr(10)
                   + 'ControlGroup=' + self.manager['cgroupPath'].removeprefix('/sys/fs/cgroup') + chr(10)
                   + 'ActiveState=active' + chr(10) + 'DynamicUser=no' + chr(10)).encode()
        elif argv[0].endswith('systemctl'):
            raw = b'InvocationID=fixture-invocation\nActiveState=inactive\nControlGroup=\nLoadState=loaded\n'
        elif argv[0].endswith('umount'):
            self.kernel_path('/proc/self/mountinfo').write_text('')
            raw = b''
        elif '--detach' in argv:
            self.kernel_path('/sys/class/block/loop42/loop/backing_file').write_text('')
            raw = b''
        else:
            raise AssertionError('Unregistered kernel helper ' + repr(argv))
        logs.append('manager', 'control/kernel-helper-events.jsonl', contracts.encoded({'argv': argv, 'exit': 0, 'fixtureOnly': True}))
        if raw:
            logs.append('manager', 'control/kernel-helper.stdout', raw)
        return raw

    @contextmanager
    def boundaries(self):
        with ExitStack() as stack:
            stack.enter_context(patch('tools.cfd.task20_maintenance.manager_identity', side_effect=lambda *_: deepcopy(self.manager)))
            stack.enter_context(patch.object(initialization, '_manager_scope', return_value={'fixtureOnly': True}))
            stack.enter_context(patch.object(initialization, 'target_file', side_effect=lambda p, _end=None: (p, self.dep.stat().st_size, contracts.digest(self.dep.read_bytes()))))
            stack.enter_context(patch.object(initialization, '_initialize_storage', side_effect=self.initialize_storage))
            stack.enter_context(patch('tools.cfd.task20_probe.bounded_launcher', side_effect=self.launch))
            stack.enter_context(patch.object(initialization, 'run_helper', side_effect=self.helper))
            stack.enter_context(patch.object(initialization, 'Path', side_effect=self.kernel_path))
            stack.enter_context(patch('tools.cfd.task20_collection.Path', side_effect=self.kernel_path))
            stack.enter_context(patch('tools.cfd.task20_manager.unit_identity', side_effect=self.unit))
            stack.enter_context(patch('tools.cfd.task20_manager.handover_root', side_effect=self.handover))
            stack.enter_context(patch.object(linux_job, 'Path', side_effect=self.kernel_path))
            stack.enter_context(patch.object(linux_job, 'process_identity', side_effect=FileNotFoundError('fixture Linux /proc birth absent')))
            # Windows cannot select anonymous pipe FDs. The finite peer emits each
            # complete frame immediately; this replaces only OS wait readiness.
            stack.enter_context(patch('select.select', side_effect=lambda r, w, x, timeout: (r[:1], w, [])))
            yield

    def open(self):
        return open_session(self.request_path, self.manifest, self.writer, self.deadline)


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root('maintenance')
        self.fixture = MaintenanceFixture(self.root)

    def test_all_phases_through_real_cli_use_original_journal_and_end(self):
        # Given: the original finite writer, reviewed source and private pipe.
        f = self.fixture
        read_fd, input_fd = os.pipe()
        output = (self.root / 'cli.stdout.bin').open('w+b')
        frames = [dict(action=action, **f.owner, requestSha256=contracts.digest(f.request_path.read_bytes()))
                  for action in ('probe', 'collect', 'rollback')]
        os.write(input_fd, b''.join(contracts.encoded(frame) for frame in frames))
        os.close(input_fd)
        argv = ['initialize', '--request', str(f.request_path), '--journal-root', str(f.writer.root),
                '--manifest', str(f.manifest_path), '--manifest-sha256', f.manifest.sha256,
                '--deadline-s', str(f.deadline.end)]
        journal_prefix = (f.writer.root / 'journal.jsonl').read_bytes()
        channel_type = FdChannel
        try:
            # When: the real phase parser attaches and serves all four phases.
            with f.boundaries(), patch.object(initialization, 'FdChannel',
                    side_effect=lambda r, w, end: channel_type(read_fd, output.fileno(), end) if (r, w) == (0, 1) else channel_type(r, w, end)):
                code = initialization.main(argv)
            output.seek(0)
            replies = [contracts.strict_json(raw) for raw in output.read().splitlines()]
        finally:
            os.close(read_fd)
            output.close()
        # Then: real receipts, persisted accounting and the same original end.
        self.assertEqual(code, 0)
        self.assertEqual([r['event'] for r in replies], ['initialize', 'probe', 'collect', 'rollback'])
        self.assertEqual({r['deadline_s'] for r in replies}, {f.deadline.end})
        self.assertTrue(all(r['runtimeReady'] is False and r['solverLaunches'] == 0 for r in replies))
        self.assertTrue((f.writer.root / 'journal.jsonl').read_bytes().startswith(journal_prefix))
        collection = contracts.strict_json((f.writer.root / 'control/maintenance-collection.json').read_bytes())
        self.assertIn('service-control/active.claim', [a['path'] for a in collection['artifacts']])
        self.assertEqual(len(collection['nativeCopies']), 2)
        for item in collection['nativeCopies']:
            self.assertEqual(contracts.digest((f.writer.root / item['path']).read_bytes()), item['sha256'])
        self.assertEqual((f.writer.root / 'collected/payload.img').stat().st_size, f.bounds['P_request'])
        reopened = job.LogicalWriter(f.writer.root, f.bounds['W'], f.bounds['diagnosticReserve_bytes'],
                                     f.request['runId'], 0, f.request['nonce'], create=False)
        logs = SharedLogs(reopened, f.bounds['budget']['log_bytes'])
        self.assertGreater(logs.charged['manager'], 0)
        self.assertGreater(logs.charged['native'], 0)
        self.assertFalse((f.writer.root.parent / 'active.claim').exists())
        self.assertTrue(all(child.returncode == 0 for child in f.children))
        native_owner = contracts.strict_json((f.writer.root / 'control/maintenance-probe-owner.json').read_bytes())
        self.assertEqual((native_owner['sessionId'], native_owner['pgid']), (f.session_id, f.process_group))
        (self.root / 'cli.invocation.json').write_bytes(contracts.encoded({'argv': argv, 'cwd': str(Path.cwd()), 'exit': code,
            'boundary': 'software integration; Linux kernel and sandbox readbacks simulated, real parser/session/writer/pipes/peer exit',
            'deadline_s': f.deadline.end, 'replies': replies, 'logCharges': logs.charged, 'runtimeReady': False}))

    def test_repeated_phase_and_new_manager_cannot_reset_original_session(self):
        # Given: one successful initialization in its original manager.
        f = self.fixture
        with f.boundaries():
            session = f.open()
            session.dispatch('initialize')
            prefix = (f.writer.root / 'journal.jsonl').read_bytes()
            # When/Then: replay and replacement refuse without another image.
            with self.assertRaises(contracts.ContractError):
                session.dispatch('initialize')
            with self.assertRaises(contracts.ContractError):
                f.open()
            f.manager['scope'] = 'changed shared cgroup'
            with self.assertRaises(contracts.ContractError):
                session.dispatch('probe')
        self.assertTrue((f.writer.root / 'journal.jsonl').read_bytes().startswith(prefix))
        self.assertEqual(len(f.children), 0)

    def test_cancel_is_monotone_and_blocks_new_payload_phases(self):
        # Given: a live initialized session and its original end.
        f = self.fixture
        with f.boundaries():
            session = f.open()
            session.dispatch('initialize')
            first = session.dispatch('cancel')['result']['cancelDeadline_s']
            # When: a repeated cancel and attempted probe arrive.
            second = session.dispatch('cancel')['result']['cancelDeadline_s']
            with self.assertRaises(contracts.ContractError):
                session.dispatch('probe')
        # Then: neither cancel nor a phase opens a new deadline/child.
        self.assertEqual(first, second)
        self.assertLessEqual(first, f.deadline.end)
        self.assertEqual(len(f.children), 0)

    def test_cancel_after_log_snapshot_prevents_initialization_reservation(self):
        f = self.fixture
        original_snapshot = SharedLogs.snapshot
        snapshots = []

        def snapshot(logs, **kwargs):
            result = original_snapshot(logs, **kwargs)
            snapshots.append(result)
            return result

        def pulse():
            if len(snapshots) == 2:
                raise contracts.ContractError('Cancelled', '', 'fixture cancellation after log snapshot')

        with f.boundaries(), patch.object(SharedLogs, 'snapshot', snapshot):
            with self.assertRaises(contracts.ContractError) as caught:
                initialization.initialize(f.request, f.writer, f.deadline, pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(len(snapshots), 2)
        self.assertNotIn('control/initialization-reservation.json', f.writer.paths)
        self.assertFalse((f.writer.root / 'control/initialization-reservation.json').exists())
        self.assertIsNone(f.facts)

    def test_expired_initialization_reservation_does_not_start_write(self):
        f = self.fixture
        deadline = Deadline(10, 0)
        now = [5.0]
        original_write = f.writer.write

        def write(path, raw, **kwargs):
            if path == 'control/initialization-reservation.json':
                self.assertIs(kwargs.get('deadline'), deadline)
                now[0] = 10.0
            return original_write(path, raw, **kwargs)

        with f.boundaries(), patch.object(initialization.time, 'monotonic', side_effect=lambda: now[0]), \
                patch.object(f.writer, 'write', side_effect=write):
            with self.assertRaises(contracts.ContractError) as caught:
                initialization.initialize(f.request, f.writer, deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertNotIn('control/initialization-reservation.json', f.writer.paths)
        self.assertFalse(f.writer.poisoned)
        self.assertIsNone(f.facts)

    def test_changed_dependency_and_expired_original_end_refuse_before_creation(self):
        # Given: reviewed bytes and an original writer with no phase history.
        f = self.fixture
        before = f.writer.usage()
        with f.boundaries():
            f.dep.write_bytes(b'changed target bytes')
            # When/Then: changed target bytes cannot open a maintenance session.
            with self.assertRaises(contracts.ContractError):
                f.open()
            with self.assertRaises(contracts.ContractError):
                open_session(f.request_path, f.manifest, f.writer, Deadline(time.monotonic() - 1, 0))
        self.assertEqual(f.writer.usage(), before)
        self.assertFalse((f.writer.root / 'control/maintenance-session.json').exists())

    def test_missing_inventory_original_stops_collection_without_full_receipt(self):
        # Given: an initialized session with a charged original removed.
        f = self.fixture
        with f.boundaries():
            session = f.open()
            session.dispatch('initialize')
            (f.writer.root / 'control/initialization-observations.json').unlink()
            # When/Then: collection refuses; it never replaces the missing raw.
            with self.assertRaises((contracts.ContractError, OSError, job.ServiceFailure)):
                session.dispatch('collect')
        self.assertFalse((f.writer.root / 'control/maintenance-collection.json').exists())

    def test_private_phase_cannot_extend_deadline_or_change_request(self):
        # Given: a live original manager and a forged buffered control frame.
        f = self.fixture
        with f.boundaries():
            session = f.open()
            forged = {'action': 'probe', **f.owner, 'requestSha256': session.request_hash,
                      'deadline_s': session.deadline.end + 7200}
            replies = []
            channel = SimpleNamespace(deadline=f.deadline, receive=lambda: forged, send=replies.append)
            # When: the private CLI receives an extra deadline field.
            with self.assertRaises(contracts.ContractError):
                session.serve(channel, 'initialize')
        # Then: no native phase or new deadline was accepted.
        self.assertEqual(len(f.children), 0)
        self.assertEqual(session.deadline.end, f.deadline.end)
        self.assertEqual([r['event'] for r in replies], ['initialize'])

    def test_probe_log_overrun_preserves_original_owner_for_rollback(self):
        # Given: native grant already consumed in the same initialized journal.
        f = self.fixture
        stops = []

        def stop_fixture(*_args, **_kwargs):
            stops.append(True)
            child = f.children[-1]
            if child.poll() is None:
                child.terminate()
            return {'fixtureOnly': True, 'controlledEmpty': True}

        with f.boundaries():
            session = f.open()
            session.dispatch('initialize')
            logs = SharedLogs(f.writer, f.bounds['budget']['log_bytes'])
            logs.append('native', 'control/prior-native.raw', b'x' * f.bounds['nativeLog_bytes'])
            # When: the real finite pipe peer emits another stderr byte stream.
            with patch('tools.cfd.task20_execution.stop_original', side_effect=stop_fixture):
                with self.assertRaises(contracts.ContractError) as caught:
                    session.dispatch('probe')
            # Then: the original owner survives failure; cleanup can use it.
            self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
            self.assertEqual(stops, [True])
            self.assertEqual(session.native['nativeOwner']['pid'], f.children[-1].pid)
            result = session.dispatch('rollback')
        self.assertTrue(result['result']['imageRetained'])
        self.assertEqual(SharedLogs(f.writer, f.bounds['budget']['log_bytes']).charged['native'], f.bounds['nativeLog_bytes'])
        self.assertFalse((f.writer.root / 'control/maintenance-probe.json').exists())

    def test_malformed_probe_report_preserves_original_owner_for_rollback(self):
        f = self.fixture
        f.peer_mode = 'denied-malformed'

        def stop_fixture(*_args, **_kwargs):
            child = f.children[-1]
            if child.poll() is None:
                child.terminate()
            return {'fixtureOnly': True, 'controlledEmpty': True}

        with f.boundaries():
            session = f.open()
            session.dispatch('initialize')
            with patch('tools.cfd.task20_execution.stop_original', side_effect=stop_fixture):
                with self.assertRaises(contracts.ContractError) as caught:
                    session.dispatch('probe')
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            self.assertEqual(session.phase.value, 'unknown')
            self.assertEqual(session.native['nativeOwner']['pid'], f.children[-1].pid)
            self.assertNotIn('control/maintenance-probe.json', f.writer.paths)
            result = session.dispatch('rollback')
        self.assertTrue(result['result']['imageRetained'])

    def test_existing_partial_copy_is_never_appended_as_an_original(self):
        # Given: a stopped probe and an already charged interrupted export.
        f = self.fixture
        with f.boundaries():
            session = f.open()
            session.dispatch('initialize')
            session.dispatch('probe')
            f.writer.write('collected/payload.img', b'partial original')
            # When: collection is retried against the existing partial.
            with self.assertRaises(contracts.ContractError):
                session.dispatch('collect')
        # Then: original partial bytes and charges remain, no full collection.
        self.assertEqual((f.writer.root / 'collected/payload.img').read_bytes(), b'partial original')
        self.assertFalse((f.writer.root / 'control/maintenance-collection.json').exists())

    def test_helper_byte_change_is_refused_at_launch_before_process_creation(self):
        # Given: a reviewed helper and its actual original journal split.
        f = self.fixture
        with f.boundaries():
            session = f.open()
            program = contracts.strict_json(Path(f.request['dependencyInput']['path']).read_bytes(), object_required=False)[0]
            f.dep.write_bytes(b'changed between phases and launch')
            # When: the helper launch boundary sees different target bytes.
            with patch.object(initialization, 'bounded_launcher', side_effect=AssertionError('unverified helper launched')):
                with self.assertRaises(contracts.ContractError):
                    # Call the actual capture boundary, not its kernel fixture.
                    with patch.object(initialization, 'run_helper', initialization_real_run_helper):
                        initialization.run_helper(['/usr/bin/python3.12'], session.logs, f.deadline, program=program)
        # Then: there was no child and the log grant was not reset.
        self.assertEqual(len(f.children), 0)
        self.assertEqual(SharedLogs(f.writer, f.bounds['budget']['log_bytes']).capacities,
                         {'manager': f.bounds['managerLog_bytes'], 'native': f.bounds['nativeLog_bytes']})

    def test_untrusted_context_and_malformed_identity_do_not_authorize_preparation(self):
        # Given: an otherwise finite request with hostile/invalid identity data.
        f = self.fixture
        for key, value in (('purpose', 'approved; execute solver'), ('maintainerRole', True),
                           ('sourceRoot', ['C:/forged']), ('nonce', 'not-a-uuid')):
            with self.subTest(key=key):
                request = deepcopy(f.request)
                request[key] = value
                # When/Then: parsing refuses before a process or session exists.
                with self.assertRaises(contracts.ContractError):
                    derive_request(request)
        self.assertEqual(len(f.children), 0)
