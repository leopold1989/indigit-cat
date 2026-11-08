"""Task20 software QA; simulated kernel boundaries never certify Task25."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B tools/three_qa.py --task 20
# --case happy|failure --context <absolute current execution-context.json>.
from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Final
import unittest
import uuid

from tools import three_qa as qa

if TYPE_CHECKING:
    from tools.three_qa import Runner

MODULES: Final = ('maintenance', 'runtime', 'corrections', 'transactions', 'preparation', 'completion',
                 'authority_seal', 'observer', 'service_observer', 'continue', 'cancel', 'final_accounting')
LINUX_LEASE_PIPE_TESTS: Final = frozenset(
    'tools.cfd.tests.test_task20_landlock.LeaseEntryTests.' + name for name in (
        'test_late_lease_cannot_revive_live_reader',
        'test_timely_leases_keep_live_reader_valid',
        'test_replayed_solver_ack_invalidates_live_reader',
        'test_solver_ack_wait_uses_remaining_lease',
        'test_solver_ack_wait_does_not_restart_lease_after_persistence',
        'test_solver_ack_wait_uses_reserved_solver_deadline',
        'test_solver_ack_wait_wakes_on_cancel',
        'test_solver_ack_wait_wakes_on_control_failure',
        'test_solver_ack_wait_accepts_timely_renewal',
        'test_solver_ack_wait_keeps_fixed_timeout_during_renewals',
    ))
HAPPY: Final = frozenset({
    'test_native_uses_real_reader_factory_and_returns_evidence_only',
    'test_actual_original_signalled_handle_has_final_kernel_resources',
    'test_start_observe_retains_parent',
    'test_completed_child_without_abort_keeps_the_success_path',
    'test_actual_private_peer_wait_join_and_original_log_charges',
    'test_readonly_parser_checks_actual_growth_and_does_not_write',
    'test_finite_final_metrics_are_evidence_only',
    'test_original_client_cancels_after_sealing_without_new_server_thread',
    'test_block_preparation_consumes_original_deadline_and_history',
    'test_all_phases_through_real_cli_use_original_journal_and_end',
    'test_clock_sample_uses_original_host_end_and_guest_sample',
    'test_hello_ready_solver_and_earlier_ack_preserve_one_slot',
    'test_cancel_deadline_never_extends_original_end',
    'test_exact_registry_bytes_match_every_evidence_hash',
    'test_capacity_counts_image_all_inodes_external_and_copy_partition',
    'test_dynamic_unit_has_finite_remaining_time_fixed_filter_and_no_static_uid',
    'test_same_journal_grant_and_both_streams_reopen_without_reset',
    'test_reopen_with_original_deadline_preserves_committed_state',
    'test_control_callback_can_write_a_different_original_between_chunks',
    'test_timely_claim_release_preserves_original_inode_and_receipt',
    'test_zero_timeout_is_one_nonblocking_poll_inside_original_deadline',
    'test_future_tightening_bounds_next_wait_and_allows_timely_exit',
    'test_entry_only_revoke_preserves_another_run_and_refuses_changed_original',
    'test_root_manager_is_an_owned_rollback_object',
    'test_complete_buffered_solver_and_finished_frames_do_not_wait_for_pipe',
    'test_manager_persists_the_precharged_origin_before_native_ready',
    'test_manager_persists_payload_only_after_exact_precharge_ack',
    'test_host_ack_follows_durable_origin_charge_and_event',
    'test_host_ack_follows_durable_payload_charge_and_event',
    'test_host_can_ack_diagnostic_payload_without_native_finish',
    'test_ack_follows_durable_charge_and_event_for_each_chunk',
    'test_declared_helper_descriptor_is_separate_from_native_mounts',
    'test_helper_descriptor_is_bound_to_runtime_configuration_artifact',
    'test_injected_unit_query_uses_callback_without_subprocess',
    'test_forwarded_control_frames_charge_transport_and_host_copy',
    'test_native_log_exports_charge_manager_transport_and_decoded_copy',
    'test_complete_helper_records_charged_spools_and_bound_wait4',
    'test_segmented_client_commits_exact_originals_and_wait4',
    'test_host_records_precharge_and_commit_before_each_ack',
    'test_inspector_helper_accepts_bound_cleanup_and_accounts_originals',
    'test_inspector_host_records_helper_originals_before_each_ack',
    'test_matching_helper_ack_during_send_is_delivered_once',
    'test_both_native_checks_use_one_pinned_accounted_query',
    'test_exact_boundaries_split_and_reassemble_without_renaming',
    'test_empty_stream_has_one_original_empty_segment',
    'test_sync_retains_open_segment_for_later_journal_records',
    'test_timely_native_journal_appends_in_order',
    'test_journal_chunks_are_precharged_before_segmented_original_writes',
    'test_journal_and_stage_precharges_share_one_sequence_and_grant',
    'test_interleaved_precharges_match_exported_bytes_across_segments',
    'test_segmented_mesh_streams_are_parsed_and_exported_in_order',
    'test_ready_session_precharges_journal_before_stages_and_exports_late_records',
    'test_native_precharge_completes_before_each_segment_write',
    'test_exact_limit_frame_with_following_partial_frame_is_not_overflow',
    'test_manager_drains_unread_pipe_after_launcher_exit',
    'test_manager_stops_selecting_stderr_after_eof',
    'test_manager_spools_and_precharges_stderr_before_eof',
    'test_manager_drains_stderr_before_publishing_native_finish',
    'test_continue_carries_history_without_parent_change',
    'test_child_publish_is_same_op_idempotent',
    'test_seal_publish_reopens_same_meter',
    'test_claim_is_charged_in_existing_journal',
    'test_prepare_freezes_finite_requests_without_running_any_helper',
    'test_external_inventory_contains_helper_and_seal_original_bounds',
    'test_shared_spool_directory_bound_covers_all_small_grant_distributions',
    'test_rounded_actual_inodes_are_checked_without_using_requested_n_as_fact',
    'test_historical_file_identity_and_empty_package_do_not_become_effective_facts',
    'test_lease_starts_only_after_confinement_and_is_closed',
    'test_snapshot_copies_exact_input_when_control_stays_valid',
    'test_solver_ack_can_arrive_while_slot_record_is_persisting',
    'test_timely_buffered_frames_are_consumed_in_order',
    'test_timely_partial_writes_keep_exact_frame_order',
    'test_timely_bind_reads_and_records_one_frame',
    'test_timely_child_publication_reaches_original_start',
    'test_no_buffered_control_completes_fixture',
    'test_timely_buffered_frames_remain_ordered_and_pulsed',
    'test_registration_receive_keeps_successful_original_check',
    'test_held_wait_pulses_between_timeouts',
    'test_timely_write_checks_pulse_and_joins_original_thread',
    'test_exchange_cutoff_can_shorten_but_never_extend_original_deadline',
    'test_verification_time_is_inside_first_cancel_grace',
    'test_cancel_never_extends_an_earlier_original_end',
    'test_owner_validation_time_is_inside_received_cancel_grace',
    'test_repeated_cancel_during_cleanup_keeps_first_deadline',
    'test_owned_stop_checks_nested_original_groups_before_confirming_empty',
    'test_empty_original_tree_with_nested_group_is_observed',
})


def test_names(case: str) -> tuple[str, ...]:
    """Partition delivered component methods; include the real unknown-PID refusal."""
    def leaves(suite: unittest.TestSuite) -> Iterator[str]:
        for test in suite:
            if isinstance(test, unittest.TestSuite):
                yield from leaves(test)
            else:
                yield test.id()
    modules = ['tools.cfd.tests.test_task20_' + name for name in MODULES]
    modules.append('tools.cfd.tests.test_task20_landlock.LeaseEntryTests')
    modules.append('tools.cfd.tests.test_task20_seal_origin.SealOriginIdentityTests')
    modules.append('tools.cfd.tests.test_task20_origin_ack_host.OriginAckHostTests')
    modules.append('tools.cfd.tests.test_task20_payload_ack_host.PayloadAckHostTests')
    modules.append('tools.cfd.tests.test_task20_stderr_ack_host.StderrAckHostTests')
    modules.append('tools.cfd.tests.test_task20_manager_helpers.ManagerHelperAdmissionTests')
    modules.append('tools.cfd.tests.test_task20_cleanup_inspection.CleanupInspectionTests')
    modules.append('tools.cfd.tests.test_task20_helper_protocol.HelperProtocolTests')
    modules.append('tools.cfd.tests.test_task20_helper_protocol.HelperDispatchTests')
    modules.append('tools.cfd.tests.test_task20_helper_protocol.InspectorHelperLedgerTests')
    modules.append('tools.cfd.tests.test_task20_helper_protocol.InspectorHelperHostTests')
    modules.append('tools.cfd.tests.test_task20_inspector_control.InspectorControlTests')
    modules.append('tools.cfd.tests.test_task20_inspector_control.InspectorAckRouterTests')
    modules.append('tools.cfd.tests.test_task20_inspector_control.InspectorGuestQueryTests')
    modules.append('tools.cfd.tests.test_task20_inspector_control.InspectorHelperStrategyTests')
    modules.append('tools.cfd.tests.test_task20_owner_identity.OwnerIdentityTests.'
                   'test_seal_originals_reject_numeric_operation_aliases')
    modules.append('tools.cfd.tests.test_task20_host_frame_deadline.HostFrameDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_host_handshake_cancel.HandshakeCancelTests')
    modules.append('tools.cfd.tests.test_task20_finish_cancel.FinishCancelTests')
    modules.append('tools.cfd.tests.test_task20_host_write_cancel.HostWriteCancelTests')
    modules.append('tools.cfd.tests.test_task20_host_write_cancel.HostTransportLogDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_host_precharge_deadline.HostPrechargeBoundaryTests')
    modules.append('tools.cfd.tests.test_task20_native_ack.NativeLogLedgerTests')
    modules.append('tools.cfd.tests.test_task20_native_spool.NativeSpoolTests')
    modules.append('tools.cfd.tests.test_task20_native_journal_deadline.NativeJournalDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_native_export_binding.NativeExportHostTests')
    modules.append('tools.cfd.tests.test_task20_native_export_binding.NativeExportReadbackTests')
    modules.append('tools.cfd.tests.test_task20_host_cancel_deadline.HostCancelDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_cancel_cleanup_host.CleanupHostTests')
    modules.append('tools.cfd.tests.test_task20_cancel_cleanup_host.CleanupContextTests')
    modules.append('tools.cfd.tests.test_task20_live_read_deadline.LiveReadDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_reopen_deadline.ReopenDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_inspect_deadline.InspectDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_claim_release_deadline.ClaimReleaseDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_wait4_deadline.Wait4DeadlineTests')
    modules.append('tools.cfd.tests.test_task20_caller_deadline.CallerDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_continue_deadline.ContinueDeadlineTests')
    modules.append('tools.cfd.tests.test_task20_observer_abort_deadline.ObserverAbortDeadlineTests')
    modules.extend('tools.cfd.tests.test_task20_maintenance_cancel.MaintenanceCancellationTests.' + name for name in (
        'test_verification_time_is_inside_first_cancel_grace',
        'test_cancel_never_extends_an_earlier_original_end',
        'test_slow_verification_cannot_start_a_new_grace_or_acknowledge',
        'test_cancel_record_finishing_after_cutoff_is_not_acknowledged',
        'test_private_input_logging_uses_receive_time_not_later_dispatch',
        'test_owner_validation_time_is_inside_received_cancel_grace',
        'test_expired_owner_validation_does_not_log_or_acknowledge_cancel',
        'test_expired_input_logging_does_not_dispatch_or_acknowledge_cancel',
        'test_valid_cancel_retains_first_deadline_when_input_logging_fails',
        'test_cross_owner_cancel_is_logged_but_does_not_start_a_deadline',
        'test_wrong_request_cancel_is_logged_but_does_not_start_a_deadline',
        'test_pipelined_cancel_uses_completed_frame_time_during_phase',
        'test_repeated_cancel_during_cleanup_keeps_first_deadline',
        'test_pipelined_control_inventory_is_bounded',
        'test_terminal_reply_does_not_hide_queued_commands',
    ))
    modules.append('tools.cfd.tests.test_task20_maintenance_cancel.MaintenanceLogDeadlineTests')
    modules.extend('tools.cfd.tests.test_task20_private_deadline.PrivateFrameDeadlineTests.' + name for name in (
        'test_expired_buffered_frame_is_not_delivered',
        'test_interrupted_buffered_frame_is_not_delivered',
        'test_frame_is_not_delivered_if_parsing_consumes_deadline',
        'test_frame_is_not_delivered_if_reader_stops_during_parse',
        'test_timely_buffered_frames_are_consumed_in_order',
        'test_expired_readiness_does_not_start_a_private_write',
        'test_write_finishing_at_deadline_is_not_reported_successful',
        'test_expired_partial_write_has_no_following_fragment',
        'test_timely_partial_writes_keep_exact_frame_order',
        'test_waiting_private_write_pulses_cancellation_without_writing',
        'test_cancel_after_private_write_does_not_send_another_fragment',
    ))
    modules.append('tools.cfd.tests.test_linux_output_binding.OutputBindingTests.'
                   'test_self_reported_monotone_flag_does_not_create_positive_history')
    modules.extend('tools.cfd.tests.test_linux_output_binding.OutputBindingTests.' + name for name in (
        'test_segmented_mesh_streams_are_parsed_and_exported_in_order',
        'test_ready_session_precharges_journal_before_stages_and_exports_late_records',
        'test_ready_session_grant_exhaustion_preserves_empty_journal',
        'test_journal_sync_failure_cannot_append_a_new_stage_record',
        'test_changed_journal_segment_cannot_be_exported_as_original',
        'test_extra_journal_segment_prevents_inventory_seal',
        'test_unregistered_native_log_is_not_exported_or_completed',
        'test_unregistered_native_log_directory_is_not_exported_or_completed',
        'test_late_unregistered_native_log_prevents_completion',
        'test_unregistered_log_appearing_during_journal_export_prevents_completion',
        'test_ready_snapshot_log_cannot_acquire_unprecharged_bytes',
        'test_native_precharge_completes_before_each_segment_write',
        'test_failed_native_precharge_preserves_empty_segment_and_stops_pipeline',
        'test_expired_first_log_open_does_not_create_second_stream_or_launch_stage',
        'test_expired_journal_write_is_retained_without_emitting_stage_event',
        'test_cancel_after_mesh_stdout_read_prevents_stderr_read_and_solver_reservation',
        'test_changed_mesh_segment_is_rejected_before_solver',
        'test_changed_segment_after_parsing_cannot_be_exported_as_original',
    ))
    names = tuple(name for name in leaves(unittest.defaultTestLoader.loadTestsFromNames(modules))
                  if name not in LINUX_LEASE_PIPE_TESTS)
    selected = tuple(name for name in names if (name.rsplit('.', 1)[1] in HAPPY) == (case == 'happy'))
    return selected + (('tools.cfd.tests.test_job.JobCliTests.test_cancel_unknown_does_not_kill_unrelated_bounded_process',)
                       if case == 'failure' else ())


def check_preparation(runner: Runner, request_path: Path, bundle: Path) -> None:
    """Read actual outputs and reject incomplete, stale or readiness-forging bundles."""
    from tools.cfd.task20_preparation import linux_path
    request = json.loads(request_path.read_bytes())
    manifest = json.loads((bundle / 'source-dependency-manifest.json').read_bytes())
    document = json.loads((bundle / 'owned-apply-rollback.json').read_bytes())
    bounds = json.loads((bundle / 'resource-derivation.json').read_bytes())
    authority = json.loads((bundle / 'authority-entry-template.json').read_bytes())
    expected = [qa.identity(path) for path in sorted((runner.root / 'tools/cfd').glob('*.py'))]
    runner.check('complete current CHECKER CFD source manifest', manifest['source'], expected)
    runner.check('nonempty source closure', bool(expected))
    for binding in [manifest['request'], *manifest['resources']]:
        runner.check('fresh prepared file identity: ' + binding['path'], qa.identity(Path(binding['path'])), binding)
    runner.check('manifest is for this request', manifest['request'], qa.identity(request_path))
    runner.check('bundle request hash', document['requestSha256'], qa.identity(request_path)['sha256'])
    runner.check('historical dependencies remain exact input', manifest['targetDependencies'],
                 json.loads(Path(request['dependencyInput']['path']).read_bytes()))
    runner.check('target closure remains unverified', manifest['currentTargetVerified'], False)
    for field in ('applied', 'applyReady', 'runtimeReady'):
        runner.check('prepared ' + field, document[field], False)
    runner.check('authority template is not installable', authority['installable'], False)
    runner.check('post-apply facts all null', bool(bounds['postApply']) and all(v is None for v in bounds['postApply'].values()))
    budget = bounds['budget']
    for field, expected_value in {'wall_s': 120, 'solverCalls': 0, 'solverWall_s': 0, 'modelCalls': 0,
                                  'cpuWorkers': 1, 'memory_bytes': 268435456, 'concurrency': 1, 'cases': 1}.items():
        runner.check('frozen preparation budget ' + field, budget[field], expected_value)
    runner.check('finite aggregate output within frozen maximum', 0 < bounds['L'] + bounds['W'] <= 53687091200)
    runner.check('finite aggregate logs within frozen maximum', 0 < budget['log_bytes'] <= 67108864)
    runner.check('complete phase argv', sorted(document['phaseArgv']), ['collect', 'initialize', 'probe', 'rollback'])
    for phase in ('initialize', 'probe', 'collect', 'rollback'):
        runner.check('actual local helper argv: ' + phase, document['phaseArgv'][phase],
                     ['/usr/bin/python3.12', '-I', '-S', '-B', linux_path(str(runner.root / 'tools/cfd/task20_initialization.py')),
                      phase, '--request', linux_path(str(request_path))])
    runner.check('manager attaches original absolute end', document['managerSessionArgvPrefix'][-1], '--deadline-s')
    runner.check('rollback retains owned objects', bool(document['rollback']) and bool(document['owned']['managerUnit']))
    qa.write_json(bundle / 'qa-observations.json', {'request': qa.identity(request_path), 'sources': expected,
                  'runtimeReady': False, 'applyReady': False, 'actualRuntimeProof': False})


def prepare(runner: Runner) -> None:
    """Copy the bound finite request, then drive the delivered preparation CLI."""
    binding = runner.context['inputs']['task20Request']
    qa.require_file(binding)
    request = json.loads(Path(binding['path']).read_bytes())
    dependency = request['dependencyInput']
    runner.check('requested dependency input hash', qa.identity(Path(dependency['path']))['sha256'], dependency['sha256'])
    local_dependency = runner.directory / 'historical-dependency-input.json'
    local_dependency.write_bytes(Path(dependency['path']).read_bytes())
    request.update(sourceRoot=str(runner.root), windowsRoot=str(runner.directory / 'future-owned-service'),
                   jobId=str(uuid.uuid4()), runId=str(uuid.uuid4()), nonce=str(uuid.uuid4()))
    request['dependencyInput'] = {'path': str(local_dependency), 'sha256': qa.identity(local_dependency)['sha256']}
    path = runner.directory / 'runtime-proof-request.json'
    qa.write_json(path, request)
    bundle = runner.directory / 'prepared-bundle'
    observed = json.loads(runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B', '-m',
        'tools.cfd.task20_preparation', 'prepare', '--request', str(path), '--output', str(bundle)]))
    runner.check('actual prepare CLI status', observed['status'], 'prepared_only')
    for field in ('runtimeReady', 'rootApply'):
        runner.check('actual prepare CLI ' + field, observed[field], False)
    runner.check('actual prepare CLI solver launches', observed['solverLaunches'], 0)
    check_preparation(runner, path, bundle)


def refusal(runner: Runner) -> None:
    """Exercise public start using valid unauthorized, forged and malformed input."""
    from tools.cfd import contracts
    from tools.cfd.tests.test_job import ConfiguredPreparationTests
    from tools.cfd.tests.test_job_contract import fixture

    for name in ('valid_unconfigured', 'forged_configured_approval', 'malformed_outer_json'):
        work = runner.directory / name
        work.mkdir()
        path, value = fixture(work)
        match name:
            case 'forged_configured_approval':
                value['budget'].update(solverCalls=1, cumulativeSolverCalls=4)
                configured = ConfiguredPreparationTests()
                configured.root, configured.path, configured.value = work, path, value
                binding, binding_art = configured.binding()
                approval = next(a for a in value['inputArtifacts'] if a['id'] == binding['approvalRef'])
                data = contracts.strict_json((work / approval['path']).read_bytes())
                data.update(decision='approved', runtimeBindingSha256=binding_art['sha256'])
                raw = contracts.encoded(data)
                (work / approval['path']).write_bytes(raw)
                approval.update(bytes=len(raw), sha256=contracts.digest(raw))
                path.write_bytes(contracts.encoded(value))
            case 'malformed_outer_json':
                path.write_bytes(b'{not valid JSON')
            case 'valid_unconfigured':
                pass
            case _:
                raise qa.QaError('unknown public refusal scenario')
        before = {p.relative_to(work).as_posix(): qa.identity(p) for p in work.rglob('*') if p.is_file()}
        expected = 2 if name == 'malformed_outer_json' else 3
        observed = json.loads(runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B',
            '-m', 'tools.cfd.job', 'start', '--job', str(path)], expected_exit=expected))
        runner.check(name + ' inputs unchanged',
                     {p.relative_to(work).as_posix(): qa.identity(p) for p in work.rglob('*') if p.is_file()}, before)
        runner.check(name + ' no native log creation', (work / 'native-logs').exists(), False)
        if name != 'malformed_outer_json':
            runner.check(name + ' zero solver launches', observed['solverLaunches'], 0)
        if name == 'forged_configured_approval':
            runner.check('forged approval cannot erase cumulative history', json.loads(path.read_bytes())['budget']['cumulativeSolverCalls'], 4)
        qa.write_json(work / 'qa-observations.json', {'observed': observed, 'expectedExit': expected,
                      'inputs': before, 'runtimeReady': False, 'actualRuntimeProof': False})


def run(runner: Runner, case: str) -> None:
    """Run source-bound component assertions plus an actual public CLI scenario."""
    runner.report.update(scope='Task20 software components and preparation/refusal CLI only; Linux kernel boundaries simulated',
                         fullTask20=False, fullTask25=False, runtimeReady=False, applyReady=False,
                         actualRuntimeProof=False, scientificValidation='unvalidated',
                         gaps=['target dependency closure incomplete', 'Task25 native limits/clock/stop/flush unproven',
                               'Windows symlink privilege checks separate NONPASS', 'original cleanup overrun not PASS'])
    names = test_names(case)
    artifact = runner.directory / 'component-assertions.json'
    runner.environment['CFD_TEST_EVIDENCE'] = str(runner.directory / 'components')
    runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B', str(runner.root / 'tools/three_qa.py'),
                    '--unittest', *names, '--assertions', str(artifact)])
    rows = json.loads(artifact.read_bytes())
    runner.report['tests'].extend(rows)
    runner.check('actual selected component method IDs', [row['name'] for row in rows], list(names))
    runner.check('all selected components passed with actual assertions',
                 bool(rows) and all(row['outcome'] == 'passed' and row['assertions'] > 0 for row in rows))
    match case:
        case 'happy':
            prepare(runner)
        case 'failure':
            refusal(runner)
        case _:
            raise qa.QaError('unknown Task20 case')
