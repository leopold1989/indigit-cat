"""DES-026 transcription semantics; handwritten oracles, no quality approval."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import unittest

from tools.cfd import contracts
from tools.cfd.tests.test_contract_schema import EXAMPLES, example, job_record, materialize, temporary_root


def evidence() -> contracts.Record:
    return example()['nodes'][0]['evidence']


def unsteady(value: contracts.Record) -> None:
    value['run']['flowRegime'] = 'unsteady'
    value['run']['statistics'].update(indexKind='time_s', first=0.0, last=1.0,
                                     transientDiscard_s=0.1, autocorrelationRef='math')


def declared_eligible(root: Path) -> contracts.Record:
    """Exercise declared metadata only, with real bytes; no approval authority."""
    value = example()
    materialize(value, root)
    for index, record in enumerate([value, value['nodes'][0]['evidence']]):
        record.update(sourceType='CFD', provenance='estimated', synthetic=False)
        if 'source' in record:
            record['source']['provenance'] = 'estimated'
            record['run'].update(execution='complete', recording='sealed')
        for key, gate in record['quality'].items():
            if key != 'scientific_validated':
                gate.update(state='pass', evidenceRefs=['license'])
        raw = f'approval evidence {index}'.encode('utf-8')
        relative = f'approval-{index}.dat'
        (root / relative).write_bytes(raw)
        record['artifacts'].append({'id': 'approval', 'path': relative, 'inlineUtf8': None,
                                    'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                                    'role': 'quality profile approval'})
        record['qualityProfile'].update(status='approved', approvalRef='approval')
    value['mapEligible'] = True
    return value


class SemanticsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.capture_index = 0

    def parse(self, value: contracts.Record, root: Path = EXAMPLES) -> contracts.Record:
        raw = (json.dumps(value, sort_keys=True) + '\n').encode('utf-8')
        capture = os.environ.get('CFD_TEST_EVIDENCE')
        outcome = {'status': 'accepted'}
        try:
            return contracts.parse_document(raw, root)
        except contracts.ContractError as exc:
            outcome = {'status': 'rejected', **exc.diagnostic()}
            raise
        finally:
            if capture:
                dest = Path(capture) / 'cases'
                dest.mkdir(exist_ok=True)
                self.capture_index += 1
                stem = f'{self._testMethodName}-{self.capture_index}'
                (dest / (stem + '.input.json')).write_bytes(raw)
                (dest / (stem + '.observed.json')).write_text(
                    json.dumps(outcome, indent=2) + '\n', encoding='utf-8')

    def reject(self, value: contracts.Record, expected: tuple[str, str]) -> None:
        with self.assertRaises(contracts.ContractError) as caught:
            self.parse(value)
        self.assertEqual((caught.exception.code, caught.exception.pointer), expected)

    def test_f2_01_q_compensated_reflection_and_nonorthogonal_rejected(self) -> None:
        for matrix, q_source in (([[1, 0, 0], [0, 1, 0], [0, 0, -1]], [.5, -.2, -.8]),
                                 ([[2, 0, 0], [0, 1, 0], [0, 0, -1]], [.25, -.2, -.8])):
            with self.subTest(matrix=matrix):
                value = example()
                value['nodes'][0]['evidence']['source'].update(
                    rotationBodyFromSource=matrix, momentReferenceSource_m=q_source)
                self.reject(value, ('IdentityMismatch', '/source/rotationBodyFromSource'))

    def test_f2_01_det_one_shear_rejected(self) -> None:
        value = evidence()
        value['source'].update(frame='DECLARED_RIGHT_HANDED',
                               rotationBodyFromSource=[[1, 1, 0], [0, 1, 0], [0, 0, 1]],
                               momentReferenceSource_m=[.7, -.2, .8])
        self.reject(value, ('IdentityMismatch', '/source/rotationBodyFromSource'))

    def test_f2_01_named_frames_reject_other_proper_rotation(self) -> None:
        for frame in ('BODY_X_FORWARD_Y_LEFT_Z_UP', 'SAE_X_FORWARD_Y_RIGHT_Z_DOWN'):
            with self.subTest(frame=frame):
                value = evidence()
                value['source'].update(frame=frame, rotationBodyFromSource=[[-1, 0, 0], [0, -1, 0], [0, 0, 1]],
                                       momentReferenceSource_m=[-.5, .2, .8])
                self.reject(value, ('IdentityMismatch', '/source/rotationBodyFromSource'))

    def test_f2_01_nonfinite_rotation_rejected(self) -> None:
        value = evidence()
        value['source']['rotationBodyFromSource'][0][0] = math.inf
        self.reject(value, ('NonFinite', '/source/rotationBodyFromSource/0/0'))

    def test_positive_body_identity(self) -> None:
        value = evidence()
        value['source'].update(frame='BODY_X_FORWARD_Y_LEFT_Z_UP',
                               rotationBodyFromSource=[[1, 0, 0], [0, 1, 0], [0, 0, 1]],
                               momentReferenceSource_m=[.5, -.2, .8])
        for name in ('pressure', 'viscous', 'porous', 'total'):
            for kind in ('force', 'moment'):
                vector = value['loads'][name][kind]
                value['loads'][name][kind] = [vector[0], -vector[1], -vector[2]]
        self.assertEqual(self.parse(value)['canonical']['forceBody_N'], [-240, -48, -96])

    def test_positive_general_rotation_offset_and_all_subtotals(self) -> None:
        value = evidence()
        value['source'].update(frame='DECLARED_RIGHT_HANDED',
                               rotationBodyFromSource=[[.36, -.48, .8], [.8, .6, 0], [-.48, .64, .6]],
                               momentReferenceSource_m=[1, 2, 3], originOffsetBody_m=[-1.3, -2.2, -1.8])
        value['loads'].update(pressure={'force': [1, 2, 3], 'moment': [1, 1, 1]},
                              viscous={'force': [4, 5, 6], 'moment': [0, -1, 2]},
                              porous={'force': [5, 13, 21], 'moment': [2, -2, 2]},
                              total={'force': [10, 20, 30], 'moment': [3, -2, 5]})
        # Hand multiplication of R gives these values, with the moment still at Q.
        value['canonical'].update(forceBody_N=[18, 20, 26], momentAtQBody_Nm=[6.04, 1.2, .28],
                                  coefficients=[18 / 480, 20 / 480, 26 / 480, 6.04 / 960, 1.2 / 960, .28 / 960])
        self.assertEqual(self.parse(value)['canonical'], value['canonical'])

    def test_positive_des036_w_sae_six_components_and_complete_work(self) -> None:
        parsed = self.parse(evidence())
        force = parsed['canonical']['forceBody_N']
        moment_q = parsed['canonical']['momentAtQBody_Nm']
        for actual, expected in zip(force + moment_q, [-240, -48, -96, 19.2, 28.8, -38.4]):
            self.assertLessEqual(abs(actual - expected) / max(abs(expected), 1), 1e-10)
        # Independently expanded (Q-S)xF and (Q-G)xF, no production math helpers.
        moment_s = [moment_q[0] + 33.6, moment_q[1] - 24, moment_q[2] - 72]
        moment_g = [moment_q[0] + 28.8, moment_q[1] - 9.6, moment_q[2] - 67.2]
        dot = lambda a, b: sum(x * y for x, y in zip(a, b))
        omega = [.01, -.02, .03]
        powers = [dot(force, [3, 1.012, .208]) + dot(moment_q, omega),
                  dot(force, [3, 1, .2]) + dot(moment_s, omega),
                  dot(force, [2.998, 1.002, .19]) + dot(moment_g, omega) + dot(force, [0, 0, .012])]
        for power in powers:
            self.assertLessEqual(abs(power + 790.08) / 790.08, 1e-10)

    def test_f2_02_each_force_and_moment_subtotal_must_sum(self) -> None:
        for name in ('pressure', 'viscous', 'porous'):
            for kind in ('force', 'moment'):
                for i in range(3):
                    with self.subTest(name=name, kind=kind, component=i):
                        value = evidence()
                        value['loads'][name][kind][i] += 1
                        self.reject(value, ('IdentityMismatch', f'/loads/total/{kind}/{i}'))

    def test_f2_02_frozen_roundoff_tolerance_accepts_small_rejects_large(self) -> None:
        for kind in ('force', 'moment'):
            value = evidence()
            # Nonzero reference: 5e-11 normalized is inside the frozen 1e-10 gate.
            value['loads']['pressure'][kind][0] += abs(value['loads']['total'][kind][0]) * 5e-11
            self.parse(value)
            value['loads']['pressure'][kind][0] += abs(value['loads']['total'][kind][0]) * 2e-10
            self.reject(value, ('IdentityMismatch', f'/loads/total/{kind}/0'))

    def test_f2_02_nonfinite_derived_sum_diagnosed(self) -> None:
        value = evidence()
        for name in ('pressure', 'viscous', 'total'):
            value['loads'][name]['force'][0] = 1e308
        self.reject(value, ('NonFinite', '/loads/total/force/0'))

    def test_f2_03_invalid_unsteady_statistics_rejected(self) -> None:
        for changes in ({'indexKind': 'outer_iteration'}, {'transientDiscard_s': None},
                        {'autocorrelationRef': None}):
            with self.subTest(changes=changes):
                value = evidence()
                unsteady(value)
                value['run']['statistics'].update(changes)
                self.reject(value, ('InvalidType', '/run/statistics'))

    def test_positive_unsteady_archival_standalone_and_map(self) -> None:
        value = example()
        unsteady(value['nodes'][0]['evidence'])
        self.assertEqual(self.parse(value['nodes'][0]['evidence'])['run']['flowRegime'], 'unsteady')
        self.assertFalse(self.parse(value)['mapEligible'])

    def test_f2_03_true_eligible_unsteady_rejected_with_valid_stats(self) -> None:
        with temporary_root() as directory:
            root = Path(directory)
            value = declared_eligible(root)
            self.assertTrue(self.parse(value, root)['mapEligible'])
            unsteady(value['nodes'][0]['evidence'])
            with self.assertRaises(contracts.ContractError) as caught:
                self.parse(value, root)
            self.assertEqual((caught.exception.code, caught.exception.pointer), ('QualityGateFailed', '/mapEligible'))
            value['mapEligible'] = False
            self.assertFalse(self.parse(value, root)['mapEligible'])

    def test_f2_04_canonical_detached_from_raw_actual_f2_mutant(self) -> None:
        value = example()
        value['nodes'][0]['coefficients'] = [0, 0, 0, 0, 0, 0]
        value['nodes'][0]['evidence']['canonical'].update(forceBody_N=[1, 2, 3],
                                                         momentAtQBody_Nm=[4, 5, 6], coefficients=[0, 0, 0, 0, 0, 0])
        self.reject(value, ('IdentityMismatch', '/canonical/forceBody_N/0'))

    def test_f2_04_each_canonical_force_and_moment_bound_to_raw(self) -> None:
        for field in ('forceBody_N', 'momentAtQBody_Nm'):
            for i in range(3):
                with self.subTest(field=field, component=i):
                    value = evidence()
                    value['canonical'][field][i] += 1
                    self.reject(value, ('IdentityMismatch', f'/canonical/{field}/{i}'))

    def test_f2_04_each_signed_coefficient_bound_even_if_node_matches(self) -> None:
        for i in range(6):
            with self.subTest(component=i):
                value = example()
                value['nodes'][0]['coefficients'][i] += .01
                value['nodes'][0]['evidence']['canonical']['coefficients'][i] += .01
                self.reject(value, ('IdentityMismatch', f'/canonical/coefficients/{i}'))

    def test_f2_04_extra_density_shift_or_total_doublecount_rejected(self) -> None:
        for fault in ('density', 'shift', 'doublecount'):
            with self.subTest(fault=fault):
                value = evidence()
                match fault:
                    case 'density':
                        value['canonical']['forceBody_N'] = [-288, -57.6, -115.2]
                        expected = ('IdentityMismatch', '/canonical/forceBody_N/0')
                    case 'shift':
                        value['canonical']['momentAtQBody_Nm'] = [52.8, 4.8, -110.4]
                        expected = ('IdentityMismatch', '/canonical/momentAtQBody_Nm/0')
                    case 'doublecount':
                        value['canonical']['forceBody_N'] = [-480, -96, -192]
                        expected = ('IdentityMismatch', '/canonical/forceBody_N/0')
                    case other:
                        self.fail(other)
                self.reject(value, expected)

    def test_f2_04_zero_missing_and_nonfinite_conversion_metadata_diagnosed(self) -> None:
        for fault, expected in (('zero', ('InvalidType', '/reference/referenceArea_m2')),
                                ('missing', ('MissingWrenchMetadata', '/reference/referenceArea_m2')),
                                ('nonfinite', ('NonFinite', '/fluid/rho_kg_m3')),
                                ('overflow', ('NonFinite', '/canonical/coefficients')),
                                ('underflow', ('MissingWrenchMetadata', '/canonical/coefficients')),
                                ('quotient', ('NonFinite', '/canonical/coefficients/0'))):
            with self.subTest(fault=fault):
                value = evidence()
                match fault:
                    case 'zero': value['reference']['referenceArea_m2'] = 0
                    case 'missing': del value['reference']['referenceArea_m2']
                    case 'nonfinite': value['fluid']['rho_kg_m3'] = math.inf
                    case 'overflow': value['fluid']['rho_kg_m3'] = 1e308
                    case 'underflow':
                        value['fluid']['rho_kg_m3'] = 1e-300
                        value['condition']['U'] = 1e-100
                    case 'quotient':
                        value['fluid']['rho_kg_m3'] = 1e-308
                        value['condition']['U'] = 1
                    case other: self.fail(other)
                self.reject(value, expected)

    def test_positive_explicit_zero_components_and_nearzero_scan_retained(self) -> None:
        value = evidence()
        for name in ('pressure', 'viscous', 'porous', 'total'):
            value['loads'][name].update(force=[0, 0, 0], moment=[0, 0, 0])
        value['canonical'].update(forceBody_N=[0, 0, 0], momentAtQBody_Nm=[0, 0, 0], coefficients=[0] * 6)
        self.assertEqual(self.parse(value)['canonical']['coefficients'], [0] * 6)
        scan = self.parse(example('valid-scan-cell.json'))
        self.assertEqual(scan['nodes'][1]['coefficients'][4], 1e-12)

    def test_f2_05_self_parent_rejected_valid_distinct_parent_retained(self) -> None:
        with temporary_root() as directory:
            root = Path(directory)
            value = job_record(root)
            self.parse(value, root)
            value.update(parentRunId='00000000-0000-4000-8000-000000000003', generation=1)
            self.assertEqual(self.parse(value, root)['generation'], 1)
            value['parentRunId'] = value['runId']
            with self.assertRaises(contracts.ContractError) as caught:
                self.parse(value, root)
            self.assertEqual((caught.exception.code, caught.exception.pointer), ('IdentityMismatch', '/parentRunId'))

    def test_f2_06_short_vectors_missing_component_diagnostic(self) -> None:
        for parent, key in [('loads/' + name, kind) for name in ('pressure', 'viscous', 'porous', 'total')
                            for kind in ('force', 'moment')] + [('canonical', key) for key in
                            ('forceBody_N', 'momentAtQBody_Nm', 'coefficients')]:
            with self.subTest(parent=parent, key=key):
                value = evidence()
                target = value
                for part in parent.split('/'):
                    target = target[part]
                target[key].pop()
                self.reject(value, ('MissingWrenchComponent', f'/{parent}/{key}'))

    def test_f2_06_null_components_remain_missing_not_zero(self) -> None:
        for kind in ('force', 'moment'):
            value = evidence()
            value['loads']['total'][kind][2] = None
            self.reject(value, ('MissingWrenchComponent', f'/loads/total/{kind}/2'))

    def test_f2_06_wrong_type_and_excess_length_remain_invalid_type(self) -> None:
        for vector in ('bad', [1, 2, 3, 4]):
            value = evidence()
            value['loads']['total']['force'] = vector
            self.reject(value, ('InvalidType', '/loads/total/force'))

    def test_f2_07_no_unapproved_id_matching_constraint(self) -> None:
        value = example()
        value['nodes'][0]['evidence']['id'] = 'different-evidence-id'
        self.assertEqual(self.parse(value)['nodes'][0]['evidence']['id'], 'different-evidence-id')
