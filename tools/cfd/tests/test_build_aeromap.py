"""Fixture map builder tests: complete lattices, bindings and explicit rejection."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

from tools.cfd.tests.test_quality import Fixture as QualityFixture, base_profile, dump, sha

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = json.loads((ROOT / 'docs/design/cfd-contract-examples/valid-fixed-node.json').read_text('utf-8'))
BASE_CONDITION = EXAMPLE['nodes'][0]['evidence']['condition']
AXES = ('U', 'beta', 'h', 'theta', 'phi', 'alpha')
GATES = ('raw_available', 'traceable', 'mesh_valid', 'iteration_established', 'grid_qualified',
         'cell_covered', 'consumer_compatible', 'scientific_validated', 'redistribution_allowed')
HEIGHT = {'groundPointWorld_m': [0., 0., 0.], 'groundNormalWorld': [0., 0., 1.],
          'pointBodyFromO_m': [0., 0., 0.], 'pointMeaning': 'Q projected to the fixed ground plane'}


def condition(**overrides) -> dict:
    value = {axis: float(BASE_CONDITION[axis]) for axis in AXES}
    value.update(overrides)
    return value


def fixed_domain() -> dict:
    return {axis: [float(BASE_CONDITION[axis])] for axis in AXES}


def materialize(record: dict, root: Path) -> None:
    for artifact in record['artifacts']:
        if artifact.get('inlineUtf8') is None:
            continue
        raw = artifact['inlineUtf8'].encode('utf-8')
        target = root / 'artifacts' / (artifact['id'] + '.json')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        artifact['path'] = 'artifacts/' + artifact['id'] + '.json'
        artifact['inlineUtf8'] = None


class MapFixture:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True)
        self.samples = []
        self.domain = fixed_domain()
        self.height = HEIGHT

    def add_sample(self, name: str, values: dict, *, quality_gates: dict | None = None,
                   quality_status: str = 'fixture_only', approved: bool = False) -> QualityFixture:
        fixture = QualityFixture(self.root / name)
        record = fixture.record
        record['condition'] = dict(values)
        if approved:
            record['synthetic'] = False
            record['sourceType'] = 'CFD'
            record['provenance'] = 'estimated'
            record['source']['provenance'] = 'estimated'
            record['qualityProfile'] = {'profileId': 'approved-fixture-1', 'status': 'approved',
                                        'approvalRef': 'approval_ref', 'reason': 'fixture approval evidence'}
            for name_gate in GATES:
                record['quality'][name_gate] = {'state': 'pass', 'evidenceRefs': ['raw'], 'reason': 'fixture'}
            record['run']['execution'] = 'complete'
            record['run']['recording'] = 'sealed'
            payload = json.dumps({'approval': 'fixture approval'}, sort_keys=True).encode('utf-8')
            record['artifacts'].append({'id': 'approval_ref', 'path': None, 'inlineUtf8': payload.decode(),
                                        'role': 'quality_profile_approval', 'bytes': len(payload),
                                        'sha256': sha(payload)})
            materialize(record, fixture.root)
        fixture.result_path.write_bytes(dump(record))
        profile = base_profile('approved' if approved else quality_status)
        if approved:
            profile['approvalRef'] = 'approval_ref'
        if not approved and quality_status == 'PROPOSED_UNFROZEN':
            profile['status'] = 'PROPOSED_UNFROZEN'
            profile['approvalRef'] = None
        profile_path = fixture.root / 'quality-profile.json'
        profile_path.write_bytes(dump(profile))
        states = {name: 'pass' for name in GATES}
        if quality_gates:
            states.update(quality_gates)
        quality = {'schema': 'cfd-quality-1',
                   'result': {'path': str(fixture.result_path),
                              'sha256': sha(fixture.result_path.read_bytes())},
                   'profile': {'path': str(profile_path), 'sha256': sha(profile_path.read_bytes()),
                               'profileId': profile['profileId'], 'status': profile['status'],
                               'approvalRef': profile.get('approvalRef')},
                   'gates': {name: {'state': states[name], 'evidenceRefs': [] if states[name] != 'pass' else ['node_0'],
                                    'reason': 'fixture'} for name in GATES},
                   'admission': {'engineering': 'fixture_only_not_eligible', 'mapEligible': False,
                                 'scientificValidated': False},
                   'scientificState': 'unvalidated'}
        quality_path = fixture.root / 'quality.json'
        quality_path.write_bytes(dump(quality))
        self.samples.append((str(fixture.result_path), str(quality_path), sha(fixture.result_path.read_bytes())))
        return fixture

    def write_results(self) -> None:
        self.output = self.root / 'map.json'

    def run(self, *, height: dict | None = None):
        self.write_results()
        argv = [sys.executable, '-B', '-m', 'tools.cfd.build_aeromap', '--output', str(self.output),
                '--height', json.dumps(height if height is not None else self.height)]
        for axis in AXES:
            argv += ['--axis', axis] + [repr(value) for value in self.domain[axis]]
        for result, quality, digest in self.samples:
            argv += ['--sample', result, quality, digest]
        return subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=60)


class BuildAeromapTests(unittest.TestCase):
    def setUp(self) -> None:
        base = Path(os.environ.get('CFD_TEST_EVIDENCE', str(ROOT / '.omo' / 'evidence' / 'aeromap-tests')))
        self.root = base / (self._testMethodName + '-' + uuid.uuid4().hex)
        self.root.mkdir(parents=True)

    def fixture(self) -> MapFixture:
        return MapFixture(self.root / 'map')

    def rejected(self, fixture: MapFixture, code: str):
        response = fixture.run()
        self.assertNotEqual(response.returncode, 0)
        diagnostic = json.loads(response.stderr)
        self.assertEqual(diagnostic['code'], code)
        self.assertFalse(fixture.output.exists())
        self.assertFalse((fixture.root / 'map.artifacts').exists())
        return diagnostic

    def map_document(self, fixture: MapFixture) -> dict:
        response = fixture.run()
        self.assertEqual(response.returncode, 0, response.stderr)
        return json.loads(fixture.output.read_bytes())

    def test_single_point_fixture_map_has_no_admission(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        document = self.map_document(fixture)
        self.assertEqual(document['schema'], 'aeromap-component-cell-2')
        self.assertTrue(document['synthetic'])
        self.assertFalse(document['mapEligible'])
        self.assertEqual(document['scientificState'], 'unvalidated')
        self.assertEqual(document['qualityProfile']['status'], 'fixture_only')
        self.assertEqual(len(document['nodes']), 1)
        self.assertEqual(document['nodes'][0]['condition'], condition())
        evidence = document['nodes'][0]['evidence']
        self.assertEqual(document['nodes'][0]['coefficients'], evidence['canonical']['coefficients'])
        node_artifact = next(item for item in document['artifacts'] if item['id'] == 'node_0')
        payload = json.loads(node_artifact['inlineUtf8'])
        for key in ('resultSha256', 'qualitySha256', 'profileSha256', 'resultPath', 'qualityPath', 'profilePath'):
            self.assertIn(key, payload)
        self.assertEqual(payload['resultSha256'], fixture.samples[0][2])
        self.assertEqual(payload['qualityPath'], fixture.samples[0][1])
        profile_path = json.loads(Path(fixture.samples[0][1]).read_bytes())['profile']['path']
        self.assertEqual(payload['profilePath'], profile_path)

    def test_complete_two_level_scan_builds_one_cell(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo', condition(beta=-.1))
        fixture.add_sample('beta_hi', condition(beta=.1))
        fixture.domain = {**fixed_domain(), 'beta': [-.1, .1]}
        document = self.map_document(fixture)
        self.assertEqual(len(document['nodes']), 2)
        self.assertEqual(document['domain']['axes']['beta']['mode'], 'active')
        self.assertEqual(document['domain']['axes']['beta']['values'], [-.1, .1])
        self.assertEqual(len(document['cells']), 1)
        self.assertEqual(document['cells'][0]['bounds']['beta'], [-.1, .1])
        self.assertEqual(document['cells'][0]['nodeIds'], ['node_0', 'node_1'])
        self.assertFalse(document['mapEligible'])

    def test_preexisting_artifact_directory_is_not_deleted(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        fixture.write_results()
        artifacts = fixture.root / 'map.artifacts'
        artifacts.mkdir()
        sentinel = artifacts / 'sentinel.txt'
        sentinel.write_text('keep', encoding='utf-8')
        response = fixture.run()
        self.assertEqual(response.returncode, 2)
        self.assertEqual(json.loads(response.stderr)['code'], 'OutputExists')
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'keep')
        self.assertTrue(artifacts.is_dir())

    def test_preexisting_map_and_artifacts_are_preserved(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        fixture.write_results()
        fixture.output.write_text('old map', encoding='utf-8')
        artifacts = fixture.root / 'map.artifacts'
        artifacts.mkdir()
        (artifacts / 'sentinel.txt').write_text('keep', encoding='utf-8')
        response = fixture.run()
        self.assertEqual(response.returncode, 2)
        self.assertEqual(fixture.output.read_text(encoding='utf-8'), 'old map')
        self.assertEqual((artifacts / 'sentinel.txt').read_text(encoding='utf-8'), 'keep')

    def test_approval_reference_path_traversal_is_rejected_before_writes(self) -> None:
        fixture = self.fixture()
        approved = fixture.add_sample('approved', condition(), approved=True)
        profile_path = approved.root / 'quality-profile.json'
        profile = json.loads(profile_path.read_bytes())
        profile['approvalRef'] = '../../escaped'
        profile_path.write_bytes(dump(profile))
        quality_path = Path(fixture.samples[0][1])
        quality = json.loads(quality_path.read_bytes())
        quality['profile']['sha256'] = sha(profile_path.read_bytes())
        quality['profile']['approvalRef'] = '../../escaped'
        quality_path.write_bytes(dump(quality))
        response = fixture.run()
        self.assertNotEqual(response.returncode, 0)
        self.assertFalse((fixture.root / 'escaped.json').exists())
        self.assertFalse((fixture.output.parent / 'escaped.json').exists())
        self.assertFalse((fixture.root / 'map.artifacts').exists())

    def test_profile_approval_reference_must_match_declaration(self) -> None:
        fixture = self.fixture()
        approved = fixture.add_sample('approved', condition(), approved=True)
        profile_path = approved.root / 'quality-profile.json'
        profile = json.loads(profile_path.read_bytes())
        profile['approvalRef'] = 'declared_but_absent'
        profile_path.write_bytes(dump(profile))
        quality_path = Path(fixture.samples[0][1])
        quality = json.loads(quality_path.read_bytes())
        quality['profile']['sha256'] = sha(profile_path.read_bytes())
        quality_path.write_bytes(dump(quality))
        self.rejected(fixture, 'IdentityMismatch')

    def test_approved_sample_produces_eligible_map_with_file_artifacts(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('approved', condition(), approved=True)
        document = self.map_document(fixture)
        self.assertFalse(document['synthetic'])
        self.assertEqual(document['qualityProfile']['status'], 'approved')
        self.assertTrue(document['mapEligible'])
        self.assertEqual(document['rights']['localUse'], 'allowed')
        for artifact in document['artifacts']:
            self.assertIsNone(artifact['inlineUtf8'])
            self.assertTrue((fixture.output.parent / artifact['path']).is_file())
        for artifact in document['nodes'][0]['evidence']['artifacts']:
            self.assertIsNone(artifact['inlineUtf8'])
            self.assertTrue((fixture.output.parent / artifact['path']).is_file())
        self.assertEqual(document['scientificState'], 'unvalidated')

    def test_missing_lattice_coordinate_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo', condition(beta=-.1))
        fixture.domain = {**fixed_domain(), 'beta': [-.1, .1]}
        diagnostic = self.rejected(fixture, 'OutsideCell')
        self.assertIn('Incomplete', diagnostic['reason'])

    def test_duplicate_coordinate_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo_a', condition(beta=-.1))
        fixture.add_sample('beta_lo_b', condition(beta=-.1))
        fixture.domain = {**fixed_domain(), 'beta': [-.1, .1]}
        self.rejected(fixture, 'IdentityMismatch')

    def test_sample_outside_declared_domain_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo', condition(beta=-.1))
        fixture.add_sample('beta_out', condition(beta=.3))
        fixture.domain = {**fixed_domain(), 'beta': [-.1, .1]}
        self.rejected(fixture, 'OutsideCell')

    def test_declared_source_hash_mismatch_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        fixture.samples[0] = (fixture.samples[0][0], fixture.samples[0][1], '0' * 64)
        self.rejected(fixture, 'HashMismatch')

    def test_unadmitted_quality_gate_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition(), quality_gates={'cell_covered': 'fail'})
        self.rejected(fixture, 'QualityGateFailed')

    def test_proposed_profile_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition(), quality_status='PROPOSED_UNFROZEN')
        self.rejected(fixture, 'QualityProfileUnapproved')

    def test_quality_report_not_bound_to_result_is_rejected(self) -> None:
        fixture = self.fixture()
        sample = fixture.add_sample('one', condition())
        quality_path = Path(fixture.samples[0][1])
        quality = json.loads(quality_path.read_bytes())
        quality['result']['sha256'] = 'f' * 64
        quality_path.write_bytes(dump(quality))
        self.rejected(fixture, 'IdentityMismatch')

    def test_profile_hash_mismatch_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        quality_path = Path(fixture.samples[0][1])
        quality = json.loads(quality_path.read_bytes())
        quality['profile']['sha256'] = 'e' * 64
        quality_path.write_bytes(dump(quality))
        self.rejected(fixture, 'HashMismatch')

    def test_inconsistent_sample_identity_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo', condition(beta=-.1))
        fixture.add_sample('beta_hi', condition(beta=.1))
        fixture.domain = {**fixed_domain(), 'beta': [-.1, .1]}
        second = QualityFixture(self.root / 'beta_hi_modified')
        second.record['fluid']['rho_kg_m3'] = second.record['fluid']['rho_kg_m3'] + 1.
        second.result_path.write_bytes(dump(second.record))
        fixture.samples[1] = (str(second.result_path), fixture.samples[1][1], sha(second.result_path.read_bytes()))
        response = fixture.run()
        self.assertNotEqual(response.returncode, 0)
        self.assertIn(json.loads(response.stderr)['code'],
                      ('IdentityMismatch', 'BadUnit', 'ProvenanceMismatch', 'HashMismatch', 'MissingField'))

    def test_existing_output_is_never_overwritten_and_artifacts_cleaned(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        fixture.write_results()
        fixture.output.write_text('existing', encoding='utf-8')
        response = fixture.run()
        self.assertEqual(response.returncode, 2)
        self.assertEqual(json.loads(response.stderr)['code'], 'OutputExists')
        self.assertEqual(fixture.output.read_text(encoding='utf-8'), 'existing')
        self.assertFalse((fixture.root / 'map.artifacts').exists())

    def test_height_block_is_required_and_copied(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        fixture.height = dict(HEIGHT)
        document = self.map_document(fixture)
        self.assertEqual(document['domain']['height'], HEIGHT)
        fixture2 = MapFixture(self.root / 'map2')
        fixture2.add_sample('one', condition())
        fixture2.height = {'groundPointWorld_m': [0., 0., 0.]}
        response = fixture2.run()
        self.assertEqual(response.returncode, 2)
        self.assertEqual(json.loads(response.stderr)['code'], 'InvalidType')

    def test_relative_sample_path_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        relative = os.path.relpath(Path(fixture.samples[0][0]), ROOT)
        fixture.samples[0] = (relative, fixture.samples[0][1], fixture.samples[0][2])
        self.rejected(fixture, 'UnsafePath')


if __name__ == '__main__':
    unittest.main()
