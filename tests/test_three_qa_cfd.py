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
            'tools.cfd.tests.test_task20_seal_origin.SealOriginIdentityTests.'
            'test_owner_change_is_rejected_by_real_observation_builder', selected)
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
                     'test_manager_stops_owned_unit_when_origin_recheck_fails',
                     'test_manager_rejects_mismatched_origin_precharge_ack',
                     'test_manager_observes_cancel_before_origin_precharge_ack',
                     'test_manager_observes_cancel_queued_after_origin_precharge_ack',
                     'test_manager_rejects_mismatched_origin_write_count',
                     'test_manager_rejects_mismatched_payload_precharge_ack',
                     'test_manager_observes_cancel_before_or_after_payload_precharge_ack',
                     'test_manager_rejects_mismatched_payload_write_count',
                     'test_manager_does_not_stop_unit_when_hello_identity_mismatches',
                     'test_manager_rejects_cancel_queued_after_root_binding',
                     'test_manager_rejects_cancel_queued_during_origin_persistence',
                     'test_manager_stops_owned_unit_on_stale_root_binding',
                     'test_manager_rejects_replayed_root_binding_before_native_ready',
                     'test_manager_checks_original_stop_on_invalid_tail_after_launcher_exit',
                     'test_manager_rejects_malformed_active_lease_before_refresh',
                     'test_manager_rejects_malformed_active_cancel_before_forwarding',
                     'test_manager_preserves_unknown_unit_when_first_identity_read_fails',
                     'test_manager_preserves_unknown_unit_when_launcher_binding_fails',
                     'test_manager_marks_stop_deadline_without_empty_proof_unknown',
                     'test_manager_marks_stop_io_failure_without_empty_proof_unknown',
                     'test_manager_marks_launcher_wait_timeout_after_stop_unknown',
                     'test_newline_after_frame_limit_is_overflow'):
            self.assertIn('tools.cfd.tests.test_task20_corrections.CorrectionTests.' + name, selected)

    def test_unread_launcher_tail_is_in_happy_selection(self) -> None:
        selected = set(cfd.test_names('happy'))
        for name in ('test_manager_drains_unread_pipe_after_launcher_exit',
                     'test_exact_limit_frame_with_following_partial_frame_is_not_overflow',
                     'test_manager_persists_the_precharged_origin_before_native_ready',
                     'test_manager_persists_payload_only_after_exact_precharge_ack',
                     'test_manager_stops_selecting_stderr_after_eof',
                     'test_manager_spools_and_precharges_stderr_before_eof',
                     'test_manager_drains_stderr_before_publishing_native_finish'):
            self.assertIn('tools.cfd.tests.test_task20_corrections.CorrectionTests.' + name, selected)

    def test_origin_precharge_host_protocol_checks_are_selected(self) -> None:
        prefix = 'tools.cfd.tests.test_task20_origin_ack_host.OriginAckHostTests.'
        self.assertIn(prefix + 'test_host_ack_follows_durable_origin_charge_and_event',
                      set(cfd.test_names('happy')))
        failure = set(cfd.test_names('failure'))
        for name in ('test_host_rejects_unbound_replayed_or_mismatched_origin',
                     'test_host_does_not_ack_failed_origin_event_write',
                     'test_host_does_not_ack_after_cancellation'):
            self.assertIn(prefix + name, failure)

    def test_payload_precharge_host_protocol_checks_are_selected(self) -> None:
        prefix = 'tools.cfd.tests.test_task20_payload_ack_host.PayloadAckHostTests.'
        happy = set(cfd.test_names('happy'))
        for name in ('test_host_ack_follows_durable_payload_charge_and_event',
                     'test_host_can_ack_diagnostic_payload_without_native_finish'):
            self.assertIn(prefix + name, happy)
        failure = set(cfd.test_names('failure'))
        for name in ('test_host_rejects_unbound_replayed_or_mismatched_payload',
                     'test_host_does_not_ack_failed_payload_or_finish_event_write',
                     'test_host_does_not_ack_after_cancellation'):
            self.assertIn(prefix + name, failure)

    def test_stderr_precharge_host_protocol_checks_are_selected(self) -> None:
        prefix = 'tools.cfd.tests.test_task20_stderr_ack_host.StderrAckHostTests.'
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual(happy & methods, {prefix + 'test_ack_follows_durable_charge_and_event_for_each_chunk'})
        self.assertEqual(failure & methods, methods - happy)
        self.assertFalse(happy & failure)

    def test_manager_helper_admission_checks_are_selected(self) -> None:
        prefix = 'tools.cfd.tests.test_task20_manager_helpers.ManagerHelperAdmissionTests.'
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual(happy & methods, {prefix + 'test_declared_helper_descriptor_is_separate_from_native_mounts',
                                           prefix + 'test_helper_descriptor_is_bound_to_runtime_configuration_artifact',
                                           prefix + 'test_injected_unit_query_uses_callback_without_subprocess',
                                           prefix + 'test_forwarded_control_frames_charge_transport_and_host_copy',
                                           prefix + 'test_native_log_exports_charge_manager_transport_and_decoded_copy',
                                           prefix + 'test_owned_stop_checks_nested_original_groups_before_confirming_empty'})
        self.assertEqual(failure & methods, methods - happy)
        self.assertIn(prefix + 'test_owned_stop_rejects_cgroup_replaced_during_signal_or_readback', failure)
        self.assertIn(prefix + 'test_owned_stop_rejects_ambiguous_cgroup_populated_counter', failure)
        self.assertIn(prefix + 'test_owned_stop_readback_crossing_deadline_cannot_claim_empty', failure)
        self.assertIn(prefix + 'test_unit_query_rejects_malformed_or_ambiguous_properties_before_pid_read', failure)
        self.assertIn(prefix + 'test_unit_query_rejects_incomplete_ambiguous_credentials_and_reused_birth', failure)
        self.assertIn(prefix + 'test_unit_query_rejects_allow_list_containing_denied_calls', failure)
        self.assertFalse(happy & failure)

    def test_cleanup_inspection_checks_are_in_matching_selections(self) -> None:
        prefix = 'tools.cfd.tests.test_task20_cleanup_inspection.CleanupInspectionTests.'
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual(happy & methods, {prefix + 'test_empty_original_tree_with_nested_group_is_observed'})
        self.assertEqual(failure & methods, methods - happy)
        self.assertIn(prefix + 'test_public_cleanup_fails_before_unbounded_stdin_and_unowned_query', failure)
        self.assertIn(prefix + 'test_public_cleanup_exits_while_the_original_input_pipe_remains_open', failure)
        self.assertIn(prefix + 'test_unaccounted_query_and_missing_original_deadline_are_blocked', failure)
        self.assertIn(prefix + 'test_malformed_owner_identity_cannot_authorize_empty_cleanup', failure)
        self.assertIn(prefix + 'test_unreadable_original_group_cannot_prove_cleanup', failure)
        self.assertIn(prefix + 'test_replaced_or_disappeared_original_during_events_read_is_not_empty_proof', failure)
        self.assertIn(prefix + 'test_cutoff_crossed_during_events_read_is_not_empty_proof', failure)
        self.assertIn(prefix + 'test_cancellation_during_events_read_is_not_empty_proof', failure)
        self.assertIn('tools.cfd.tests.test_task20_authority_seal.NativeProtectedReaderTests.'
                      'test_native_reader_blocks_unaccounted_cleanup_before_authority', failure)
        self.assertFalse(happy & failure)

    def test_manager_helper_protocol_checks_are_selected_without_platform_skips(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_helper_protocol.'
        suites = ('HelperProtocolTests', 'HelperDispatchTests')
        methods = {case.id() for suite in suites
                   for case in unittest.defaultTestLoader.loadTestsFromName(prefix + suite)}
        self.assertEqual(happy & methods, {
            prefix + 'HelperProtocolTests.test_complete_helper_records_charged_spools_and_bound_wait4',
            prefix + 'HelperProtocolTests.test_segmented_client_commits_exact_originals_and_wait4',
            prefix + 'HelperDispatchTests.test_host_records_precharge_and_commit_before_each_ack',
        })
        self.assertEqual(failure & methods, methods - happy)
        self.assertFalse(happy & failure)
        self.assertFalse(any(prefix + name in selected for selected in happy | failure
                             for name in ('HelperSpoolLinuxTests', 'HelperRealPipeTests')))

    def test_helper_cleanup_deadlines_are_in_failure_selection(self) -> None:
        selected = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_corrections.CorrectionTests.'
        self.assertIn(prefix + 'test_manager_cleanup_helper_uses_tightened_deadline_before_commit', selected)
        self.assertIn(prefix + 'test_manager_cleanup_stderr_ack_uses_tightened_deadline', selected)

    def test_inspector_helper_protocol_checks_are_in_matching_selections(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_helper_protocol.'
        suites = ('InspectorHelperLedgerTests', 'InspectorHelperHostTests')
        methods = {case.id() for suite in suites
                   for case in unittest.defaultTestLoader.loadTestsFromName(prefix + suite)}
        self.assertEqual(happy & methods, {
            prefix + 'InspectorHelperLedgerTests.test_inspector_helper_accepts_bound_cleanup_and_accounts_originals',
            prefix + 'InspectorHelperHostTests.test_inspector_host_records_helper_originals_before_each_ack',
        })
        self.assertEqual(failure & methods, methods - happy)
        self.assertFalse(happy & failure)
        self.assertIn(prefix + 'InspectorHelperHostTests.'
                      'test_inspector_host_retains_charges_and_sends_no_ack_after_cancel', failure)
        for name in ('test_inspector_host_forwards_original_cancel_deadline_without_ack',
                     'test_inspector_host_refuses_success_when_cancel_delivery_or_claim_is_unknown',
                     'test_inspector_host_does_not_send_cancel_after_uncertain_ack'):
            self.assertIn(prefix + 'InspectorHelperHostTests.' + name, failure)

    def test_inspector_ack_and_query_checks_are_in_matching_selections(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_inspector_control.'
        suites = ('InspectorAckRouterTests', 'InspectorGuestQueryTests', 'InspectorHelperStrategyTests')
        methods = {case.id() for suite in suites
                   for case in unittest.defaultTestLoader.loadTestsFromName(prefix + suite)}
        self.assertEqual(happy & methods, {
            prefix + 'InspectorAckRouterTests.test_matching_helper_ack_during_send_is_delivered_once',
            prefix + 'InspectorGuestQueryTests.test_both_native_checks_use_one_pinned_accounted_query',
        })
        self.assertEqual(failure & methods, methods - happy)
        self.assertFalse(happy & failure)
        self.assertIn(prefix + 'InspectorAckRouterTests.'
                      'test_cancel_deadline_only_shrinks_active_query_stop_window', failure)
        self.assertIn(prefix + 'InspectorAckRouterTests.'
                      'test_untrusted_cancel_deadline_cannot_change_original_stop_bound', failure)
        self.assertIn(prefix + 'InspectorAckRouterTests.'
                      'test_control_read_failure_unblocks_only_the_active_query', failure)
        self.assertIn(prefix + 'InspectorHelperStrategyTests.'
                      'test_direct_stop_requires_one_original_cancellation_strategy_before_launch', failure)

    def test_external_helper_inventory_bounds_are_in_happy_selection(self) -> None:
        selected = set(cfd.test_names('happy'))
        prefix = 'tools.cfd.tests.test_task20_preparation.PreparationTests.'
        self.assertIn(prefix + 'test_external_inventory_contains_helper_and_seal_original_bounds', selected)
        self.assertIn(prefix + 'test_shared_spool_directory_bound_covers_all_small_grant_distributions', selected)

    def test_segmented_helper_transactions_are_in_matching_selections(self) -> None:
        prefix = 'tools.cfd.tests.test_task20_helper_protocol.HelperProtocolTests.'
        self.assertIn(prefix + 'test_segmented_client_commits_exact_originals_and_wait4',
                      set(cfd.test_names('happy')))
        failure = set(cfd.test_names('failure'))
        self.assertIn(prefix + 'test_segmented_commit_rejects_replay_gap_and_inode_reuse_before_birth', failure)
        self.assertIn(prefix + 'test_lost_later_segment_ack_keeps_full_precharge_and_partial_host_state', failure)
        self.assertIn(prefix + 'test_bad_segment_history_never_sends_a_commit', failure)

    def test_checked_helper_log_boundaries_are_in_failure_selection(self) -> None:
        selected = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_runtime.AccountingTests.'
        for name in ('test_checked_append_preserves_charge_and_stops_at_each_boundary',
                     'test_checked_log_operation_does_not_charge_after_writer_lock_wait',
                     'test_checked_log_operation_does_not_charge_after_journal_lock_wait',
                     'test_checked_append_retains_charge_without_target_after_target_lock_wait',
                     'test_started_transaction_stops_after_cutoff_and_keeps_pending'):
            self.assertIn(prefix + name, selected)
        prefix = 'tools.cfd.tests.test_task20_live_read_deadline.LiveReadDeadlineTests.'
        for name in ('test_writer_reservation_flush_crossing_cutoff_does_not_create_target',
                     'test_writer_identity_fstat_crossing_cutoff_does_not_write_reservation',
                     'test_writer_data_write_crossing_cutoff_keeps_partial_without_commit',
                     'test_writer_commit_flush_crossing_cutoff_does_not_report_success',
                     'test_writer_directory_creation_crossing_cutoff_keeps_only_created_parent',
                     'test_writer_target_open_crossing_cutoff_closes_empty_original',
                     'test_stream_flush_crossing_cutoff_does_not_start_platform_sync'):
            self.assertIn(prefix + name, selected)
        self.assertIn('tools.cfd.tests.test_task20_host_precharge_deadline.HostPrechargeBoundaryTests.'
                      'test_shortened_deadline_prevents_new_precharge_in_every_stream', selected)

    def test_shared_log_views_and_recovery_are_in_failure_selection(self) -> None:
        selected = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_runtime.AccountingTests.'
        for name in ('test_existing_view_cannot_allocate_a_second_grant',
                     'test_existing_view_uses_current_spend_before_charge',
                     'test_existing_view_replays_charge_committed_before_writer_exception',
                     'test_existing_view_cannot_reallocate_after_first_grant_committed_then_raised',
                     'test_existing_writer_rejects_different_original_log_limit',
                     'test_wrong_limit_on_reopened_writer_does_not_replace_original_grant',
                     'test_new_view_detects_changed_original_journal_bytes',
                     'test_snapshot_detects_changed_original_journal_bytes',
                     'test_snapshot_rejects_replaced_original_with_identical_bytes',
                     'test_replay_streams_a_committed_log_journal_larger_than_one_mib',
                     'test_replay_rejects_an_incomplete_last_journal_line',
                     'test_snapshot_stops_journal_replay_after_deadline',
                     'test_log_counters_are_snapshots_not_mutable_grant_state',
                     'test_snapshot_rejects_pending_writer',
                     'test_two_views_cannot_concurrently_allocate_two_splits',
                     'test_two_views_cannot_concurrently_spend_the_same_remaining_grant',
                     'test_waiting_for_other_view_cannot_restart_deadline',
                     'test_snapshot_cannot_succeed_after_waiting_past_deadline',
                     'test_snapshot_cannot_succeed_after_waiting_for_writer_past_deadline'):
            self.assertIn(prefix + name, selected)
        self.assertIn('tools.cfd.tests.test_task20_maintenance.MaintenanceTests.'
                      'test_cancel_after_log_snapshot_prevents_initialization_reservation', selected)
        self.assertIn('tools.cfd.tests.test_task20_maintenance.MaintenanceTests.'
                      'test_expired_initialization_reservation_does_not_start_write', selected)

    def test_writer_recovery_and_inspection_deadlines_are_in_matching_selections(self) -> None:
        failure = set(cfd.test_names('failure'))
        happy = set(cfd.test_names('happy'))
        reopen = 'tools.cfd.tests.test_task20_reopen_deadline.ReopenDeadlineTests.'
        for name in ('test_journal_replay_stops_after_header_parse_crosses_deadline',
                     'test_artifact_replay_stops_after_first_late_chunk',
                     'test_artifact_replay_observes_a_shortened_original_deadline',
                     'test_empty_artifact_open_crossing_deadline_does_not_start_read',
                     'test_empty_artifact_close_crossing_deadline_does_not_scan_directory',
                     'test_publication_replay_stops_after_first_late_event',
                     'test_changed_publication_bytes_are_rejected_before_interpretation',
                     'test_directory_enumeration_stops_after_first_late_entry',
                     'test_held_service_original_is_read_in_deadline_bounded_chunks',
                     'test_reopen_rejects_replaced_committed_inode_even_if_bytes_match'):
            self.assertIn(reopen + name, failure)
        self.assertIn(reopen + 'test_reopen_with_original_deadline_preserves_committed_state', happy)
        inspect = 'tools.cfd.tests.test_task20_inspect_deadline.InspectDeadlineTests.'
        for name in ('test_empty_original_open_crossing_cutoff_does_not_read',
                     'test_empty_original_eof_crossing_cutoff_cannot_succeed',
                     'test_original_close_crossing_cutoff_cannot_succeed',
                     'test_control_callback_is_never_called_while_writer_mutex_is_held',
                     'test_explicit_deadline_stops_after_first_late_chunk',
                     'test_waiting_for_writer_polls_original_cutoff',
                     'test_changed_writer_version_between_chunks_is_rejected'):
            self.assertIn(inspect + name, failure)
        self.assertIn(inspect + 'test_control_callback_can_write_a_different_original_between_chunks', happy)

    def test_claim_release_deadlines_are_in_matching_selections(self) -> None:
        failure = set(cfd.test_names('failure'))
        happy = set(cfd.test_names('happy'))
        prefix = 'tools.cfd.tests.test_task20_claim_release_deadline.ClaimReleaseDeadlineTests.'
        for name in ('test_release_intent_flush_crossing_cutoff_does_not_create_target',
                     'test_claim_close_crossing_cutoff_does_not_move_original',
                     'test_moved_claim_readback_crossing_cutoff_preserves_unknown_outcome',
                     'test_final_receipt_crossing_cutoff_is_not_reported_successful'):
            self.assertIn(prefix + name, failure)
        self.assertIn(prefix + 'test_timely_claim_release_preserves_original_inode_and_receipt', happy)

    def test_wait4_deadlines_are_in_matching_selections(self) -> None:
        failure = set(cfd.test_names('failure'))
        happy = set(cfd.test_names('happy'))
        prefix = 'tools.cfd.tests.test_task20_wait4_deadline.Wait4DeadlineTests.'
        for name in ('test_expired_deadline_rejects_even_an_already_reaped_child',
                     'test_wait4_crossing_original_deadline_retains_receipt_but_is_not_success',
                     'test_poll_does_not_reap_an_expired_child',
                     'test_poll_crossing_deadline_retains_receipt_but_is_not_success',
                     'test_nonexiting_poll_crossing_deadline_does_not_return_live',
                     'test_poll_does_not_report_old_receipt_after_deadline',
                     'test_shortening_during_wait_is_observed_before_another_wait4_poll',
                     'test_wait_respects_shorter_timeout_after_a_late_poll'):
            self.assertIn(prefix + name, failure)
        for name in ('test_zero_timeout_is_one_nonblocking_poll_inside_original_deadline',
                     'test_future_tightening_bounds_next_wait_and_allows_timely_exit'):
            self.assertIn(prefix + name, happy)
        self.assertIn('tools.cfd.tests.test_task20_corrections.CorrectionTests.'
                      'test_manager_launcher_wait4_shares_original_dynamic_stop_deadline', failure)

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

    def test_linux_only_lease_pipe_methods_are_not_selected(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        selected = happy | failure
        prefix = 'tools.cfd.tests.test_task20_landlock.LeaseEntryTests.'
        linux_only = {prefix + name for name in (
            'test_late_lease_cannot_revive_live_reader',
            'test_timely_leases_keep_live_reader_valid',
            'test_replayed_solver_ack_invalidates_live_reader',
            'test_solver_ack_wait_uses_remaining_lease',
            'test_solver_ack_wait_does_not_restart_lease_after_persistence',
            'test_solver_ack_wait_uses_reserved_solver_deadline',
            'test_solver_ack_wait_wakes_on_cancel',
            'test_solver_ack_wait_wakes_on_control_failure',
            'test_solver_ack_wait_accepts_timely_renewal',
            'test_solver_ack_wait_keeps_fixed_timeout_during_renewals')}
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual(methods & linux_only, linux_only)
        self.assertEqual(selected & linux_only, set())
        self.assertEqual(selected & methods, methods - linux_only)
        self.assertFalse(happy & failure)

    def test_selected_methods_are_not_statically_skipped_on_this_platform(self) -> None:
        selected = cfd.test_names('happy') + cfd.test_names('failure')
        def leaves(suite):
            for case in suite:
                if isinstance(case, unittest.TestSuite):
                    yield from leaves(case)
                else:
                    yield case
        suite = unittest.defaultTestLoader.loadTestsFromNames(selected)
        skipped = [case.id() for case in leaves(suite)
                   if getattr(case, '__unittest_skip__', False)
                   or getattr(getattr(case, case._testMethodName), '__unittest_skip__', False)]
        self.assertEqual(skipped, [])

    def test_buffered_private_frame_deadlines_are_selected_without_pipe_skip(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_private_deadline.PrivateFrameDeadlineTests.'
        self.assertIn(prefix + 'test_timely_buffered_frames_are_consumed_in_order', happy)
        self.assertIn(prefix + 'test_timely_partial_writes_keep_exact_frame_order', happy)
        for name in ('test_expired_buffered_frame_is_not_delivered',
                     'test_interrupted_buffered_frame_is_not_delivered',
                     'test_frame_is_not_delivered_if_parsing_consumes_deadline',
                     'test_frame_is_not_delivered_if_reader_stops_during_parse',
                     'test_expired_readiness_does_not_start_a_private_write',
                     'test_write_finishing_at_deadline_is_not_reported_successful',
                     'test_expired_partial_write_has_no_following_fragment',
                     'test_waiting_private_write_pulses_cancellation_without_writing',
                     'test_cancel_after_private_write_does_not_send_another_fragment'):
            self.assertIn(prefix + name, failure)
        for name in ('test_real_pipe_second_frame_cannot_outlive_deadline',
                     'test_real_pipe_readiness_after_deadline_does_not_send',
                     'test_real_pipe_write_after_deadline_is_not_success'):
            self.assertNotIn(prefix + name, happy | failure)

    def test_maintenance_cancel_contracts_are_selected_without_linux_pipe_skip(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_maintenance_cancel.MaintenanceCancellationTests.'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        linux_only = {prefix + 'test_real_private_pipe_carries_only_deadline_valid_replies',
                      prefix + 'test_blocked_reply_observes_cancel_before_sending_any_frame'}
        self.assertTrue(linux_only <= methods)
        self.assertEqual((happy | failure) & methods, methods - linux_only)
        self.assertEqual(happy & methods, {
            prefix + 'test_verification_time_is_inside_first_cancel_grace',
            prefix + 'test_cancel_never_extends_an_earlier_original_end',
            prefix + 'test_owner_validation_time_is_inside_received_cancel_grace',
            prefix + 'test_repeated_cancel_during_cleanup_keeps_first_deadline'})
        self.assertEqual(failure & methods, methods - linux_only - happy)
        self.assertFalse(any('UnownedStartupTests' in name for name in happy | failure))

    def test_maintenance_log_deadline_boundaries_are_in_failure_selection(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        suite = 'tools.cfd.tests.test_task20_maintenance_cancel.MaintenanceLogDeadlineTests'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(suite)}
        self.assertGreaterEqual(len(methods), 5)
        self.assertEqual(failure & methods, methods)
        self.assertFalse(happy & methods)

    def test_host_transport_log_deadline_boundaries_are_in_failure_selection(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        suite = 'tools.cfd.tests.test_task20_host_write_cancel.HostTransportLogDeadlineTests'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(suite)}
        self.assertGreaterEqual(len(methods), 6)
        self.assertEqual(failure & methods, methods)
        self.assertFalse(happy & methods)

    def test_host_precharge_boundaries_are_in_failure_selection(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        suite = 'tools.cfd.tests.test_task20_host_precharge_deadline.HostPrechargeBoundaryTests'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(suite)}
        self.assertGreaterEqual(len(methods), 3)
        self.assertEqual(failure & methods, methods)
        self.assertFalse(happy & methods)

    def test_native_log_precharge_segments_and_export_binding_are_selected(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        suites = (
            'tools.cfd.tests.test_task20_native_ack.NativeLogLedgerTests',
            'tools.cfd.tests.test_task20_native_spool.NativeSpoolTests',
            'tools.cfd.tests.test_task20_native_export_binding.NativeExportHostTests',
            'tools.cfd.tests.test_task20_native_export_binding.NativeExportReadbackTests',
        )
        methods = {case.id() for suite in suites
                   for case in unittest.defaultTestLoader.loadTestsFromName(suite)}
        expected_happy = {
            suites[0] + '.test_journal_and_stage_precharges_share_one_sequence_and_grant',
            suites[1] + '.test_exact_boundaries_split_and_reassemble_without_renaming',
            suites[1] + '.test_empty_stream_has_one_original_empty_segment',
            suites[1] + '.test_sync_retains_open_segment_for_later_journal_records',
            suites[2] + '.test_interleaved_precharges_match_exported_bytes_across_segments',
        }
        self.assertEqual(happy & methods, expected_happy)
        self.assertEqual(failure & methods, methods - expected_happy)
        self.assertFalse(happy & failure)
        self.assertFalse(any('NativeLeaseLogAckTests' in name for name in happy | failure))
        prefix = 'tools.cfd.tests.test_linux_output_binding.OutputBindingTests.'
        for name in ('test_segmented_mesh_streams_are_parsed_and_exported_in_order',
                     'test_ready_session_precharges_journal_before_stages_and_exports_late_records',
                     'test_native_precharge_completes_before_each_segment_write'):
            self.assertIn(prefix + name, happy)
        for name in ('test_failed_native_precharge_preserves_empty_segment_and_stops_pipeline',
                     'test_ready_session_grant_exhaustion_preserves_empty_journal',
                     'test_journal_sync_failure_cannot_append_a_new_stage_record',
                     'test_changed_journal_segment_cannot_be_exported_as_original',
                     'test_extra_journal_segment_prevents_inventory_seal',
                     'test_unregistered_native_log_is_not_exported_or_completed',
                     'test_unregistered_native_log_directory_is_not_exported_or_completed',
                     'test_late_unregistered_native_log_prevents_completion',
                     'test_unregistered_log_appearing_during_journal_export_prevents_completion',
                     'test_ready_snapshot_log_cannot_acquire_unprecharged_bytes',
                     'test_expired_first_log_open_does_not_create_second_stream_or_launch_stage',
                     'test_expired_journal_write_is_retained_without_emitting_stage_event',
                     'test_cancel_after_mesh_stdout_read_prevents_stderr_read_and_solver_reservation',
                     'test_changed_mesh_segment_is_rejected_before_solver',
                     'test_changed_segment_after_parsing_cannot_be_exported_as_original'):
            self.assertIn(prefix + name, failure)

    def test_native_journal_deadlines_are_selected(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        suite = 'tools.cfd.tests.test_task20_native_journal_deadline.NativeJournalDeadlineTests'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(suite)}
        self.assertEqual(happy & methods, {
            suite + '.test_timely_native_journal_appends_in_order',
            suite + '.test_journal_chunks_are_precharged_before_segmented_original_writes',
        })
        self.assertEqual(failure & methods, methods - happy)
        self.assertFalse(happy & failure)

    def test_cancel_cleanup_boundaries_are_selected_without_platform_skips(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_cancel_cleanup_host.'
        methods = {case.id() for suite in ('CleanupHostTests', 'CleanupContextTests')
                   for case in unittest.defaultTestLoader.loadTestsFromName(prefix + suite)}
        self.assertGreaterEqual(len(methods), 8)
        self.assertEqual(failure & methods, methods)
        self.assertFalse(happy & methods)
        self.assertFalse(any(prefix + 'CleanupHostPipeTests.' in name for name in happy | failure))

    def test_live_reader_deadlines_are_in_failure_selection(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        suite = 'tools.cfd.tests.test_task20_live_read_deadline.LiveReadDeadlineTests'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(suite)}
        self.assertGreaterEqual(len(methods), 15)
        self.assertEqual(failure & methods, methods)
        self.assertFalse(happy & methods)

    def test_host_cancel_deadline_boundaries_are_in_failure_selection(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        suite = 'tools.cfd.tests.test_task20_host_cancel_deadline.HostCancelDeadlineTests'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(suite)}
        self.assertGreaterEqual(len(methods), 4)
        self.assertEqual(failure & methods, methods)
        self.assertFalse(happy & methods)

    def test_original_caller_deadlines_are_selected(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_caller_deadline.CallerDeadlineTests.'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual((happy | failure) & methods, methods)
        self.assertEqual(happy & methods, {prefix + 'test_timely_bind_reads_and_records_one_frame'})
        self.assertFalse(happy & failure)

    def test_continuation_deadlines_are_selected_without_windows_claim_skip(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_continue_deadline.ContinueDeadlineTests.'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual((happy | failure) & methods, methods)
        self.assertEqual(happy & methods, {prefix + 'test_timely_child_publication_reaches_original_start'})
        self.assertEqual(failure & methods, methods - happy)
        self.assertFalse(any('ContinueClaimDeadlineTests' in name for name in happy | failure))

    def test_service_observer_contracts_are_selected(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_service_observer.ServiceObserverTests.'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual((happy | failure) & methods, methods)
        self.assertEqual(happy & methods, {prefix + 'test_start_observe_retains_parent'})
        self.assertEqual(failure & methods, methods - happy)
        self.assertFalse(happy & failure)

    def test_observer_abort_deadlines_are_selected(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_observer_abort_deadline.ObserverAbortDeadlineTests.'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual((happy | failure) & methods, methods)
        self.assertEqual(happy & methods, {prefix + 'test_completed_child_without_abort_keeps_the_success_path'})
        self.assertEqual(failure & methods, methods - happy)
        self.assertFalse(any('ServiceObserverWindowsTests' in name for name in happy | failure))

    def test_inspector_control_is_selected_without_linux_pipe_skips(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_inspector_control.InspectorControlTests.'
        self.assertIn(prefix + 'test_no_buffered_control_completes_fixture', happy)
        for name in ('test_buffered_cancel_refuses_before_inspection',
                     'test_buffered_foreign_cancel_refuses_before_inspection',
                     'test_fragmented_buffered_cancel_refuses_before_inspection',
                     'test_cancel_still_in_pipe_refuses_before_inspection',
                     'test_buffered_cancel_deadline_refuses_before_inspection',
                     'test_buffered_cancel_deadline_rejects_invalid_time',
                     'test_buffered_cancel_rejects_extra_fields',
                     'test_unexpected_buffered_control_refuses_before_inspection',
                     'test_queued_cancel_after_inspection_prevents_reply',
                     'test_buffered_cancel_after_reader_stops_prevents_reply',
                     'test_reader_failure_during_shutdown_cannot_be_silenced',
                     'test_control_limit_is_not_relaxed_for_large_replies',
                     'test_invalid_inspector_identity_is_rejected_before_sampling'):
            self.assertIn(prefix + name, failure)
        host_identity = ('tools.cfd.tests.test_task20_owner_identity.OwnerIdentityTests.'
                         'test_seal_originals_reject_numeric_operation_aliases')
        self.assertIn(host_identity, failure)
        self.assertNotIn(host_identity, happy)
        self.assertFalse(any('InspectorControlPipeTests' in name for name in happy | failure))

    def test_host_buffered_replies_are_selected_without_windows_pipe_skip(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_host_frame_deadline.HostFrameDeadlineTests.'
        self.assertIn(prefix + 'test_timely_buffered_frames_remain_ordered_and_pulsed', happy)
        for name in ('test_expired_buffered_frame_is_not_delivered',
                     'test_cancelled_pulse_refuses_buffered_frame',
                     'test_cancel_after_queue_wait_refuses_new_frame',
                     'test_frame_is_not_delivered_if_parsing_consumes_deadline',
                     'test_frame_is_not_delivered_if_cancelled_during_parse',
                     'test_existing_reader_error_refuses_buffered_frame',
                     'test_reader_error_during_parse_refuses_frame',
                     'test_invalid_frame_is_not_consumed',
                     'test_oversized_buffered_frame_is_not_consumed'):
            self.assertIn(prefix + name, failure)
        self.assertFalse(any('HostFramePipeTests' in name for name in happy | failure))

    def test_handshake_cancellation_is_selected_without_windows_pipe_skip(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_host_handshake_cancel.HandshakeCancelTests.'
        self.assertIn(prefix + 'test_registration_receive_keeps_successful_original_check', happy)
        for name in ('test_registration_receive_polls_original_cancellation',
                     'test_manager_sample_receive_polls_before_grant',
                     'test_seal_sample_receive_polls_before_grant_or_inspection'):
            self.assertIn(prefix + name, failure)
        self.assertFalse(any('HandshakePipeTests' in name for name in happy | failure))

    def test_finish_cancellation_is_selected_without_windows_pipe_skip(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_finish_cancel.FinishCancelTests.'
        self.assertIn(prefix + 'test_held_wait_pulses_between_timeouts', happy)
        for name in ('test_held_wait_refuses_cancel_before_signal',
                     'test_held_wait_refuses_cancel_after_signal',
                     'test_held_wait_cannot_extend_original_deadline',
                     'test_held_wait_refuses_failed_kernel_wait',
                     'test_finish_cancel_after_log_does_not_publish_observation',
                     'test_registration_cancel_during_thread_join_is_not_accepted'):
            self.assertIn(prefix + name, failure)
        self.assertFalse(any('FinishPipeTests' in name for name in happy | failure))

    def test_host_write_cancellation_is_selected_without_windows_pipe_skips(self) -> None:
        happy = set(cfd.test_names('happy'))
        failure = set(cfd.test_names('failure'))
        prefix = 'tools.cfd.tests.test_task20_host_write_cancel.HostWriteCancelTests.'
        methods = {case.id() for case in unittest.defaultTestLoader.loadTestsFromName(prefix[:-1])}
        self.assertEqual((happy | failure) & methods, methods)
        for name in ('test_timely_write_checks_pulse_and_joins_original_thread',
                     'test_exchange_cutoff_can_shorten_but_never_extend_original_deadline'):
            self.assertIn(prefix + name, happy)
        for name in ('test_cancellation_before_write_never_starts_a_worker',
                     'test_cancellation_interrupts_blocked_owned_write',
                     'test_cancelled_partial_write_never_sends_remainder',
                     'test_unstoppable_write_is_unknown_and_remains_registered',
                     'test_completed_write_cannot_outlive_original_deadline',
                     'test_failed_exchange_write_cannot_be_retried_or_received',
                     'test_context_check_waits_for_current_writer_transaction',
                     'test_stopped_reader_does_not_spool_bytes_after_unblocking'):
            self.assertIn(prefix + name, failure)
        self.assertFalse(any('HostWritePipeTests' in name for name in happy | failure))
        self.assertFalse(happy & failure)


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
