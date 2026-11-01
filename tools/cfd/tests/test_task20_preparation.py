"""Finite nonprivileged preparation and measured/requested separation."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job
from tools.cfd.task20_preparation import derive_request, prepare_bundle
from tools.cfd.task20_initialization import check_geometry, initialize
from tools.cfd.task20_protocol import Deadline
from tools.cfd.tests.test_job_contract import preserved_root


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root(self._testMethodName)
        dependency = self.root / 'dependency-input.json'
        raw = contracts.encoded([{'path': '/usr/bin/python3.12', 'resolved': '/usr/bin/python3.12',
                                  'bytes': 1, 'sha256': 'a' * 64}])
        dependency.write_bytes(raw)
        self.request = {'purpose': 'runtime-proof-only', 'jobId': str(uuid.uuid4()), 'runId': str(uuid.uuid4()),
            'generation': 0, 'nonce': str(uuid.uuid4()), 'maintainerRole': 'Task25 environment configuration maintainer',
            'sourceRoot': str(Path(__file__).resolve().parents[3]), 'windowsRoot': str(self.root / 'future-service'),
            'dependencyInput': {'path': str(dependency), 'sha256': contracts.digest(raw)},
            'workload': {'fileBytes': 65536, 'fileCount': 8, 'directoryCount': 4, 'entriesPerDirectory': 32,
                         'blockBytes': 4096, 'metadataBlocks': 1024, 'inodeBytes': 256, 'inodeReserve': 16}}

    def test_prepare_freezes_finite_requests_without_running_any_helper(self):
        request_path = self.root / 'request.json'
        request_path.write_bytes(contracts.encoded(self.request))
        with patch('subprocess.Popen', side_effect=AssertionError('preparation attempted process execution')):
            result = prepare_bundle(request_path, self.root / 'bundle')
        bounds = contracts.strict_json((self.root / 'bundle/resource-derivation.json').read_bytes())
        self.assertEqual((bounds['P_request'], bounds['N_request'], bounds['b_request'], bounds['f'], bounds['d']),
                         (4825088, 32, 4096, 65536, 16384))
        self.assertGreaterEqual(bounds['C_linux'], 827392)
        self.assertEqual(bounds['C_linux'], sum(row['maxBytes'] for row in bounds['externalInventory']))
        self.assertLessEqual(bounds['L'] + bounds['W'], 53687091200)
        self.assertTrue(all(v is None for v in bounds['postApply'].values()))
        self.assertFalse(result['runtimeReady'])
        self.assertEqual(result['solverLaunches'], 0)
        manifest = contracts.strict_json((self.root / 'bundle/source-dependency-manifest.json').read_bytes())
        for item in manifest['source'] + manifest['resources']:
            self.assertEqual(contracts.digest(Path(item['path']).read_bytes()), item['sha256'])

    def test_rounded_actual_inodes_are_checked_without_using_requested_n_as_fact(self):
        bounds = derive_request(self.request)
        measured = {'imageBytes': 4825088, 'inodes': 96, 'blockBytes': 4096}
        self.assertEqual(check_geometry(bounds, measured), 4825088 + 96 * 65536 + bounds['C_linux'])
        self.assertIsNone(bounds['postApply']['N_actual'])
        with self.assertRaises(contracts.ContractError):
            check_geometry(bounds, dict(measured, inodes=bounds['N_ceiling'] + 1))
        with self.assertRaises(contracts.ContractError):
            check_geometry(bounds, dict(measured, blockBytes=1024))

    def test_malformed_or_unbounded_workload_is_refused(self):
        for key, value in (('fileCount', True), ('fileBytes', 10 ** 100), ('directoryCount', 17), ('blockBytes', 1024)):
            with self.subTest(key=key):
                request = deepcopy(self.request)
                request['workload'][key] = value
                with self.assertRaises(contracts.ContractError):
                    derive_request(request)

    def test_changed_dependency_input_and_existing_bundle_are_never_accepted(self):
        request_path = self.root / 'request.json'
        request_path.write_bytes(contracts.encoded(self.request))
        prepare_bundle(request_path, self.root / 'bundle')
        before = (self.root / 'bundle/owned-apply-rollback.json').read_bytes()
        with self.assertRaises(FileExistsError):
            prepare_bundle(request_path, self.root / 'bundle')
        self.assertEqual((self.root / 'bundle/owned-apply-rollback.json').read_bytes(), before)
        Path(self.request['dependencyInput']['path']).write_bytes(b'[]')
        with self.assertRaises(contracts.ContractError):
            derive_request(self.request)

    def test_windows_cannot_turn_preparation_into_privileged_initialization(self):
        writer = job.LogicalWriter(self.root / 'spool', 100000, 1000, self.request['runId'], 0, self.request['nonce'])
        before = writer.usage()
        with patch('tools.cfd.task20_initialization.sys.platform', 'win32'):
            with self.assertRaises(contracts.ContractError):
                initialize(self.request, writer, Deadline(200, 0))
        self.assertEqual(writer.usage(), before)

    def test_historical_file_identity_and_empty_package_do_not_become_effective_facts(self):
        # Given: a captured empty Python package with historical file identity.
        dependency = Path(self.request['dependencyInput']['path'])
        raw = contracts.encoded([{'path': '/usr/lib/python3.12/urllib/__init__.py',
            'resolved': '/usr/lib/python3.12/urllib/__init__.py', 'bytes': 0, 'sha256': contracts.digest(b''),
            'device': 2096, 'inode': 11213, 'uid': 0, 'mode': '0o644'}])
        dependency.write_bytes(raw)
        self.request['dependencyInput']['sha256'] = contracts.digest(raw)
        request_path = self.root / 'request.json'
        request_path.write_bytes(contracts.encoded(self.request))
        # When: preparation packages the actual preserved input shape.
        prepare_bundle(request_path, self.root / 'bundle')
        manifest = contracts.strict_json((self.root / 'bundle/source-dependency-manifest.json').read_bytes())
        bounds = contracts.strict_json((self.root / 'bundle/resource-derivation.json').read_bytes())
        # Then: the empty resource is pinned while live identities remain missing.
        self.assertEqual(manifest['targetDependencies'][0]['bytes'], 0)
        self.assertEqual(manifest['targetDependencies'][0]['sha256'], contracts.digest(b''))
        self.assertFalse(manifest['currentTargetVerified'])
        self.assertIsNone(bounds['postApply']['uid'])
