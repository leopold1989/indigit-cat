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
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, linux_job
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
(root.parent/(name+'.fixture-process.json')).write_text(json.dumps({'kind':'python-subprocess-fixture','pid':os.getpid(),'parentPid':os.getppid(),'executable':sys.executable,'stage':name,'mode':mode}))
if name=='snapshot':
    (root/'system').mkdir(parents=True);(root/'constant').mkdir()
    (root/'system/controlDict').write_text('application simpleFoam; libs ("/fixture/libforces.so"); functions { f { type forces; } s { type wallShearStress; writeFields true; } }')
    (root/'system/fvSolution').write_text('SIMPLE {}')
    (root/'constant/turbulenceProperties').write_text('simulationType RAS;')
    (root/'input.dat').write_bytes(b'input must never become a fresh output')
    if mode=='stale':
        (root/'1').mkdir();(root/'1/wallShearStress').write_bytes(b'old input shear')
elif name=='checkMesh':
    if mode=='mesh_stderr_only':print('Mesh OK.\nEnd',file=sys.stderr)
    else:
        print('Failed 1 mesh checks.' if mode=='mesh_failed' else 'Mesh OK.')
        if mode!='mesh_truncated':print('End')
    if mode=='mesh_nonzero':sys.exit(7)
elif name=='blockMesh' and mode=='early_output':
    (root/'1').mkdir();(root/'1/wallShearStress').write_bytes(b'not solver output')
elif name=='simpleFoam':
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

    def execute(self) -> int:
        test = self

        class Storage:
            root = test.native
            per_file_limit_bytes = 100000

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
            name = ('blockMesh', 'checkMesh', 'simpleFoam')[sum(c['name'] != 'snapshot' for c in self.children)]
            return child(name, cwd=self.native / 'case', stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        try:
            with ExitStack() as stack:
                replacements = {
                    'inspect_configured': lambda *args: {}, 'installed_adapter': lambda *args: self.spec,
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
                code = linux_job.execute_configured(self.value, self.binding, self.root)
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
