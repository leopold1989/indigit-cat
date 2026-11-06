"""Direct software scenarios. Fixtures and Python children are not a live solver."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, linux_job
from tools.cfd.tests.test_job_contract import cli, fixture, preserved_root


def _linux_test_path(path: Path) -> str:
    absolute = Path(path).resolve().as_posix()
    if sys.platform == 'linux':
        if not absolute.startswith('/mnt/c/'):
            raise AssertionError(f'Expected the C: checkout under /mnt/c, got {absolute}')
        return absolute
    if not absolute.startswith('C:/'):
        raise AssertionError(f'Expected the C: checkout, got {absolute}')
    return '/mnt/c/' + absolute[3:]


def _windows_test_root() -> str:
    if os.name == 'nt':
        return str(Path(os.environ['LOCALAPPDATA']) / 'vehicle-cfd-offline-service')
    inherited = os.environ.get('LOCALAPPDATA')
    if inherited and Path(inherited).is_absolute():
        return str(Path(inherited) / 'vehicle-cfd-offline-service')
    return 'C:/Users/test/AppData/Local/vehicle-cfd-offline-service'


class LinuxTestPathTests(unittest.TestCase):
    def test_windows_and_wsl_paths_have_the_same_binding(self):
        for platform, absolute in (
                ('win32', PureWindowsPath('C:/checkout/package.json')),
                ('linux', PurePosixPath('/mnt/c/checkout/package.json'))):
            with self.subTest(platform=platform), patch.object(sys, 'platform', platform), \
                    patch.object(Path, 'resolve', return_value=absolute):
                self.assertEqual(_linux_test_path(Path('package.json')), '/mnt/c/checkout/package.json')

    def test_other_drive_or_linux_root_is_not_rewritten_as_c(self):
        for platform, absolute in (
                ('win32', PureWindowsPath('D:/checkout/package.json')),
                ('linux', PurePosixPath('/home/test/checkout/package.json'))):
            with self.subTest(platform=platform), patch.object(sys, 'platform', platform), \
                    patch.object(Path, 'resolve', return_value=absolute):
                with self.assertRaises(AssertionError):
                    _linux_test_path(Path('package.json'))

    def test_windows_root_requires_localappdata(self):
        with patch.object(os, 'name', 'nt'), patch.dict(os.environ):
            os.environ.pop('LOCALAPPDATA', None)
            with self.assertRaises(KeyError):
                _windows_test_root()

    def test_linux_fixture_uses_explicit_synthetic_windows_root(self):
        with patch.object(os, 'name', 'posix'), patch.dict(os.environ):
            os.environ.pop('LOCALAPPDATA', None)
            self.assertEqual(_windows_test_root(), 'C:/Users/test/AppData/Local/vehicle-cfd-offline-service')

    def test_linux_fixture_ignores_inherited_localappdata(self):
        with patch.object(os, 'name', 'posix'), patch.dict(os.environ, LOCALAPPDATA='C:/inherited/windows/path'):
            self.assertEqual(_windows_test_root(), 'C:/Users/test/AppData/Local/vehicle-cfd-offline-service')


class JobCliTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root(self._testMethodName)
        self.path, self.value = fixture(self.root)

    def test_preflight_reports_valid_contract_but_real_missing_capabilities(self):
        proc = cli(self.root, 'preflight', self.path)
        data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 3)
        self.assertTrue(data['contractValid'])
        self.assertGreater(len(data['blockers']), 0)
        self.assertEqual(data['solverLaunches'], 0)
        self.assertEqual(Path(data['moduleFile']).resolve(), Path(job.__file__).resolve())
        self.assertFalse(data['environmentActionPreparation']['applied'])

    def test_start_cannot_turn_inert_preparation_into_root_or_solver_launch(self):
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        proc = cli(self.root, 'start', self.path)
        data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 3)
        self.assertEqual(data['solverLaunches'], 0)
        self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir() if p.name in before}, before)

    def test_command_injection_rejected_without_side_effect(self):
        sentinel = self.root / 'injected'
        for payload in (b'#include "evil"', b'codeStream { code #{system("bad");#}; }', b'libs ("evil.so");',
                        b'codedFixedValue', b'$(touch injected)', b'`touch injected`', b'#calc "1+1"', b'functions { evil { type execute; } }'):
            with self.subTest(payload=payload), self.assertRaises(contracts.ContractError):
                job.reject_case_code(payload, '/config')
        self.assertFalse(sentinel.exists())

    def test_injection_reaches_actual_cli_boundary(self):
        item = self.value['inputArtifacts'][1]
        raw = b'codeStream { code malicious; }'
        (self.root / item['path']).write_bytes(raw)
        item.update(bytes=len(raw), sha256=contracts.digest(raw))
        # A hash-consistent attack must pass inventory, then hit the content boundary.
        inputs = [a for a in self.value['inputArtifacts'] if a['role'] != 'case_table']
        inventory = [{'path': a['path'], 'bytes': a['bytes'], 'sha256': a['sha256']} for a in sorted(inputs, key=lambda a: a['path'])]
        inventory_hash = contracts.digest(contracts.encoded(inventory))
        table = self.value['inputArtifacts'][2]
        rows = json.loads((self.root / table['path']).read_bytes()); rows[0]['inputInventoryHash'] = inventory_hash; rows[0]['configId'] = item['sha256']
        raw_table = contracts.encoded(rows); (self.root / table['path']).write_bytes(raw_table)
        table.update(bytes=len(raw_table), sha256=contracts.digest(raw_table))
        policy_art = self.value['outputArtifacts'][0]
        policy = json.loads((self.root / policy_art['path']).read_bytes())
        policy.update(inputInventoryHash=inventory_hash, caseTableSha256=table['sha256'])
        raw_policy = contracts.encoded(policy); (self.root / policy_art['path']).write_bytes(raw_policy)
        policy_art.update(bytes=len(raw_policy), sha256=contracts.digest(raw_policy))
        control_art = self.value['outputArtifacts'][2]
        control = json.loads((self.root / control_art['path']).read_bytes()); control['policySnapshotHash'] = policy_art['sha256']
        raw_control = contracts.encoded(control); (self.root / control_art['path']).write_bytes(raw_control)
        control_art.update(bytes=len(raw_control), sha256=contracts.digest(raw_control))
        self.path.write_bytes(contracts.encoded(self.value))
        proc = cli(self.root, 'start', self.path)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['code'], 'UnsafePath')

    def test_cancel_unknown_does_not_kill_unrelated_bounded_process(self):
        # An unrelated owned test child waits for EOF, avoiding sleep-based races.
        child = subprocess.Popen([sys.executable, '-c', 'import sys;print("ready",flush=True);sys.stdin.buffer.read()'],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertEqual(child.stdout.readline().strip(), b'ready')
            proc = cli(self.root, 'cancel', self.path)
            self.assertEqual(proc.returncode, 8)
            self.assertEqual(json.loads(proc.stdout)['signalsSent'], 0)
            self.assertIsNone(child.poll())
        finally:
            out, err = child.communicate(input=b'', timeout=10)
            (self.root / 'unrelated-child.json').write_bytes(contracts.encoded({'pid': child.pid, 'exit': child.returncode, 'stdout': out.decode(), 'stderr': err.decode(), 'cleanup': 'joined'}))
        self.assertEqual(child.returncode, 0)

    def test_unverified_complete_reopens_as_unknown_without_mutation(self):
        self.value['execution'] = 'complete'; self.value['recording'] = 'sealed'
        raw = contracts.encoded(self.value); self.path.write_bytes(raw)
        proc = cli(self.root, 'status', self.path)
        self.assertEqual(proc.returncode, 8)
        self.assertEqual(json.loads(proc.stdout)['execution'], 'unknown')
        self.assertEqual(self.path.read_bytes(), raw)

    def test_continue_keeps_cumulative_failed_history_without_new_run(self):
        self.value['budget'].update(cumulativeWall_s=123, cumulativeSolverCalls=4)
        self.path.write_bytes(contracts.encoded(self.value))
        proc = cli(self.root, 'continue', self.path)
        data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 3)
        self.assertEqual((data['cumulativeWall_s'], data['cumulativeSolverCalls']), (123, 4))
        self.assertFalse(data['newRunCreated'])

    def test_explicit_parallel_request_is_not_silently_serial(self):
        root = preserved_root('parallel'); path, _ = fixture(root, ranks=3)
        proc = cli(root, 'preflight', path); data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 3)
        self.assertEqual(data['ranksRequested'], 3)
        self.assertTrue(any('MPI' in reason for reason in data['blockers']))

    def test_overbudget_refused_by_actual_cli(self):
        self.value['budget']['wall_s'] = 7201
        self.path.write_bytes(contracts.encoded(self.value))
        proc = cli(self.root, 'preflight', self.path)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['pointer'], '/budget/wall_s')

    def test_success_looking_native_exit7_stays_failure(self):
        argv = [sys.executable, '-c', 'import sys;print("Mesh OK. PASS COMPLETE");sys.exit(7)']
        proc = subprocess.run(argv, capture_output=True, timeout=10)
        (self.root / 'native.stdout.bin').write_bytes(proc.stdout)
        (self.root / 'native.stderr.bin').write_bytes(proc.stderr)
        (self.root / 'native.process.json').write_bytes(contracts.encoded({'argv': argv, 'cwd': str(Path.cwd()), 'exit': proc.returncode}))
        code, _ = linux_job.stage_verdict('checkMesh', proc.returncode, proc.stdout)
        self.assertEqual(proc.returncode, 7)
        self.assertEqual(code, 6)

    def test_zero_native_mesh_needs_actual_selected_version_parser(self):
        self.assertEqual(linux_job.stage_verdict('checkMesh', 0, b'Mesh OK.')[0], 3)


class LogicalWriterTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root(self._testMethodName)
        self.nonce, self.run_id = str(uuid.uuid4()), str(uuid.uuid4())

    def writer(self, limit=20000, reserve=1000):
        return job.LogicalWriter(self.root / 'spool', limit, reserve, self.run_id, 0, self.nonce)

    def test_encoded_bytes_journal_and_copy_overlap_are_charged(self):
        writer = self.writer()
        raw = '中文'.encode('utf-8') * 100
        writer.write('source.raw', raw); writer.write('copy.raw', raw)
        actual = sum(p.stat().st_size for p in writer.root.iterdir())
        self.assertEqual(writer.usage()['logicalLive_bytes'], actual)
        self.assertGreaterEqual(actual, len(raw) * 2)
        reopened = job.LogicalWriter(writer.root, 20000, 1000, self.run_id, 0, self.nonce, create=False)
        self.assertEqual(reopened.usage(), writer.usage())

    def test_budget_failure_is_before_target_creation(self):
        writer = self.writer(3000, 1000)
        with self.assertRaises(job.ServiceFailure) as caught:
            writer.write('too-large.raw', b'x' * 3000)
        self.assertEqual(caught.exception.code, 5)
        self.assertFalse((writer.root / 'too-large.raw').exists())
        self.assertEqual(writer.pending, 0)

    def test_concurrent_predebits_cannot_spend_same_remaining_bytes(self):
        writer = self.writer(6000, 500)
        barrier = threading.Barrier(2)
        def attempt(name):
            barrier.wait(timeout=10)
            try:
                writer.write(name, b'x' * 2500)
                return 0
            except job.ServiceFailure as exc:
                return exc.code
        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(attempt, name) for name in ('one.raw', 'two.raw')]
            codes = sorted(f.result(timeout=10) for f in futures)
        self.assertEqual(codes, [0, 5])
        self.assertLessEqual(writer.committed + writer.pending + writer.reserve, writer.limit)
        self.assertEqual(len(list(writer.root.glob('*.raw'))), 1)

    def test_flush_failure_retains_written_bytes_and_unresolved_precharge(self):
        writer = self.writer()
        real_flush = job.flush_file
        calls = 0
        def fail_target(stream):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError(28, 'injected target flush storage failure')
            real_flush(stream)
        with patch('tools.cfd.job.flush_file', side_effect=fail_target), self.assertRaises(OSError):
            writer.write('partial.raw', b'uniquely retained raw bytes')
        self.assertTrue(writer.poisoned)
        self.assertGreater(writer.pending, 0)
        self.assertEqual(writer.usage()['logicalLive_bytes'],sum(p.stat().st_size for p in writer.root.iterdir()))
        self.assertEqual((writer.root / 'partial.raw').read_bytes(), b'uniquely retained raw bytes')
        reopened = job.LogicalWriter(writer.root, 20000, 1000, self.run_id, 0, self.nonce, create=False)
        self.assertTrue(reopened.poisoned)
        with self.assertRaises(job.ServiceFailure) as caught:
            reopened.write('new.raw', b'do not reset')
        self.assertEqual(caught.exception.code, 8)

    def test_tampered_data_is_unknown_on_reopen(self):
        writer = self.writer(); writer.write('raw.dat', b'original')
        (writer.root / 'raw.dat').write_bytes(b'changed!')
        with self.assertRaises(job.ServiceFailure) as caught:
            job.LogicalWriter(writer.root, 20000, 1000, self.run_id, 0, self.nonce, create=False)
        self.assertEqual(caught.exception.code, 8)

    def test_crash_journal_truncation_does_not_reset(self):
        writer = self.writer(); writer.write('raw.dat', b'original')
        raw = (writer.root / 'journal.jsonl').read_bytes(); (writer.root / 'journal.jsonl').write_bytes(raw[:-4])
        with self.assertRaises(job.ServiceFailure):
            job.LogicalWriter(writer.root, 20000, 1000, self.run_id, 0, self.nonce, create=False)


class OwnershipTests(unittest.TestCase):
    def test_concurrent_claim_is_persistent_and_exclusive(self):
        root = preserved_root('claims')
        with job.claim(root, {'nonce': 'first'}):
            # A second actual process contests the same file, not a mocked call.
            argv = [sys.executable, '-c', 'from pathlib import Path;from tools.cfd.job import claim;import sys\nwith claim(Path(sys.argv[1]), {"nonce":"second"}): print("wrong")', str(root)]
            proc = subprocess.run(argv, cwd=Path(__file__).resolve().parents[3], capture_output=True, timeout=10)
            (root / 'contender.stdout.bin').write_bytes(proc.stdout); (root / 'contender.stderr.bin').write_bytes(proc.stderr)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn(b'wrong', proc.stdout)
        self.assertFalse((root / 'active.claim').exists())

    def test_failed_owner_leaves_claim_and_does_not_reclaim_stale(self):
        root = preserved_root('persistent-claim')
        with self.assertRaises(RuntimeError):
            with job.claim(root, {'nonce': 'first'}):
                raise RuntimeError('simulated owner failure')
        self.assertTrue((root / 'active.claim').exists())
        with self.assertRaises(job.ServiceFailure):
            with job.claim(root, {'nonce': 'second'}):
                self.fail('stale claim was incorrectly reclaimed')

    def test_lifecycle_partial_or_missing_cleanup_never_completes(self):
        for kwargs in ({}, {'cleanup': True}, {'cleanup': True, 'full_seal': True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(job.ServiceFailure):
                job.transition('sealing', 'completed', **kwargs)
        with self.assertRaises(job.ServiceFailure):
            job.transition('unknown', 'completed', cleanup=True, full_seal=True, resources=True)

    def test_exact_lifecycle_graph_matches_frozen_contract(self):
        design=json.loads((Path(__file__).resolve().parents[3]/'docs/design/cfd-contract-examples/job-lifecycle.json').read_bytes())
        self.assertEqual(set(job.STATES),set(design['states']))
        self.assertEqual(job.EDGES,{tuple(edge) for edge in design['allowed_edges']})
        with self.assertRaises(job.ServiceFailure):
            job.transition('failed','solving',cleanup=True)

    def test_no_replace_publication_preserves_existing_bytes(self):
        root = preserved_root('publish')
        source, target = root / 'partial', root / 'sealed'
        source.mkdir(); target.mkdir(); (target / 'raw').write_bytes(b'keep')
        with self.assertRaises((OSError, job.ServiceFailure)):
            job.rename_no_replace(source, target)
        self.assertEqual((target / 'raw').read_bytes(), b'keep')
        self.assertTrue(source.is_dir())


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root(self._testMethodName)
        self.writer = job.LogicalWriter(self.root / 'budget-spool', 20000, 1000, str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.tick = 100.0
        self.events = 0
        def record(value):
            self.events += 1
            self.writer.write('event-' + str(self.events) + '.json', contracts.encoded(value))
        self.budget = job.BlockBudget(wall_s=30,solver_s=10,log_bytes=50,grace_s=5,reserve_s=6,
                                      cumulative_wall_s=123,cumulative_slots=4,record=record,clock=lambda:self.tick)

    def test_failed_native_launch_consumes_only_solver_slot(self):
        self.budget.reserve_solver()
        with self.assertRaises(OSError):
            subprocess.run([str(self.root / 'absent-native-program.exe')],check=True,timeout=5)
        with self.assertRaises(job.ServiceFailure) as caught:
            self.budget.reserve_solver()
        self.assertEqual(caught.exception.code,124)
        self.assertEqual(self.budget.history()['cumulativeSolverCalls'],5)
        self.assertEqual(self.events,1)

    def test_all_phase_wall_includes_stop_and_seal_reserve(self):
        self.tick = 124.0
        with self.assertRaises(job.ServiceFailure) as caught:
            self.budget.before_stage()
        self.assertEqual(caught.exception.code,124)
        self.assertEqual(self.budget.history()['cumulativeWall_s'],147)

    def test_aggregate_stdout_stderr_predebit_is_not_per_stream(self):
        self.budget.precharge_log(30)
        with self.assertRaises(job.ServiceFailure) as caught:
            self.budget.precharge_log(21)
        self.assertEqual(caught.exception.code,124)
        self.assertEqual(self.budget.history()['log_bytes'],30)


class SealBytesTests(unittest.TestCase):
    def setUp(self):
        self.root=preserved_root(self._testMethodName)
        self.path,self.value=fixture(self.root)
        art=next(a for a in self.value['outputArtifacts'] if a['role']=='job_control')
        control=json.loads((self.root/art['path']).read_bytes())
        control.update(lifecycleState='sealing',completeness='partial',sealRef=None)
        raw=contracts.encoded(control);(self.root/art['path']).write_bytes(raw)
        art.update(bytes=len(raw),sha256=contracts.digest(raw))
        self.value['execution']='failed';self.value['recording']='sealed'
        manifest=contracts.encoded(self.value);self.path.write_bytes(manifest)
        receipt={'runId':self.value['runId'],'generation':0,'completeness':'partial','manifestPath':self.path.name,
                 'manifestBytes':len(manifest),'manifestSha256':contracts.digest(manifest),
                 'inputInventoryHash':json.loads((self.root/'case-table.json').read_bytes())[0]['inputInventoryHash'],
                 'policySnapshotHash':control['policySnapshotHash'],'verified':True,'reason':'authored software bytes only'}
        self.receipt=self.root/'external.seal.json';self.receipt.write_bytes(contracts.encoded(receipt))

    def test_real_partial_manifest_reopens_with_bytes_verified_but_not_complete(self):
        result=job.verify_external_seal(self.path,self.receipt)
        self.assertTrue(result['bytesVerified'])
        self.assertFalse(result['executionVerified'])
        self.assertNotEqual(result['contractExit'],0)

    def test_tamper_after_receipt_is_unknown(self):
        self.path.write_bytes(self.path.read_bytes()+b' ')
        with self.assertRaises(job.ServiceFailure) as caught:
            job.verify_external_seal(self.path,self.receipt)
        self.assertEqual(caught.exception.code,8)

    def test_artifact_tamper_despite_unchanged_manifest_is_rejected(self):
        (self.root/'geometry.dat').write_bytes(b'spoof')
        with self.assertRaises(contracts.ContractError) as caught:
            job.verify_external_seal(self.path,self.receipt)
        self.assertEqual(caught.exception.code,'HashMismatch')

class ConfiguredPreparationTests(unittest.TestCase):
    def setUp(self):
        self.root=preserved_root(self._testMethodName)
        self.path,self.value=fixture(self.root)

    def binding(self):
        from tools.cfd.tests.test_job_contract import artifact
        approval=artifact(self.root,'not-authorized.json',contracts.encoded({'decision':'unapproved_fixture','scope':'task7_explicit_manager_and_preconfigured_storage','jobId':self.value['jobId'],'runId':self.value['runId'],'generation':0,'helperSha256':contracts.digest(Path(linux_job.__file__).read_bytes()),'runtimeBindingSha256':'0'*64}),'environment_authorization')
        adapter=artifact(self.root,'adapter-fixture.txt',b'assumed parser fixture; not installed-version approval\n','installed_adapter_evidence')
        source=_linux_test_path(Path(job.__file__).resolve().parents[2])
        windows_root=_windows_test_root()
        binding={'mode':'explicit_configured_manager','jobId':self.value['jobId'],'runId':self.value['runId'],'generation':0,'nonce':str(uuid.uuid4()),
            'approvalRef':approval['id'],'bridgeSha256':'1'*64,'helperSha256':contracts.digest(Path(linux_job.__file__).read_bytes()),
            'linuxSourceRoot':source,'linuxJobPath':_linux_test_path(self.path),
            'managerSha256':'2'*64,'pythonSha256':'3'*64,'windowsRoot':windows_root,
            'windowsPartition_bytes':1048576,'diagnosticReserve_bytes':8192,'stopSealReserve_s':10,'lease_s':5,
            'storage':{'backend':'persistent_loop_ext4_inode_fsize_dirlimit_v1','root':'/var/lib/vehicle-cfd-owned/'+self.value['runId']+'/payload.fs','mountId':1,'rootInode':1,'device':'/dev/loop999999','backingFile':'/var/lib/vehicle-cfd-owned/'+self.value['runId']+'/payload.img','backingInode':1,'allocatedLimit_bytes':1048576,'perFileLimit_bytes':4096,'inodeLimit':1,'partition_bytes':1048576,'directoryLimit_bytes':4096},
            'programs':{name:{'path':'/usr/lib/openfoam/openfoam2606/platforms/linux64GccDPInt32Opt/bin/'+name,'sha256':'4'*64} for name in ('blockMesh','checkMesh','simpleFoam')},
            'libraries':[{'path':'/usr/lib/openfoam/openfoam2606/platforms/linux64GccDPInt32Opt/lib/libforces.so','sha256':'5'*64}],
            'environment':{'WM_PROJECT_DIR':'/usr/lib/openfoam/openfoam2606','FOAM_ETC':'/usr/lib/openfoam/openfoam2606/etc','LD_LIBRARY_PATH':'/usr/lib/openfoam/openfoam2606/platforms/linux64GccDPInt32Opt/lib'},'adapterEvidenceRef':adapter['id']}
        art=artifact(self.root,'runtime-binding.json',contracts.encoded(binding),'service_runtime_binding')
        self.value['inputArtifacts'] += [approval,adapter,art]
        self.path.write_bytes(contracts.encoded(self.value))
        return binding,art

    def save(self,binding,art):
        raw=contracts.encoded(binding);(self.root/art['path']).write_bytes(raw);art.update(bytes=len(raw),sha256=contracts.digest(raw));self.path.write_bytes(contracts.encoded(self.value))

    def test_well_formed_binding_is_data_and_does_not_authorize_or_launch(self):
        binding,_=self.binding()
        parsed=contracts.parse_document(self.path.read_bytes(),self.root)
        result=linux_job.runtime_binding(parsed,self.root)
        self.assertEqual(result['runId'],binding['runId'])
        with self.assertRaises(contracts.ContractError) as caught:
            job.inspect_runtime(parsed,result,self.path)
        self.assertEqual(caught.exception.code,'IdentityMismatch')
        self.assertFalse((self.root/'native-logs').exists())

    def test_runtime_unknown_shell_field_rejected_by_actual_cli(self):
        binding,art=self.binding();binding['shell']='touch /tmp/not-allowed';self.save(binding,art)
        proc=cli(self.root,'start',self.path)
        self.assertEqual(proc.returncode,2)
        self.assertEqual(json.loads(proc.stdout)['code'],'UnknownField')

    def test_unapproved_runtime_cannot_start_manager_or_modify_case(self):
        self.binding();before=(self.root/'config.dat').read_bytes()
        proc=cli(self.root,'start',self.path)
        self.assertEqual(proc.returncode,2)
        self.assertEqual(json.loads(proc.stdout)['pointer'],'/runtime/approvalRef')
        self.assertEqual((self.root/'config.dat').read_bytes(),before)

    def test_bool_storage_limit_refused_before_native_bridge(self):
        binding,art=self.binding();binding['storage']['directoryLimit_bytes']=False;self.save(binding,art)
        proc=cli(self.root,'preflight',self.path)
        self.assertEqual(proc.returncode,2)
        self.assertEqual(json.loads(proc.stdout)['pointer'],'/runtime/storage/directoryLimit_bytes')

    def test_other_checkout_helper_cannot_be_selected(self):
        binding,art=self.binding();binding['linuxSourceRoot']='/mnt/c/other-checkout';self.save(binding,art)
        proc=cli(self.root,'start',self.path)
        self.assertEqual(proc.returncode,2)
        self.assertEqual(json.loads(proc.stdout)['code'],'UnsafePath')


class StreamingLedgerTests(unittest.TestCase):
    def test_nested_stream_appends_count_exact_bytes_and_reopen(self):
        root=preserved_root(self._testMethodName);run,nonce=str(uuid.uuid4()),str(uuid.uuid4())
        writer=job.LogicalWriter(root/'spool',4000000,10000,run,0,nonce)
        chunks=[b'a'*400000,b'\x00'*400000,b'z'*400000,b'last'*30000]
        for i,raw in enumerate(chunks):writer.write('partial/case/field',raw,append=i>0)
        expected=b''.join(chunks)
        self.assertEqual((writer.root/'partial/case/field').read_bytes(),expected)
        self.assertEqual(writer.usage()['logicalLive_bytes'],sum(p.stat().st_size for p in writer.root.rglob('*') if p.is_file()))
        reopened=job.LogicalWriter(writer.root,4000000,10000,run,0,nonce,create=False)
        self.assertEqual(reopened.paths['partial/case/field'],(len(expected),contracts.digest(expected)))

    def test_failed_append_preserves_prefix_and_reservation(self):
        root=preserved_root(self._testMethodName);writer=job.LogicalWriter(root/'spool',20000,1000,str(uuid.uuid4()),0,str(uuid.uuid4()))
        writer.write('raw',b'prefix')
        original=job.flush_file;count=0
        def fail_after_data(stream):
            nonlocal count
            count+=1
            if count==2:raise OSError(28,'injected append flush failure')
            original(stream)
        with patch('tools.cfd.job.flush_file',side_effect=fail_after_data),self.assertRaises(OSError):writer.write('raw',b'-partial',append=True)
        self.assertEqual((writer.root/'raw').read_bytes(),b'prefix-partial')
        self.assertTrue(writer.poisoned);self.assertGreater(writer.pending,0)

if __name__ == '__main__':
    unittest.main()