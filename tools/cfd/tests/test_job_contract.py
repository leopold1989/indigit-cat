"""CFD contract tests; authored assumed fixtures, never live CFD evidence."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job


def preserved_root(label: str) -> Path:
    root = Path(os.environ.get('CFD_TEST_EVIDENCE', '.omo/evidence/cfd-tests')).resolve() / (label + '-' + str(uuid.uuid4()))
    root.mkdir(parents=True, exist_ok=False)
    return root


def artifact(root: Path, name: str, value: bytes, role: str) -> dict:
    (root / name).write_bytes(value)
    return {'id': name.replace('.', '-'), 'path': name, 'inlineUtf8': None,
            'bytes': len(value), 'sha256': contracts.digest(value), 'role': role}


def fixture(root: Path, *, ranks: int = 1) -> tuple[Path, dict]:
    geometry = artifact(root, 'geometry.dat', b'original assumed box\n', 'case_input')
    config = artifact(root, 'config.dat', b'application simpleFoam;\n', 'case_input')
    inputs = [geometry, config]
    inventory = [{'path': a['path'], 'bytes': a['bytes'], 'sha256': a['sha256']} for a in sorted(inputs, key=lambda a: a['path'])]
    inv_hash = contracts.digest(contracts.encoded(inventory))
    case_id = 'assumed-software-only'
    row = {'caseId': case_id, 'geometryId': geometry['sha256'], 'configId': config['sha256'], 'inputInventoryHash': inv_hash}
    table = artifact(root, 'case-table.json', contracts.encoded([row]), 'case_table')
    budget = {'policyId': 'cfd-offline-budget-1', 'wall_s': 7200, 'solverWall_s': 1800,
              'solverCalls': 0, 'modelCalls': 0, 'cpuWorkers': ranks, 'memory_bytes': 1073741824,
              'output_bytes': 2097152, 'log_bytes': 67108864, 'cancelGrace_s': 5,
              'cumulativeWall_s': 0, 'cumulativeSolverCalls': 0}
    maxima = {'casesPerBlock': 1, 'solverCalls': 1, 'modelCalls': 0, 'concurrency': 1,
              'blockWall_s': 7200, 'solverWall_s': 1800, 'log_bytes': 67108864,
              'cpuWorkers': 6, 'memory_bytes': 34359738368, 'output_bytes': 53687091200, 'cancelGrace_s': 5}
    policy = {'policyId': budget['policyId'], 'maxima': maxima,
              'requested': {'synthetic': True, 'caseId': case_id, 'cpuWorkers': ranks, 'nRanks': ranks,
                            'threadsPerRank': 1, 'memory_bytes': budget['memory_bytes'],
                            'output_bytes': budget['output_bytes'], 'blockWall_s': budget['wall_s'],
                            'solverWall_s': budget['solverWall_s'], 'log_bytes': budget['log_bytes'], 'modelCalls': 0},
              'parallel': {'nRanks': ranks, 'threadsPerRank': 1}, 'caseId': case_id,
              'caseTableRef': table['id'], 'caseTableSha256': table['sha256'], 'inputInventoryHash': inv_hash,
              'storageEnforcement': {'budgetMetric': 'logical_file_bytes', 'logicalBoundRequiredForAllocatedBackend': True,
                                     'rootPartitions': [{'rootId': 'windows-spool', 'platform': 'Windows', 'method': 'trusted_bounded_writer', 'limit_bytes': 1048576, 'diagnosticReserve_bytes': 8192},
                                                        {'rootId': 'linux-native', 'platform': 'Linux', 'method': 'verified_native_hard_limit', 'limit_bytes': 1048576, 'diagnosticReserve_bytes': 0}]},
              'storageReservations': []}
    policy_art = artifact(root, 'policy.json', contracts.encoded(policy), 'budget_policy')
    journal = artifact(root, 'initial-journal.jsonl', contracts.encoded({'fixture': 'not a live journal'}), 'journal')
    job_id, run_id = str(uuid.uuid4()), str(uuid.uuid4())
    control = {'jobId': job_id, 'runId': run_id, 'parentRunId': None, 'generation': 0, 'studyId': 'software-study', 'caseId': case_id,
               'lifecycleState': 'pending', 'owner': {'nonce': str(uuid.uuid4()), 'windows': dict(job.native_owner(), lockPath='unclaimed.lock'), 'linux': None},
               'policySnapshotHash': policy_art['sha256'], 'policyRef': policy_art['id'], 'limitsRef': None, 'usageRef': None,
               'journalRef': journal['id'], 'sealRef': None, 'cleanupRef': None,
               'firstCause': {'code': 'RuntimeBlocked', 'stage': 'preflight', 'nativeCode': None, 'nativeSignal': None, 'reason': 'missing live limits, usage and cleanup', 'artifactRef': None},
               'secondaryCauses': [], 'completeness': 'partial',
               'recovery': {'action': 'none', 'parentJournalHash': None, 'cumulativeWall_s': 0, 'cumulativeSolverCalls': 0, 'cleanupConfirmed': False, 'reason': 'software fixture; no live owner'}}
    control_art = artifact(root, 'control.json', contracts.encoded(control), 'job_control')
    value = {'schema': 'cfd-job-2', 'jobId': job_id, 'runId': run_id, 'parentRunId': None, 'generation': 0, 'studyId': 'software-study',
             'inputArtifacts': inputs + [table], 'outputArtifacts': [policy_art, journal, control_art], 'budget': budget,
             'stages': [{'name': 'preflight', 'state': 'not_run', 'argv': ['preflight'], 'cwd': 'case', 'exitCode': None,
                         'stdoutRef': None, 'stderrRef': None, 'inputRefs': [a['id'] for a in inputs], 'outputRefs': []}],
             'execution': 'created', 'recording': 'unsealed', 'qualityRef': None}
    path = root / 'job.json'
    path.write_bytes(contracts.encoded(value))
    return path, value


def cli(root: Path, action: str, path: Path) -> subprocess.CompletedProcess:
    argv = [sys.executable, '-m', 'tools.cfd.job', action, '--job', str(path.absolute())]
    proc = subprocess.run(argv, cwd=Path(__file__).resolve().parents[3], capture_output=True, timeout=20)
    ident = action + '-' + str(uuid.uuid4())
    (root / (ident + '.stdout.bin')).write_bytes(proc.stdout)
    (root / (ident + '.stderr.bin')).write_bytes(proc.stderr)
    (root / (ident + '.process.json')).write_bytes(contracts.encoded({'argv': argv, 'cwd': str(Path.cwd()), 'exit': proc.returncode,
                                                                   'pythonSha256': contracts.digest(Path(sys.executable).read_bytes())}))
    return proc


class StrictJsonTests(unittest.TestCase):
    def test_duplicate_reports_nested_pointer(self):
        with self.assertRaises(contracts.ContractError) as caught:
            contracts.strict_json(b'{"x":{"a/b":1,"a/b":2}}')
        self.assertEqual((caught.exception.code, caught.exception.pointer), ('DuplicateKey', '/x/a~1b'))

    def test_invalid_bytes_and_nonfinite_rejected(self):
        for raw in (b'\xef\xbb\xbf{}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":1e400}', b'{}{}', b'\xff', br'{"x":"\ud800"}'):
            with self.subTest(raw=raw), self.assertRaises(contracts.ContractError):
                contracts.strict_json(raw)

    def test_bounded_depth_array_document(self):
        for raw in (b'{"x":' + b'[' * 34 + b'0' + b']' * 34 + b'}', contracts.encoded({'x': [0] * 4097}), b' ' * 1048577):
            with self.subTest(size=len(raw)), self.assertRaises(contracts.ContractError):
                contracts.strict_json(raw)


class EvidenceRootTests(unittest.TestCase):
    def test_default_evidence_root_is_absolute(self):
        with patch.dict(os.environ):
            os.environ.pop('CFD_TEST_EVIDENCE', None)
            root = preserved_root('default-root')
        self.assertTrue(root.is_absolute())
        self.assertEqual(root.parent, (Path.cwd() / '.omo/evidence/cfd-tests').resolve())
        self.assertTrue(root.is_dir())

    def test_relative_evidence_override_is_resolved_and_unique(self):
        base = preserved_root('relative-root')
        with patch.dict(os.environ, CFD_TEST_EVIDENCE=os.path.relpath(base, Path.cwd())):
            first = preserved_root('same-label')
            second = preserved_root('same-label')
        self.assertEqual(first.parent, base)
        self.assertEqual(second.parent, base)
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_dir() and second.is_dir())


class JobContractTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root(self._testMethodName)
        self.path, self.value = fixture(self.root)

    def test_contract_reads_actual_artifacts(self):
        parsed = contracts.parse_document(self.path.read_bytes(), self.root)
        self.assertEqual(parsed['runId'], self.value['runId'])
        self.assertEqual(job.preflight(parsed, self.root)['solverLaunches'], 0)

    def test_unknown_key_and_bool_budget_rejected(self):
        for value in (dict(self.value, unknown=True), dict(self.value, budget=dict(self.value['budget'], cpuWorkers=True))):
            with self.subTest(value=value), self.assertRaises(contracts.ContractError):
                contracts.parse_document(contracts.encoded(value), self.root)

    def test_tamper_rejected_by_real_cli(self):
        (self.root / 'geometry.dat').write_bytes(b'modified\n')
        proc = cli(self.root, 'preflight', self.path)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['code'], 'HashMismatch')

    def test_traversal_drive_unc_ads_rejected(self):
        for path in ('../x', '/x', 'C:x', 'C:/x', '//server/x', 'a\\b', 'a//b', 'a/./b', 'x:stream', 'CON.txt', 'x. '):
            with self.subTest(path=path), self.assertRaises(contracts.ContractError):
                contracts.safe_relative(path)

    def test_hardlink_rejected(self):
        os.link(self.root / 'geometry.dat', self.root / 'alias.dat')
        proc = cli(self.root, 'preflight', self.path)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['code'], 'UnsafePath')

    def test_stale_control_identity_rejected(self):
        item = next(a for a in self.value['outputArtifacts'] if a['role'] == 'job_control')
        control = json.loads((self.root / item['path']).read_bytes())
        control['generation'] += 1
        raw = contracts.encoded(control)
        (self.root / item['path']).write_bytes(raw)
        item.update(bytes=len(raw), sha256=contracts.digest(raw))
        self.path.write_bytes(contracts.encoded(self.value))
        proc = cli(self.root, 'start', self.path)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['pointer'], '/control/generation')

    def test_multiple_case_rows_rejected(self):
        item = next(a for a in self.value['inputArtifacts'] if a['role'] == 'case_table')
        raw = (self.root / item['path']).read_bytes()
        rows = json.loads(raw)
        bad = contracts.encoded(rows + rows)
        (self.root / item['path']).write_bytes(bad)
        item.update(bytes=len(bad), sha256=contracts.digest(bad))
        self.path.write_bytes(contracts.encoded(self.value))
        proc = cli(self.root, 'preflight', self.path)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['pointer'], '/caseTable')

    def test_schema1_readonly_and_stale_log(self):
        legacy = {'schemaVersion': 1, 'taskId': 'old', 'generatedAt': '2026-01-01', 'status': 'completed', 'scientificState': 'unvalidated',
                  'case': {}, 'environment': {}, 'steps': {'solve': {'workLog': 'C:/stale/log.simpleFoam'}}, 'qualityGate': {'mesh': 'mesh-ok'}}
        raw = contracts.encoded(legacy); self.path.write_bytes(raw)
        proc = cli(self.root, 'status', self.path)
        data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(data['rawSha256'], contracts.digest(raw))
        self.assertEqual(len(data['staleWorkLogs']), 1)
        self.assertTrue(all(g['state'] == 'unknown' for g in data['quality'].values()))
        self.assertEqual(cli(self.root, 'start', self.path).returncode, 2)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_corrupt_json_returns_structured_nonzero_on_real_cli(self):
        for raw in (b'{', b'{"schema":"cfd-job-2","schema":"cfd-job-2"}', b'\xef\xbb\xbf{}', b'{"schema":"cfd-job-2","x":1e400}'):
            self.path.write_bytes(raw)
            proc=cli(self.root,'preflight',self.path)
            self.assertEqual(proc.returncode,2)
            self.assertIn(json.loads(proc.stdout)['code'],('InvalidJson','DuplicateKey','NonFinite'))
            self.assertNotIn(b'Traceback',proc.stderr)

    def test_zero_input_cannot_borrow_empty_log_exception(self):
        item=self.value['inputArtifacts'][0]
        (self.root/item['path']).write_bytes(b'')
        item.update(bytes=0,sha256=contracts.digest(b''),role='stdout')
        with self.assertRaises(contracts.ContractError) as caught:
            contracts.parse_document(contracts.encoded(self.value),self.root)
        self.assertEqual(caught.exception.code,'HashMismatch')

    def test_future_schema_rejected(self):
        self.value['schema'] = 'cfd-job-999'
        self.path.write_bytes(contracts.encoded(self.value))
        proc = cli(self.root, 'status', self.path)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['code'], 'UnknownSchema')


class ResultContractTests(unittest.TestCase):
    def test_existing_fixed_and_scan_examples_parse_without_admission(self):
        root = Path(__file__).resolve().parents[3] / 'docs/design/cfd-contract-examples'
        for name in ('valid-fixed-node.json', 'valid-scan-cell.json'):
            parsed = contracts.parse_document((root / name).read_bytes(), root)
            self.assertFalse(parsed['mapEligible'])
            self.assertEqual(parsed['scientificState'], 'unvalidated')

    def test_wrong_unit_fails_at_domain_boundary(self):
        root = Path(__file__).resolve().parents[3] / 'docs/design/cfd-contract-examples'
        value = json.loads((root / 'valid-fixed-node.json').read_bytes())
        value['domain']['axes']['beta']['unit'] = 'deg'
        with self.assertRaises(contracts.ContractError) as caught:
            contracts.parse_document(contracts.encoded(value), root)
        self.assertEqual(caught.exception.code, 'BadUnit')

    def test_fixture_cannot_self_approve(self):
        root = Path(__file__).resolve().parents[3] / 'docs/design/cfd-contract-examples'
        value = json.loads((root / 'valid-fixed-node.json').read_bytes()); value['mapEligible'] = True
        with self.assertRaises(contracts.ContractError) as caught:
            contracts.parse_document(contracts.encoded(value), root)
        self.assertEqual(caught.exception.code, 'QualityProfileUnapproved')


if __name__ == '__main__':
    unittest.main()