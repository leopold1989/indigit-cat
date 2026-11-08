"""Production pipeline with real Python children; no native CFD acceptance.

Only Linux kernel/manager/package capabilities and the process launch boundary
are replaced. OwnedSupervisor, installed-version selection and export are real.
"""
from __future__ import annotations

from contextlib import ExitStack
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, linux_job
from tools.cfd.task20_protocol import Deadline, Owner
from tools.cfd.tests import test_job_contract


SOURCE_HASHES = (
    ('applications/utilities/mesh/manipulation/checkMesh/checkMesh.C',
     '0af1bfe434db0460eb14a7e9ba2d44a59f1c81d34082a90e010abf31f9813644'),
    ('src/functionObjects/forces/forces/forces.C',
     '4e6e563622b3f88b0cba5b3ddb477823ac3e1ed47c2910d9453a986206de9a00'),
    ('src/functionObjects/field/wallShearStress/wallShearStress.C',
     '6825dc3e5976d84100129aafd3ed5abd736000c8c698292bfa0407bb5d372a4a'),
)
REQUIRED = ['postProcessing/forces/1/force.dat', '1/wallShearStress']
REAL_POPEN = subprocess.Popen
CHILD = r'''
import json,os,sys
from pathlib import Path
name,root,mode=sys.argv[1:];root=Path(root)
(root.parent/(name+'.fixture-process.json')).write_text(json.dumps({'kind':'python-subprocess-fixture','pid':os.getpid(),'parentPid':os.getppid(),'executable':sys.executable,'stage':name,'mode':mode,'cwd':os.getcwd()}))
if name=='snapshot':
    (root/'system').mkdir(parents=True);(root/'constant').mkdir()
    (root/'system/controlDict').write_text('application simpleFoam; libs ("/fixture/libforces.so"); functions { f { type forces; } s { type wallShearStress; writeFields true; } }')
    (root/'system/fvSolution').write_text('SIMPLE {}')
    (root/'constant/turbulenceProperties').write_text('simulationType RAS;')
    (root/'input.dat').write_bytes(b'input must never become a fresh output')
    if mode=='stale':
        (root/'1').mkdir();(root/'1/wallShearStress').write_bytes(b'old input shear')
elif name=='checkMesh':
    if mode=='segment-streams':
        sys.stdout.buffer.write(b'Mesh OK.\nEnd\n')
        sys.stderr.buffer.write(b'warning!\n')
    elif mode=='mesh_stderr_only':print('Mesh OK.\nEnd',file=sys.stderr)
    else:
        print('Failed 1 mesh checks.' if mode=='mesh_failed' else 'Mesh OK.')
        if mode!='mesh_truncated':print('End')
    if mode=='mesh_nonzero':sys.exit(7)
elif name=='blockMesh' and mode=='early_output':
    (root/'1').mkdir();(root/'1/wallShearStress').write_bytes(b'not solver output')
elif name=='simpleFoam':
    if mode in ('unexpected-log','unexpected-nested-log'):
        extra=root.parent/'native-logs'/('nested/unregistered.log' if mode=='unexpected-nested-log' else 'unregistered.log')
        extra.parent.mkdir(parents=True,exist_ok=True)
        extra.write_bytes(b'' if mode=='unexpected-nested-log' else b'unprecharged')
    if mode=='snapshot-log-tamper':
        (root.parent/'native-logs'/'snapshot.stdout').write_bytes(b'unprecharged')
    for rel in ['postProcessing/forces/1/force.dat','1/wallShearStress']:
        p=root/rel;p.parent.mkdir(parents=True,exist_ok=True)
        if mode=='stale' and p.exists():continue
        if mode=='missing' and rel.endswith('wallShearStress'):continue
        if mode=='alias' and rel.endswith('wallShearStress'):os.link(root/'input.dat',p)
        elif mode=='renamed_input' and rel.endswith('wallShearStress'):(root/'input.dat').replace(p)
        elif mode=='directory' and rel.endswith('wallShearStress'):p.mkdir()
        else:p.write_bytes(b'' if mode=='empty' else b'fresh '+rel.encode())
        if mode=='old_mtime':os.utime(p,(1,1))
    if mode=='solver_nonzero':sys.exit(7)
'''


class PipeSelector:
    """Finite fixture pipes, read synchronously on Windows; no kernel claims."""

    def __init__(self) -> None:
        self.keys: dict[int, selectors.SelectorKey] = {}

    def __enter__(self) -> PipeSelector:
        return self

    def __exit__(self, *args) -> None:
        self.keys.clear()

    def register(self, fileobj, events, data) -> None:
        self.keys[fileobj.fileno()] = selectors.SelectorKey(fileobj, fileobj.fileno(), events, data)

    def unregister(self, fileobj) -> None:
        del self.keys[fileobj.fileno()]

    def get_map(self) -> dict[int, selectors.SelectorKey]:
        return self.keys

    def select(self, timeout=None) -> list[tuple[selectors.SelectorKey, int]]:
        return [(key, selectors.EVENT_READ) for key in self.keys.values()]


class OutputBindingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = test_job_contract.preserved_root(self._testMethodName)
        self.native = self.root / 'native'
        self.native.mkdir()
        self.events: list[dict] = []
        self.children: list[dict] = []
        self.outcomes: list[dict] = []
        self.mode = 'fresh'
        self.per_file_limit = 100000
        self.confinement = {'softwareFixture': True}
        self.spec = {
            'distribution': 'OpenCFD', 'version': 'v2606', 'packageVersion': '2606.0~rc2-1',
            'sources': [{'path': '/usr/lib/openfoam/openfoam2606/' + path, 'sha256': sha}
                        for path, sha in SOURCE_HASHES],
            'requiredOutputs': list(REQUIRED), 'rawForcesAuthority': 'forces',
            'wallShearStressUnitPolicy': 'record_actual_dimensions',
        }
        (self.root / 'policy.json').write_bytes(contracts.encoded({'parallel': {'nRanks': 1}}))
        self.value = {
            'jobId': str(uuid.uuid4()), 'runId': str(uuid.uuid4()), 'generation': 3,
            'inputArtifacts': [], 'outputArtifacts': [{'role': 'budget_policy', 'path': 'policy.json'}],
            'budget': {'cpuWorkers': 1, 'solverCalls': 1, 'memory_bytes': 10000, 'wall_s': 60,
                       'solverWall_s': 20, 'cancelGrace_s': 1, 'log_bytes': 100000},
        }
        self.binding = {
            'nonce': str(uuid.uuid4()), 'stopSealReserve_s': 2,
            'programs': {name: {'path': sys.executable, 'sha256': hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()}
                         for name in ('blockMesh', 'checkMesh', 'simpleFoam')},
            'libraries': [{'path': '/fixture/libforces.so', 'sha256': '0' * 64}],
            'environment': {}, 'linuxJobPath': str(self.root / 'job.json'),
        }

    def tearDown(self) -> None:
        (self.root / 'events.json').write_bytes(contracts.encoded(self.events))
        (self.root / 'children.json').write_bytes(contracts.encoded(self.children))
        (self.root / 'outcomes.json').write_bytes(contracts.encoded(self.outcomes))

    def adapter_document(self) -> tuple[contracts.Record, contracts.Record]:
        raw = contracts.encoded(self.spec)
        (self.root / 'adapter.json').write_bytes(raw)
        art = {'id': 'adapter', 'role': 'installed_adapter_evidence', 'path': 'adapter.json',
               'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
        return {'inputArtifacts': [art]}, {'adapterEvidenceRef': 'adapter'}

    def execute(self, *, session=None) -> int:
        test = self

        class Storage:
            root = test.native
            per_file_limit_bytes = test.per_file_limit

            def verify(self) -> dict:
                return {'hardLimitVerified': True, 'logicalBoundVerified': True, 'softwareFixture': True}

        class Group:
            def __init__(self, path, inode, boot, uid, unit, invocation, workers, memory) -> None:
                self.path, self.inode, self.boot_id, self.uid = path, inode, boot, uid
                self.unit_name, self.unit_invocation_id = unit, invocation

            def verify(self) -> dict:
                return {'softwareFixture': True}

            configure_owned_limits = verify

        class Lease:
            def __init__(self, *args) -> None:
                self.cancel = False

            def valid(self) -> bool:
                return True

        def identity(pid: int) -> linux_job.LinuxIdentity:
            return linux_job.LinuxIdentity('fixture-boot', pid, pid, pid, pid, 1000, str(self.native), 42)

        def child(name: str, **kwargs):
            argv = [sys.executable, '-B', '-c', CHILD, name, str(self.native / 'case'), self.mode]
            process = REAL_POPEN(argv, **kwargs)
            self.children.append({'name': name, 'pid': process.pid, 'argv': argv, 'process': process})
            return process

        def run(argv, **kwargs):
            if argv[0] == '/usr/bin/systemctl':
                return subprocess.CompletedProcess(argv, 0, b'fixture-invocation\n', b'')
            process = child('snapshot', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = process.communicate(timeout=10)
            return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)

        def launch(argv, **kwargs):
            requested_cwd = kwargs['cwd']
            self.assertEqual(requested_cwd, self.native / 'case')
            # Windows CreateProcess rejects long working directories; the
            # synthetic child uses only the explicit absolute case argument.
            fixture_cwd = (Path(sys.executable).parent
                           if os.name == 'nt' and len(str(requested_cwd)) >= 260 else requested_cwd)
            name = ('blockMesh', 'checkMesh', 'simpleFoam')[sum(c['name'] != 'snapshot' for c in self.children)]
            process = child(name, cwd=fixture_cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.children[-1].update(requestedCwd=str(requested_cwd), fixtureCwd=str(fixture_cwd))
            return process

        try:
            with ExitStack() as stack:
                replacements = {
                    'inspect_configured': lambda *args, **kwargs: {}, 'installed_adapter': lambda *args: self.spec,
                    'process_identity': identity, 'CgroupBinding': Group, '_Lease': Lease,
                    'storage_from_binding': lambda *args: Storage(),
                    'establish_process_file_limit': lambda *args: None,
                    'confine_native_writes': lambda *args: self.confinement,
                    '_emit': self.events.append,
                }
                for name, replacement in replacements.items():
                    stack.enter_context(patch.object(linux_job, name, replacement))
                stack.enter_context(patch.object(linux_job.FixedProgram, 'verify', lambda program: None))
                stack.enter_context(patch.object(linux_job.OwnedSupervisor, '_stop_owned', lambda supervisor, grace: True))
                stack.enter_context(patch.object(linux_job.selectors, 'DefaultSelector', PipeSelector))
                stack.enter_context(patch.object(linux_job.subprocess, 'run', run))
                stack.enter_context(patch.object(linux_job.subprocess, 'Popen', launch))
                if session is not None:
                    def snapshot(*_args, **_kwargs):
                        process = child('snapshot', stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                        stdout, stderr = process.communicate(timeout=10)
                        self.assertEqual((process.returncode, stdout, stderr), (0, b'', b''))

                    stack.enter_context(patch('tools.cfd.task20_configuration.registered_adapter',
                                              return_value=self.spec))
                    stack.enter_context(patch('tools.cfd.task20_storage.MappedStorage',
                                              return_value=Storage()))
                    stack.enter_context(patch('tools.cfd.task20_cgroup.NativeGroup', Group))
                    stack.enter_context(patch.object(linux_job, 'snapshot_inputs', snapshot))
                code = linux_job.execute_configured(self.value, self.binding, self.root, session=session)
                self.outcomes.append({'mode': self.mode, 'contractExit': code})
                return code
        except contracts.ContractError as error:
            self.outcomes.append({'mode': self.mode, 'diagnostic': error.diagnostic()})
            raise
        finally:
            for receipt in self.children:
                if 'process' not in receipt:
                    continue
                process = receipt.pop('process')
                receipt['exit'] = process.wait(timeout=10)
                receipt['joined'] = process.poll() is not None
                receipt['childSelfReport'] = json.loads((self.native / (receipt['name'] + '.fixture-process.json')).read_bytes())
            attempt = len(list(self.root.glob('invocation-*.json')))
            (self.root / f'invocation-{attempt}.json').write_bytes(contracts.encoded({
                'mode': self.mode, 'children': self.children, 'events': self.events,
                'outcomes': self.outcomes,
            }))

    def execute_ready(self, native_grant: int) -> int:
        test = self
        owner = Owner(self.value['jobId'], self.value['runId'], self.value['generation'],
                      self.binding['nonce'])
        session = SimpleNamespace(
            deadline=Deadline(time.monotonic() + 60, 0), gate=SimpleNamespace(cancel_deadline=None),
            log_grant={'native_bytes': native_grant}, invocation_id='fixture-invocation',
            configuration=SimpleNamespace(stop_bound_s=1))
        self.precharged: dict[str, bytes] = {}
        self.ready_lease_closed = False

        class FixtureLease:
            def __init__(self, _value, _binding, _session):
                self.cancel = False
                self.record = None
                self.send_precharge = None
                self.sequence = 0

            def poll_before_start(self):
                pass

            def start(self):
                pass

            def close(self):
                test.ready_lease_closed = True

            def valid(self):
                return True

            def precharge_log(self, stream, raw):
                test.assertIsNotNone(self.send_precharge)
                base = (test.native / stream if stream == 'native.events.jsonl'
                        else test.native / 'native-logs' / stream)
                paths = [base, *sorted(base.parent.glob(base.name + '.????????'))]
                test.assertEqual(b''.join(path.read_bytes() for path in paths),
                                 test.precharged.get(stream, b''))
                self.sequence += 1
                event = {'event': 'log_precharge', **owner.frame(), 'sequence': self.sequence,
                         'stream': stream, 'bytes': len(raw), 'sha256': contracts.digest(raw)}
                self.send_precharge(event)
                test.precharged[stream] = test.precharged.get(stream, b'') + raw

            def authorize_solver(self, timing):
                test.assertIsNotNone(self.record)
                self.record({'event': 'solver_slot_reserved', **owner.frame(), **timing, 'solverCalls': 1})
                return timing['guestDeadline_s']

        with patch('tools.cfd.task20_lease.NativeLease', FixtureLease):
            return self.execute(session=session)

    def test_preexisting_input_output_is_rejected_before_any_launch(self) -> None:
        # Given a required output that is already a frozen input.
        self.mode = 'stale'
        self.value['inputArtifacts'] = [{'role': 'case_input', 'path': 'case/1/wallShearStress'}]
        # When the production configured path is called.
        with self.assertRaises(contracts.ContractError):
            self.execute()
        # Then even the snapshot child was not launched.
        self.assertEqual(self.children, [])

    def test_self_reported_monotone_flag_does_not_create_positive_history(self) -> None:
        self.confinement = {'monotoneGrowthEnforced': True}
        self.assertEqual(self.execute(), 0)
        finished = next(event for event in self.events if event.get('event') == 'finished')
        self.assertGreater(finished['finalLogical_bytes'], 0)
        self.assertIsNone(finished['positiveLogical_bytes'])
        self.assertIsNone(finished['positiveHistoryMethod'])

    @unittest.skipUnless(os.name == 'nt', 'Windows process working-directory limit')
    def test_windows_fixture_runs_when_case_directory_exceeds_max_path(self) -> None:
        self.native = self.root / 'long-case'
        while len(str(self.native / 'case')) < 270:
            self.native /= 'x' * 40
        self.native.mkdir(parents=True)

        self.assertGreater(len(str(self.native / 'case')), 260)
        self.assertEqual(self.execute(), 0)
        stages = [child for child in self.children if child['name'] != 'snapshot']
        self.assertEqual([child['name'] for child in stages], ['blockMesh', 'checkMesh', 'simpleFoam'])
        for child in stages:
            self.assertEqual(child['requestedCwd'], str(self.native / 'case'))
            self.assertEqual(child['fixtureCwd'], str(Path(sys.executable).parent))
            self.assertEqual(Path(child['childSelfReport']['cwd']), Path(child['fixtureCwd']))

    def test_public_limits_probe_blocks_before_owned_cgroup_writes(self) -> None:
        # Given: real owned control files; all native identity/launch seams are inert.
        path, value = test_job_contract.fixture(self.root)
        group = self.root / 'owned-cgroup'
        group.mkdir()
        before = {'cpu.max': b'max 100000\n', 'memory.max': b'max\n',
                  'memory.swap.max': b'max\n', 'memory.oom.group': b'0\n'}
        for name, raw in before.items():
            (group / name).write_bytes(raw)
        identity = linux_job.LinuxIdentity('fixture-boot', 123, 456, 123, 123, 1000,
                                            str(group), group.stat().st_ino)
        output = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
        with patch.object(sys, 'argv', ['linux_job.py', 'limits-probe', '--job', str(path)]), \
                patch.object(sys, 'stdout', output), \
                patch.object(linux_job, 'process_identity', return_value=identity) as inspect, \
                patch.object(linux_job.subprocess, 'run', return_value=subprocess.CompletedProcess(
                    ['intercepted-systemctl'], 0, b'fixture-invocation\n', b'')) as manager, \
                patch.object(linux_job.CgroupBinding, 'configure_owned_limits', side_effect=
                    contracts.ContractError('RuntimeBlocked', '', 'RED sentinel intercepted cgroup write')) as configure, \
                patch.object(linux_job.subprocess, 'Popen', side_effect=AssertionError('unexpected launch')) as launch:
            # When: the actual public Linux entry is invoked, including argument parsing.
            code = linux_job.runtime_main()
        after = {p.name: p.read_bytes() for p in group.iterdir()}
        output.flush()
        report = json.loads(output.buffer.getvalue())
        (self.root / 'public-limits-observed.json').write_bytes(contracts.encoded({
            'exit': code, 'report': report, 'identityCalls': inspect.call_count,
            'managerCalls': manager.call_count, 'configureCalls': configure.call_count,
            'launchCalls': launch.call_count, 'filesUnchanged': before == after,
            'runId': value['runId']}))
        # Then: rejection precedes even native inspection, and every byte survives.
        inspect.assert_not_called()
        manager.assert_not_called()
        configure.assert_not_called()
        launch.assert_not_called()
        self.assertEqual((code, report['code']), (3, 'RuntimeBlocked'))
        self.assertIn('protected runtime authority', report['reason'])
        self.assertEqual(after, before)

    def test_fresh_outputs_are_bound_to_single_solver_and_exported_bytes(self) -> None:
        # Given an empty run root and one successful Python solver fixture.
        code = self.execute()
        # Then each required capture binds this run and the bytes actually exported.
        self.assertEqual(code, 0)
        captures = [e for e in self.events if e['event'] == 'required_output_captured']
        self.assertEqual({e['path'] for e in captures}, {'case/' + p for p in REQUIRED})
        self.assertEqual(sum(c['name'] == 'simpleFoam' for c in self.children), 1)
        for child in self.children:
            # The fixed Windows venv redirects through a launcher (ENVIRONMENT).
            reported = child['childSelfReport']
            if child['pid'] != reported['pid']:
                self.assertEqual(child['pid'], reported['parentPid'])
            self.assertEqual(Path(reported['executable']), Path(sys.executable))
            self.assertTrue(child['joined'])
        for capture in captures:
            producer = capture['producer']
            self.assertEqual([producer[k] for k in ('jobId', 'runId', 'generation', 'nonce')],
                             [self.value['jobId'], self.value['runId'], 3, self.binding['nonce']])
            self.assertEqual(producer['nativeExit'], 0)
            self.assertEqual(producer['pid'], next(c['pid'] for c in self.children if c['name'] == 'simpleFoam'))
            raw = b''.join(base64.b64decode(part) for e in self.events
                           if e['event'] == 'artifact_chunk' and e['path'] == capture['path'] for part in e['base64'])
            self.assertEqual(raw, b'fresh ' + capture['path'][5:].encode())
            self.assertEqual(capture['sha256'], hashlib.sha256(raw).hexdigest())

    def test_segmented_mesh_streams_are_parsed_and_exported_in_order(self) -> None:
        self.mode = 'segment-streams'
        self.per_file_limit = 8
        self.assertEqual(self.execute(), 0)
        for stream, expected in (('stdout', b'Mesh OK.\nEnd\n'), ('stderr', b'warning!\n')):
            prefix = 'native-logs/checkMesh.' + stream
            paths = [prefix, prefix + '.00000001']
            chunks = []
            for path in paths:
                actual = self.native.joinpath(*path.split('/')).read_bytes()
                self.assertLessEqual(len(actual), self.per_file_limit)
                exported = b''.join(base64.b64decode(part) for event in self.events
                                    if event['event'] == 'artifact_chunk' and event['path'] == path
                                    for part in event['base64'])
                receipt = next(event for event in self.events
                               if event['event'] == 'artifact_end' and event['path'] == path)
                self.assertEqual(exported, actual)
                self.assertEqual(receipt['sha256'], hashlib.sha256(actual).hexdigest())
                chunks.append(exported)
            self.assertEqual(b''.join(chunks), expected)
        self.assertEqual(sum(child['name'] == 'simpleFoam' for child in self.children), 1)
        finished = next(event for event in self.events if event['event'] == 'finished')
        journal_paths = sorted(self.native.glob('native.events.jsonl*'))
        self.assertGreater(len(journal_paths), 1)
        journal = b''
        for path in journal_paths:
            actual = path.read_bytes()
            self.assertLessEqual(len(actual), self.per_file_limit)
            exported = b''.join(base64.b64decode(part) for event in self.events
                                if event['event'] == 'artifact_chunk' and event['path'] == path.name
                                for part in event['base64'])
            self.assertEqual(exported, actual)
            journal += actual
        previous = '0' * 64
        journal_events = []
        for sequence, line in enumerate(journal.splitlines(keepends=True), 1):
            record = contracts.strict_json(line)
            self.assertEqual((record['seq'], record['previousRecordHash']), (sequence, previous))
            previous = hashlib.sha256(line).hexdigest()
            journal_events.append(record['event'])
        self.assertEqual(sum(event['event'] == 'required_output_captured' for event in journal_events), 2)
        self.assertEqual(finished['log_bytes'], len(b'Mesh OK.\nEnd\nwarning!\n') + len(journal))

    def test_ready_session_precharges_journal_before_stages_and_exports_late_records(self) -> None:
        self.mode = 'segment-streams'
        self.per_file_limit = 512
        self.assertEqual(self.execute_ready(100_000), 0)
        self.assertTrue(self.ready_lease_closed)
        precharges = [event for event in self.events if event['event'] == 'log_precharge']
        self.assertEqual([event['sequence'] for event in precharges], list(range(1, len(precharges) + 1)))
        self.assertEqual(precharges[0]['stream'], 'native.events.jsonl')
        first_stage = next(i for i, event in enumerate(self.events) if event['event'] == 'stage_started')
        self.assertLess(self.events.index(precharges[0]), first_stage)
        self.assertEqual(self.precharged['checkMesh.stdout'], b'Mesh OK.\nEnd\n')
        self.assertEqual(self.precharged['checkMesh.stderr'], b'warning!\n')
        journal_paths = sorted(self.native.glob('native.events.jsonl*'))
        self.assertGreater(len(journal_paths), 1)
        journal = b''.join(path.read_bytes() for path in journal_paths)
        self.assertEqual(journal, self.precharged['native.events.jsonl'])
        exported = b''.join(base64.b64decode(part) for path in journal_paths for event in self.events
                            if event['event'] == 'artifact_chunk' and event['path'] == path.name
                            for part in event['base64'])
        self.assertEqual(exported, journal)
        records = [contracts.strict_json(line) for line in journal.splitlines()]
        self.assertEqual(sum(record['event']['event'] == 'required_output_captured'
                             for record in records), 2)
        finished = next(event for event in self.events if event['event'] == 'finished')
        self.assertEqual(finished['log_bytes'], sum(len(raw) for raw in self.precharged.values()))

    def test_ready_session_grant_exhaustion_preserves_empty_journal(self) -> None:
        with self.assertRaises(contracts.ContractError) as caught:
            self.execute_ready(1)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        self.assertTrue(self.ready_lease_closed)
        self.assertEqual((self.native / 'native.events.jsonl').read_bytes(), b'')
        self.assertEqual(self.precharged, {})
        self.assertFalse(any(event['event'] in ('log_precharge', 'stage_started', 'finished')
                             for event in self.events))
        self.assertFalse(any(child['name'] in ('checkMesh', 'simpleFoam') for child in self.children))

    def test_journal_sync_failure_cannot_append_a_new_stage_record(self) -> None:
        original_sync = linux_job.NativeSpool.sync
        failed = []

        def sync(spool, check):
            if spool.base.name == 'native.events.jsonl':
                failed.append(spool.base)
                raise OSError('fixture journal fsync failed')
            original_sync(spool, check)

        with patch.object(linux_job.NativeSpool, 'sync', sync):
            with self.assertRaisesRegex(OSError, 'fixture journal fsync failed'):
                self.execute_ready(100_000)
        journal = (self.native / 'native.events.jsonl').read_bytes()
        records = [contracts.strict_json(line) for line in journal.splitlines()]
        self.assertEqual(len(failed), 1)
        self.assertEqual([record['event']['event'] for record in records], ['stage_started'])
        self.assertEqual(journal, self.precharged['native.events.jsonl'])
        self.assertTrue(self.ready_lease_closed)
        self.assertFalse(any(event['event'] in ('stage_started', 'stage_finished', 'finished')
                             for event in self.events))
        self.assertFalse(any(child['name'] in ('checkMesh', 'simpleFoam') for child in self.children))

    def test_changed_journal_segment_cannot_be_exported_as_original(self) -> None:
        original_finish = linux_job.NativeSpool.finish

        def finish(spool, check):
            segments = original_finish(spool, check)
            if spool.base.name == 'native.events.jsonl':
                path = segments[0].path
                raw = path.read_bytes()
                path.write_bytes(b'!' + raw[1:])
            return segments

        with patch.object(linux_job.NativeSpool, 'finish', finish):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute()
        self.assertEqual(caught.exception.code, 'IdentityMismatch')
        self.assertTrue((self.native / 'native.events.jsonl').read_bytes().startswith(b'!'))
        self.assertFalse(any(event['event'] == 'artifact_end'
                             and event['path'] == 'native.events.jsonl' for event in self.events))
        self.assertFalse(any(event['event'] == 'finished' for event in self.events))

    def test_extra_journal_segment_prevents_inventory_seal(self) -> None:
        original_finish = linux_job.NativeSpool.finish
        extra = self.native / 'native.events.jsonl.00000009'

        def finish(spool, check):
            segments = original_finish(spool, check)
            if spool.base.name == 'native.events.jsonl':
                extra.write_bytes(b'extra')
            return segments

        with patch.object(linux_job.NativeSpool, 'finish', finish):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(extra.read_bytes(), b'extra')
        self.assertFalse(any(event['event'] == 'finished' for event in self.events))

    def test_unregistered_native_log_is_not_exported_or_completed(self) -> None:
        self.mode = 'unexpected-log'
        extra = self.native / 'native-logs' / 'unregistered.log'
        with self.assertRaises(contracts.ContractError) as caught:
            self.execute_ready(100_000)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(extra.read_bytes(), b'unprecharged')
        self.assertFalse(any(event['event'] == 'artifact_end'
                             and event['path'] == 'native-logs/unregistered.log' for event in self.events))
        self.assertFalse(any(event['event'] == 'finished' for event in self.events))

    def test_unregistered_native_log_directory_is_not_exported_or_completed(self) -> None:
        self.mode = 'unexpected-nested-log'
        extra = self.native / 'native-logs' / 'nested' / 'unregistered.log'
        with self.assertRaises(contracts.ContractError) as caught:
            self.execute_ready(100_000)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(extra.read_bytes(), b'')
        self.assertFalse(any(event['event'] == 'artifact_end'
                             and event['path'] == 'native-logs/nested/unregistered.log' for event in self.events))
        self.assertFalse(any(event['event'] == 'finished' for event in self.events))

    def test_late_unregistered_native_log_prevents_completion(self) -> None:
        original_finish = linux_job.NativeSpool.finish
        extra = self.native / 'native-logs' / 'late-unregistered.log'

        def finish(spool, check):
            segments = original_finish(spool, check)
            if spool.base.name == 'native.events.jsonl':
                extra.write_bytes(b'late')
            return segments

        with patch.object(linux_job.NativeSpool, 'finish', finish):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute_ready(100_000)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(extra.read_bytes(), b'late')
        self.assertFalse(any(event['event'] == 'finished' for event in self.events))

    def test_unregistered_log_appearing_during_journal_export_prevents_completion(self) -> None:
        extra = self.native / 'native-logs' / 'after-journal.log'

        class Events(list):
            def append(self, event):
                super().append(event)
                if event.get('event') == 'artifact_end' and event.get('path') == 'native.events.jsonl':
                    extra.write_bytes(b'late')

        self.events = Events()
        with self.assertRaises(contracts.ContractError) as caught:
            self.execute_ready(100_000)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(extra.read_bytes(), b'late')
        self.assertFalse(any(event['event'] == 'finished' for event in self.events))

    def test_ready_snapshot_log_cannot_acquire_unprecharged_bytes(self) -> None:
        self.mode = 'snapshot-log-tamper'
        snapshot = self.native / 'native-logs' / 'snapshot.stdout'
        with self.assertRaises(contracts.ContractError) as caught:
            self.execute_ready(100_000)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(snapshot.read_bytes(), b'unprecharged')
        self.assertFalse(any(event['event'] == 'artifact_end'
                             and event['path'] == 'native-logs/snapshot.stdout' for event in self.events))
        self.assertFalse(any(event['event'] == 'finished' for event in self.events))

    def test_expired_first_log_open_does_not_create_second_stream_or_launch_stage(self) -> None:
        expired = False
        original_enter = linux_job.NativeSpool.__enter__
        original_check = linux_job.OwnedSupervisor._require_stage_start

        def enter(spool):
            nonlocal expired
            result = original_enter(spool)
            if spool.base.name == 'blockMesh.stdout':
                expired = True
            return result

        def check(supervisor, end):
            if expired:
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline during first stream open')
            original_check(supervisor, end)

        with patch.object(linux_job.NativeSpool, '__enter__', enter), \
                patch.object(linux_job.OwnedSupervisor, '_require_stage_start', check):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertTrue((self.native / 'native-logs' / 'blockMesh.stdout').is_file())
        self.assertFalse((self.native / 'native-logs' / 'blockMesh.stderr').exists())
        self.assertEqual([child['name'] for child in self.children], ['snapshot'])

    def test_expired_journal_write_is_retained_without_emitting_stage_event(self) -> None:
        original = linux_job._append_native_journal
        checks = 0
        expired = False

        def append(spool, raw, check, precharge):
            def boundary():
                nonlocal checks, expired
                check()
                if expired:
                    raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture journal deadline')
                checks += 1
                if checks == 7:
                    expired = True
                    raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture journal write crossed deadline')
            original(spool, raw, boundary, precharge)

        with patch.object(linux_job, '_append_native_journal', side_effect=append):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        retained = contracts.strict_json((self.native / 'native.events.jsonl').read_bytes())
        self.assertEqual(retained['event']['event'], 'stage_started')
        self.assertFalse(any(event['event'] in ('stage_started', 'stage_finished', 'finished')
                             for event in self.events))
        self.assertFalse(any(child['name'] in ('checkMesh', 'simpleFoam') for child in self.children))

    def test_native_precharge_completes_before_each_segment_write(self) -> None:
        self.mode = 'segment-streams'
        self.per_file_limit = 8
        previous: dict[str, bytes] = {}
        original = linux_job.OwnedSupervisor.run_stage

        def precharge(stream, raw):
            base = self.native / 'native-logs' / stream
            paths = [base, *sorted(base.parent.glob(base.name + '.????????'))]
            self.assertEqual(b''.join(path.read_bytes() for path in paths), previous.get(stream, b''))
            previous[stream] = previous.get(stream, b'') + raw

        def run_stage(supervisor, name):
            supervisor.log_precharge = precharge
            return original(supervisor, name)

        with patch.object(linux_job.OwnedSupervisor, 'run_stage', new=run_stage):
            self.assertEqual(self.execute(), 0)
        self.assertEqual(previous, {'checkMesh.stdout': b'Mesh OK.\nEnd\n',
                                    'checkMesh.stderr': b'warning!\n'})

    def test_failed_native_precharge_preserves_empty_segment_and_stops_pipeline(self) -> None:
        self.mode = 'segment-streams'
        self.per_file_limit = 8
        recorded = []
        original = linux_job.OwnedSupervisor.run_stage

        def precharge(stream, raw):
            recorded.append((stream, raw))
            raise contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture missing original ACK')

        def run_stage(supervisor, name):
            supervisor.log_precharge = precharge
            return original(supervisor, name)

        with patch.object(linux_job.OwnedSupervisor, 'run_stage', new=run_stage):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIn('fixture missing original ACK', caught.exception.reason)
        self.assertEqual(len(recorded), 1)
        stream, _ = recorded[0]
        self.assertEqual((self.native / 'native-logs' / stream).read_bytes(), b'')
        self.assertNotIn('simpleFoam', [child['name'] for child in self.children])
        self.assertFalse(any(event['event'] in ('artifact_end', 'finished') for event in self.events))

    def test_changed_mesh_segment_is_rejected_before_solver(self) -> None:
        self.mode = 'segment-streams'
        self.per_file_limit = 8
        original_read = linux_job.read_native_spool

        def mutate_before_read(segments, limit, check):
            if segments[0].path.name == 'checkMesh.stdout':
                segments[0].path.write_bytes(b'changed!')
            return original_read(segments, limit, check)

        with patch.object(linux_job, 'read_native_spool', side_effect=mutate_before_read):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertNotIn('simpleFoam', [child['name'] for child in self.children])
        self.assertEqual((self.native / 'native-logs/checkMesh.stdout').read_bytes(), b'changed!')

    def test_cancel_after_mesh_stdout_read_prevents_stderr_read_and_solver_reservation(self) -> None:
        self.mode = 'segment-streams'
        self.per_file_limit = 8
        cancelled = False
        reads = []
        original_read = linux_job.read_native_spool
        original_owner = linux_job.OwnedSupervisor._require_owner

        def read(segments, limit, *args):
            nonlocal cancelled
            name = segments[0].path.name
            reads.append(name)
            raw = original_read(segments, limit, *args)
            if name == 'checkMesh.stdout':
                cancelled = True
            return raw

        def require_owner(supervisor):
            if cancelled:
                raise contracts.ContractError('Cancelled', '', 'fixture cancellation during mesh read')
            original_owner(supervisor)

        with patch.object(linux_job, 'read_native_spool', side_effect=read), \
                patch.object(linux_job.OwnedSupervisor, '_require_owner', require_owner):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute()
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(reads, ['checkMesh.stdout'])
        self.assertFalse(any(event['event'] == 'solver_slot_reserved' for event in self.events))
        self.assertNotIn('simpleFoam', [child['name'] for child in self.children])

    def test_changed_segment_after_parsing_cannot_be_exported_as_original(self) -> None:
        self.mode = 'segment-streams'
        self.per_file_limit = 8
        original_read = linux_job.read_native_spool

        def mutate_after_read(segments, limit, check):
            raw = original_read(segments, limit, check)
            if segments[0].path.name == 'checkMesh.stderr':
                segments[0].path.write_bytes(b'changed!')
            return raw

        with patch.object(linux_job, 'read_native_spool', side_effect=mutate_after_read):
            with self.assertRaises(contracts.ContractError) as caught:
                self.execute()
        self.assertEqual(caught.exception.code, 'IdentityMismatch')
        self.assertIn('simpleFoam', [child['name'] for child in self.children])
        self.assertFalse(any(event['event'] == 'artifact_end'
                             and event['path'] == 'native-logs/checkMesh.stderr' for event in self.events))
        self.assertFalse(any(event['event'] == 'finished' for event in self.events))

    def test_unknown_source_cannot_use_generic_mesh_success_parser(self) -> None:
        # Given a self-declared version with a source outside the immutable registry.
        self.spec['sources'][0]['sha256'] = 'f' * 64
        # When selecting through production, no launch is allowed.
        with self.assertRaises(contracts.ContractError) as error:
            self.execute()
        self.assertEqual(error.exception.code, 'RuntimeBlocked')
        self.assertEqual(self.children, [])

    def test_preexisting_native_file_is_preserved_without_launch(self) -> None:
        # Given actual stale bytes, independently of their inventory declaration.
        path = self.native / 'case/1/wallShearStress'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'preserve stale evidence')
        # When the configured entry is called, it must not remove/reuse them.
        with self.assertRaises(contracts.ContractError):
            self.execute()
        # Then no native stage or helper launched and the bytes survive.
        self.assertEqual(self.children, [])
        self.assertEqual(path.read_bytes(), b'preserve stale evidence')

    def test_duplicate_required_paths_are_rejected_before_launch(self) -> None:
        # Given duplicate declarations of the same required file.
        self.spec['requiredOutputs'].append(REQUIRED[0])
        # When the production path prepares that set.
        with self.assertRaises(contracts.ContractError) as error:
            self.execute()
        # Then it cannot count one physical result twice.
        self.assertEqual(error.exception.code, 'UnsafePath')
        self.assertEqual(self.children, [])

    def test_unknown_package_version_is_blocked_without_launch(self) -> None:
        # Given the same source names but another claimed package version.
        self.spec['packageVersion'] = '2606.0-1'
        # When selecting in production, there is no generic fallback.
        with self.assertRaises(contracts.ContractError) as error:
            self.execute()
        self.assertEqual(error.exception.code, 'RuntimeBlocked')
        self.assertEqual(self.children, [])

    def test_legacy_success_boolean_cannot_select_parser(self) -> None:
        # Given no installed evidence, even an explicit caller success flag.
        code, _ = linux_job.stage_verdict('checkMesh', 0, b'Mesh OK.\nEnd\n',
                                         selected_mesh_adapter_verified=True)
        self.outcomes.append({'contractExit': code})
        # Then the common production verdict entry remains blocked.
        self.assertEqual(code, 3)

    def test_changed_adapter_artifact_hash_is_rejected(self) -> None:
        # Given a valid descriptor whose stored evidence bytes are later changed.
        value, binding = self.adapter_document()
        with (self.root / 'adapter.json').open('ab') as stream:
            stream.write(b' ')
        # When the real installed-adapter boundary reads it.
        with self.assertRaises(contracts.ContractError) as error:
            linux_job.installed_adapter(value, binding, self.root)
        # Then a matching version string cannot bypass the artifact hash.
        self.assertEqual(error.exception.code, 'HashMismatch')
        self.outcomes.append(error.exception.diagnostic())

    def test_unavailable_installed_source_is_explicitly_blocked(self) -> None:
        # Given unavailable installed source bytes at the platform boundary.
        value, binding = self.adapter_document()
        with patch.object(linux_job.FixedProgram, 'verify', side_effect=FileNotFoundError('fixture missing source')):
            # When the real adapter verifier runs, no guessed parser is admitted.
            with self.assertRaises(contracts.ContractError) as error:
                linux_job.installed_adapter(value, binding, self.root)
        self.assertEqual(error.exception.code, 'RuntimeBlocked')
        self.outcomes.append(error.exception.diagnostic())

    def test_actual_package_mismatch_is_explicitly_blocked(self) -> None:
        # Given verified source fixtures but another actual package inventory.
        value, binding = self.adapter_document()
        inventory = subprocess.CompletedProcess(['fixture-dpkg-query'], 0, b'openfoam2606 2606.0-1 install ok installed\n', b'')
        with patch.object(linux_job.FixedProgram, 'verify', return_value=None), \
                patch.object(linux_job.subprocess, 'run', return_value=inventory):
            # When the actual installed-adapter selection boundary is evaluated.
            with self.assertRaises(contracts.ContractError) as error:
                linux_job.installed_adapter(value, binding, self.root)
        self.assertEqual(error.exception.code, 'RuntimeBlocked')
        self.outcomes.append(error.exception.diagnostic())

    def test_mesh_parser_rejects_incomplete_or_stderr_only_success(self) -> None:
        for mode in ('mesh_truncated', 'mesh_stderr_only'):
            with self.subTest(mode=mode):
                self.mode = mode
                self.native = self.root / mode
                self.native.mkdir()
                self.children, self.events = [], []
                # When zero exit has no complete selected stdout verdict.
                with self.assertRaises(contracts.ContractError) as error:
                    self.execute()
                # Then the actual selected callback rejects it before solver.
                self.assertEqual(error.exception.code, 'StageFailure')
                self.assertNotIn('simpleFoam', [c['name'] for c in self.children])

    def test_mesh_stage_cannot_supply_required_solver_output(self) -> None:
        # Given a mesher that creates a required result before the solver starts.
        self.mode = 'early_output'
        # When the next production guard inspects freshness.
        with self.assertRaises(contracts.ContractError):
            self.execute()
        # Then no solver was launched, and the early bytes are preserved.
        self.assertNotIn('simpleFoam', [c['name'] for c in self.children])
        self.assertEqual((self.native / 'case/1/wallShearStress').read_bytes(), b'not solver output')

    def test_old_timestamp_on_fresh_created_bytes_is_not_a_freshness_oracle(self) -> None:
        # Given files created by this solver with intentionally ancient mtimes.
        self.mode = 'old_mtime'
        # When the production path binds them by absence, receipt and handle.
        self.assertEqual(self.execute(), 0)
        # Then both outputs are accepted without inferring their origin from time.
        self.assertEqual(sum(e['event'] == 'required_output_captured' for e in self.events), 2)

    def test_renamed_single_link_input_cannot_become_fresh_output(self) -> None:
        # Given an input renamed to the required output (still st_nlink==1).
        self.mode = 'renamed_input'
        # When the handle identity is checked against the snapshot inputs.
        with self.assertRaises(contracts.ContractError) as error:
            self.execute()
        self.assertEqual(error.exception.code, 'UnsafePath')
        self.assertFalse(any(e['event'] == 'required_output_captured' for e in self.events))

    def test_required_directory_is_not_a_regular_output(self) -> None:
        # Given a zero-exit solver creating a directory at a required file path.
        self.mode = 'directory'
        # When capturing, the regular-file contract must reject it before open.
        with self.assertRaises(contracts.ContractError) as error:
            self.execute()
        self.assertEqual(error.exception.code, 'UnsafePath')

    def test_nonzero_mesh_exit_dominates_success_log_and_stops_solver(self) -> None:
        # Given Mesh OK bytes from a real child exiting 7.
        self.mode = 'mesh_nonzero'
        # When running the production stage sequence.
        self.assertEqual(self.execute(), 6)
        # Then no solver child ran.
        self.assertNotIn('simpleFoam', [c['name'] for c in self.children])

    def test_zero_mesh_failed_checks_does_not_start_solver(self) -> None:
        # Given the installed source's zero-exit failure-log convention.
        self.mode = 'mesh_failed'
        # When the actual selected production callback evaluates that log.
        with self.assertRaises(contracts.ContractError) as error:
            self.execute()
        # Then it fails closed before the solver slot.
        self.assertEqual(error.exception.code, 'StageFailure')
        self.assertNotIn('simpleFoam', [c['name'] for c in self.children])

    def test_nonzero_solver_exit_dominates_fresh_files(self) -> None:
        # Given a child that creates all required files then exits 7.
        self.mode = 'solver_nonzero'
        # When its native receipt is evaluated.
        self.assertEqual(self.execute(), 6)
        # Then raw files cannot produce accepted capture receipts.
        self.assertFalse(any(e['event'] == 'required_output_captured' for e in self.events))

    def test_missing_and_empty_required_files_are_incomplete(self) -> None:
        for mode in ('missing', 'empty'):
            with self.subTest(mode=mode):
                self.mode = mode
                self.native = self.root / mode
                self.native.mkdir()
                self.children, self.events = [], []
                # When a successful child omits or empties a required file.
                self.assertEqual(self.execute(), 7)
                # Then no accepted required-output set is claimed.
                self.assertFalse(any(e['event'] == 'required_output_captured' for e in self.events))

    def test_required_hardlink_is_rejected(self) -> None:
        # Given a solver fixture aliasing an input inode as its output.
        self.mode = 'alias'
        # When capturing via the production exporter.
        with self.assertRaises(contracts.ContractError) as error:
            self.execute()
        # Then no alias can be accepted as a required result.
        self.assertEqual(error.exception.code, 'UnsafePath')
        self.assertFalse(any(e['event'] == 'required_output_captured' for e in self.events))


if __name__ == '__main__':
    unittest.main()
