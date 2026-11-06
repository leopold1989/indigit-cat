"""Preflight byte bounds and explicit start admission; no native CFD launch."""
from __future__ import annotations

import json
import os
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from tools.cfd import contracts, job
from tools.cfd.tests import test_job
from tools.cfd.tests.test_job_contract import artifact, fixture, preserved_root


class PreflightArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        if not os.environ.get('CFD_TEST_EVIDENCE'):
            raise RuntimeError('CFD_TEST_EVIDENCE is required for preserved fixtures')
        self.root = preserved_root(self._testMethodName)
        self.path, self.value = fixture(self.root)

    def test_large_opaque_input_and_output_reach_runtime_blockers(self) -> None:
        # Given: opaque data exceeds the structured document bound by one byte.
        for group, name in (('inputArtifacts', 'opaque-input.dat'),
                            ('outputArtifacts', 'opaque-output.dat')):
            self.value[group].append(artifact(self.root, name,
                                             b'x' * (contracts.MAX_DOCUMENT + 1), 'raw_data'))
        parsed = contracts.parse_document(contracts.encoded(self.value), self.root)
        # When: the shared preflight checks the exact artifacts.
        result = job.preflight(parsed, self.root)
        # Then: structural acceptance still reports real runtime blockers.
        self.assertTrue(result['contractValid'])
        self.assertEqual(result['solverLaunches'], 0)
        self.assertTrue(result['blockers'])
        (self.root / 'observed.json').write_bytes(contracts.encoded(result))

    def test_large_structured_documents_are_rejected(self) -> None:
        # Given: each consumed structured document is over the fixed bound.
        for role in ('case_table', 'budget_policy', 'job_control', 'case_input'):
            with self.subTest(role=role):
                root = preserved_root(self._testMethodName + '-' + role)
                _, value = fixture(root)
                item = next(a for a in value['inputArtifacts'] + value['outputArtifacts']
                            if a['role'] == role)
                raw = (root / item['path']).read_bytes()
                raw += b' ' * (contracts.MAX_DOCUMENT + 1 - len(raw))
                (root / item['path']).write_bytes(raw)
                item.update(bytes=len(raw), sha256=contracts.digest(raw))
                # When / Then: oversized structured content is never accepted.
                with self.assertRaises(contracts.ContractError) as caught:
                    job.preflight(value, root)
                self.assertEqual(caught.exception.code, 'InvalidType')

    def test_same_size_opaque_tamper_is_rejected(self) -> None:
        # Given: an already parsed manifest whose opaque bytes later change.
        item = artifact(self.root, 'opaque.dat', b'x' * (contracts.MAX_DOCUMENT + 1), 'raw_data')
        self.value['outputArtifacts'].append(item)
        parsed = contracts.parse_document(contracts.encoded(self.value), self.root)
        (self.root / item['path']).write_bytes(b'y' * item['bytes'])
        # When / Then: preflight independently checks the actual hash.
        with self.assertRaises(contracts.ContractError) as caught:
            job.preflight(parsed, self.root)
        self.assertEqual(caught.exception.code, 'HashMismatch')

    def test_opaque_length_tamper_is_rejected(self) -> None:
        # Given: a manifest with a mismatching byte count but correct hash.
        item = artifact(self.root, 'opaque.dat', b'x' * (contracts.MAX_DOCUMENT + 1), 'raw_data')
        self.value['outputArtifacts'].append(item)
        item['bytes'] += 1
        # When / Then: direct preflight rejects the length discrepancy.
        with self.assertRaises(contracts.ContractError) as caught:
            job.preflight(self.value, self.root)
        self.assertEqual(caught.exception.code, 'HashMismatch')

    def test_zero_cap_start_refuses_before_manager_or_debit(self) -> None:
        # Given: zero requested calls is structurally valid, with no usage.
        contracts.parse_document(self.path.read_bytes(), self.root)
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        with patch.object(job, 'validate_runtime_authorization'), \
                patch.object(job, 'inspect_runtime') as manager, \
                patch.object(job, 'LogicalWriter') as writer, \
                patch('subprocess.Popen') as launch:
            # When / Then: admission fails before even probing a manager.
            with self.assertRaises(contracts.ContractError) as caught:
                job.configured_action('start', self.value, {}, self.path,
                                      block_started=time.monotonic())
            self.assertEqual((caught.exception.code, caught.exception.pointer),
                             ('InvalidType', '/budget/solverCalls'))
            manager.assert_not_called()
            writer.assert_not_called()
            launch.assert_not_called()
        self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir()}, before)
        self.assertEqual(self.value['budget']['cumulativeSolverCalls'], 0)

    def test_one_cap_configured_start_blocks_without_root_or_debit(self) -> None:
        # Given: prior-block history and no admitted capability originals.
        self.value['budget'].update(solverCalls=1, cumulativeSolverCalls=4)
        binding = {'windowsRoot': str(self.root / 'vehicle-cfd-offline-service')}
        with patch.dict(os.environ, LOCALAPPDATA=str(self.root)), \
                patch.object(job, 'validate_runtime_authorization'), \
                patch.object(job, 'inspect_runtime') as manager, \
                patch.object(job, 'LogicalWriter') as writer, \
                patch('subprocess.Popen') as launch:
            # When: explicit start reaches the capability inventory gate.
            code, result = job.configured_action('start', self.value, binding, self.path,
                                                 block_started=time.monotonic())
        # Then: rejection precedes root access, launch and history reset.
        self.assertEqual((code, result['status']), (3, 'blocked'))
        self.assertEqual(result['reason'], 'Missing admitted capability originals: installed_adapter_evidence, '
                         'native_storage_proof, publication_capability_proof, runtime_configuration, windows_writer_proof')
        self.assertEqual(result['solverLaunches'], 0)
        self.assertEqual(self.value['budget']['cumulativeSolverCalls'], 4)
        manager.assert_not_called()
        writer.assert_not_called()
        launch.assert_not_called()

    def test_one_cap_zero_usage_reaches_normal_preflight(self) -> None:
        # Given: one requested solver call, no prior calls.
        self.value['budget']['solverCalls'] = 1
        self.path.write_bytes(contracts.encoded(self.value))
        # When: start follows the ordinary unconfigured path.
        code, result = job.execute('start', self.path)
        # Then: missing hardware blocks it, rather than a false budget refusal.
        self.assertEqual(code, 3)
        self.assertTrue(result['contractValid'])
        self.assertEqual(result['solverLaunches'], 0)
        (self.root / 'observed.json').write_bytes(contracts.encoded(result))

    def test_self_approved_configured_start_blocks_before_runtime_side_effects(self) -> None:
        # Given: a complete, hash-consistent binding and job-supplied approval.
        self.value['budget'].update(solverCalls=1, cumulativeSolverCalls=4)
        with patch.dict(os.environ, LOCALAPPDATA=str(self.root)):
            prepared = test_job.ConfiguredPreparationTests()
            prepared.root, prepared.path, prepared.value = self.root, self.path, self.value
            binding, binding_art = prepared.binding()
            Path(binding['windowsRoot']).mkdir()
            approval = next(a for a in self.value['inputArtifacts'] if a['id'] == binding['approvalRef'])
            authority = json.loads((self.root / approval['path']).read_bytes())
            authority.update(decision='approved', runtimeBindingSha256=binding_art['sha256'])
            raw = contracts.encoded(authority)
            (self.root / approval['path']).write_bytes(raw)
            approval.update(bytes=len(raw), sha256=contracts.digest(raw))
            self.path.write_bytes(contracts.encoded(self.value))
            parsed = contracts.parse_document(self.path.read_bytes(), self.root)
            facts = job.preflight(parsed, self.root, configured=True)
            self.assertEqual(facts['quality'], 'PROPOSED_UNFROZEN; not map eligible; scientific unvalidated')
            job.validate_runtime_authorization(parsed, binding, self.path)
            before = {str(p.relative_to(self.root)): p.read_bytes()
                      for p in self.root.rglob('*') if p.is_file()}
            with patch.object(job, 'inspect_runtime', return_value={
                    'contractExit': 3, 'reason': 'RED sentinel intercepted runtime inspection'}) as inspect, \
                    patch.object(job, 'claim') as claim, \
                    patch.object(job, 'LogicalWriter') as writer, \
                    patch('subprocess.Popen', side_effect=AssertionError('unexpected process launch')) as launch:
                # When: the actual public service dispatch receives explicit start.
                code, result = job.execute('start', self.path)
            after = {str(p.relative_to(self.root)): p.read_bytes()
                     for p in self.root.rglob('*') if p.is_file()}
        (self.root / 'authority-gate-observed.json').write_bytes(contracts.encoded({
            'exit': code, 'report': result, 'inspectCalls': inspect.call_count,
            'claimCalls': claim.call_count, 'writerCalls': writer.call_count,
            'launchCalls': launch.call_count, 'filesUnchanged': before == after}))
        # Then: a self-supplied approved artifact never enables protected runtime.
        inspect.assert_not_called()
        claim.assert_not_called()
        writer.assert_not_called()
        launch.assert_not_called()
        self.assertEqual((code, result['status'], result['solverLaunches']), (3, 'blocked', 0))
        self.assertEqual(result['reason'], 'Missing admitted capability originals: native_storage_proof, '
                         'publication_capability_proof, runtime_configuration, windows_writer_proof')
        self.assertIsNot(result.get('executionVerified'), True)
        self.assertNotEqual(result.get('execution'), 'complete')
        self.assertEqual(after, before)
        self.assertEqual(self.value['budget']['cumulativeSolverCalls'], 4)

    def test_one_cap_preserves_prior_block_usage_at_configured_dispatch(self) -> None:
        # Given: cumulative calls are history, not the current block request.
        self.value['budget'].update(solverCalls=1, cumulativeSolverCalls=4)
        self.path.write_bytes(contracts.encoded(self.value))
        with patch.object(job.linux_job, 'runtime_binding', return_value={'fixture': True}), \
                patch.object(job, 'preflight', return_value={}), \
                patch.object(job, 'configured_action', return_value=(3, {'status': 'blocked'})) as manager:
            # When: the configured route is reached without a real manager.
            code, _ = job.execute('start', self.path)
        # Then: the unchanged cumulative history reaches that route.
        self.assertEqual(code, 3)
        self.assertEqual(manager.call_args.args[1]['budget']['cumulativeSolverCalls'], 4)
        self.assertEqual(json.loads(self.path.read_bytes())['budget']['cumulativeSolverCalls'], 4)
