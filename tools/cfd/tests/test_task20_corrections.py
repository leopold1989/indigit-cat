"""Correction regressions; kernel and manager observations remain fixtures."""
from contextlib import ExitStack, contextmanager
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, linux_job, task20_execution as execution
from tools.cfd.task20_accounting import SharedLogs, account_bridge
from tools.cfd.task20_authority import revoke_owned_entry
from tools.cfd.task20_configuration import ManagerHelper, parse_configuration, review_bundle
from tools.cfd.task20_helper_protocol import UNIT_IDENTITY_FIELDS
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner, TighteningDeadline
from tools.cfd.task20_transactions import checked_cleanup
from tools.cfd.tests.test_job_contract import artifact, preserved_root
from tools.cfd.tests.test_task20_runtime import config_fixture
from tools.cfd.tests import test_job as job_tests


class CorrectionTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root(self._testMethodName)
        self.run = str(uuid.uuid4())
        self.config = parse_configuration(contracts.encoded(config_fixture(self.run)), dict(job.MAXIMA))

    def test_changed_dependency_bytes_stop_before_manager_observation(self):
        dependency = self.root / 'dependency'
        dependency.write_bytes(b'pinned')
        config = replace(self.config, dependencies=((str(dependency), contracts.digest(b'pinned')),))
        dependency.write_bytes(b'changed')
        with patch.object(execution, 'load_configuration', return_value=config), \
                patch.object(execution, 'require_accounted_unit_clients'), patch.object(
                linux_job, 'installed_adapter', side_effect=AssertionError('advanced past dependency check')):
            with self.assertRaises(contracts.ContractError):
                execution.enter_configured_manager({}, {}, self.root)

    def test_matching_hex_dictionary_cannot_supply_reader_authority(self):
        fixture = job_tests.ConfiguredPreparationTests('test_well_formed_binding_is_data_and_does_not_authorize_or_launch')
        fixture.setUp()
        binding, binding_art = fixture.binding()
        approval = next(a for a in fixture.value['inputArtifacts'] if a['id'] == binding['approvalRef'])
        data = contracts.strict_json((fixture.root / approval['path']).read_bytes())
        data.update(decision='approved', runtimeBindingSha256=binding_art['sha256'])
        raw = contracts.encoded(data)
        (fixture.root / approval['path']).write_bytes(raw)
        approval.update(bytes=len(raw), sha256=contracts.digest(raw))
        fake = {**{k: fixture.value[k] for k in ('jobId', 'runId', 'generation')},
                'bindingSha256': binding_art['sha256'], 'approvalSha256': approval['sha256'],
                'registrySha256': 'f' * 64}
        with self.assertRaises(contracts.ContractError):
            job.validate_runtime_authorization(fixture.value, binding, fixture.path, native_authority=fake)

    def test_irrelevant_hash_checked_windows_document_is_not_cleanup(self):
        documents = {'native': {'controlledEmpty': True, 'originalBirthAlive': False, 'unitReadback': {'ActiveState': 'inactive'}},
                     'windows': {'irrelevant': 'hash checked but no writer identity'}, 'inventory': {},
                     'process': {'exitConfirmed': True}, 'thread': {'joined': True}, 'resource': {'complete': True}}
        artifacts = {name: artifact(self.root, name + '.json', contracts.encoded(data), name)
                     for name, data in documents.items()}
        artifacts['windows']['role'] = 'windows_writer_proof'
        receipt = {'jobId': str(uuid.uuid4()), 'runId': self.run, 'generation': 0, 'nonce': str(uuid.uuid4()),
                   'nativeProofRef': 'native', 'windowsOwnerRef': 'windows', 'inventoryRef': 'inventory',
                   'processReceiptsRefs': ['process'], 'threadReceiptsRefs': ['thread'],
                   'resourceRefs': ['resource'], 'reason': 'synthetic negative'}
        with self.assertRaises(contracts.ContractError):
            checked_cleanup(receipt, artifacts, self.root)

    def test_old_flat_storage_binding_is_rejected_before_authority(self):
        fixture = job_tests.ConfiguredPreparationTests('test_well_formed_binding_is_data_and_does_not_authorize_or_launch')
        fixture.setUp()
        binding, art = fixture.binding()
        binding['storage']['root'] = '/var/lib/vehicle-cfd-owned/' + binding['runId'] + '.fs'
        binding['storage']['backingFile'] = '/var/lib/vehicle-cfd-owned/' + binding['runId'] + '.img'
        fixture.save(binding, art)
        with self.assertRaises(contracts.ContractError) as caught:
            linux_job.runtime_binding(fixture.value, fixture.root)
        self.assertEqual(caught.exception.code, 'UnsafePath')

    def test_entry_only_revoke_preserves_another_run_and_refuses_changed_original(self):
        owned, other = {'configId': 'owned', 'runId': self.run}, {'configId': 'other', 'runId': str(uuid.uuid4())}
        raw = contracts.encoded({'entries': [owned, other]})
        replacement = revoke_owned_entry(raw, 'owned', contracts.digest(contracts.encoded(owned)))
        self.assertEqual(contracts.strict_json(replacement)['entries'], [other])
        with self.assertRaises(contracts.ContractError):
            revoke_owned_entry(raw, 'owned', 'f' * 64)

    def test_root_manager_is_an_owned_rollback_object(self):
        binding = {'linuxSourceRoot': '/frozen', 'linuxJobPath': '/frozen/job.json', '_budget': dict(job.MAXIMA),
                   'programs': {n: {'path': '/native/' + n} for n in ('blockMesh', 'checkMesh', 'simpleFoam')}}
        bundle = review_bundle(self.config, binding, Path(__file__).resolve().parents[3])
        self.assertIn('cfdmgr' + uuid.UUID(self.run).hex + '.service', bundle['owned'].values())
        self.assertIn(bundle['owned']['managerUnit'], bundle['rollbackUnits'])

    def test_complete_buffered_solver_and_finished_frames_do_not_wait_for_pipe(self):
        self._manager_exchange(8192)

    def test_manager_persists_the_precharged_origin_before_native_ready(self):
        self._manager_exchange(8192, assert_origin_precharge=True)

    def test_manager_stops_owned_unit_when_origin_recheck_fails(self):
        self._manager_exchange(8192, startup_mode='origin-recheck-failure')

    def test_manager_rejects_mismatched_origin_precharge_ack(self):
        for mode in ('origin-ack-owner', 'origin-ack-bytes', 'origin-ack-bytes-alias',
                     'origin-ack-hash', 'origin-ack-root', 'origin-ack-action',
                     'origin-ack-replay'):
            with self.subTest(mode=mode):
                self._manager_exchange(8192, startup_mode=mode)

    def test_manager_observes_cancel_before_origin_precharge_ack(self):
        self._manager_exchange(8192, startup_mode='origin-ack-cancel')

    def test_manager_observes_cancel_queued_after_origin_precharge_ack(self):
        self._manager_exchange(8192, startup_mode='origin-ack-then-cancel')

    def test_manager_rejects_mismatched_origin_write_count(self):
        for mode in ('origin-write-count', 'origin-write-count-alias'):
            with self.subTest(mode=mode):
                self._manager_exchange(8192, startup_mode=mode)

    def test_exact_limit_frame_with_following_partial_frame_is_not_overflow(self):
        channel = FdChannel(0, 1, Deadline(time.monotonic() + 10, 0))
        frame = contracts.encoded({'event': 'fixture'})
        channel.pending = frame[:-1] + b' ' * (channel.max_bytes - len(frame))
        with patch.object(execution.os, 'read', return_value=b'\n{') as read:
            execution._read_private_chunk(channel)
        read.assert_called_once_with(0, 2)
        self.assertEqual(channel.receive(), {'event': 'fixture'})
        self.assertEqual(channel.pending, b'{')

    def test_newline_after_frame_limit_is_overflow(self):
        channel = FdChannel(0, 1, Deadline(time.monotonic() + 10, 0))
        frame = contracts.encoded({'event': 'fixture'})
        channel.pending = frame[:-1] + b' ' * (channel.max_bytes - len(frame) + 1)
        with patch.object(execution.os, 'read', return_value=b'\n') as read:
            with self.assertRaises(contracts.ContractError) as caught:
                execution._read_private_chunk(channel)
        read.assert_called_once_with(0, 1)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_manager_rejects_partial_hello_eof(self):
        self._manager_exchange(8192, hello_mode='eof')

    def test_manager_rejects_oversized_hello(self):
        self._manager_exchange(8192, hello_mode='overflow')

    def test_manager_rejects_early_stderr_over_original_grant(self):
        self._manager_exchange(8192, stderr_bytes=b'x' * 8192, hello_mode='over-grant')

    def test_manager_preserves_original_deadline_before_hello(self):
        self._manager_exchange(8192, hello_mode='timeout')

    def test_manager_prioritizes_buffered_cancel_before_buffered_hello(self):
        self._manager_exchange(8192, hello_mode='buffered-cancel')

    def test_manager_clamps_prehello_cancel_to_original_deadline(self):
        self._manager_exchange(8192, hello_mode='late-cancel')

    def test_manager_accepts_prehello_cancel_without_deadline_frame(self):
        self._manager_exchange(8192, hello_mode='cancel-only')

    def test_manager_rejects_stale_prehello_cancel(self):
        self._manager_exchange(8192, hello_mode='stale-cancel')

    def test_manager_rejects_unexpected_prehello_control(self):
        self._manager_exchange(8192, hello_mode='unexpected-control')

    def test_manager_rejects_prehello_control_eof_and_overflow(self):
        for mode in ('host-eof', 'host-overflow'):
            with self.subTest(mode=mode):
                self._manager_exchange(8192, hello_mode=mode)

    def test_manager_stops_owned_unit_on_root_handover_failure(self):
        self._manager_exchange(8192, startup_mode='handover-failure')

    def test_manager_checks_original_stop_when_launcher_already_exited(self):
        self._manager_exchange(8192, startup_mode='handover-failure-exited')

    def test_manager_does_not_retry_failed_startup_stop(self):
        self._manager_exchange(8192, startup_mode='stop-failure')

    def test_manager_marks_stop_deadline_without_empty_proof_unknown(self):
        self._manager_exchange(8192, startup_mode='stop-deadline')

    def test_manager_marks_stop_io_failure_without_empty_proof_unknown(self):
        self._manager_exchange(8192, startup_mode='stop-io-failure')

    def test_manager_marks_launcher_wait_timeout_after_stop_unknown(self):
        self._manager_exchange(8192, startup_mode='stop-wait-timeout')

    def test_manager_launcher_wait4_shares_original_dynamic_stop_deadline(self):
        self._manager_exchange(8192, startup_mode='cancel-after-binding',
                               require_wait4_deadline=True)

    def test_manager_cleanup_helper_uses_tightened_deadline_before_commit(self):
        self._manager_exchange(8192, startup_mode='cleanup-helper-deadline')

    def test_manager_cleanup_stderr_ack_uses_tightened_deadline(self):
        self._manager_exchange(8192, startup_mode='cleanup-stderr-deadline',
                               stderr_bytes=b'cleanup diagnostic')

    def test_manager_announces_helper_cleanup_once_before_original_commits(self):
        self._manager_exchange(8192, startup_mode='helper-cancel')

    def test_manager_does_not_announce_cleanup_for_unresolved_helper_transaction(self):
        self._manager_exchange(8192, startup_mode='helper-cancel-uncertain')

    def test_manager_does_not_stop_unit_when_hello_identity_mismatches(self):
        self._manager_exchange(8192, startup_mode='identity-mismatch')

    def test_manager_preserves_unknown_unit_when_first_identity_read_fails(self):
        self._manager_exchange(8192, startup_mode='identity-unavailable')

    def test_manager_preserves_unknown_unit_when_launcher_binding_fails(self):
        self._manager_exchange(8192, startup_mode='wait4-bind-failure')

    def test_manager_rejects_cancel_queued_after_root_binding(self):
        self._manager_exchange(8192, startup_mode='cancel-after-binding')

    def test_manager_rejects_cancel_queued_during_origin_persistence(self):
        self._manager_exchange(8192, startup_mode='cancel-after-persist')

    def test_manager_stops_owned_unit_on_stale_root_binding(self):
        self._manager_exchange(8192, startup_mode='stale-binding')

    def test_manager_rejects_replayed_root_binding_before_native_ready(self):
        self._manager_exchange(8192, startup_mode='duplicate-binding')

    def test_manager_checks_original_stop_on_invalid_tail_after_launcher_exit(self):
        self._manager_exchange(8192, tail_mode='exited-with-extra-tail')

    def test_manager_rejects_malformed_active_lease_before_refresh(self):
        self._manager_exchange(8192, active_control='lease')

    def test_manager_rejects_malformed_active_cancel_before_forwarding(self):
        self._manager_exchange(8192, active_control='cancel')

    def test_manager_drains_unread_pipe_after_launcher_exit(self):
        self._manager_exchange(8192, exited_with_unread=True)

    def test_manager_rejects_pipe_eof_without_finish_after_launcher_exit(self):
        self._manager_exchange(8192, ack_mode='early-eof', exited_with_unread=True)

    def test_manager_stops_selecting_stderr_after_eof(self):
        self._manager_exchange(8192, stderr_eof=True)

    def test_manager_spools_and_precharges_stderr_before_eof(self):
        self._manager_exchange(16384, stderr_eof=True, stderr_bytes=b'launcher diagnostic\n')

    def test_manager_rejects_stderr_over_original_grant_before_spool(self):
        with self.assertRaises(contracts.ContractError) as caught:
            self._manager_exchange(8192, stderr_eof=True, stderr_bytes=b'x' * 8192)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        self.assertFalse((self.root / 'manager.stderr').exists())

    def test_manager_drains_stderr_before_publishing_native_finish(self):
        self._manager_exchange(16384, tail_mode='stderr')

    def test_manager_rejects_extra_native_output_after_finish(self):
        for mode in ('buffered-extra', 'stdout'):
            with self.subTest(mode=mode):
                self._manager_exchange(8192, tail_mode=mode)

    def test_manager_honors_cancel_while_draining_launcher_tail(self):
        self._manager_exchange(8192, tail_mode='cancel')

    def test_manager_rejects_lost_lease_during_launcher_tail(self):
        self._manager_exchange(8192, tail_mode='lease-loss')

    def test_manager_rejects_over_budget_stderr_after_native_finish(self):
        self._manager_exchange(8192, tail_mode='stderr-over-grant')

    def test_manager_keeps_forged_transport_coverage_incomplete(self):
        self._manager_exchange(16384, forged_transport=True)

    def test_manager_rejects_mismatched_tail_acknowledgements(self):
        for mode in ('wrong-owner', 'wrong-count', 'alias-count', 'wrong-hash',
                     'missing-hash', 'wrong-action', 'cancel'):
            with self.subTest(mode=mode):
                self._manager_exchange(8192, ack_mode=mode)

    def test_manager_never_finishes_without_the_original_native_owner(self):
        self._manager_exchange(4096, ack_mode='missing-native-owner')

    def test_manager_never_finishes_when_payload_persistence_fails(self):
        self._manager_exchange(8192, ack_mode='persist-failure')

    def test_manager_persists_payload_only_after_exact_precharge_ack(self):
        self._manager_exchange(8192)

    def test_manager_rejects_mismatched_payload_precharge_ack(self):
        for mode in ('wrong-owner', 'wrong-count', 'alias-count', 'wrong-hash', 'wrong-root',
                     'missing-hash', 'wrong-action', 'replay'):
            with self.subTest(mode=mode):
                self._manager_exchange(8192, payload_ack_mode=mode)

    def test_manager_observes_cancel_before_or_after_payload_precharge_ack(self):
        for mode in ('cancel-before', 'cancel-after'):
            with self.subTest(mode=mode):
                self._manager_exchange(8192, payload_ack_mode=mode)

    def test_manager_rejects_mismatched_payload_write_count(self):
        for mode in ('write-count', 'write-count-alias'):
            with self.subTest(mode=mode):
                self._manager_exchange(8192, payload_ack_mode=mode)

    def test_wait4_observation_consumes_the_original_manager_grant(self):
        with self.assertRaises(contracts.ContractError) as caught:
            self._manager_exchange(4096)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')

    def test_manager_cannot_emit_transport_outside_its_shared_grant(self):
        with self.assertRaises(contracts.ContractError) as caught:
            self._manager_exchange(1)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')

    def _manager_exchange(self, manager_bytes, ack_mode=None, forged_transport=False,
                          exited_with_unread=False, stderr_eof=False, stderr_bytes=b'',
                          tail_mode=None, hello_mode=None, startup_mode=None, active_control=None,
                          assert_origin_precharge=False, payload_ack_mode=None,
                          require_wait4_deadline=False):
        owner = Owner(str(uuid.uuid4()), self.run, 0, str(uuid.uuid4()))
        end = time.monotonic() + 30
        observed = {'DynamicUser': 'yes', 'pid': 42, 'startTicks': 123, 'uid': 61234,
                    'gid': 61234, 'unitInvocationId': 'fixture', 'bootId': 'fixture-boot',
                    'sessionId': 42, 'pgid': 42, 'cgroupPath': '/fixture/original/supervisor',
                    'cgroupInode': 1234, 'unitName': 'fixture.service'}
        hello = {'event': 'HELLO', **owner.frame(), **{k: observed[k] for k in ('pid', 'startTicks', 'uid', 'gid', 'unitInvocationId')}}
        native = FdChannel(11, 13, Deadline(end, 0))
        native_owner = {'event': 'owner', **owner.frame(), **{k: observed[k] for k in (
            'pid', 'startTicks', 'uid', 'bootId', 'cgroupPath', 'cgroupInode', 'unitInvocationId')}}
        frames = [hello]
        if ack_mode != 'missing-native-owner':
            frames.append(native_owner)
        stage = {'event': 'stage_started', 'name': 'blockMesh', 'pid': 43, 'startTicks': 124,
                 'pgid': 43, 'argv': ['/fixture/blockMesh', '-case', '/job/case']}
        extra_stage = None
        if forged_transport:
            stage['transportRole'] = 'activation'
            extra_stage = {'event': 'stage_started', 'name': 'checkMesh', 'pid': 44, 'startTicks': 125,
                           'pgid': 44, 'argv': ['/fixture/checkMesh', '-case', '/job/case'],
                           'transportRole': 'inspection'}
        frames.append(stage)
        if extra_stage is not None:
            frames.append(extra_stage)
        finished = {'event': 'finished', **owner.frame(), 'contractExit': 0}
        if forged_transport:
            finished.update(positiveHistoryMethod='kernel-monotone-no-truncate-remove-refer',
                            positiveLogical_bytes=1, solverCalls=1,
                            cpuScope={'activation': 1.0, 'inspection': 1.0})
        frames.append({'event': 'solver_slot_reserved', **owner.frame(), 'guestDeadline_s': end - 1})
        if ack_mode != 'early-eof':
            frames.append(finished)
        if tail_mode in ('buffered-extra', 'exited-with-extra-tail'):
            frames.append({'event': 'unexpected-after-finish'})
        native.pending = contracts.encoded(frames[0]) if exited_with_unread else b''.join(
            contracts.encoded(frame) for frame in frames)
        buffered_controls = ('buffered-cancel', 'late-cancel', 'cancel-only',
                             'stale-cancel', 'unexpected-control')
        if hello_mode in buffered_controls:
            native.pending = contracts.encoded(hello)
        elif hello_mode is not None:
            native.pending = b'{"event":'
        if exited_with_unread:
            tail = [b''.join(contracts.encoded(frame) for frame in frames[1:])]
        tail_state = {'finished': False, 'stdout_eof': False, 'stderr_eof': False,
                      'stderr_sent': False, 'tail_controls': 0}
        receive_next = native.receive

        def receive_tracked():
            event = receive_next()
            if event.get('event') == 'finished':
                tail_state['finished'] = True
            return event

        native.receive = receive_tracked
        sent = []
        received_origin_acks = []
        received_payload_acks = []
        received_stderr_acks = []
        persisted_origins = []
        cleanup_modes = ('cleanup-helper-deadline', 'cleanup-stderr-deadline')
        helper_cancel_modes = ('helper-cancel', 'helper-cancel-uncertain')
        cleanup_state = {'active': False, 'deadline': None, 'stderr_read': False}
        def send_native(frame):
            sent.append(frame)
            if frame.get('action') == 'ownership_ready' and active_control is not None:
                bootstrap.pending = contracts.encoded({'action': active_control, **owner.frame(), 'unexpected': True})
        native.send = send_native
        grant = {'manager_bytes': manager_bytes, 'native_bytes': 4096, 'log_bytes': manager_bytes + 4096}
        request_frames = [{'action': 'deadline_sample_request', **owner.frame(), 'sampleNonce': 'sample', 'logGrant': grant},
                          {'action': 'deadline_grant', **owner.frame(), 'sampleNonce': 'sample', 'guestDeadline_s': end},
                          {'action': 'lease', **owner.frame()}]
        if ack_mode == 'cancel':
            request_frames.extend([{'action': 'cancel_deadline', **owner.frame(), 'guestDeadline_s': end - 1},
                                   {'action': 'cancel', **owner.frame()}])
        if tail_mode == 'cancel':
            request_frames.extend([{'action': 'cancel_deadline', **owner.frame(), 'guestDeadline_s': end - 1},
                                   {'action': 'cancel', **owner.frame()}])
        requests = iter(request_frames)
        ack_receive_deadlines = []
        def receive():
            if bootstrap.pending:
                raw, bootstrap.pending = bootstrap.pending.split(b'\n', 1)
                frame = contracts.strict_json(raw)
                if frame.get('action') == 'seal_origin_precharge_ack':
                    received_origin_acks.append(frame)
                elif frame.get('action') == 'payload_exit_precharge_ack':
                    received_payload_acks.append(frame)
                elif frame.get('action') == 'manager_log_precharge_ack':
                    received_stderr_acks.append(frame)
                    if startup_mode == 'cleanup-stderr-deadline':
                        ack_receive_deadlines.append(bootstrap.deadline.end)
                        time.sleep(max(0, bootstrap.deadline.end - time.monotonic()) + .02)
                return frame
            frame = next(requests, None)
            if frame is not None:
                if ack_mode == 'cancel' and frame.get('action') == 'cancel':
                    ack_receive_deadlines.append(bootstrap.deadline.end)
                if frame.get('action') == 'deadline_grant' and hello_mode in buffered_controls:
                    action = ('cancel' if hello_mode == 'cancel-only'
                              else 'lease' if hello_mode == 'unexpected-control' else 'cancel_deadline')
                    control = {'action': action, **owner.frame()}
                    if action == 'cancel_deadline':
                        control['guestDeadline_s'] = end + 20 if hello_mode == 'late-cancel' else end - 10
                    if hello_mode == 'stale-cancel':
                        control['nonce'] = str(uuid.uuid4())
                    bootstrap.pending = contracts.encoded(control)
                return frame
            tail = [event for event in sent if event.get('event') == 'payload_exit_precharge'][-1]
            terminal = next(event for event in sent if event.get('event') == 'manager_finished')
            frame = {'action': 'manager_finish_ack', **owner.frame(), 'payloadExitBytes': tail['bytes'],
                     'payloadExitSha256': terminal['payloadExitSha256']}
            if ack_mode == 'wrong-owner':
                frame['generation'] = False
            elif ack_mode == 'wrong-count':
                frame['payloadExitBytes'] += 1
            elif ack_mode == 'alias-count':
                frame['payloadExitBytes'] = float(frame['payloadExitBytes'])
            elif ack_mode == 'wrong-hash':
                frame['payloadExitSha256'] = '0' * 64
            elif ack_mode == 'missing-hash':
                del frame['payloadExitSha256']
            elif ack_mode == 'wrong-action':
                frame['action'] = 'unregistered'
            return frame
        def send(frame, *, pulse=None):
            if pulse is not None:
                pulse()
            sent.append(frame)
            if frame.get('event') == 'manager_log_precharge':
                bootstrap.pending += contracts.encoded({
                    'action': 'manager_log_precharge_ack', **owner.frame(),
                    'sequence': frame['sequence'], 'bytes': frame['bytes'], 'sha256': frame['sha256']})
            elif frame.get('event') == 'manager_log_commit':
                bootstrap.pending += contracts.encoded({
                    'action': 'manager_log_commit_ack', **owner.frame(),
                    **{key: frame[key] for key in ('sequence', 'bytes', 'sha256',
                                                   'segmentIndex', 'device', 'inode', 'spoolBytes')}})
            elif frame.get('event') == 'manager_helper_precharge':
                ack = {'action': 'manager_helper_precharge_ack', **owner.frame(),
                       **{key: frame[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}}
                bootstrap.pending += contracts.encoded(ack)
                if startup_mode in cleanup_modes:
                    cleanup_state['deadline'] = time.monotonic() + .15
                    bootstrap.pending += contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                             'guestDeadline_s': cleanup_state['deadline']})
            elif frame.get('event') == 'manager_helper_commit':
                bootstrap.pending += contracts.encoded({
                    'action': 'manager_helper_commit_ack', **owner.frame(),
                    **{key: frame[key] for key in ('sequence', 'stream', 'bytes', 'sha256',
                                                   'segmentIndex', 'device', 'inode', 'spoolBytes')}})
            elif frame.get('event') == 'ownership_ready':
                root_frame = {'action': 'root_binding', **owner.frame(), 'rootBindingSha256': 'a' * 64}
                if startup_mode == 'stale-binding':
                    root_frame['nonce'] = str(uuid.uuid4())
                bootstrap.pending = contracts.encoded(root_frame)
                if startup_mode == 'cancel-after-binding':
                    bootstrap.pending += contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                             'guestDeadline_s': end - 10})
                elif startup_mode == 'duplicate-binding':
                    bootstrap.pending += contracts.encoded(root_frame)
            elif frame.get('event') == 'seal_origin_precharge':
                ack = {'action': 'seal_origin_precharge_ack', **owner.frame(),
                       'rootBindingSha256': frame['rootBindingSha256'],
                       'bytes': frame['bytes'], 'sha256': frame['sha256']}
                if startup_mode == 'origin-ack-owner':
                    ack['nonce'] = str(uuid.uuid4())
                elif startup_mode == 'origin-ack-bytes':
                    ack['bytes'] += 1
                elif startup_mode == 'origin-ack-bytes-alias':
                    ack['bytes'] = float(ack['bytes'])
                elif startup_mode == 'origin-ack-hash':
                    ack['sha256'] = '0' * 64
                elif startup_mode == 'origin-ack-root':
                    ack['rootBindingSha256'] = '0' * 64
                elif startup_mode == 'origin-ack-action':
                    ack['action'] = 'lease'
                if startup_mode == 'origin-ack-cancel':
                    bootstrap.pending = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                            'guestDeadline_s': end - 10})
                else:
                    bootstrap.pending = contracts.encoded(ack)
                    if startup_mode == 'origin-ack-replay':
                        bootstrap.pending += contracts.encoded(ack)
                    elif startup_mode == 'origin-ack-then-cancel':
                        bootstrap.pending += contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                               'guestDeadline_s': end - 10})
            elif frame.get('event') == 'payload_exit_precharge':
                ack = {'action': 'payload_exit_precharge_ack', **owner.frame(),
                       'rootBindingSha256': frame['rootBindingSha256'],
                       'bytes': frame['bytes'], 'sha256': frame['sha256']}
                if payload_ack_mode == 'wrong-owner':
                    ack['nonce'] = str(uuid.uuid4())
                elif payload_ack_mode == 'wrong-count':
                    ack['bytes'] += 1
                elif payload_ack_mode == 'alias-count':
                    ack['bytes'] = float(ack['bytes'])
                elif payload_ack_mode == 'wrong-hash':
                    ack['sha256'] = '0' * 64
                elif payload_ack_mode == 'wrong-root':
                    ack['rootBindingSha256'] = '0' * 64
                elif payload_ack_mode == 'missing-hash':
                    del ack['sha256']
                elif payload_ack_mode == 'wrong-action':
                    ack['action'] = 'unregistered'
                cancel = {'action': 'cancel_deadline', **owner.frame(), 'guestDeadline_s': end - 10}
                if payload_ack_mode == 'cancel-before':
                    bootstrap.pending = contracts.encoded(cancel)
                else:
                    bootstrap.pending = contracts.encoded(ack)
                    if payload_ack_mode == 'replay':
                        bootstrap.pending += contracts.encoded(ack)
                    elif payload_ack_mode == 'cancel-after':
                        bootstrap.pending += contracts.encoded(cancel)
            if pulse is not None:
                pulse()

        bootstrap = SimpleNamespace(receive=receive, send=send, pending=b'', read_fd=0,
                                    deadline=Deadline(end, 0))
        child = SimpleNamespace(stdout=SimpleNamespace(fileno=lambda: 11), stderr=SimpleNamespace(fileno=lambda: 12),
                                stdin=SimpleNamespace(close=lambda: None, fileno=lambda: 13),
                                returncode=0 if (exited_with_unread or startup_mode in ('handover-failure-exited',
                                                    'identity-unavailable', 'wait4-bind-failure')
                                                 or tail_mode == 'exited-with-extra-tail') else None)
        child.poll = lambda: child.returncode
        child.wait = lambda **_: setattr(child, 'returncode', 0)
        observation = {'kind': 'linux-wait4-direct-child', 'pid': 51, 'startTicks': 100,
                       'bootId': 'fixture-boot', 'uid': 0, 'parentPid': 77,
                       'cgroupPath': '/fixture/manager', 'cgroupInode': 123, 'cgroupScope': 'sampled-at-bind',
                       'executableSha256': 'a' * 64, 'executableScope': 'sampled-at-bind', 'exit': 0,
                       'user_s': 0.1, 'system_s': 0.2, 'total_s': 0.3,
                       'cpuScope': 'child-and-waited-descendants'}

        class FixtureWait4:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def poll(self):
                if tail_state['finished'] and tail_state['stdout_eof'] and tail_state['stderr_eof']:
                    child.returncode = 0
                return child.poll()

            def wait(self, **kwargs):
                if startup_mode == 'stop-wait-timeout':
                    raise subprocess.TimeoutExpired('fixture launcher after stop', kwargs['timeout'])
                if tail_mode == 'stderr' and not tail_state['stderr_eof']:
                    raise subprocess.TimeoutExpired('fixture launcher with undrained stderr', kwargs['timeout'])
                child.wait(**kwargs)
                return child.returncode

            def receipt(self):
                if child.returncode is None:
                    raise contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture not reaped')
                return observation

        stop_limits = []

        @contextmanager
        def launch(*_, **_kwargs):
            try:
                yield child
            finally:
                stop_limits.append(_kwargs['stop_deadline']())
        stderr_state = {'saw_eof': False, 'removed': False}
        stderr_reads = iter((stderr_bytes, b'') if stderr_bytes else (b'',))
        tail_stderr = (b'late launcher diagnostic\n' if tail_mode == 'stderr'
                       else b'x' * 8192 if tail_mode == 'stderr-over-grant' else b'')

        def read_pipe(fd, size):
            if hello_mode in ('host-eof', 'host-overflow') and fd == 0:
                return b'x' * size if hello_mode == 'host-overflow' else b''
            if hello_mode is not None and fd == 11:
                return b'x' * size if hello_mode == 'overflow' else b''
            if tail_mode == 'cancel' and tail_state['finished'] and fd == 0:
                frame = next(requests, None)
                return contracts.encoded(frame) if frame is not None else b''
            if exited_with_unread and not tail_state['finished'] and fd == 11:
                raw, tail[0] = tail[0], b''
                return raw
            self.assertEqual(size, 32768)
            if tail_state['finished'] and fd == 11:
                tail_state['stdout_eof'] = True
                return b'unexpected' if tail_mode == 'stdout' else b''
            self.assertEqual(fd, 12)
            if startup_mode == 'cleanup-stderr-deadline' and cleanup_state['active']:
                cleanup_state['stderr_read'] = True
            if tail_state['finished']:
                if tail_stderr and not tail_state['stderr_sent']:
                    tail_state['stderr_sent'] = True
                    return tail_stderr
                tail_state['stderr_eof'] = True
                return b''
            chunk = next(stderr_reads)
            if not chunk:
                stderr_state['saw_eof'] = True
                tail_state['stderr_eof'] = True
            return chunk

        def ready(fds, writes, errors, timeout):
            if (startup_mode == 'cleanup-stderr-deadline' and cleanup_state['active']
                    and not cleanup_state['stderr_read'] and 12 in fds):
                return [12], [], []
            if hello_mode is not None:
                selected = (0 if hello_mode in ('host-eof', 'host-overflow')
                            else 12 if hello_mode == 'over-grant' else 11)
                return ([] if hello_mode == 'timeout' else [selected]), [], []
            if tail_state['finished']:
                if tail_mode == 'cancel' and tail_state['tail_controls'] < 2:
                    tail_state['tail_controls'] += 1
                    return [0], [], []
                if tail_mode == 'lease-loss':
                    time.sleep(min(timeout, .05))
                    return [], [], []
                return [fd for fd in (11, 12) if fd in fds], [], []
            if stderr_eof:
                if 12 in fds:
                    self.assertFalse(stderr_state['saw_eof'], 'closed stderr must not remain in select')
                    return [12], [], []
                stderr_state['removed'] = True
            if exited_with_unread and 11 in fds and b'\n' not in native.pending:
                return [11], [], []
            self.assertEqual(timeout, 0, 'complete buffered control frame must precede blocking select')
            return [], [], []
        dependency = self.root / 'dependency'
        dependency.write_bytes(b'fixed')
        config = replace(self.config, dependencies=((str(dependency), contracts.digest(b'fixed')),),
                         manager_log_bytes=manager_bytes,
                         manager_helper=(ManagerHelper('/usr/bin/systemctl', '/fixture/systemctl', 1, 'a' * 64)
                                         if startup_mode in (*cleanup_modes, *helper_cancel_modes)
                                         else self.config.manager_helper))
        value = {**owner.frame(), 'budget': dict(job.MAXIMA, log_bytes=manager_bytes + 4096)}
        binding = {'nonce': owner.nonce, 'lease_s': 1, 'stopSealReserve_s': 0, 'managerSha256': 'a' * 64,
                   'linuxSourceRoot': '/frozen', 'linuxJobPath': '/frozen/job.json', 'storage': {}}
        persisted_payload = []
        stop_deadlines = []
        wait4_deadlines = []

        def persist_payload(_config, body, _deadline, *, precharged_payload):
            self.assertEqual(precharged_payload, contracts.encoded(body))
            self.assertEqual(received_payload_acks, [
                {'action': 'payload_exit_precharge_ack', **owner.frame(), 'rootBindingSha256': 'a' * 64,
                 'bytes': len(precharged_payload), 'sha256': contracts.digest(precharged_payload)}])
            if ack_mode == 'persist-failure':
                raise OSError('injected protected payload write failure')
            persisted_payload.append(precharged_payload)
            sent.append({'event': 'fixture_payload_persisted'})
            if payload_ack_mode == 'write-count':
                return len(precharged_payload) + 1
            if payload_ack_mode == 'write-count-alias':
                return float(len(precharged_payload))
            return len(precharged_payload)

        def append_stderr(_config, raw, _deadline, *, previous):
            event = {'event': 'manager_log_precharge', **owner.frame(), 'sequence': 1,
                     'bytes': len(raw), 'sha256': contracts.digest(raw)}
            self.assertIn(event, sent)
            self.assertEqual(received_stderr_acks, [{'action': 'manager_log_precharge_ack',
                                                     **owner.frame(), 'sequence': 1,
                                                     'bytes': len(raw), 'sha256': contracts.digest(raw)}])
            self.assertIsNone(previous)
            path = self.root / 'manager.stderr'
            with path.open('xb') as stream:
                stream.write(raw)
            entry = path.stat()
            return {'device': entry.st_dev, 'inode': entry.st_ino, 'bytes': entry.st_size,
                    'segment': 0, 'total': entry.st_size, 'identities': [[entry.st_dev, entry.st_ino]],
                    'segments': [{'segmentIndex': 0, 'device': entry.st_dev,
                                  'inode': entry.st_ino, 'spoolBytes': entry.st_size}]}

        def stop(_config, _identity, cutoff, *, query):
            self.assertTrue(callable(query))
            if require_wait4_deadline:
                self.assertIsInstance(wait4_deadlines[0], TighteningDeadline)
                self.assertIs(cutoff, wait4_deadlines[0])
            stop_deadlines.append(cutoff.end)
            if startup_mode in cleanup_modes:
                unit = 'cfdjob' + uuid.UUID(owner.run_id).hex + '.service'
                query(['/usr/bin/systemctl', 'show', unit,
                       *('--property=' + field for field in UNIT_IDENTITY_FIELDS)])
            if startup_mode == 'stop-failure':
                raise contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture stop failed')
            if startup_mode == 'stop-deadline':
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture stop deadline')
            if startup_mode == 'stop-io-failure':
                raise OSError('fixture stop I/O failed')
            return {}

        def handover(*_args, query):
            self.assertTrue(callable(query))
            if startup_mode in helper_cancel_modes:
                unit = 'cfdjob' + uuid.UUID(owner.run_id).hex + '.service'
                query(['/usr/bin/systemctl', 'show', unit,
                       *('--property=' + field for field in UNIT_IDENTITY_FIELDS)])
                self.fail('Cancelled helper must not return to handover')
            if startup_mode in ('handover-failure', 'handover-failure-exited', 'stop-failure',
                                'stop-deadline', 'stop-io-failure', 'stop-wait-timeout',
                                *cleanup_modes):
                raise contracts.ContractError('StorageFailure', '', 'fixture handover failed')
            return {'beforeOwner': 0, 'afterMode': 0o700, 'afterOwner': 61234, 'afterGid': 61234}

        def persist_origin(*_args, **kwargs):
            persisted_origins.append(kwargs.get('precharged_origin'))
            if assert_origin_precharge:
                prepared = kwargs.get('precharged_origin')
                self.assertEqual(prepared, b'kernel-boundary-fixture')
                self.assertEqual(sent[-1], {'event': 'seal_origin_precharge', **owner.frame(),
                                             'rootBindingSha256': 'a' * 64, 'bytes': len(prepared),
                                             'sha256': contracts.digest(prepared)})
                self.assertEqual(received_origin_acks, [
                    {'action': 'seal_origin_precharge_ack', **owner.frame(),
                     'rootBindingSha256': 'a' * 64, 'bytes': len(prepared),
                     'sha256': contracts.digest(prepared)}])
                self.assertFalse(any(f.get('action') == 'ownership_ready' for f in sent))
            if startup_mode == 'origin-recheck-failure':
                raise contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture origin changed')
            if startup_mode == 'cancel-after-persist':
                bootstrap.pending = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': end - 10})
            if startup_mode == 'origin-write-count':
                return 22
            if startup_mode == 'origin-write-count-alias':
                return 23.0
            return 23

        def helper(_args, sink, helper_deadline, *, program, pulse, stop_deadline, cancel_cleanup):
            self.assertEqual(program['sha256'], 'a' * 64)
            if startup_mode in helper_cancel_modes:
                cleanup_state['deadline'] = time.monotonic() + 3
                bootstrap.pending = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': cleanup_state['deadline']})
                bootstrap.pending += contracts.encoded({'action': 'cancel', **owner.frame()})
                try:
                    pulse()
                except contracts.ContractError as error:
                    self.assertEqual(error.code, 'Cancelled')
                    if startup_mode == 'helper-cancel-uncertain':
                        sink.usable = False
                    cancel_cleanup()
                    sink.append('manager', 'control/helper-events.jsonl', b'fixture-original',
                                deadline=helper_deadline)
                    raise
                self.fail('Original cancellation must interrupt the helper')
            self.assertLessEqual(helper_deadline.end, stop_deadline().end)
            cleanup_state['active'] = True
            if startup_mode == 'cleanup-stderr-deadline':
                cleanup_state['deadline'] = time.monotonic() + .15
                bootstrap.pending = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': cleanup_state['deadline']})
                pulse()
            else:
                sink.append('manager', 'control/helper-events.jsonl', b'fixture-original',
                            deadline=helper_deadline)
            self.fail('Late cleanup helper operation must not succeed')

        def append_helper(_config, stream, raw, helper_deadline, *, previous):
            self.assertEqual(stream, 'events')
            self.assertIsNone(previous)
            if startup_mode == 'helper-cancel':
                count = len(raw)
                return {'device': 1, 'inode': 2, 'bytes': count, 'segment': 0, 'total': count,
                        'segments': [{'segmentIndex': 0, 'device': 1, 'inode': 2, 'spoolBytes': count}],
                        'identities': [[1, 2]]}
            self.assertEqual(helper_deadline.end, cleanup_state['deadline'])
            (self.root / 'helper-original').write_bytes(raw)
            time.sleep(max(0, helper_deadline.end - time.monotonic()) + .02)
            helper_deadline.remaining(time.monotonic())
            self.fail('Late helper spool must not report success')

        def bind_wait4(_child, _sha, cutoff):
            if startup_mode == 'wait4-bind-failure':
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture wait4 bind deadline')
            wait4_deadlines.append(cutoff)
            return FixtureWait4()

        identity = dict(observed, pid=999) if startup_mode == 'identity-mismatch' else observed
        patches = [
            patch.object(execution, 'load_configuration', return_value=config),
            patch.object(execution, 'require_accounted_unit_clients'),
            patch.object(linux_job, 'installed_adapter'),
            patch.object(execution, 'verify_loaded_closure', return_value={'kernelBoundaryFixture': True}),
            patch.object(execution, 'clock_identity', return_value={'bootId': 'fixture-boot', 'timeNamespaceInode': 4321}),
            patch('tools.cfd.task20_manager.seal_origin_bytes', return_value=b'kernel-boundary-fixture'),
            patch('tools.cfd.task20_manager.persist_seal_origin', side_effect=persist_origin),
            patch('tools.cfd.task20_manager.persist_payload_exit', side_effect=persist_payload),
            patch('tools.cfd.task20_manager.append_manager_stderr', side_effect=append_stderr),
            patch('tools.cfd.task20_manager.append_manager_helper', side_effect=append_helper),
            patch('tools.cfd.task20_initialization.run_helper', side_effect=helper),
            patch.object(linux_job, 'process_identity', return_value=SimpleNamespace(pid=77, start_ticks=88,
                boot_id='fixture-boot', uid=0, cgroup_path='/fixture/manager')),
            patch.object(execution, 'aggregate_scope', return_value={}),
            patch.object(execution, 'stop_original', side_effect=stop),
            patch.object(execution, 'FdChannel', side_effect=[bootstrap, native]),
            patch.object(execution, 'bounded_launcher', launch),
            patch.object(execution, 'DirectChildWait4', side_effect=bind_wait4),
            patch.object(execution, 'unit_identity', return_value=identity,
                side_effect=(contracts.ContractError('BlockBudgetExceeded', '', 'fixture identity deadline')
                             if startup_mode == 'identity-unavailable' else None)),
            patch.object(execution, 'handover_root', side_effect=handover),
            patch.object(execution.select, 'select', side_effect=ready),
            patch.object(execution.os, 'read', side_effect=read_pipe),
        ]
        with ExitStack() as patch_stack:
            for patcher in patches:
                patch_stack.enter_context(patcher)
            if active_control is not None:
                with self.assertRaises(contracts.ContractError) as caught:
                    execution.enter_configured_manager(value, binding, self.root)
                self.assertEqual(caught.exception.code, 'UnknownField')
                self.assertFalse(any(f.get('action') == active_control and 'unexpected' in f for f in sent))
                self.assertEqual(len(stop_deadlines), 1)
                return
            if startup_mode is not None:
                with self.assertRaises(contracts.ContractError) as caught:
                    execution.enter_configured_manager(value, binding, self.root)
                self.assertEqual(caught.exception.code,
                                 'StorageFailure' if startup_mode in ('handover-failure', 'handover-failure-exited')
                                 else 'Cancelled' if startup_mode in ('cancel-after-binding', 'cancel-after-persist',
                                                                      'origin-ack-cancel', 'origin-ack-then-cancel',
                                                                      'helper-cancel')
                                 else 'OwnershipOrRecoveryUnknown')
                self.assertEqual(len(stop_deadlines), 0 if startup_mode in ('identity-mismatch',
                    'identity-unavailable', 'wait4-bind-failure', 'helper-cancel-uncertain') else 1)
                if startup_mode in ('identity-unavailable', 'wait4-bind-failure'):
                    self.assertIsInstance(caught.exception.__cause__, contracts.ContractError)
                    self.assertEqual(caught.exception.__cause__.code, 'BlockBudgetExceeded')
                    self.assertIn('not confirmed', caught.exception.reason)
                    self.assertIn('BlockBudgetExceeded', caught.exception.reason)
                if startup_mode == 'stop-deadline':
                    self.assertIsInstance(caught.exception.__cause__, contracts.ContractError)
                    self.assertEqual(caught.exception.__cause__.code, 'BlockBudgetExceeded')
                if startup_mode == 'stop-io-failure':
                    self.assertIsInstance(caught.exception.__cause__, OSError)
                    self.assertIn('fixture stop I/O failed', caught.exception.reason)
                if startup_mode == 'stop-wait-timeout':
                    self.assertIsInstance(caught.exception.__cause__, subprocess.TimeoutExpired)
                if startup_mode in ('stop-deadline', 'stop-io-failure', 'stop-wait-timeout'):
                    self.assertIsInstance(caught.exception.__cause__.__context__, contracts.ContractError)
                    self.assertEqual(caught.exception.__cause__.__context__.code, 'StorageFailure')
                if startup_mode in cleanup_modes:
                    self.assertIsInstance(caught.exception.__cause__, contracts.ContractError)
                    self.assertEqual(caught.exception.__cause__.code, 'BlockBudgetExceeded')
                    self.assertLess(cleanup_state['deadline'], stop_deadlines[0])
                    self.assertFalse(any(f.get('event') == 'manager_helper_commit' for f in sent))
                    if startup_mode == 'cleanup-helper-deadline':
                        self.assertEqual((self.root / 'helper-original').read_bytes(), b'fixture-original')
                    else:
                        self.assertEqual(ack_receive_deadlines, [cleanup_state['deadline']])
                        self.assertFalse((self.root / 'manager.stderr').exists())
                if startup_mode == 'stop-failure':
                    self.assertIsInstance(caught.exception.__context__, contracts.ContractError)
                    self.assertEqual(caught.exception.__context__.code, 'StorageFailure')
                if startup_mode in ('cancel-after-binding', 'cancel-after-persist',
                                    'origin-ack-cancel', 'origin-ack-then-cancel'):
                    self.assertLessEqual(stop_deadlines[0], end - 10)
                    markers = [frame for frame in sent if frame.get('event') == 'manager_cleanup_begin']
                    self.assertEqual(len(markers), 1)
                    self.assertEqual({key: markers[0][key] for key in owner.frame()}, owner.frame())
                    self.assertLessEqual(markers[0]['guestDeadline_s'], end - 10)
                elif startup_mode == 'helper-cancel':
                    events = [frame['event'] for frame in sent if 'event' in frame]
                    self.assertEqual(events.count('manager_cleanup_begin'), 1)
                    self.assertLess(events.index('manager_cleanup_begin'), events.index('manager_helper_precharge'))
                    self.assertLess(events.index('manager_helper_precharge'), events.index('manager_helper_commit'))
                    self.assertLessEqual(stop_deadlines[0], cleanup_state['deadline'])
                else:
                    self.assertFalse(any(frame.get('event') == 'manager_cleanup_begin' for frame in sent))
                if startup_mode.startswith('origin-ack-'):
                    self.assertEqual(persisted_origins, [])
                self.assertFalse(any(f.get('action') == 'ownership_ready' for f in sent))
                self.assertFalse(any(f.get('event') in ('root_binding_saved', 'finished', 'manager_finished')
                                     for f in sent))
                return
            if hello_mode is not None:
                with self.assertRaises(contracts.ContractError) as caught:
                    execution.enter_configured_manager(value, binding, self.root)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertIsInstance(caught.exception.__cause__, contracts.ContractError)
                self.assertEqual(caught.exception.__cause__.code,
                                 'LogBudgetExceeded' if hello_mode == 'over-grant'
                                 else 'BlockBudgetExceeded' if hello_mode == 'timeout'
                                 else 'Cancelled' if hello_mode in ('buffered-cancel', 'late-cancel', 'cancel-only')
                                 else 'OwnershipOrRecoveryUnknown')
                self.assertEqual(stop_deadlines, [])
                self.assertFalse(any(f.get('event') in ('ownership_ready', 'manager_finished',
                                                       'manager_log_precharge') for f in sent))
                self.assertFalse((self.root / 'manager.stderr').exists())
                if hello_mode in ('buffered-cancel', 'late-cancel', 'cancel-only'):
                    self.assertIsNotNone(stop_limits[0])
                    self.assertLessEqual(stop_limits[0].end, end)
                    if hello_mode == 'buffered-cancel':
                        self.assertEqual(stop_limits[0].end, end - 10)
                    elif hello_mode == 'late-cancel':
                        self.assertEqual(stop_limits[0].end, end)
                return
            if tail_mode in ('buffered-extra', 'exited-with-extra-tail', 'stdout', 'cancel',
                             'lease-loss', 'stderr-over-grant'):
                with self.assertRaises(contracts.ContractError) as caught:
                    execution.enter_configured_manager(value, binding, self.root)
                self.assertEqual(caught.exception.code, 'Cancelled' if tail_mode == 'cancel'
                                 else 'LogBudgetExceeded' if tail_mode == 'stderr-over-grant'
                                 else 'OwnershipOrRecoveryUnknown')
                self.assertFalse(any(f.get('event') in ('finished', 'manager_finished') for f in sent))
                if tail_mode == 'cancel':
                    self.assertTrue(stop_deadlines)
                    self.assertLessEqual(stop_deadlines[0], end - 1)
                    self.assertFalse(any(f.get('action') == 'lease' for f in sent))
                    markers = [frame for frame in sent if frame.get('event') == 'manager_cleanup_begin']
                    self.assertEqual(len(markers), 1)
                    self.assertLessEqual(markers[0]['guestDeadline_s'], end - 1)
                if tail_mode == 'exited-with-extra-tail':
                    self.assertEqual(len(stop_deadlines), 1)
                if tail_mode == 'stderr-over-grant':
                    self.assertFalse((self.root / 'manager.stderr').exists())
                return
            if payload_ack_mode is not None:
                with self.assertRaises(contracts.ContractError) as caught:
                    execution.enter_configured_manager(value, binding, self.root)
                self.assertEqual(caught.exception.code,
                                 'Cancelled' if payload_ack_mode.startswith('cancel-')
                                 else 'MissingField' if payload_ack_mode == 'missing-hash'
                                 else 'OwnershipOrRecoveryUnknown')
                self.assertEqual(len(persisted_payload), 1 if payload_ack_mode.startswith('write-count') else 0)
                self.assertFalse(any(f.get('event') == 'manager_finished' for f in sent))
                return
            if ack_mode is None:
                self.assertEqual(execution.enter_configured_manager(value, binding, self.root), 0)
            elif ack_mode == 'persist-failure':
                with self.assertRaises(OSError):
                    execution.enter_configured_manager(value, binding, self.root)
            else:
                with self.assertRaises(contracts.ContractError) as caught:
                    execution.enter_configured_manager(value, binding, self.root)
                self.assertEqual(caught.exception.code, 'Cancelled' if ack_mode == 'cancel'
                                 else 'MissingField' if ack_mode == 'missing-hash'
                                 else 'OwnershipOrRecoveryUnknown')
                if ack_mode == 'cancel':
                    self.assertEqual(bootstrap.deadline.end, end)
                    self.assertEqual(len(ack_receive_deadlines), 1)
                    self.assertLessEqual(ack_receive_deadlines[0], end - 1)
                    self.assertIsNotNone(stop_limits[0])
                    self.assertLessEqual(stop_limits[0].end, end - 1)
        if ack_mode in ('missing-native-owner', 'persist-failure', 'early-eof'):
            self.assertFalse(any(f.get('event') == 'manager_finished' for f in sent))
            return
        if stderr_eof:
            self.assertTrue(stderr_state['saw_eof'])
            self.assertTrue(stderr_state['removed'])
            if stderr_bytes:
                self.assertEqual((self.root / 'manager.stderr').read_bytes(), stderr_bytes)
                self.assertIn({'event': 'manager_log_precharge', **owner.frame(),
                               'sequence': 1, 'bytes': len(stderr_bytes), 'sha256': contracts.digest(stderr_bytes)}, sent)
        if tail_stderr:
            self.assertEqual((self.root / 'manager.stderr').read_bytes(), tail_stderr)
            late_precharge = {'event': 'manager_log_precharge', **owner.frame(), 'sequence': 1,
                              'bytes': len(tail_stderr), 'sha256': contracts.digest(tail_stderr)}
            self.assertLess(sent.index(late_precharge), sent.index(finished))
        self.assertTrue(any(f.get('action') == 'solver_deadline_ack' for f in sent))
        events = [frame for frame in sent if 'event' in frame]
        finished = next(i for i, frame in enumerate(events) if frame['event'] == 'finished')
        tail, persisted, terminal = events[finished + 1:]
        self.assertEqual(tail['event'], 'payload_exit_precharge')
        self.assertEqual(persisted['event'], 'fixture_payload_persisted')
        self.assertEqual(terminal, {'event': 'manager_finished', **owner.frame(),
                                    'nativeUnitWaitExit': 0, 'managerContractExit': 0,
                                    'payloadExitBytes': len(persisted_payload[0]),
                                    'payloadExitSha256': contracts.digest(persisted_payload[0])})
        self.assertEqual(tail['bytes'], len(persisted_payload[0]))
        self.assertEqual(tail['sha256'], contracts.digest(persisted_payload[0]))
        self.assertEqual(tail['rootBindingSha256'], 'a' * 64)
        payload = contracts.strict_json(persisted_payload[0])
        self.assertEqual(payload['nativeOwner'], native_owner)
        self.assertEqual(payload['nativeLauncherWait4'], observation)
        enrichment = {key: observed[key] for key in ('bootId', 'uid', 'cgroupPath', 'unitInvocationId')}
        stages = [stage] + ([extra_stage] if extra_stage is not None else [])
        self.assertEqual(payload['nativeActors'], [{**item, **enrichment} for item in stages])
        self.assertIs(payload['scopeCoverage']['nativePayloadMonotone'], False)
        self.assertIs(payload['scopeCoverage']['allNativeTransportAndUnitActors'], False)
        self.assertNotIn('positiveOutput_bytes', payload)
        if forged_transport:
            self.assertTrue(payload['scopeCoverage']['missing'])
        self.assertIn(stage, sent)

    def test_manager_transport_and_native_reservations_share_one_journal(self):
        writer = job.LogicalWriter(self.root / 'spool', 100000, 1000, self.run, 0, str(uuid.uuid4()))
        logs = SharedLogs(writer, 4096)
        logs.allocate(1024)
        account_bridge(logs, 'event', contracts.encoded({'event': 'manager_log_precharge', 'bytes': 800}))
        with self.assertRaises(contracts.ContractError):
            account_bridge(logs, 'stderr', b't' * 225)
        account_bridge(logs, 'event', contracts.encoded({'event': 'log_precharge', 'bytes': 3072}))
        with self.assertRaises(contracts.ContractError):
            account_bridge(logs, 'event', contracts.encoded({'event': 'log_precharge', 'bytes': 1}))
        self.assertFalse((writer.root / 'bridge.stderr').exists())
        self.assertLessEqual(sum(logs.charged.values()), 4096)
