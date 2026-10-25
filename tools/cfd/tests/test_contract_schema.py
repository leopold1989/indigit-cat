"""Standalone declaration parsing QA; accepted assumed fixtures are not science."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from tools.cfd import contracts


EXAMPLES = Path(__file__).resolve().parents[3] / 'docs/design/cfd-contract-examples'
CORPUS = json.loads((EXAMPLES / 'invalid-metadata-cases.json').read_bytes())


def example(name: str = 'valid-fixed-node.json') -> contracts.Record:
    return json.loads((EXAMPLES / name).read_bytes())


def temporary_root() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(dir=os.environ.get('CFD_TEST_EVIDENCE'))


def materialize(value: contracts.Record, root: Path) -> None:
    """Keep accepted artifact bytes/hash declarations; only change transport."""
    for i, record in enumerate([value, *(n['evidence'] for n in value['nodes'])]):
        for artifact in record['artifacts']:
            relative = f'{i}-{artifact["id"]}.dat'
            (root / relative).write_bytes(artifact['inlineUtf8'].encode('utf-8'))
            artifact.update(path=relative, inlineUtf8=None)


def mutate(value: contracts.Record, case: contracts.Record) -> None:
    parts = [p.replace('~1', '/').replace('~0', '~') for p in case['pointer'].split('/')[1:]]
    parent = value
    for part in parts[:-1]:
        parent = parent[int(part)] if isinstance(parent, list) else parent[part]
    key = int(parts[-1]) if isinstance(parent, list) else parts[-1]
    if case['operation'] == 'remove':
        del parent[key]
    else:
        parent[key] = copy.deepcopy(case['value'])


class AcceptedCorpusTests(unittest.TestCase):
    def check_case(self, case: contracts.Record, *, provenance: bool) -> None:
        with temporary_root() as directory:
            root = EXAMPLES
            if provenance:
                value = example()
                root = Path(directory)
                materialize(value, root)
                for record in [value, *(n['evidence'] for n in value['nodes'])]:
                    record.update(sourceType=case['sourceType'], provenance=case['declaredProvenance'], synthetic=False)
                    if 'source' in record:
                        record['source']['provenance'] = case['originalProvenance']
                raw = contracts.encoded(value)
            elif 'rawUtf8' in case:
                raw = case['rawUtf8'].encode('utf-8')
            else:
                value = example(case['base'])
                mutate(value, case)
                raw = contracts.encoded(value)
            if case['expectedCode'] == 'accepted':
                parsed = contracts.parse_document(raw, root)
                self.assertEqual(parsed['provenance'], case['declaredProvenance'])
                self.assertEqual(parsed['nodes'][0]['evidence']['source']['provenance'], case['originalProvenance'])
                self.assertFalse(parsed['mapEligible'])
            else:
                with self.assertRaises(contracts.ContractError) as caught:
                    contracts.parse_document(raw, root)
                self.assertEqual(caught.exception.code, case['expectedCode'])


def corpus_test(case: contracts.Record, provenance: bool):
    def test(self: AcceptedCorpusTests) -> None:
        self.check_case(case, provenance=provenance)
    test.__doc__ = case['id']
    return test


for _case in CORPUS['cases']:
    setattr(AcceptedCorpusTests, 'test_' + _case['id'].replace('-', '_'), corpus_test(_case, False))
for _case in CORPUS['provenanceCases']:
    setattr(AcceptedCorpusTests, 'test_' + _case['id'].replace('-', '_'), corpus_test(_case, True))


def job_record(root: Path) -> contracts.Record:
    raw = b'original assumed input\n'
    (root / 'case.dat').write_bytes(raw)
    return {
        'schema': 'cfd-job-2', 'jobId': '00000000-0000-4000-8000-000000000001',
        'runId': '00000000-0000-4000-8000-000000000002', 'parentRunId': None,
        'generation': 0, 'studyId': 'contract-only',
        'inputArtifacts': [{'id': 'case', 'path': 'case.dat', 'inlineUtf8': None,
                            'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'role': 'case_input'}],
        'outputArtifacts': [],
        'budget': {'policyId': 'cfd-offline-budget-1', 'wall_s': 7200, 'solverWall_s': 1800,
                   'solverCalls': 1, 'modelCalls': 0, 'cpuWorkers': 1, 'memory_bytes': 1073741824,
                   'output_bytes': 2097152, 'log_bytes': 67108864, 'cancelGrace_s': 5,
                   'cumulativeWall_s': 0, 'cumulativeSolverCalls': 0},
        'stages': [{'name': 'preflight', 'state': 'not_run', 'argv': ['preflight'], 'cwd': 'case',
                    'exitCode': None, 'stdoutRef': None, 'stderrRef': None, 'inputRefs': ['case'], 'outputRefs': []}],
        'execution': 'created', 'recording': 'unsealed', 'qualityRef': None,
    }


class BudgetTests(unittest.TestCase):
    def test_requested_cap_does_not_prefill_history(self):
        with temporary_root() as directory:
            root = Path(directory)
            for cap, actual in ((1, 0), (0, 0), (1, 4), (0, 4)):
                with self.subTest(cap=cap, actual=actual):
                    value = job_record(root)
                    value['budget'].update(solverCalls=cap, cumulativeSolverCalls=actual)
                    parsed = contracts.parse_document(contracts.encoded(value), root)
                    self.assertEqual((parsed['budget']['solverCalls'], parsed['budget']['cumulativeSolverCalls']), (cap, actual))

    def test_invalid_budget_ranges_still_fail(self):
        with temporary_root() as directory:
            root = Path(directory)
            for key, invalid in (('solverCalls', 2), ('solverCalls', -1), ('solverCalls', True),
                                 ('cumulativeSolverCalls', -1), ('cumulativeSolverCalls', True),
                                 ('modelCalls', 1), ('wall_s', 7201), ('solverWall_s', 1801)):
                with self.subTest(key=key, invalid=invalid):
                    value = job_record(root)
                    value['budget'][key] = invalid
                    with self.assertRaises(contracts.ContractError) as caught:
                        contracts.parse_document(contracts.encoded(value), root)
                    self.assertEqual(caught.exception.code, 'InvalidType')


class DeclarationTests(unittest.TestCase):
    def test_fixed_and_scan_values_retained(self):
        for name, speeds in (('valid-fixed-node.json', [20]), ('valid-scan-cell.json', [10, 20])):
            with self.subTest(name=name):
                parsed = contracts.parse_document((EXAMPLES / name).read_bytes(), EXAMPLES)
                self.assertEqual([n['condition']['U'] for n in parsed['nodes']], speeds)
                self.assertEqual(parsed['nodes'][0]['coefficients'], [-0.5, -0.1, -0.2, 0.02, 0.03, -0.04])
                self.assertFalse(parsed['mapEligible'])
                self.assertEqual(parsed['scientificState'], 'unvalidated')

    def test_distinct_approval_artifacts_retained(self) -> None:
        with temporary_root() as directory:
            root = Path(directory)
            value = example()
            materialize(value, root)
            for index, record in enumerate([value, *(n['evidence'] for n in value['nodes'])]):
                record.update(sourceType='CFD', provenance='estimated', synthetic=False)
                if 'source' in record:
                    record['source']['provenance'] = 'estimated'
                    record['run'].update(execution='complete', recording='sealed')
                for gate in record['quality'].values():
                    gate.update(state='pass', evidenceRefs=['license'])
                raw = f'approval evidence {index}\n'.encode('utf-8')
                relative = f'approval-{index}.dat'
                (root / relative).write_bytes(raw)
                record['artifacts'].append({
                    'id': 'approval', 'path': relative, 'inlineUtf8': None,
                    'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                    'role': 'quality profile approval',
                })
                record['qualityProfile'].update(status='approved', approvalRef='approval')
            value['mapEligible'] = True
            parsed = contracts.parse_document(contracts.encoded(value), root)
            self.assertTrue(parsed['mapEligible'])
            self.assertEqual(parsed['qualityProfile']['approvalRef'], 'approval')
            self.assertEqual(parsed['nodes'][0]['evidence']['qualityProfile']['approvalRef'], 'approval')
            self.assertEqual(parsed['scientificState'], 'unvalidated')

    def test_approval_cannot_borrow_license_artifact(self):
        for target in ('map', 'node'):
            with self.subTest(target=target), temporary_root() as directory:
                root = Path(directory)
                value = example()
                materialize(value, root)
                for record in [value, *(n['evidence'] for n in value['nodes'])]:
                    record.update(sourceType='CFD', provenance='estimated', synthetic=False)
                    if 'source' in record:
                        record['source']['provenance'] = 'estimated'
                        record['run'].update(execution='complete', recording='sealed')
                    for gate in record['quality'].values():
                        gate.update(state='pass', evidenceRefs=['license'])
                # Reproduce the reviewed false map-eligibility declaration.
                value['mapEligible'] = target == 'map'
                record = value if target == 'map' else value['nodes'][0]['evidence']
                record['qualityProfile'].update(status='approved', approvalRef='license')
                with self.assertRaises(contracts.ContractError) as caught:
                    contracts.parse_document(contracts.encoded(value), root)
                self.assertEqual(caught.exception.code, 'QualityProfileUnapproved')

    def test_lattice_cell_membership_and_identity(self):
        for fault, code in (('corner-order', 'OutsideCell'), ('cell-bounds', 'OutsideCell'),
                            ('duplicate-coordinate', 'IdentityMismatch'), ('duplicate-cell', 'IdentityMismatch'),
                            ('different-reference', 'IdentityMismatch')):
            with self.subTest(fault=fault):
                value = example('valid-scan-cell.json')
                if fault == 'corner-order':
                    value['cells'][0]['nodeIds'].reverse()
                elif fault == 'cell-bounds':
                    value['cells'][0]['bounds']['U'][1] = 19
                elif fault == 'duplicate-coordinate':
                    value['nodes'][1]['condition'] = copy.deepcopy(value['nodes'][0]['condition'])
                    value['nodes'][1]['evidence']['condition'] = copy.deepcopy(value['nodes'][0]['condition'])
                elif fault == 'duplicate-cell':
                    value['cells'].append(copy.deepcopy(value['cells'][0]))
                else:
                    value['nodes'][1]['evidence']['reference']['referenceArea_m2'] = 3
                with self.assertRaises(contracts.ContractError) as caught:
                    contracts.parse_document(contracts.encoded(value), EXAMPLES)
                self.assertEqual(caught.exception.code, code)


def two_axis_grid() -> contracts.Record:
    value = example('valid-scan-cell.json')
    value['domain']['axes']['beta'].update(mode='active', values=[0, 5])
    nodes = []
    for speed, base in zip((10, 20), value['nodes']):
        for beta in (0, 5):
            node = copy.deepcopy(base)
            node['id'] = f'grid-U{speed}-B{beta}'
            node['condition']['beta'] = beta
            node['evidence']['id'] = node['id']
            node['evidence']['condition'] = copy.deepcopy(node['condition'])
            nodes.append(node)
    value['nodes'] = nodes
    value['cells'][0].update(id='grid-cell', nodeIds=[
        'grid-U10-B0', 'grid-U10-B5', 'grid-U20-B0', 'grid-U20-B5',
    ])
    value['cells'][0]['bounds']['beta'] = [0, 5]
    return value


class TwoAxisLatticeTests(unittest.TestCase):
    def test_complete_four_node_grid_retains_canonical_order(self) -> None:
        parsed = contracts.parse_document(contracts.encoded(two_axis_grid()), EXAMPLES)
        self.assertEqual([(n['condition']['U'], n['condition']['beta']) for n in parsed['nodes']],
                         [(10, 0), (10, 5), (20, 0), (20, 5)])
        self.assertEqual(len(parsed['cells']), 1)
        self.assertEqual(parsed['cells'][0]['nodeIds'],
                         ['grid-U10-B0', 'grid-U10-B5', 'grid-U20-B0', 'grid-U20-B5'])

    def test_reordered_four_node_corners_rejected(self) -> None:
        value = two_axis_grid()
        value['cells'][0]['nodeIds'] = ['grid-U10-B0', 'grid-U20-B0', 'grid-U10-B5', 'grid-U20-B5']
        with self.assertRaises(contracts.ContractError) as caught:
            contracts.parse_document(contracts.encoded(value), EXAMPLES)
        self.assertEqual((caught.exception.code, caught.exception.pointer), ('OutsideCell', '/cells/0/nodeIds'))

    def test_missing_four_node_corner_rejected(self) -> None:
        value = two_axis_grid()
        value['nodes'].pop()
        with self.assertRaises(contracts.ContractError) as caught:
            contracts.parse_document(contracts.encoded(value), EXAMPLES)
        self.assertEqual((caught.exception.code, caught.exception.pointer), ('OutsideCell', '/nodes'))


class ArtifactReaderTests(unittest.TestCase):
    def test_exact_one_mib_retains_structured_bytes(self) -> None:
        with temporary_root() as directory:
            root = Path(directory)
            raw = b'x' * 1048576
            (root / 'exact.bin').write_bytes(raw)
            captured = contracts.read_artifact(root, 'exact.bin')
            self.assertEqual(captured.bytes, 1048576)
            self.assertEqual(captured.sha256, hashlib.sha256(raw).hexdigest())
            self.assertEqual(captured.structured, raw)
            self.assertEqual(contracts.read_bytes(root, 'exact.bin'), raw)

    def test_one_byte_over_one_mib_is_opaque(self) -> None:
        with temporary_root() as directory:
            root = Path(directory)
            raw = b'x' * 1048577
            (root / 'above.bin').write_bytes(raw)
            captured = contracts.read_artifact(root, 'above.bin')
            self.assertEqual(captured.bytes, 1048577)
            self.assertEqual(captured.sha256, hashlib.sha256(raw).hexdigest())
            self.assertIsNone(captured.structured)
            with self.assertRaises(contracts.ContractError) as caught:
                contracts.read_bytes(root, 'above.bin')
            self.assertEqual(caught.exception.code, 'InvalidType')

    def test_large_opaque_bytes_and_hash_without_structured_payload(self):
        with temporary_root() as directory:
            root = Path(directory)
            raw = bytes(range(256)) * 4097
            (root / 'opaque.bin').write_bytes(raw)
            captured = contracts.read_artifact(root, 'opaque.bin')
            self.assertEqual(captured.bytes, 1048832)
            self.assertEqual(captured.sha256, hashlib.sha256(raw).hexdigest())
            self.assertIsNone(captured.structured)
            with self.assertRaises(contracts.ContractError):
                contracts.read_bytes(root, 'opaque.bin')

    def test_large_opaque_tamper_rejected_by_document_reader(self):
        for size in (1048576, 1048577):
            with self.subTest(size=size), temporary_root() as directory:
                root = Path(directory)
                value = job_record(root)
                raw = b'x' * size
                (root / 'case.dat').write_bytes(raw)
                value['inputArtifacts'][0].update(bytes=size, sha256=hashlib.sha256(raw).hexdigest())
                parsed = contracts.parse_document(contracts.encoded(value), root)
                self.assertEqual(parsed['inputArtifacts'][0]['bytes'], size)
                with (root / 'case.dat').open('r+b') as stream:
                    stream.seek(size - 1)
                    stream.write(b'y')
                self.assertEqual((root / 'case.dat').stat().st_size, size)
                with self.assertRaises(contracts.ContractError) as caught:
                    contracts.parse_document(contracts.encoded(value), root)
                self.assertEqual(caught.exception.code, 'HashMismatch')


if __name__ == '__main__':
    unittest.main()
