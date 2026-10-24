"""Explicit quality-profile tests: gate evidence from fixtures, never admission."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / 'docs/design/cfd-contract-examples/valid-fixed-node.json'
COMPONENTS = ('Cx', 'Cy', 'Cz', 'CMx', 'CMy', 'CMz')
C_STAR = (-.5, .1, -.2, .02, -.03, .04)
AMPLITUDE = (1e-4, 2e-5, 3e-5, 1e-6, 2e-6, 3e-6)
GRID_ERROR = (1e-4, 2e-5, -3e-5, 1e-6, -2e-6, 3e-6)
GRID_H = (.04, .02, .01)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump(value) -> bytes:
    return (json.dumps(value, allow_nan=False, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8')


def base_profile(status: str = 'fixture_only', *, scale_cmx: float = .01) -> dict:
    return {
        'schema': 'cfd-quality-profile-1',
        'profileId': 'fixture-only-quality-1',
        'status': status,
        'approvalRef': 'approval-fixture-1' if status == 'approved' else None,
        'nearZeroScale': {name: (scale_cmx if name == 'CMx' else .01) for name in COMPONENTS},
        'iteration': {'requiredRecords': 2000, 'window': 100, 'stabilityRelative': .002,
                      'residualAbsolute': 1e-5, 'residualDropRatio': 1e-5, 'massImbalance': 1e-5},
        'grid': {'tolerance': .02, 'requiredLevels': 3},
        'coverage': {'requireComplete': True},
        'reference': {'requireIndependentReference': True, 'requireUncertainty': True},
    }


def iteration_history() -> dict:
    residuals = {field: {'initial': .01, 'final': 1e-7}
                 for field in ('Ux', 'Uy', 'Uz', 'k', 'omega', 'p')}
    flux = {'inlet': 1.0, 'outlet': -0.99999, 'other': 0.0}
    records = []
    for index in range(2000):
        sign = 1 if index % 2 == 0 else -1
        records.append({'iteration': index,
                        'coefficients': [C_STAR[j] + sign * AMPLITUDE[j] for j in range(6)],
                        'residuals': residuals, 'massFlux': flux})
    return {'records': records}


def grid_study() -> dict:
    levels = []
    for h, name in ((.04, 'coarse'), (.02, 'mid'), (.01, 'fine')):
        factor = (h / .01) ** 2
        levels.append({'gridId': name, 'h': h, 'iteration_established': True,
                       'coefficients': [C_STAR[j] + GRID_ERROR[j] * factor for j in range(6)]})
    return {'levels': levels, 'method': 'fixed same-family refinement fixture; no solver'}


class Fixture:
    def __init__(self, root: Path, *, status: str = 'fixture_only', synthetic: bool = True,
                 profile: dict | None = None):
        self.root = root
        self.root.mkdir(parents=True)
        self.record = json.loads(EXAMPLE.read_text('utf-8'))['nodes'][0]['evidence']
        self.record.update(synthetic=synthetic,
                           sourceType='synthetic_fixture' if synthetic else 'CFD')
        self.record['run'].update(jobId='job-fixture-1', runId='run-fixture-1', generation=0,
                                  flowRegime='steady', solverVersion='OpenCFD-v2606',
                                  execution='complete', recording='sealed')
        self.record['boundary']['coverage'] = 'closed_declared_body'
        self.record['artifacts'] = list(self.record['artifacts'])
        self.profile = profile if profile is not None else base_profile(status)
        self.put('parsed_volume_fields', 'volume.json',
                 {'kind': 'volume_fields', 'cellVolumes_m3': [.001, .002],
                  'faces': [[0, 1, 2], [1, 2, 3], [2, 3, 0]], 'owner': [0, 0, 0], 'neighbour': [1],
                  'patches': [{'name': 'body', 'startFace': 1, 'nFaces': 2}]})
        self.put('iteration_history', 'history.json', iteration_history())
        self.put('grid_study', 'grid.json', grid_study())
        self.put('rights', 'rights.json', {'localUse': True, 'redistributionAllowed': False,
                                           'evidenceRef': 'fixture-license'})
        self.profile_path = self.root / 'profile.json'
        self.profile_path.write_bytes(dump(self.profile))
        self.result_path = self.root / 'result.json'
        self.result_path.write_bytes(dump(self.record))
        self.output = self.root / 'quality.json'

    def put(self, role: str, name: str, value: dict) -> None:
        raw = dump(value)
        target = self.root / name
        target.write_bytes(raw)
        self.record['artifacts'].append({'id': role, 'path': name, 'role': role, 'inlineUtf8': None,
                                         'bytes': len(raw), 'sha256': sha(raw)})

    def rewrite(self, role: str, value: dict) -> None:
        artifact = next(a for a in self.record['artifacts'] if a['role'] == role)
        raw = dump(value)
        (self.root / artifact['path']).write_bytes(raw)
        artifact.update(bytes=len(raw), sha256=sha(raw))
        self.result_path.write_bytes(dump(self.record))

    def rewrite_profile(self) -> None:
        self.profile_path.write_bytes(dump(self.profile))

    def run(self, *, result: Path | None = None, profile: Path | None = None, output: Path | None = None,
            env: dict | None = None):
        argv = [sys.executable, '-B', '-m', 'tools.cfd.quality',
                '--result', str(result or self.result_path),
                '--profile', str(profile or self.profile_path),
                '--output', str(output or self.output)]
        environment = os.environ.copy()
        if env:
            environment.update(env)
        return subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=60, env=environment)


class QualityTests(unittest.TestCase):
    def setUp(self) -> None:
        base = Path(os.environ.get('CFD_TEST_EVIDENCE', str(ROOT / '.omo' / 'evidence' / 'quality-tests')))
        self.root = base / (self._testMethodName + '-' + uuid.uuid4().hex)
        self.root.mkdir(parents=True)

    def fixture(self, **kwargs) -> Fixture:
        return Fixture(self.root / 'case', **kwargs)

    def report(self, fixture: Fixture) -> dict:
        response = fixture.run()
        self.assertEqual(response.returncode, 0, response.stderr)
        return json.loads(fixture.output.read_bytes())

    def rejected(self, fixture: Fixture, code: str) -> dict:
        response = fixture.run()
        self.assertNotEqual(response.returncode, 0)
        diagnostic = json.loads(response.stderr)
        self.assertEqual(diagnostic['code'], code)
        self.assertFalse(fixture.output.exists())
        return diagnostic

    def test_fixture_computes_all_nine_gates_without_admission(self) -> None:
        fixture = self.fixture()
        report = self.report(fixture)
        self.assertEqual(report['schema'], 'cfd-quality-1')
        self.assertEqual(set(report['gates']), {
            'raw_available', 'traceable', 'mesh_valid', 'iteration_established', 'grid_qualified',
            'cell_covered', 'consumer_compatible', 'scientific_validated', 'redistribution_allowed'})
        for name in ('raw_available', 'traceable', 'mesh_valid', 'iteration_established', 'grid_qualified',
                     'cell_covered', 'consumer_compatible'):
            self.assertEqual(report['gates'][name]['state'], 'pass', name)
        self.assertEqual(report['gates']['scientific_validated']['state'], 'unknown')
        self.assertEqual(report['gates']['redistribution_allowed']['state'], 'fail')
        self.assertEqual(report['admission']['engineering'], 'fixture_only_not_eligible')
        self.assertFalse(report['admission']['mapEligible'])
        self.assertFalse(report['admission']['scientificValidated'])
        self.assertEqual(report['scientificState'], 'unvalidated')
        self.assertEqual(report['profile']['status'], 'fixture_only')

    def test_checkpoint_change_fails_even_when_grid_is_small(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        for index in range(1000, 2000):
            history['records'][index]['coefficients'][0] += .01
        fixture.rewrite('iteration_history', history)
        report = self.report(fixture)
        gate = report['gates']['iteration_established']
        self.assertEqual(gate['state'], 'fail')
        self.assertIn('checkpoint', gate['reason'].lower())
        self.assertEqual(report['gates']['grid_qualified']['state'], 'pass')
        self.assertEqual(report['admission']['engineering'], 'fixture_only_not_eligible')

    def test_zero_mean_oscillation_cannot_pass_by_mean(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        for index, record in enumerate(history['records']):
            record['coefficients'][3] = (1e-4 if index % 2 == 0 else -1e-4)
        fixture.rewrite('iteration_history', history)
        report = self.report(fixture)
        gate = report['gates']['iteration_established']
        self.assertEqual(gate['state'], 'fail')
        self.assertIn('std', gate['reason'].lower())

    def test_insufficient_iteration_records_fails(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        history['records'] = history['records'][:1000]
        fixture.rewrite('iteration_history', history)
        report = self.report(fixture)
        self.assertEqual(report['gates']['iteration_established']['state'], 'fail')
        self.assertIn('1000 of 2000', report['gates']['iteration_established']['reason'])

    def test_missing_residual_evidence_is_rejected(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        del history['records'][10]['residuals']
        fixture.rewrite('iteration_history', history)
        self.rejected(fixture, 'MissingField')

    def test_residual_drop_ratio_failure_rejects(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        history['records'][-1]['residuals']['k'] = {'initial': .01, 'final': 1e-6}
        fixture.rewrite('iteration_history', history)
        report = self.report(fixture)
        self.assertEqual(report['gates']['iteration_established']['state'], 'fail')
        self.assertIn('k', report['gates']['iteration_established']['reason'])

    def test_grid_gate_uses_declared_scale_and_fails_zero_mean_component(self) -> None:
        fixture = self.fixture()
        study = grid_study()
        for level, coefficient in zip(study['levels'], (.001, .00025, 0.)):
            level['coefficients'][3] = coefficient
        fixture.rewrite('grid_study', study)
        report = self.report(fixture)
        gate = report['gates']['grid_qualified']
        self.assertEqual(gate['state'], 'fail')
        self.assertGreater(gate['observed']['worstError'], .02)
        fixture.output.unlink()
        fixture.profile = base_profile(scale_cmx=1.)
        fixture.rewrite_profile()
        response = fixture.run()
        self.assertEqual(response.returncode, 0, response.stderr)
        second = json.loads(fixture.output.read_bytes())
        self.assertEqual(second['gates']['grid_qualified']['state'], 'pass')

    def test_unapproved_profile_is_rejected(self) -> None:
        fixture = self.fixture(status='PROPOSED_UNFROZEN')
        fixture.rewrite_profile()
        self.rejected(fixture, 'QualityProfileUnapproved')

    def test_approved_profile_without_approval_reference_is_rejected(self) -> None:
        fixture = self.fixture()
        fixture.profile = base_profile('approved')
        fixture.profile['approvalRef'] = None
        fixture.rewrite_profile()
        self.rejected(fixture, 'QualityProfileUnapproved')

    def test_fixture_profile_cannot_evaluate_real_synthetic_false_record(self) -> None:
        from tools.cfd import quality as quality_module
        fixture = self.fixture()
        profile, _ = quality_module.read_profile(fixture.profile_path)
        record = {'schema': 'cfd-sixwrench-evidence-1', 'synthetic': False, 'artifacts': []}
        with self.assertRaises(quality_module.c.ContractError) as raised:
            quality_module.evaluate_sixwrench(record, fixture.root, profile)
        self.assertEqual(raised.exception.code, 'ProvenanceMismatch')

    def test_tampered_artifact_bytes_are_rejected(self) -> None:
        fixture = self.fixture()
        (fixture.root / 'volume.json').write_bytes(b'{}\n')
        self.rejected(fixture, 'HashMismatch')

    def test_unknown_profile_keys_are_rejected(self) -> None:
        fixture = self.fixture()
        fixture.profile['unexpected'] = True
        fixture.rewrite_profile()
        self.rejected(fixture, 'InvalidType')

    def test_existing_output_is_never_overwritten(self) -> None:
        fixture = self.fixture()
        fixture.output.write_text('existing', encoding='utf-8')
        response = fixture.run()
        self.assertEqual(response.returncode, 2)
        self.assertEqual(json.loads(response.stderr)['code'], 'OutputExists')
        self.assertEqual(fixture.output.read_text(encoding='utf-8'), 'existing')

    def test_relative_paths_are_rejected(self) -> None:
        fixture = self.fixture()
        response = subprocess.run([sys.executable, '-B', '-m', 'tools.cfd.quality',
                                   '--result', 'result.json', '--profile', str(fixture.profile_path),
                                   '--output', str(fixture.root / 'quality.json')],
                                  cwd=ROOT, capture_output=True, timeout=60)
        self.assertEqual(response.returncode, 2)
        self.assertEqual(json.loads(response.stderr)['code'], 'UnsafePath')

    def test_missing_one_residual_field_is_rejected(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        del history['records'][0]['residuals']['k']
        fixture.rewrite('iteration_history', history)
        self.rejected(fixture, 'MissingField')

    def test_mass_imbalance_is_rejected(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        for record in history['records']:
            record['massFlux'] = {'inlet': 1.0, 'outlet': -0.5, 'other': 0.0}
        fixture.rewrite('iteration_history', history)
        report = self.report(fixture)
        gate = report['gates']['iteration_established']
        self.assertEqual(gate['state'], 'fail')
        self.assertIn('mass', gate['reason'].lower())

    def test_last_200_residual_maximum_is_enforced(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        history['records'][-1]['residuals']['p'] = {'initial': .01, 'final': 1e-3}
        fixture.rewrite('iteration_history', history)
        report = self.report(fixture)
        gate = report['gates']['iteration_established']
        self.assertEqual(gate['state'], 'fail')
        self.assertIn('p', gate['reason'])

    def test_negative_residual_is_rejected(self) -> None:
        fixture = self.fixture()
        history = iteration_history()
        for record in history['records']:
            record['residuals']['p'] = {'initial': .01, 'final': -1e-7}
        fixture.rewrite('iteration_history', history)
        self.rejected(fixture, 'BadValue')

    def test_profile_cannot_loosen_the_grid_tolerance(self) -> None:
        fixture = self.fixture()
        fixture.profile['grid']['tolerance'] = .05
        fixture.rewrite_profile()
        self.rejected(fixture, 'QualityProfileUnapproved')

    def test_fabricated_approval_reference_cannot_enable_map_eligibility(self) -> None:
        from tools.cfd import quality as quality_module
        fixture = self.fixture(status='approved', synthetic=False)
        profile, _ = quality_module.read_profile(fixture.profile_path)
        record = {'schema': 'cfd-sixwrench-evidence-1', 'synthetic': False, 'artifacts': []}
        with self.assertRaises(quality_module.c.ContractError) as raised:
            quality_module.evaluate_sixwrench(record, fixture.root, profile)
        self.assertEqual(raised.exception.code, 'QualityProfileUnapproved')

    def test_frozen_record_schema_is_enforced_before_evaluation(self) -> None:
        fixture = self.fixture()
        record = json.loads(fixture.result_path.read_bytes())
        del record['run']['historyRef']
        fixture.result_path.write_bytes(dump(record))
        response = fixture.run()
        self.assertEqual(response.returncode, 2)
        self.assertIn(json.loads(response.stderr)['code'], ('MissingField', 'InvalidType'))

    def test_importer_boundary_patch_contract_is_required(self) -> None:
        fixture = self.fixture()
        fixture.rewrite('parsed_volume_fields',
                        {'kind': 'volume_fields', 'cellVolumes_m3': [.001, .002],
                         'faces': [[0, 1, 2], [1, 2, 3], [2, 3, 0]], 'owner': [0, 0, 0], 'neighbour': [1],
                         'patches': [{'name': 'body', 'startFace': 0, 'nFaces': 2}]})
        self.rejected(fixture, 'BadTopology')

    def test_legacy_grid_inside_tolerance_is_computed_without_traceback(self) -> None:
        levels = [{'gridId': name, 'h': h, 'iteration_established': True, 'coefficients': [.5] * 6}
                  for h, name in ((.04, 'coarse'), (.02, 'mid'), (.01, 'fine'))]
        legacy = {'grid_study': {'levels': levels, 'last_two_normalized_difference': [0.] * 6},
                  'cases': [{'case': 'legacy-inside', 'iteration_count': 2000,
                             'last_residuals': {field: {'initial': .01, 'final': 1e-7}
                                                for field in ('Ux', 'Uy', 'Uz', 'k', 'omega', 'p')}}]}
        path = self.root / 'legacy-inside.json'
        path.write_bytes(dump(legacy))
        fixture = self.fixture()
        response = fixture.run(result=path)
        self.assertEqual(response.returncode, 0, response.stderr)
        report = json.loads(fixture.output.read_bytes())
        self.assertEqual(report['gates']['grid_qualified']['state'], 'pass')
        self.assertEqual(report['gates']['grid_qualified']['observed']['declaredMax'], 0.)
        self.assertEqual(report['admission']['engineering'], 'not_admitted')
        self.assertFalse(report['admission']['mapEligible'])
        self.assertNotIn('2%%', report['gates']['grid_qualified']['method'])

    def test_legacy_c_summary_is_read_only_not_admitted(self) -> None:
        legacy = ROOT / 'tools/simulation_data/results/C-aerodynamics/validation.json'
        self.assertTrue(legacy.is_file())
        before = legacy.read_bytes()
        fixture = self.fixture()
        response = fixture.run(result=legacy)
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(legacy.read_bytes(), before)
        report = json.loads(fixture.output.read_bytes())
        self.assertEqual(report['result']['sha256'], sha(before))
        self.assertEqual(report['gates']['grid_qualified']['state'], 'fail')
        self.assertEqual(report['gates']['iteration_established']['state'], 'fail')
        self.assertEqual(report['admission']['engineering'], 'not_admitted')
        self.assertFalse(report['admission']['mapEligible'])
        notes = ' '.join(report['limitations'])
        self.assertIn('0.0707', notes)


if __name__ == '__main__':
    unittest.main()
