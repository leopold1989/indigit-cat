"""Finite nonprivileged preparation and measured/requested separation."""
from copy import deepcopy
from itertools import combinations_with_replacement
import math
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_helper_protocol
from tools.cfd.task20_helper_protocol import (MANAGER_SPOOL_NAMES, spool_directory_bytes,
                                               spool_segment_count, spool_segment_name)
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
                         (4997120, 32, 4096, 65536, 45056))
        self.assertGreaterEqual(bounds['C_linux'], 827392)
        self.assertEqual(bounds['C_linux'], sum(row['maxBytes'] for row in bounds['externalInventory']))
        external = {Path(row['path']).name: row['maxBytes'] for row in bounds['externalInventory']
                    if row['kind'] == 'regular'}
        for name in ('manager-helper.events', 'manager-helper.stdout', 'manager-helper.stderr',
                     *task20_helper_protocol.INSPECTOR_SPOOL_NAMES):
            self.assertEqual(external[name], min(bounds['f'], bounds['managerLog_bytes']))
        for name in ('seal-origin.json', 'native-payload-exit.json'):
            self.assertEqual(external[name], bounds['managerLog_bytes'])
        self.assertLessEqual(bounds['L'] + bounds['W'], 53687091200)
        self.assertTrue(all(v is None for v in bounds['postApply'].values()))
        self.assertFalse(result['runtimeReady'])
        self.assertEqual(result['solverLaunches'], 0)
        manifest = contracts.strict_json((self.root / 'bundle/source-dependency-manifest.json').read_bytes())
        for item in manifest['source'] + manifest['resources']:
            self.assertEqual(contracts.digest(Path(item['path']).read_bytes()), item['sha256'])

    def test_rounded_actual_inodes_are_checked_without_using_requested_n_as_fact(self):
        bounds = derive_request(self.request)
        measured = {'imageBytes': 4997120, 'inodes': 96, 'blockBytes': 4096}
        self.assertEqual(check_geometry(bounds, measured), 4997120 + 96 * 65536 + bounds['C_linux'])
        self.assertIsNone(bounds['postApply']['N_actual'])
        with self.assertRaises(contracts.ContractError):
            check_geometry(bounds, dict(measured, inodes=bounds['N_ceiling'] + 1))
        with self.assertRaises(contracts.ContractError):
            check_geometry(bounds, dict(measured, blockBytes=1024))

    def test_external_inventory_contains_helper_and_seal_original_bounds(self):
        request = deepcopy(self.request)
        source, dependency = Path(request['sourceRoot']), Path(request['dependencyInput']['path'])
        request['sourceRoot'] = r'C:\fixture\source'
        request['windowsRoot'] = r'C:\fixture\owned'
        request['dependencyInput']['path'] = r'C:\fixture\dependency-input.json'
        paths = {request['sourceRoot']: source, request['dependencyInput']['path']: dependency}
        with patch('tools.cfd.task20_preparation.host_path', side_effect=lambda path: paths[path]):
            for requested in (1, 65536, 131072):
                with self.subTest(file_bytes=requested):
                    request['workload']['fileBytes'] = requested
                    bounds = derive_request(request)
                    external = {Path(row['path']).name: row['maxBytes']
                                for row in bounds['externalInventory'] if row['kind'] == 'regular'}
                    segments = spool_segment_count(bounds['f'], bounds['managerLog_bytes'])
                    inspector_names = ('inspector-helper.events', 'inspector-helper.stdout',
                                       'inspector-helper.stderr')
                    self.assertEqual(task20_helper_protocol.INSPECTOR_SPOOL_NAMES, inspector_names)
                    for name in (*MANAGER_SPOOL_NAMES, *inspector_names):
                        sizes = [external[spool_segment_name(name, index)] for index in range(segments)]
                        self.assertEqual(sum(sizes), bounds['managerLog_bytes'])
                        self.assertTrue(all(0 < size <= bounds['f'] for size in sizes))
                    streams = len(MANAGER_SPOOL_NAMES) + len(inspector_names)
                    shared = min(streams * segments, segments + streams - 1, bounds['managerLog_bytes'])
                    entries = max(len(MANAGER_SPOOL_NAMES) * segments, shared) + 16
                    directory_bytes = math.ceil(entries * 264 / bounds['b_request']) * bounds['b_request']
                    self.assertEqual(spool_directory_bytes(
                        bounds['f'], bounds['managerLog_bytes'], bounds['b_request']), directory_bytes)
                    self.assertGreaterEqual(bounds['d'], spool_directory_bytes(
                        bounds['f'], bounds['managerLog_bytes'], bounds['b_request']))
                    log_bytes = bounds['budget']['log_bytes']
                    event_floor = len(contracts.encoded({'event': 'owner'}))
                    operations = (2 * math.ceil(bounds['copyBytesOneGeneration'] / 32768) + 64 + 128
                                  + 2 * log_bytes + 2 * math.ceil(log_bytes / event_floor))
                    self.assertEqual(bounds['journalOperationsBound'], operations)
                    self.assertEqual(bounds['journalBytesBound'], operations * 2 * 4096)
                    for name in ('seal-origin.json', 'native-payload-exit.json'):
                        self.assertEqual(external[name], bounds['managerLog_bytes'])
                    self.assertEqual(bounds['C_linux'], sum(row['maxBytes'] for row in bounds['externalInventory']))
            request['workload']['fileBytes'] = 262144
            with self.assertRaises(contracts.ContractError) as caught:
                derive_request(request)
            self.assertEqual(caught.exception.code, 'RuntimeBlocked')

    def test_shared_spool_directory_bound_covers_all_small_grant_distributions(self):
        names = (*MANAGER_SPOOL_NAMES, *task20_helper_protocol.INSPECTOR_SPOOL_NAMES)
        for file_bytes in (1, 2, 3, 7):
            for grant in range(1, 11):
                maximum = max(sum(math.ceil(amount / file_bytes) for amount in amounts)
                              for amounts in combinations_with_replacement(range(grant + 1), len(names))
                              if sum(amounts) <= grant)
                required = (maximum + 16) * 264
                with self.subTest(file_bytes=file_bytes, grant=grant):
                    self.assertGreaterEqual(spool_directory_bytes(file_bytes, grant, 4096), required)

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
