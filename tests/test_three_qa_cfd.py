"""Reject stale or misleading Task20 preparation evidence after real preparation."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -m unittest tests.test_three_qa_cfd.
from __future__ import annotations

import json
import unittest

from tools import three_qa as qa, three_qa_cfd as cfd
from tools.cfd.task20_preparation import prepare_bundle
from tools.cfd.tests import test_task20_preparation as preparation


class SelectionTests(unittest.TestCase):
    def test_transport_scope_refusals_are_in_failure_selection(self) -> None:
        selected = set(cfd.test_names('failure'))
        self.assertIn(
            'tools.cfd.tests.test_task20_final_accounting.FinalAccountingTests.'
            'test_transport_claims_cannot_substitute_kernel_scope', selected)
        self.assertIn(
            'tools.cfd.tests.test_task20_corrections.CorrectionTests.'
            'test_manager_keeps_forged_transport_coverage_incomplete', selected)
        self.assertIn(
            'tools.cfd.tests.test_task20_final_accounting.FinalAccountingTests.'
            'test_kernel_reader_refuses_incomplete_or_ambiguous_counters', selected)
        self.assertIn(
            'tools.cfd.tests.test_task20_corrections.CorrectionTests.'
            'test_wait4_observation_consumes_the_original_manager_grant', selected)
        self.assertIn(
            'tools.cfd.tests.test_task20_corrections.CorrectionTests.'
            'test_manager_rejects_pipe_eof_without_finish_after_launcher_exit', selected)
        self.assertIn(
            'tools.cfd.tests.test_task20_corrections.CorrectionTests.'
            'test_manager_rejects_stderr_over_original_grant_before_spool', selected)
        self.assertIn(
            'tools.cfd.tests.test_task20_maintenance.MaintenanceTests.'
            'test_malformed_probe_report_preserves_original_owner_for_rollback', selected)
        for name in ('test_manager_rejects_extra_native_output_after_finish',
                     'test_manager_honors_cancel_while_draining_launcher_tail',
                     'test_manager_rejects_lost_lease_during_launcher_tail',
                     'test_manager_rejects_over_budget_stderr_after_native_finish',
                     'test_manager_rejects_partial_hello_eof',
                     'test_manager_rejects_oversized_hello',
                     'test_manager_rejects_early_stderr_over_original_grant',
                     'test_manager_preserves_original_deadline_before_hello',
                     'test_manager_prioritizes_buffered_cancel_before_buffered_hello',
                     'test_manager_clamps_prehello_cancel_to_original_deadline',
                     'test_manager_accepts_prehello_cancel_without_deadline_frame',
                     'test_manager_rejects_stale_prehello_cancel',
                     'test_manager_rejects_unexpected_prehello_control',
                     'test_manager_rejects_prehello_control_eof_and_overflow',
                     'test_manager_stops_owned_unit_on_root_handover_failure',
                     'test_manager_checks_original_stop_when_launcher_already_exited',
                     'test_manager_does_not_retry_failed_startup_stop',
                     'test_manager_does_not_stop_unit_when_hello_identity_mismatches',
                     'test_manager_rejects_cancel_queued_after_root_binding',
                     'test_manager_rejects_cancel_queued_during_origin_persistence',
                     'test_manager_stops_owned_unit_on_stale_root_binding',
                     'test_manager_rejects_replayed_root_binding_before_native_ready',
                     'test_manager_checks_original_stop_on_invalid_tail_after_launcher_exit',
                     'test_manager_rejects_malformed_active_lease_before_refresh',
                     'test_manager_rejects_malformed_active_cancel_before_forwarding',
                     'test_newline_after_frame_limit_is_overflow'):
            self.assertIn('tools.cfd.tests.test_task20_corrections.CorrectionTests.' + name, selected)

    def test_unread_launcher_tail_is_in_happy_selection(self) -> None:
        selected = set(cfd.test_names('happy'))
        for name in ('test_manager_drains_unread_pipe_after_launcher_exit',
                     'test_exact_limit_frame_with_following_partial_frame_is_not_overflow',
                     'test_manager_stops_selecting_stderr_after_eof',
                     'test_manager_spools_and_precharges_stderr_before_eof',
                     'test_manager_drains_stderr_before_publishing_native_finish'):
            self.assertIn('tools.cfd.tests.test_task20_corrections.CorrectionTests.' + name, selected)

    def test_landlock_control_software_checks_are_selected_without_kernel_skips(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_landlock.LeaseEntryTests.'
        self.assertIn(prefix + 'test_lease_starts_only_after_confinement_and_is_closed', happy)
        self.assertIn(prefix + 'test_snapshot_copies_exact_input_when_control_stays_valid', happy)
        self.assertIn(prefix + 'test_solver_ack_can_arrive_while_slot_record_is_persisting', happy)
        for name in ('test_unstarted_lease_is_not_valid_and_can_be_closed',
                     'test_ready_preserves_buffered_cancel_for_preflight',
                     'test_fragmented_buffered_cancel_is_consumed_before_start',
                     'test_fragmented_control_frame_cannot_extend_existing_lease',
                     'test_early_solver_ack_does_not_preload_future_authorization',
                     'test_solver_ack_cannot_authorize_after_reader_failure',
                     'test_lease_loss_during_program_verification_prevents_launch',
                     'test_lease_loss_after_log_open_prevents_launch',
                     'test_expired_solver_ack_consumes_slot_without_launch',
                     'test_reader_start_failure_is_explicit_and_unstarted_reader_closes',
                     'test_dead_or_cancelled_reader_cannot_be_a_valid_lease',
                     'test_rejected_confinement_closes_without_starting_lease',
                     'test_preflight_cancellation_precedes_confinement',
                     'test_snapshot_stops_before_writing_next_chunk_on_cancellation'):
            self.assertIn(prefix + name, failure)
        self.assertIn('tools.cfd.tests.test_linux_output_binding.OutputBindingTests.'
                      'test_self_reported_monotone_flag_does_not_create_positive_history', failure)
        self.assertFalse(any('LandlockKernelTests' in name for name in happy | failure))


class PreparationEvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = preparation.PreparationTests()
        self.fixture.setUp()
        self.request = self.fixture.root / 'request.json'
        qa.write_json(self.request, self.fixture.request)
        self.bundle = self.fixture.root / 'bundle'
        prepare_bundle(self.request, self.bundle)
        context = self.fixture.root / 'context.json'
        qa.write_json(context, {'checkoutRoot': str(qa.ROOT), 'evidenceRoot': str(self.fixture.root.resolve())})
        self.runner = qa.Runner(context, 20, 'adapter-unit')

    def test_actual_prepared_bundle_is_accepted_without_runtime_claim(self) -> None:
        # Given real prepared files; When read back; Then actual comparisons pass.
        cfd.check_preparation(self.runner, self.request, self.bundle)
        observed = json.loads((self.bundle / 'qa-observations.json').read_bytes())
        self.assertFalse(observed['actualRuntimeProof'])
        self.assertEqual(observed['request']['sha256'], qa.identity(self.request)['sha256'])
        self.assertTrue(all(row['passed'] for row in self.runner.report['assertions']))

    def test_missing_source_is_rejected_after_actual_preparation(self) -> None:
        # Given actual preparation; When a manifest entry disappears; Then reject.
        path = self.bundle / 'source-dependency-manifest.json'
        manifest = json.loads(path.read_bytes())
        manifest['source'].pop()
        qa.write_json(path, manifest)
        with self.assertRaises(qa.QaError):
            cfd.check_preparation(self.runner, self.request, self.bundle)

    def test_changed_request_is_rejected_after_actual_preparation(self) -> None:
        # Given pinned request bytes; When replaced; Then the real reader rejects.
        request = json.loads(self.request.read_bytes())
        request['workload']['fileCount'] += 1
        qa.write_json(self.request, request)
        with self.assertRaises(qa.QaError):
            cfd.check_preparation(self.runner, self.request, self.bundle)

    def test_prepared_document_cannot_claim_runtime_ready(self) -> None:
        # Given actual preparation; When readiness is forged; Then no software PASS.
        path = self.bundle / 'owned-apply-rollback.json'
        document = json.loads(path.read_bytes())
        document['runtimeReady'] = True
        qa.write_json(path, document)
        with self.assertRaises(qa.QaError):
            cfd.check_preparation(self.runner, self.request, self.bundle)


if __name__ == '__main__':
    unittest.main()
