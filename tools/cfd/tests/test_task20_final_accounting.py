"""Software-only final resource evidence checks; no native reader or capability."""
from __future__ import annotations

import copy
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

from tools.cfd import contracts
from tools.cfd import task20_native_view as native_view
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
                self.assertIs(scope['nativePayloadMonotone'], False)
                self.assertIs(scope['allNativeTransportAndUnitActors'], False)
                self.assertEqual(scope['missing'], [
                    'actual all-writer isolation and positive logical growth history',
                    'actual final CPU scope for native activation/inspection transport clients',
                    'launcher executable/cgroup continuity and waited-descendant CPU overlap evidence'])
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
                ('cpu_s', 10**400),
                ('positiveOutput_bytes', 1.5), ('positiveOutput_bytes', 10**400),
                ('peakMemory_bytes', True), ('peakMemory_bytes', 10**400),
                ('solverCalls', -1), ('solverCalls', 2), ('solverCalls', 10**400),
                ('allActorsFinal', False)]:
            variants.append(dict(self.value, **{key: bad}))
        for key in ('cpu_s', 'positiveOutput_bytes', 'peakMemory_bytes', 'solverCalls', 'scopeCoverage'):
            row = copy.deepcopy(self.value)
            del row[key]
            variants.append(row)
        for row in variants:
            with self.assertRaises(contracts.ContractError):
                checked_final_metrics(row)
        self.assertEqual(self.value['solverCalls'], 1)

    def test_kernel_reader_refuses_incomplete_or_ambiguous_counters(self) -> None:
        # A local tree stands in for UNC; it is not a kernel or transport proof.
        base = self.root / 'fake-wsl'
        group = '/sys/fs/cgroup/cfdr2' + 'a' * 32 + '.slice'
        directory = base / group.lstrip('/')
        directory.mkdir(parents=True)
        boot = base / 'proc' / 'sys' / 'kernel' / 'random' / 'boot_id'
        boot.parent.mkdir(parents=True)
        boot.write_text('fixture-boot\n', encoding='ascii')
        files = {
            'cgroup.events': 'populated 0\nfrozen 0\n',
            'cgroup.procs': '',
            'cpu.stat': 'usage_usec 1250000\nuser_usec 900000\nsystem_usec 350000\n',
            'memory.events': 'low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\n',
            'memory.peak': '1048576\n',
        }
        for name, content in files.items():
            (directory / name).write_text(content, encoding='ascii')
        originals = {'protectedPayload': self.value, 'finalCounterTarget': {
            'group': group, 'bootId': 'fixture-boot', 'inode': directory.stat().st_ino}}

        def observe() -> dict:
            with patch.object(native_view, 'os', SimpleNamespace(name='nt')), \
                    patch.object(native_view, 'Path', return_value=base):
                return final_native_usage(originals, Deadline(time.monotonic() + 30, 0))

        self.assertEqual(observe()['cpu_s'], 1.25)
        variants = [
            ('memory.events', 'oom_kill 0\n'),
            ('memory.events', 'oom 0\n'),
            ('memory.events', ''),
            ('memory.events', 'oom 1\noom 0\noom_kill 0\n'),
            ('memory.events', 'oom 0\noom_kill invalid\n'),
            ('memory.events', 'oom 0\noom_kill -1\n'),
            ('cgroup.events', 'populated 1\npopulated 0\n'),
            ('cgroup.events', 'frozen 0\n'),
            ('cgroup.events', 'populated 2\n'),
            ('cpu.stat', 'user_usec 0\n'),
            ('cpu.stat', 'usage_usec 1\nusage_usec 1250000\n'),
            ('cpu.stat', 'usage_usec invalid\n'),
            ('cpu.stat', 'usage_usec 18446744073709551616\n'),
            ('memory.peak', 'invalid\n'),
            ('memory.peak', '-1\n'),
            ('memory.peak', '9' * 5000 + '\n'),
        ]
        for name, content in variants:
            with self.subTest(name=name, content=content):
                (directory / name).write_text(content, encoding='ascii')
                try:
                    with self.assertRaises(contracts.ContractError) as caught:
                        observe()
                    self.assertEqual(caught.exception.code, 'QualityOrResourceIncomplete')
                finally:
                    (directory / name).write_text(files[name], encoding='ascii')
        (directory / 'memory.events').write_bytes(b'oom 0\noom_kill \xff\n')
        with self.assertRaises(contracts.ContractError) as caught:
            observe()
        self.assertEqual(caught.exception.code, 'QualityOrResourceIncomplete')
        for content in ('oom 1\noom_kill 0\n', 'oom 0\noom_kill 1\n'):
            (directory / 'memory.events').write_text(content, encoding='ascii')
            with self.assertRaises(contracts.ContractError) as caught:
                observe()
            self.assertEqual(caught.exception.code, 'StageFailure')
        (directory / 'memory.events').write_text(files['memory.events'], encoding='ascii')
        for name, content in (('cgroup.events', 'populated 1\n'), ('cgroup.procs', '123\n')):
            (directory / name).write_text(content, encoding='ascii')
            try:
                with self.assertRaises(contracts.ContractError) as caught:
                    observe()
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            finally:
                (directory / name).write_text(files[name], encoding='ascii')
        (directory / 'memory.events').unlink()
        try:
            with self.assertRaises(contracts.ContractError) as caught:
                observe()
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        finally:
            (directory / 'memory.events').write_text(files['memory.events'], encoding='ascii')

        original_counter = native_view._counter

        def change_boot(raw: str, name: str) -> int:
            value = original_counter(raw, name)
            if name == 'memory.peak':
                boot.write_text('different-boot\n', encoding='ascii')
            return value

        with patch.object(native_view, '_counter', side_effect=change_boot):
            with self.assertRaises(contracts.ContractError) as caught:
                observe()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        boot.write_text('fixture-boot\n', encoding='ascii')

        def repopulate(raw: str, name: str) -> int:
            value = original_counter(raw, name)
            if name == 'memory.peak':
                (directory / 'cgroup.events').write_text('populated 1\n', encoding='ascii')
            return value

        with patch.object(native_view, '_counter', side_effect=repopulate):
            with self.assertRaises(contracts.ContractError) as caught:
                observe()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        (directory / 'cgroup.events').write_text(files['cgroup.events'], encoding='ascii')

        def replace_group(raw: str, name: str) -> int:
            value = original_counter(raw, name)
            if name == 'memory.peak':
                directory.rename(directory.with_name(directory.name + '-old'))
                directory.mkdir()
                for filename, content in files.items():
                    (directory / filename).write_text(content, encoding='ascii')
            return value

        with patch.object(native_view, '_counter', side_effect=replace_group):
            with self.assertRaises(contracts.ContractError) as caught:
                observe()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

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
