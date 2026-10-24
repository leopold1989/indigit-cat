"""Fixture-only map builder tests: complete lattices and explicit rejection."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

from tools.cfd.tests.test_quality import Fixture as QualityFixture, dump, sha

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = json.loads((ROOT / 'docs/design/cfd-contract-examples/valid-fixed-node.json').read_text('utf-8'))
BASE_CONDITION = EXAMPLE['nodes'][0]['evidence']['condition']
AXES = ('U', 'beta', 'h', 'theta', 'phi', 'alpha')


def condition(**overrides) -> dict:
    value = {axis: float(BASE_CONDITION[axis]) for axis in AXES}
    value.update(overrides)
    return value


def fixed_domain() -> dict:
    return {axis: [float(BASE_CONDITION[axis])] for axis in AXES}


def quality_report(status: str = 'fixture_only', *, gates: dict | None = None) -> dict:
    states = {name: 'pass' for name in
              ('raw_available', 'traceable', 'mesh_valid', 'iteration_established', 'grid_qualified',
               'cell_covered', 'consumer_compatible', 'scientific_validated', 'redistribution_allowed')}
    if gates:
        states.update(gates)
    return {'schema': 'cfd-quality-1', 'result': {'path': 'result.json', 'sha256': '0' * 64},
            'profile': {'path': 'profile.json', 'sha256': '1' * 64, 'profileId': 'fixture-only-quality-1',
                        'status': status, 'approvalRef': None},
            'gates': {name: {'state': states[name], 'evidenceRefs': [] if states[name] != 'pass' else ['node_0'],
                             'reason': 'fixture'} for name in states},
            'admission': {'engineering': 'fixture_only_not_eligible', 'mapEligible': False,
                          'scientificValidated': False},
            'scientificState': 'unvalidated'}


class MapFixture:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True)
        self.samples = []
        self.domain = fixed_domain()

    def add_sample(self, name: str, values: dict, *, quality_gates: dict | None = None,
                   quality_status: str = 'fixture_only') -> None:
        fixture = QualityFixture(self.root / name)
        fixture.record['condition'] = dict(values)
        fixture.result_path.write_bytes(dump(fixture.record))
        quality = quality_report(quality_status, gates=quality_gates)
        quality_path = fixture.root / 'quality.json'
        quality_path.write_bytes(dump(quality))
        self.samples.append({'result': str(fixture.result_path), 'quality': str(quality_path),
                             'sha256': sha(fixture.result_path.read_bytes())})

    def write_layout(self, *, domain: dict | None = None) -> tuple[Path, Path]:
        if domain is not None:
            self.domain = {axis: list(domain[axis]) for axis in AXES}
        listing = {'schema': 'cfd-result-list-1', 'id': 'map-fixture-1', 'domain': self.domain,
                   'samples': self.samples}
        path = self.root / 'results.json'
        path.write_bytes(dump(listing))
        self.output = self.root / 'map.json'
        return path, self.output

    def run(self, *, results: Path | None = None, output: Path | None = None):
        if results is None or output is None:
            results, output = self.write_layout()
        argv = [sys.executable, '-B', '-m', 'tools.cfd.build_aeromap',
                '--results', str(results), '--output', str(output)]
        return subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=60)


class BuildAeromapTests(unittest.TestCase):
    def setUp(self) -> None:
        base = Path(os.environ.get('CFD_TEST_EVIDENCE', str(ROOT / '.omo' / 'evidence' / 'aeromap-tests')))
        self.root = base / (self._testMethodName + '-' + uuid.uuid4().hex)
        self.root.mkdir(parents=True)

    def fixture(self) -> MapFixture:
        return MapFixture(self.root / 'map')

    def rejected(self, fixture: MapFixture, code: str, *, results: Path | None = None) -> dict:
        response = fixture.run(results=results)
        self.assertNotEqual(response.returncode, 0)
        diagnostic = json.loads(response.stderr)
        self.assertEqual(diagnostic['code'], code)
        self.assertFalse(fixture.output.exists())
        return diagnostic

    def test_single_point_fixture_map_has_no_admission(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        response = fixture.run()
        self.assertEqual(response.returncode, 0, response.stderr)
        document = json.loads(fixture.output.read_bytes())
        self.assertEqual(document['schema'], 'aeromap-component-cell-2')
        self.assertTrue(document['synthetic'])
        self.assertFalse(document['mapEligible'])
        self.assertEqual(document['scientificState'], 'unvalidated')
        self.assertEqual(document['qualityProfile']['status'], 'fixture_only')
        self.assertEqual(len(document['nodes']), 1)
        self.assertEqual(document['nodes'][0]['condition'], condition())
        evidence = document['nodes'][0]['evidence']
        self.assertEqual(evidence['condition'], condition())
        self.assertEqual(document['nodes'][0]['coefficients'], evidence['canonical']['coefficients'])
        self.assertEqual(len(document['cells']), 1)
        self.assertEqual(document['cells'][0]['nodeIds'], ['node_0'])
        self.assertTrue(all(axis['mode'] == 'fixed' for axis in document['domain']['axes'].values()))

    def test_complete_two_level_scan_builds_one_cell(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo', condition(beta=-.1))
        fixture.add_sample('beta_hi', condition(beta=.1))
        results, output = fixture.write_layout(domain={**fixed_domain(), 'beta': [-.1, .1]})
        response = fixture.run(results=results, output=output)
        self.assertEqual(response.returncode, 0, response.stderr)
        document = json.loads(fixture.output.read_bytes())
        self.assertEqual(len(document['nodes']), 2)
        self.assertEqual(document['domain']['axes']['beta']['mode'], 'active')
        self.assertEqual(document['domain']['axes']['beta']['values'], [-.1, .1])
        self.assertEqual(len(document['cells']), 1)
        self.assertEqual(document['cells'][0]['bounds']['beta'], [-.1, .1])
        self.assertEqual(document['cells'][0]['nodeIds'], ['node_0', 'node_1'])
        for artifact in document['nodes'][0]['evidence']['artifacts']:
            if artifact['inlineUtf8'] is None:
                self.assertTrue((fixture.output.parent / artifact['path']).is_file())
            self.assertTrue(artifact['inlineUtf8'] is not None or artifact['path'] is not None)
        self.assertFalse(document['mapEligible'])

    def test_missing_lattice_coordinate_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo', condition(beta=-.1))
        domain = fixed_domain()
        domain['beta'] = [-.1, .1]
        results, _output = fixture.write_layout(domain=domain)
        diagnostic = self.rejected(fixture, 'OutsideCell', results=results)
        self.assertIn('Incomplete', diagnostic['reason'])

    def test_duplicate_coordinate_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo_a', condition(beta=-.1))
        fixture.add_sample('beta_lo_b', condition(beta=-.1))
        fixture.write_layout(domain={**fixed_domain(), 'beta': [-.1, .1]})
        self.rejected(fixture, 'IdentityMismatch')

    def test_sample_outside_declared_domain_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo', condition(beta=-.1))
        fixture.add_sample('beta_out', condition(beta=.3))
        domain = fixed_domain()
        domain['beta'] = [-.1, .1]
        fixture.write_layout(domain=domain)
        self.rejected(fixture, 'OutsideCell')

    def test_declared_source_hash_mismatch_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        fixture.samples[0]['sha256'] = '0' * 64
        fixture.write_layout()
        self.rejected(fixture, 'HashMismatch')

    def test_unadmitted_quality_gate_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition(), quality_gates={'cell_covered': 'fail'})
        fixture.write_layout()
        self.rejected(fixture, 'QualityGateFailed')

    def test_proposed_profile_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition(), quality_status='PROPOSED_UNFROZEN')
        fixture.write_layout()
        self.rejected(fixture, 'QualityProfileUnapproved')

    def test_inconsistent_sample_identity_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('beta_lo', condition(beta=-.1))
        fixture.add_sample('beta_hi', condition(beta=.1))
        second = QualityFixture(self.root / 'beta_hi_modified')
        second.record['fluid']['rho_kg_m3'] = second.record['fluid']['rho_kg_m3'] + 1.
        second.result_path.write_bytes(dump(second.record))
        fixture.samples[1]['result'] = str(second.result_path)
        fixture.samples[1]['sha256'] = sha(second.result_path.read_bytes())
        fixture.write_layout(domain={**fixed_domain(), 'beta': [-.1, .1]})
        response = fixture.run()
        self.assertNotEqual(response.returncode, 0)
        self.assertIn(json.loads(response.stderr)['code'],
                      ('IdentityMismatch', 'BadUnit', 'ProvenanceMismatch', 'HashMismatch'))

    def test_existing_output_is_never_overwritten(self) -> None:
        fixture = self.fixture()
        fixture.add_sample('one', condition())
        results, output = fixture.write_layout()
        output.write_text('existing', encoding='utf-8')
        response = fixture.run(results=results, output=output)
        self.assertEqual(response.returncode, 2)
        self.assertEqual(json.loads(response.stderr)['code'], 'OutputExists')
        self.assertEqual(output.read_text(encoding='utf-8'), 'existing')


if __name__ == '__main__':
    unittest.main()
