"""Software-only final resource evidence checks; no native reader or capability."""
from __future__ import annotations

import copy
import unittest
from unittest.mock import patch

from tools.cfd import contracts
from tools.cfd.task20_execution import transport_scope_coverage
from tools.cfd.task20_native_view import checked_final_metrics, final_native_usage
from tools.cfd.task20_protocol import Deadline
from tools.cfd.tests.test_job_contract import preserved_root


class FinalAccountingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = preserved_root('final-accounting-data')
        self.value = {'cpu_s': 1.25, 'positiveOutput_bytes': 4096, 'peakMemory_bytes': 1048576,
            'solverCalls': 1, 'allActorsFinal': True,
            'scopeCoverage': {'nativePayloadMonotone': True, 'allNativeTransportAndUnitActors': True, 'missing': []}}

    def test_finite_final_metrics_are_evidence_only(self) -> None:
        # Given: finite component evidence. These fixture values establish no kernel facts.
        result = checked_final_metrics(self.value)
        # When / Then: data remains data and cannot become protected-reader authority.
        self.assertEqual(result, self.value)
        from tools.cfd.task20_authority import require_reader_authority
        with self.assertRaises(contracts.ContractError):
            require_reader_authority(contracts.strict_json(contracts.encoded(result)))
        (self.root / 'software-only-metrics.json').write_bytes(contracts.encoded({
            'classification': 'synthetic data checks only; no runtime proof', 'metrics': result}))

    def test_missing_transport_scope_refuses_before_any_platform_read(self) -> None:
        # Given: the current native producer explicitly cannot cover its transport actors.
        payload = copy.deepcopy(self.value)
        payload['scopeCoverage'].update(allNativeTransportAndUnitActors=False,
            missing=['actual final CPU scope for native activation/inspection transport clients'])
        # When: final observation is requested with that incomplete protected payload.
        with patch('pathlib.Path.open', side_effect=AssertionError('No platform IO permitted')) as opened:
            with self.assertRaises(contracts.ContractError) as caught:
                final_native_usage({'protectedPayload': payload}, Deadline(1, 0))
        # Then: no UNC/native IO is attempted and the whole-run metric is incomplete.
        self.assertEqual(caught.exception.code, 'QualityOrResourceIncomplete')
        opened.assert_not_called()
        (self.root / 'refusal.json').write_bytes(contracts.encoded({
            'code': caught.exception.code, 'platformReads': 0, 'actualRuntimeProof': False}))

    def test_transport_claims_cannot_substitute_kernel_scope(self) -> None:
        actors = [{'transportRole': 'activation', 'pid': 42, 'startTicks': 100},
                  {'transportRole': 'inspection', 'pid': 43, 'startTicks': 101}]
        claims = (None, {}, {'activation': 1, 'inspection': 1},
                  {'activation': 0.1, 'inspection': 0},
                  {'activation': float('inf'), 'inspection': 0},
                  {'activation': float('nan'), 'inspection': 0},
                  {'activation': -1, 'inspection': 0},
                  {'activation': True, 'inspection': 0},
                  {'activation': 10**400, 'inspection': 0})
        for claim in claims:
            with self.subTest(claim=claim):
                scope = transport_scope_coverage(actors, claim)
                self.assertIs(scope['allNativeTransportAndUnitActors'], False)
                self.assertEqual(scope['missing'], [
                    'actual final CPU scope for native activation/inspection transport clients'])
                with patch('pathlib.Path.open', side_effect=AssertionError('No platform IO permitted')) as opened:
                    with self.assertRaises(contracts.ContractError) as caught:
                        final_native_usage({'protectedPayload': {'scopeCoverage': scope}}, Deadline(1, 0))
                self.assertEqual(caught.exception.code, 'QualityOrResourceIncomplete')
                opened.assert_not_called()
        self.assertIs(transport_scope_coverage([{'transportRole': []}], None)
                      ['allNativeTransportAndUnitActors'], False)

    def test_missing_or_nonfinite_metrics_never_become_final_zero(self) -> None:
        # Given / When / Then: incomplete, fractional, Boolean and nonfinite counters refuse.
        variants = []
        for key, bad in [('cpu_s', float('nan')), ('cpu_s', float('inf')),
                ('positiveOutput_bytes', 1.5), ('peakMemory_bytes', True),
                ('solverCalls', -1), ('solverCalls', 2), ('allActorsFinal', False)]:
            variants.append(dict(self.value, **{key: bad}))
        for key in ('cpu_s', 'positiveOutput_bytes', 'peakMemory_bytes', 'solverCalls', 'scopeCoverage'):
            row = copy.deepcopy(self.value)
            del row[key]
            variants.append(row)
        for row in variants:
            with self.assertRaises(contracts.ContractError):
                checked_final_metrics(row)
        self.assertEqual(self.value['solverCalls'], 1)

    def test_nonempty_scope_does_not_substitute_complete_actor_coverage(self) -> None:
        # Given: plausible nonempty metadata with no exact complete coverage.
        for scope in ({'description': 'whole run'},
                {'nativePayloadMonotone': True, 'allNativeTransportAndUnitActors': 1, 'missing': []},
                {'nativePayloadMonotone': True, 'allNativeTransportAndUnitActors': True, 'missing': ['actor']}):
            # When / Then: a true-sounding object is not a completed resource scope.
            with self.assertRaises(contracts.ContractError):
                checked_final_metrics(dict(self.value, scopeCoverage=scope))


if __name__ == '__main__':
    unittest.main()
