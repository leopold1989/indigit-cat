"""Ordinary Linux child exercises the manager tail; privileged boundaries are fixtures."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import threading
import time
import traceback
import unittest
from unittest.mock import DEFAULT, patch
import uuid

from tools.cfd import contracts, job, linux_job, task20_dispatch, task20_execution as execution
from tools.cfd.task20_configuration import ManagerHelper, parse_configuration
from tools.cfd.task20_helper_protocol import UNIT_IDENTITY_FIELDS
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner
from tools.cfd.tests.test_job_contract import preserved_root
from tools.cfd.tests.test_task20_cancel_cleanup_host import HostFixture
from tools.cfd.tests.test_task20_runtime import config_fixture


NATIVE = r"""
import hashlib, json, os, sys, time
from pathlib import Path

owner = json.loads(sys.argv[1])
end = float(sys.argv[2])
mode = sys.argv[3]
identity = {'pid': os.getpid(), 'startTicks': 123, 'uid': 61234, 'gid': 61234,
            'unitInvocationId': 'fixture'}
def send(frame):
    print(json.dumps(frame, separators=(',', ':')), flush=True)
def read():
    return json.loads(sys.stdin.buffer.readline())

hello = {'event': 'HELLO', **owner, **identity}
if mode.startswith(('stderr-', 'commit-')):
    sys.stderr.buffer.write(b'X')
    sys.stderr.flush()
    if mode == 'stderr-success':
        send(hello)
    else:
        time.sleep(10)
elif mode in ('pre-hello-partial', 'pre-hello-stderr-eof',
            'pre-hello-cancel', 'pre-hello-cancel-fragment', 'pre-hello-cancel-incomplete'):
    raw = json.dumps(hello, separators=(',', ':')).encode() + b'\n'
    middle = len(raw) // 2
    os.write(1, raw[:middle])
    if mode == 'pre-hello-stderr-eof':
        os.close(2)
        time.sleep(.1)
    elif mode.startswith('pre-hello-cancel'):
        sys.stderr.buffer.write(b'x')
        sys.stderr.flush()
        time.sleep(10)
    else:
        sys.stderr.buffer.write(b'x' * 262144)
        sys.stderr.flush()
    os.write(1, raw[middle:])
else:
    send(hello)
if mode in ('root-binding-interleaved', 'origin-ack-interleaved'):
    while not os.path.exists(sys.argv[4]):
        if time.monotonic() >= end:
            sys.exit(71)
        time.sleep(.005)
    sys.stderr.buffer.write(b'R' if mode == 'root-binding-interleaved' else b'O')
    sys.stderr.flush()
if mode == 'root-binding-stderr':
    sys.stderr.buffer.write(b'x' * 262144)
    sys.stderr.flush()
assert read()['action'] == 'ownership_ready'
send({'event': 'owner', **owner, **{k: identity[k] for k in ('pid', 'startTicks', 'uid', 'unitInvocationId')},
      'bootId': 'fixture-boot', 'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 1234})
if mode.startswith('native-log-'):
    stage = {'event': 'stage_started', 'name': 'blockMesh', 'pid': os.getpid() + 1,
             'startTicks': 124, 'pgid': os.getpid() + 1, 'argv': ['/fixture/blockMesh']}
    if mode != 'native-log-journal-before-stage':
        send(stage)
    stream = 'native.events.jsonl' if mode == 'native-log-journal-before-stage' else 'blockMesh.stdout'
    precharge = {'event': 'log_precharge', **owner, 'sequence': 1, 'stream': stream,
                 'bytes': 3, 'sha256': hashlib.sha256(b'abc').hexdigest()}
    send(precharge)
    if mode == 'native-log-stderr-interleave':
        while not os.path.exists(sys.argv[4]):
            if time.monotonic() >= end:
                sys.exit(73)
            time.sleep(.005)
        sys.stderr.buffer.write(b'L')
        sys.stderr.flush()
    while True:
        frame = read()
        if frame['action'] != 'lease':
            break
    expected = {'action': 'native_log_precharge_ack', **owner,
                **{key: precharge[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}}
    if frame != expected:
        sys.exit(72)
    Path(sys.argv[4]).with_name('native-write-after-ack').write_bytes(b'abc')
    if mode == 'native-log-journal-before-stage':
        send(stage)
solver = {'event': 'solver_slot_reserved', **owner, 'guestDeadline_s': end - 1}
if mode in ('active-fragment-native-cancel', 'active-fragment-host-cancel'):
    if mode == 'active-fragment-native-cancel':
        while read()['action'] != 'lease':
            pass
        raw = json.dumps({'event': 'fixture-progress', **owner}, separators=(',', ':')).encode() + b'\n'
        middle = len(raw) // 2
        os.write(1, raw[:middle])
    else:
        time.sleep(.3)
    sys.stderr.buffer.write(b'A')
    sys.stderr.flush()
    while read()['action'] != 'cancel_deadline':
        pass
    while read()['action'] != 'cancel':
        pass
    sys.stderr.buffer.write(b'B')
    sys.stderr.flush()
    if mode == 'active-fragment-native-cancel':
        os.write(1, raw[middle:])
    send({'event': 'finished', **owner, 'contractExit': 1})
    sys.exit(0)
elif mode.startswith('active-stderr-'):
    while read()['action'] != 'lease':
        pass
    sys.stderr.buffer.write(b'L')
    sys.stderr.flush()
    if mode == 'active-stderr-cancel-flood':
        sys.stderr.buffer.write(b'x' * 262144)
        sys.stderr.flush()
    if mode == 'active-stderr-lease-renew':
        while read()['action'] != 'lease':
            pass
        send(solver)
    else:
        time.sleep(10)
elif mode == 'active-fragment-host-overflow':
    time.sleep(10)
elif mode == 'active-fragment-host-stalled':
    time.sleep(.3)
    sys.stderr.buffer.write(b'x')
    sys.stderr.flush()
    time.sleep(10)
elif mode == 'active-closed-native-input':
    os.close(0)
    sys.stderr.buffer.write(b'P')
    sys.stderr.flush()
    time.sleep(10)
elif mode in ('active-write-host', 'active-write-host-event'):
    while read()['action'] != 'lease':
        pass
    if mode == 'active-write-host':
        sys.stderr.buffer.write(b'x')
        sys.stderr.flush()
    else:
        send(solver)
    time.sleep(10)
elif mode in ('active-write-native', 'active-write-cancel', 'active-write-cancel-short'):
    time.sleep(10)
elif mode == 'active-only-deadline':
    while read()['action'] != 'cancel_deadline':
        pass
    time.sleep(10)
elif mode == 'active-write-solver':
    time.sleep(.3)
    send(solver)
    time.sleep(10)
elif mode == 'active-lease-validation-stalled':
    while read()['action'] != 'lease':
        pass
    send(solver)
elif mode in ('active-fragment-native-eof', 'active-fragment-native-overflow', 'active-fragment-native-exact'):
    sys.stderr.buffer.write(b'E')
    sys.stderr.flush()
    if mode == 'active-fragment-native-eof':
        os.write(1, b'{"event":')
    elif mode == 'active-fragment-native-exact':
        frame = {'event': 'fixture-cap', 'padding': ['x' * 4096] * 255 + ['']}
        raw = json.dumps(frame, separators=(',', ':')).encode() + b'\n'
        fill = 1048576 - len(raw)
        assert 0 <= fill <= 4096
        frame['padding'][-1] = 'x' * fill
        raw = json.dumps(frame, separators=(',', ':')).encode() + b'\n'
        assert len(raw) == 1048576
        sys.stdout.buffer.write(raw)
        sys.stdout.flush()
    else:
        sys.stdout.buffer.write(b'x' * 1048577)
        sys.stdout.flush()
    sys.exit(0)
elif mode == 'active-fragment-native-stderr':
    while read()['action'] != 'lease':
        pass
    raw = json.dumps(solver, separators=(',', ':')).encode() + b'\n'
    middle = len(raw) // 2
    os.write(1, raw[:middle])
    sys.stderr.buffer.write(b'x' * 262144)
    sys.stderr.flush()
    os.write(1, raw[middle:])
elif mode == 'active-fragment-host-stderr':
    time.sleep(.3)
    sys.stderr.buffer.write(b'x' * 262144)
    sys.stderr.flush()
    send(solver)
elif mode == 'tail-fragment-host-stderr':
    while read()['action'] != 'lease':
        pass
    send(solver)
elif mode.startswith('tail-stderr-'):
    while read()['action'] != 'lease':
        pass
    send(solver)
elif mode == 'active-fragment-host-exact':
    while read()['action'] != 'lease':
        pass
    send(solver)
else:
    send(solver)
while read()['action'] != 'solver_deadline_ack':
    pass
if mode in ('backpressure', 'backpressure-finish'):
    while read()['action'] != 'lease':
        pass
send({'event': 'finished', **owner, 'contractExit': 0})
if mode.startswith('tail-stderr-'):
    if mode != 'tail-stderr-racy':
        sys.stdin.buffer.read()
    sys.stderr.buffer.write(b'T')
    sys.stderr.flush()
if mode == 'tail-fragment-host-stderr':
    time.sleep(.3)
if (not mode.startswith(('finish-', 'payload-', 'native-log-'))
        and mode not in ('backpressure-finish', 'pre-hello-partial', 'pre-hello-stderr-eof', 'root-binding-stderr',
                         'root-binding-interleaved', 'origin-ack-interleaved', 'active-stderr-lease-renew',
                         'tail-stderr-lease-renew', 'tail-stderr-no-ack', 'tail-stderr-racy',
                         'active-fragment-native-stderr', 'active-fragment-host-stderr',
                         'tail-lease-validation-stalled')):
    sys.stderr.buffer.write(b'x' if mode == 'partial-control' else b'x' * 262144)
    sys.stderr.flush()
if mode in ('partial-control', 'tail-lease-validation-stalled'):
    time.sleep(10)
"""


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires an ordinary non-root Linux child and pipes')
class LauncherTailIntegrationTests(unittest.TestCase):
    def test_prehello_stderr_requires_durable_host_ack_before_spooling(self) -> None:
        self._run_case('stderr-no-ack')

    def test_prehello_stderr_accepts_matching_ack(self) -> None:
        self._run_case('stderr-success')

    def test_prehello_stderr_rejects_malformed_stale_or_replayed_ack(self) -> None:
        for mode in ('stderr-partial-ack', 'stderr-wrong-owner', 'stderr-wrong-sequence',
                     'stderr-sequence-alias', 'stderr-wrong-bytes', 'stderr-bytes-alias',
                     'stderr-wrong-hash', 'stderr-missing-hash', 'stderr-extra-field',
                     'stderr-unexpected-action', 'stderr-replay-ack'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_prehello_stderr_observes_cancellation_around_ack(self) -> None:
        for mode in ('stderr-cancel-before-ack', 'stderr-ack-then-cancel'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_prehello_stderr_commit_rejects_bad_ack_without_discarding_original(self) -> None:
        for mode in ('commit-wrong-owner', 'commit-wrong-sequence', 'commit-bytes-alias',
                     'commit-wrong-hash', 'commit-wrong-segment', 'commit-wrong-inode',
                     'commit-wrong-size', 'commit-missing-field', 'commit-extra-field',
                     'commit-replay', 'commit-cancel', 'commit-no-ack', 'commit-partial-ack'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_native_log_precharge_ack_and_stderr_interleaving(self) -> None:
        for mode in ('native-log-success', 'native-log-stderr-interleave',
                     'native-log-wrong-ack', 'native-log-replayed-ack', 'native-log-cancel'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_native_journal_precharge_can_precede_first_stage(self) -> None:
        self._run_case('native-log-journal-before-stage')

    def test_root_binding_can_arrive_before_stderr_ack(self) -> None:
        self._run_case('root-binding-interleaved')

    def test_origin_ack_can_arrive_before_stderr_ack(self) -> None:
        self._run_case('origin-ack-interleaved')

    def test_active_stderr_ack_wait_forwards_fresh_leases(self) -> None:
        self._run_case('active-stderr-lease-renew')

    def test_tail_stderr_ack_wait_renews_without_closed_native_control(self) -> None:
        self._run_case('tail-stderr-lease-renew')

    def test_finished_frame_precedes_simultaneously_ready_tail_stderr(self) -> None:
        self._run_case('tail-stderr-racy')

    def test_active_stderr_ack_wait_fails_closed(self) -> None:
        for mode in ('active-stderr-no-ack', 'active-stderr-partial-ack', 'active-stderr-mismatched-ack',
                     'active-stderr-ack-validation-stalled', 'active-stderr-lease-validation-stalled',
                     'active-stderr-cancel-before-ack', 'active-stderr-ack-then-cancel'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_active_stderr_late_write_or_cancel_during_write_blocks_further_phases(self) -> None:
        for mode in ('active-stderr-persist-stalled', 'active-stderr-cancel-during-write'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_interrupted_stderr_requires_stop_attempt_or_unknown(self) -> None:
        for mode in ('active-stderr-cancel-before-ack', 'active-stderr-ack-then-cancel',
                     'active-stderr-cancel-during-write'):
            with self.subTest(mode=mode):
                self._run_case(mode, expect_unconfirmed=True)

    def test_suspended_stderr_backpressure_does_not_block_cleanup_pulse(self) -> None:
        self._run_case('active-stderr-cancel-flood')

    def test_host_and_manager_exchange_suspended_stderr_cleanup(self) -> None:
        self._run_host_manager_handoff(fail_cleanup_ack=False)

    def test_host_and_manager_exchange_queued_stderr_cleanup(self) -> None:
        self._run_host_manager_handoff(fail_cleanup_ack=False, queued_precharge=True)

    def test_host_and_manager_do_not_stop_after_failed_cleanup_ack(self) -> None:
        self._run_host_manager_handoff(fail_cleanup_ack=True)

    def test_suspended_stderr_requires_exact_cleanup_ack_before_stop(self) -> None:
        for fault in ('missing', 'partial', 'wrong-owner', 'wrong-sequence', 'boolean-sequence',
                      'wrong-bytes', 'wrong-hash', 'missing-field', 'extra-field',
                      'extended-deadline', 'duplicate', 'stale-stderr-ack', 'missing-stderr-ack'):
            with self.subTest(fault=fault):
                self._run_case('active-stderr-suspend-' + fault)

    def test_blocked_cancel_write_requires_stop_attempt_or_unknown(self) -> None:
        self._run_case('active-write-cancel', expect_unconfirmed=True)

    def test_fragmented_cancel_requires_stop_attempt_or_unknown(self) -> None:
        for mode in ('active-fragment-native-cancel', 'active-fragment-host-cancel'):
            with self.subTest(mode=mode):
                self._run_case(mode, expect_unconfirmed=True)

    def test_tail_stderr_is_not_spooled_without_ack(self) -> None:
        self._run_case('tail-stderr-no-ack')

    def test_manager_drains_stderr_while_hello_is_fragmented(self) -> None:
        self._run_case('pre-hello-partial')

    def test_manager_removes_stderr_eof_before_hello_completes(self) -> None:
        self._run_case('pre-hello-stderr-eof')

    def test_manager_observes_cancel_before_fragmented_hello(self) -> None:
        self._run_case('pre-hello-cancel')

    def test_fragmented_cancel_before_hello_is_not_lost(self) -> None:
        self._run_case('pre-hello-cancel-fragment')

    def test_incomplete_prehello_control_cannot_extend_original_deadline(self) -> None:
        self._run_case('pre-hello-cancel-incomplete')

    def test_manager_stops_original_after_cancel_while_awaiting_root_binding(self) -> None:
        self._run_case('root-binding-cancel')

    def test_manager_stops_original_after_fragmented_root_binding_cancel(self) -> None:
        self._run_case('root-binding-cancel-fragment')

    def test_manager_drains_stderr_while_awaiting_root_binding(self) -> None:
        self._run_case('root-binding-stderr')

    def test_manager_waits_for_durable_origin_ack(self) -> None:
        self._run_case('origin-no-ack')

    def test_manager_observes_cancel_before_origin_ack(self) -> None:
        self._run_case('origin-cancel-before-ack')

    def test_manager_observes_cancel_queued_after_origin_ack(self) -> None:
        self._run_case('origin-ack-then-cancel')

    def test_manager_drains_stderr_during_fragmented_native_frame(self) -> None:
        self._run_case('active-fragment-native-stderr')

    def test_manager_drains_stderr_during_fragmented_host_control(self) -> None:
        self._run_case('active-fragment-host-stderr')

    def test_manager_forwards_cancel_during_fragmented_native_frame(self) -> None:
        self._run_case('active-fragment-native-cancel')

    def test_manager_forwards_fragmented_host_cancel(self) -> None:
        self._run_case('active-fragment-host-cancel')

    def test_fragmented_active_host_control_cannot_extend_lease(self) -> None:
        self._run_case('active-fragment-host-stalled')

    def test_fragmented_active_native_eof_is_rejected(self) -> None:
        self._run_case('active-fragment-native-eof')

    def test_oversized_active_native_frame_is_rejected(self) -> None:
        self._run_case('active-fragment-native-overflow')

    def test_exact_limit_native_frame_reaches_original_log_grant(self) -> None:
        self._run_case('active-fragment-native-exact')

    def test_oversized_active_host_control_is_rejected(self) -> None:
        self._run_case('active-fragment-host-overflow')

    def test_exact_limit_active_host_control_is_accepted(self) -> None:
        self._run_case('active-fragment-host-exact')

    def test_closed_native_control_pipe_fails_explicitly(self) -> None:
        self._run_case('active-closed-native-input')

    def test_active_blocked_host_write_cannot_extend_lease(self) -> None:
        self._run_case('active-write-host')

    def test_active_blocked_host_event_cannot_extend_lease(self) -> None:
        self._run_case('active-write-host-event')

    def test_active_blocked_native_write_cannot_extend_lease(self) -> None:
        self._run_case('active-write-native')

    def test_active_blocked_solver_ack_cannot_extend_lease(self) -> None:
        self._run_case('active-write-solver')

    def test_active_blocked_cancel_write_cannot_extend_cancel_deadline(self) -> None:
        self._run_case('active-write-cancel')

    def test_short_cancel_window_reserves_time_for_original_stop(self) -> None:
        self._run_case('active-write-cancel-short')

    def test_deadline_alone_starts_original_stop_before_expiry(self) -> None:
        self._run_case('active-only-deadline')

    def test_manager_finish_ack_cannot_outlive_last_observed_lease(self) -> None:
        self._run_case('finish-no-ack')

    def test_fragmented_manager_finish_ack_cannot_extend_lease(self) -> None:
        self._run_case('finish-partial-ack')

    def test_manager_finish_accepts_fresh_leases_before_ack(self) -> None:
        self._run_case('finish-lease-renew')

    def test_manager_finish_rejects_malformed_lease_before_ack(self) -> None:
        self._run_case('finish-invalid-lease')

    def test_manager_finish_rejects_stale_lease_before_ack(self) -> None:
        self._run_case('finish-stale-lease')

    def test_manager_finish_cannot_renew_lease_after_validation_expiry(self) -> None:
        self._run_case('finish-lease-validation-stalled')

    def test_active_cannot_renew_lease_after_validation_expiry(self) -> None:
        self._run_case('active-lease-validation-stalled')

    def test_launcher_tail_cannot_renew_lease_after_validation_expiry(self) -> None:
        self._run_case('tail-lease-validation-stalled')

    def test_manager_finish_honors_cancel_before_ack(self) -> None:
        self._run_case('finish-cancel')

    def test_manager_finish_precharge_write_cannot_extend_lease(self) -> None:
        self._run_case('finish-precharge-write-block')

    def test_payload_precharge_requires_ack_before_persisting(self) -> None:
        self._run_case('payload-no-ack')

    def test_fragmented_payload_precharge_ack_cannot_extend_lease(self) -> None:
        self._run_case('payload-partial-ack')

    def test_payload_precharge_rejects_mismatched_ack(self) -> None:
        self._run_case('payload-invalid-ack')

    def test_payload_precharge_observes_cancel_before_or_after_ack(self) -> None:
        for mode in ('payload-cancel-before-ack', 'payload-ack-then-cancel'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_payload_precharge_accepts_fresh_leases_before_ack(self) -> None:
        self._run_case('payload-lease-renew')

    def test_payload_precharge_rejects_malformed_or_stale_lease(self) -> None:
        for mode in ('payload-invalid-lease', 'payload-stale-lease'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_payload_precharge_cannot_accept_late_validation(self) -> None:
        for mode in ('payload-lease-validation-stalled', 'payload-ack-validation-stalled'):
            with self.subTest(mode=mode):
                self._run_case(mode)

    def test_manager_finished_write_cannot_extend_lease(self) -> None:
        self._run_case('finish-terminal-write-block')

    def test_slow_payload_persist_does_not_publish_after_observed_lease_expires(self) -> None:
        self._run_case('finish-persist-stalled')

    def test_manager_drains_tail_during_fragmented_host_control(self) -> None:
        self._run_case('tail-fragment-host-stderr')

    def test_manager_drains_real_child_stderr_before_publishing_finish(self) -> None:
        self._run_case('normal')

    def test_fragmented_host_control_cannot_extend_tail_lease(self) -> None:
        self._run_case('partial-control')

    def test_blocked_host_cannot_extend_tail_lease(self) -> None:
        self._run_case('backpressure')

    def test_blocked_finish_cannot_extend_tail_lease(self) -> None:
        self._run_case('backpressure-finish')

    def test_large_frame_send_expires_when_reader_stalls(self) -> None:
        reader, writer = os.pipe()
        program = (
            "import sys, time\n"
            "from tools.cfd.contracts import ContractError\n"
            "from tools.cfd.task20_protocol import Deadline, FdChannel\n"
            "channel = FdChannel(0, int(sys.argv[1]), Deadline(time.monotonic() + 0.5, 0))\n"
            "channel.max_bytes = 262144\n"
            "try:\n"
            "    channel.send({'payload': ['x' * 4096] * 32})\n"
            "except ContractError as exc:\n"
            "    print(exc.code, flush=True)\n"
            "else:\n"
            "    print('unexpected-success', flush=True)\n"
        )
        child = None
        try:
            child = subprocess.Popen([sys.executable, '-B', '-c', program, str(writer)],
                                     pass_fds=(writer,), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            os.close(writer)
            writer = -1
            try:
                stdout, stderr = child.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
                self.fail('large pipe write blocked past the original deadline')
            self.assertEqual(child.returncode, 0, stderr.decode(errors='replace'))
            self.assertEqual(stdout.strip(), b'BlockBudgetExceeded')
        finally:
            if child is not None and child.poll() is None:
                child.kill()
                child.wait()
            if writer != -1:
                os.close(writer)
            os.close(reader)

    def test_large_frame_round_trip_with_concurrent_reader(self) -> None:
        reader, writer = os.pipe()
        deadline = Deadline(time.monotonic() + 5, 0)
        sender, receiver = FdChannel(0, writer, deadline), FdChannel(reader, 1, deadline)
        sender.max_bytes = receiver.max_bytes = 262144
        frames, failures = [], []

        def receive() -> None:
            try:
                frames.append(receiver.receive())
            except BaseException as exc:
                failures.append(exc)

        thread = threading.Thread(target=receive, name='fixture-large-frame-reader')
        try:
            thread.start()
            sender.send({'payload': ['x' * 4096] * 32})
            thread.join(timeout=5)
        finally:
            os.close(writer)
            thread.join(timeout=5)
            os.close(reader)
        self.assertFalse(thread.is_alive())
        self.assertEqual(failures, [])
        self.assertEqual(frames, [{'payload': ['x' * 4096] * 32}])

    def _run_host_manager_handoff(self, *, fail_cleanup_ack: bool, queued_precharge: bool = False) -> None:
        """Real host/manager state machines over pipes; unit and helper are fixtures."""
        root = preserved_root(self._testMethodName)
        fixture = HostFixture(self)
        owner, context = fixture.owner, fixture.context
        budget = context.value['budget']
        config = parse_configuration(contracts.encoded(config_fixture(owner.run_id)), budget)
        config = replace(config, manager_log_bytes=context.configuration.manager_log_bytes,
                         stop_bound_s=2,
                         manager_helper=ManagerHelper('/usr/bin/systemctl', '/usr/bin/systemctl',
                                                       1, 'a' * 64))
        context.configuration.file_bytes = config.file_bytes
        context.root_bindings = lambda: {'fixture': 'not native authority'}
        binary_sha = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
        binding = dict(context.binding, nonce=owner.nonce, managerSha256=binary_sha, storage={})
        value = {**owner.frame(), 'budget': budget}
        argv = [sys.executable, '-I', '-S', '-B', '-u', '-c', NATIVE,
                json.dumps(owner.frame()), str(fixture.deadline.end),
                'active-stderr-cancel-flood', str(root / 'unused')]
        control_read, control_write = os.pipe()
        response_read, response_write = os.pipe()
        host_channel = FdChannel(response_read, control_write, fixture.deadline)
        host_channel.max_bytes = 1048576
        child_holder = {}
        trace = []
        events = []
        sent = []
        held_events = []
        host_errors = []
        manager_errors = []
        deadline_sent = threading.Event()
        precharge_acked = threading.Event()
        precharge_queued = threading.Event()
        marker_acked = threading.Event()
        helper_calls = []
        stop_calls = []
        real_select = select.select
        real_send = FdChannel.send
        original_launcher = execution.bounded_launcher
        manager_thread = threading.current_thread()

        class HostPipe:
            def send(self, frame, *, pulse=None, stop_deadline=None, deadline=None):
                if pulse is not None:
                    pulse()
                cutoff = deadline or fixture.deadline
                cutoff.remaining(time.monotonic())
                context.logs.append('manager', 'control/fixture-host-transport.raw',
                                    contracts.encoded(frame), deadline=cutoff)
                action = frame['action']
                if action == 'manager_cleanup_begin_ack':
                    marker = next(event for event in events if event.get('event') == 'manager_cleanup_begin')
                    saved = [contracts.strict_json((fixture.writer.root / path).read_bytes())
                             for path in fixture.writer.paths if path.startswith('control/native-event-')]
                    self_case.assertIn(marker, saved)
                    if fail_cleanup_ack:
                        raise OSError('fixture cleanup acknowledgement delivery failed')
                host_channel.deadline = Deadline(cutoff.end, 0)
                real_send(host_channel, frame, pulse=pulse)
                trace.append(('host-send', action, time.monotonic()))
                sent.append(frame)
                if action == 'manager_log_precharge_ack':
                    precharge_acked.set()
                elif action == 'cancel_deadline':
                    deadline_sent.set()
                elif action == 'manager_cleanup_begin_ack':
                    marker_acked.set()

            def receive(self, *, pulse=None):
                while True:
                    if pulse is not None:
                        pulse()
                    if held_events:
                        return held_events.pop(0)
                    cutoff = context.read_deadline
                    remaining = cutoff.remaining(time.monotonic())
                    if b'\n' not in host_channel.pending and not real_select([response_read], [], [],
                                                                              min(.05, remaining))[0]:
                        continue
                    host_channel.deadline = Deadline(cutoff.end, 0)
                    event = host_channel.receive()
                    context.logs.append('manager', 'control/fixture-manager-transport.raw',
                                        contracts.encoded(event), deadline=cutoff)
                    events.append(event)
                    trace.append(('host-receive', event.get('event'), time.monotonic()))
                    if queued_precharge and event.get('event') == 'manager_log_precharge':
                        held_events.append(event)
                        precharge_queued.set()
                        if pulse is not None:
                            pulse()
                        raise AssertionError('queued precharge did not trigger cancellation')
                    return event

        self_case = self
        pipe = HostPipe()
        context.exchange = lambda *_args: pipe

        def poll_cancel():
            if (precharge_acked.is_set() or precharge_queued.is_set()) and not fixture.cancelled.is_set():
                fixture.cutoff = Deadline(min(fixture.deadline.end, time.monotonic() + 4), 0)
                context.cancel_deadline = fixture.cutoff
                fixture.reader_deadline.shorten(fixture.cutoff)
                fixture.cancelled.set()

        context.cancel_endpoint.poll = poll_cancel

        def host_run():
            try:
                task20_dispatch.run_started(context)
            except BaseException as exc:
                host_errors.append(exc)

        @contextmanager
        def launch(command, deadline, **kwargs):
            with original_launcher(command, deadline, **kwargs) as child:
                child_holder['child'] = child
                yield child

        def channel_factory(read_fd, write_fd, deadline):
            if (read_fd, write_fd) == (0, 1):
                return FdChannel(control_read, response_write, deadline)
            return FdChannel(read_fd, write_fd, deadline)

        def fixture_select(reads, writes, errors, timeout):
            if threading.current_thread() is not manager_thread:
                return real_select(reads, writes, errors, timeout)
            translated = [control_read if fd == 0 else fd for fd in reads]
            ready, writable, failed = real_select(translated, writes, errors, timeout)
            return [0 if fd == control_read and 0 in reads else fd for fd in ready], writable, failed

        def hold_after_precharge(channel, frame, *, pulse=None):
            result = real_send(channel, frame, pulse=pulse)
            if channel.write_fd == response_write and frame.get('event') == 'manager_log_precharge':
                if not deadline_sent.wait(3):
                    raise TimeoutError('host did not deliver the original cancellation deadline')
            return result

        def observed(*_args, query):
            self.assertTrue(callable(query))
            return {'DynamicUser': 'yes', 'pid': child_holder['child'].pid, 'startTicks': 123,
                    'uid': 61234, 'gid': 61234, 'unitInvocationId': 'fixture',
                    'bootId': 'fixture-boot', 'sessionId': 42, 'pgid': 42,
                    'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 1234,
                    'unitName': 'fixture.service'}

        def spool(_config, stream, raw, write_deadline, *, previous):
            write_deadline.remaining(time.monotonic())
            path = root / ('manager-helper.' + stream)
            with path.open('ab' if previous is not None else 'xb') as output:
                self.assertEqual(output.write(raw), len(raw))
                output.flush()
                os.fsync(output.fileno())
            info = path.stat()
            return {'device': info.st_dev, 'inode': info.st_ino, 'bytes': info.st_size,
                    'segment': 0, 'total': info.st_size, 'identities': [[info.st_dev, info.st_ino]],
                    'segments': [{'segmentIndex': 0, 'device': info.st_dev,
                                  'inode': info.st_ino, 'spoolBytes': info.st_size}]}

        def fake_helper(args, logs, deadline, *, program, pulse, **_kwargs):
            self.assertTrue(marker_acked.is_set())
            self.assertEqual(program['sha256'], 'a' * 64)
            helper_calls.append(time.monotonic())
            trace.append(('fixture', 'helper', helper_calls[-1]))
            stderr_fd = child_holder['child'].stderr.fileno()
            self.assertIn(stderr_fd, real_select([stderr_fd], [], [], 0)[0])
            pulse()
            self.assertIn(stderr_fd, real_select([stderr_fd], [], [], 0)[0])
            boot = execution.clock_identity()['bootId']
            group = '/sys/fs/cgroup/cfdr2' + uuid.UUID(owner.run_id).hex + '.slice/cfdmgr' + \
                    uuid.UUID(owner.run_id).hex + '.service'
            birth = {'event': 'created', 'argv': args, 'pid': 321, 'startTicks': 654,
                     'bootId': boot, 'cgroupPath': group, 'cgroupInode': 987,
                     'programSha256': 'a' * 64}
            receipt = {'kind': 'linux-wait4-direct-child', 'pid': 321, 'startTicks': 654,
                       'bootId': boot, 'uid': 0, 'parentPid': 123, 'cgroupPath': group,
                       'cgroupInode': 987, 'cgroupScope': 'sampled-at-bind',
                       'executableSha256': 'a' * 64, 'executableScope': 'sampled-at-bind',
                       'exit': 0, 'user_s': .1, 'system_s': .2, 'total_s': .1 + .2,
                       'cpuScope': 'child-and-waited-descendants'}
            exited = {'event': 'exited', 'argv': args, 'pid': 321, 'startTicks': 654,
                      'bootId': boot, 'exit': 0, 'wait4': receipt}
            for target, raw in (('control/helper-events.jsonl', contracts.encoded(birth)),
                                ('control/initialization.stdout', b'fixture\n'),
                                ('control/helper-events.jsonl', contracts.encoded(exited))):
                logs.append('manager', target, raw, deadline=deadline)
                pulse()
            return b'fixture\n'

        def stop_original(_config, identity, cutoff, *, query):
            self.assertTrue(marker_acked.is_set())
            stop_calls.append((identity, cutoff.end, time.monotonic()))
            trace.append(('fixture', 'stop', stop_calls[-1][2]))
            unit = 'cfdjob' + uuid.UUID(owner.run_id).hex + '.service'
            query(['/usr/bin/systemctl', 'show', unit,
                   *('--property=' + field for field in UNIT_IDENTITY_FIELDS)])
            child_holder['child'].terminate()

        def unexpected_stderr_append(*_args, **_kwargs):
            raise AssertionError('cancelled stderr precharge must remain suspended')

        peer = threading.Thread(target=host_run, name='fixture-actual-host-dispatch')
        patches = [
            patch.object(execution, 'load_configuration', return_value=config),
            patch.multiple(execution, require_accounted_unit_clients=DEFAULT, verify_dependencies=DEFAULT),
            patch.object(execution, 'verify_loaded_closure'),
            patch.object(linux_job, 'installed_adapter'),
            patch.object(execution, 'aggregate_scope', return_value={}),
            patch.object(execution, 'unit_argv', return_value=argv),
            patch.object(execution, 'bounded_launcher', launch),
            patch.object(execution, 'stop_original', side_effect=stop_original),
            patch.object(execution, 'unit_identity', side_effect=observed),
            patch.object(execution, 'handover_root', return_value={'beforeOwner': 0, 'afterMode': 0o700,
                                                                  'afterOwner': 61234, 'afterGid': 61234}),
            patch.object(execution, 'FdChannel', side_effect=channel_factory),
            patch.object(FdChannel, 'send', new=hold_after_precharge),
            patch.object(execution.select, 'select', side_effect=fixture_select),
            patch('tools.cfd.task20_manager.seal_origin_bytes', return_value=b'fixture-origin'),
            patch('tools.cfd.task20_manager.persist_seal_origin',
                  side_effect=lambda *_args, precharged_origin, **_kwargs: len(precharged_origin)),
            patch('tools.cfd.task20_manager.append_manager_stderr', side_effect=unexpected_stderr_append),
            patch('tools.cfd.task20_manager.append_manager_helper', side_effect=spool),
            patch('tools.cfd.task20_initialization.run_helper', side_effect=fake_helper),
        ]
        try:
            with ExitStack() as stack:
                for patcher in patches:
                    stack.enter_context(patcher)
                peer.start()
                try:
                    execution.enter_configured_manager(value, binding, root)
                except BaseException as exc:
                    manager_errors.append(exc)
                    if not fail_cleanup_ack:
                        real_send(FdChannel(control_read, response_write, fixture.cutoff),
                                  {'event': 'error', 'code': getattr(exc, 'code', type(exc).__name__)})
                peer.join(timeout=6)
        finally:
            deadline_sent.set()
            for fd in (response_write, control_write, response_read, control_read):
                os.close(fd)
            if peer.ident is not None:
                peer.join(timeout=6)
            child = child_holder.get('child')
            if child is not None and child.poll() is None:
                child.kill()
                child.wait()
        self.assertFalse(peer.is_alive())
        self.assertEqual(len(host_errors), 1)
        self.assertIsInstance(host_errors[0], contracts.ContractError)
        self.assertEqual(host_errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(len(manager_errors), 1)
        self.assertIsInstance(manager_errors[0], contracts.ContractError)
        precharge = next(event for event in events if event.get('event') == 'manager_log_precharge')
        marker = next(event for event in events if event.get('event') == 'manager_cleanup_begin')
        self.assertEqual(marker['stderrPrecharge'],
                         {key: precharge[key] for key in ('sequence', 'bytes', 'sha256')})
        cancel = next(frame for frame in sent if frame['action'] == 'cancel_deadline')
        grant = next(frame for frame in sent if frame['action'] == 'deadline_grant')
        self.assertLessEqual(marker['guestDeadline_s'], cancel['guestDeadline_s'])
        self.assertLessEqual(cancel['guestDeadline_s'], grant['guestDeadline_s'])
        self.assertLessEqual(cancel['guestDeadline_s'], fixture.cutoff.end)
        paths = fixture.writer.paths
        expected_charge = sum(size for path, (size, _digest) in paths.items()
                              if path.startswith('control/native-event-')
                              or path in ('control/fixture-host-transport.raw',
                                          'control/fixture-manager-transport.raw'))
        expected_charge += sum(event['bytes'] for event in events
                               if event.get('event') in ('seal_origin_precharge', 'manager_log_precharge',
                                                         'manager_helper_precharge'))
        capacities, charged = context.logs.snapshot()
        self.assertEqual(capacities, {'manager': config.manager_log_bytes,
                                      'native': budget['log_bytes'] - config.manager_log_bytes})
        self.assertEqual(charged, {'manager': expected_charge, 'native': 0})
        self.assertFalse(any(event.get('event') in ('manager_log_commit', 'finished', 'manager_finished')
                             for event in events))
        actions = [frame['action'] for frame in sent]
        if queued_precharge:
            self.assertLess(actions.index('cancel'), actions.index('manager_log_precharge_ack'))
        else:
            self.assertNotIn('cancel', actions)
        if fail_cleanup_ack:
            self.assertFalse(marker_acked.is_set())
            self.assertEqual(stop_calls, [])
            self.assertEqual(helper_calls, [])
        else:
            diagnostic = ''.join(traceback.format_exception(manager_errors[0])) + '\n' + repr(trace)
            self.assertEqual(manager_errors[0].code, 'Cancelled', diagnostic)
            self.assertEqual(len(stop_calls), 1)
            self.assertEqual(len(helper_calls), 1)
            ack_time = next(when for source, action, when in trace
                            if source == 'host-send' and action == 'manager_cleanup_begin_ack')
            self.assertLessEqual(ack_time, stop_calls[0][2])
            self.assertLessEqual(stop_calls[0][1], marker['guestDeadline_s'])
            self.assertEqual(sum(event.get('event') == 'manager_helper_precharge' for event in events), 3)
            self.assertEqual(sum(event.get('event') == 'manager_helper_commit' for event in events), 3)
            self.assertEqual(events[-1], {'event': 'error', 'code': 'Cancelled'})

    def _run_case(self, mode: str, *, expect_unconfirmed: bool = False) -> None:
        root = preserved_root(self._testMethodName)
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        end = time.monotonic() + (3 if mode in ('stderr-no-ack', 'stderr-partial-ack',
                                                 'commit-no-ack', 'commit-partial-ack') else 7 if mode.startswith(
            ('pre-hello-', 'root-binding-', 'origin-', 'payload-', 'active-fragment-', 'active-closed-', 'active-write-', 'active-only-', 'finish-',
             'active-lease-', 'tail-fragment-', 'tail-lease-', 'stderr-', 'commit-', 'native-log-',
             'active-stderr-', 'tail-stderr-')) else 20)
        budget = dict(job.MAXIMA, log_bytes=404096)
        config = parse_configuration(contracts.encoded(config_fixture(owner.run_id)), budget)
        config = replace(config, manager_log_bytes=400000,
                         stop_bound_s=3 if mode in ('active-write-cancel', 'active-write-cancel-short') else config.stop_bound_s)
        if mode == 'active-stderr-cancel-flood':
            config = replace(config, manager_helper=ManagerHelper('/usr/bin/systemctl', '/usr/bin/systemctl',
                                                                  1, 'a' * 64))
        value = {**owner.frame(), 'budget': budget}
        binary_sha = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
        binding = {'nonce': owner.nonce, 'lease_s': 2 if mode in ('active-write-cancel', 'active-write-cancel-short') else 1, 'stopSealReserve_s': 0,
                   'managerSha256': binary_sha, 'storage': {}}
        startup_marker = root / 'release-stderr'
        argv = [sys.executable, '-I', '-S', '-B', '-u', '-c', NATIVE,
                json.dumps(owner.frame()), str(end), mode, str(startup_marker)]
        control_read, control_write = os.pipe()
        response_read, response_write = os.pipe()
        host = FdChannel(response_read, control_write, Deadline(end, 0))
        events: list[dict] = []
        failures: list[BaseException] = []
        payloads: list[dict] = []
        persisted_origins: list[bytes] = []
        child_holder = {}
        stop_calls = []
        cancel_end = []
        write_limits = []
        completed_writes = []
        finish_times = []
        payload_times = []
        finish_barrier = threading.Event()
        acknowledged_stderr = []
        interleaved_startup = []
        stderr_ack_times = []
        stderr_write_started = threading.Event()
        stderr_write_release = threading.Event()
        helper_pulses = []
        lease_validation_completed = threading.Event()
        reads_after_lease_validation = []
        early_stderr_eof = False
        original_launcher = execution.bounded_launcher
        real_select = select.select
        real_send = FdChannel.send
        real_require = Owner.require

        @contextmanager
        def launch(command, deadline, **kwargs):
            with original_launcher(command, deadline, **kwargs) as child:
                child_holder['child'] = child
                yield child

        def select_manager(reads, writes, errors, timeout):
            nonlocal early_stderr_eof
            if lease_validation_completed.is_set() and 0 in reads:
                reads_after_lease_validation.append(time.monotonic())
            stderr_fd = (child_holder['child'].stderr.fileno()
                         if mode == 'pre-hello-stderr-eof' and 'child' in child_holder else None)
            if stderr_fd is not None and early_stderr_eof:
                self.assertNotIn(stderr_fd, reads, 'EOF stderr must not be selected again')
            translated = [control_read if fd == 0 else fd for fd in reads]
            ready, writable, failed = real_select(translated, writes, errors, timeout)
            if stderr_fd is not None and stderr_fd in ready:
                early_stderr_eof = True
            return [0 if fd == control_read and 0 in reads else fd for fd in ready], writable, failed

        def channel_factory(read_fd, write_fd, deadline):
            if (read_fd, write_fd) == (0, 1):
                return FdChannel(control_read, response_write, deadline)
            return FdChannel(read_fd, write_fd, deadline)

        def capture_send(channel, frame, *, pulse=None):
            if mode.startswith(('active-write-', 'active-only-', 'active-stderr-', 'tail-stderr-', 'finish-', 'payload-')) and 'child' in child_holder:
                child = child_holder['child']
                native_fd = None if child.stdin.closed else child.stdin.fileno()
                if channel.write_fd in (response_write, native_fd):
                    write_limits.append((frame.get('event') or frame.get('action'),
                                         channel.deadline.end, time.monotonic()))
                    result = real_send(channel, frame, pulse=pulse)
                    completed_writes.append(frame.get('event') or frame.get('action'))
                    if mode == 'finish-precharge-write-block' and frame.get('event') == 'finished':
                        if not finish_barrier.wait(2):
                            raise TimeoutError('host did not fill response pipe')
                    return result
            return real_send(channel, frame, pulse=pulse)

        def fill_pipe(fd):
            import fcntl
            flags = fcntl.fcntl(fd, fcntl.F_GETFL)
            fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
            try:
                while True:
                    os.write(fd, b'x' * 4096)
            except BlockingIOError:
                pass
            finally:
                fcntl.fcntl(fd, fcntl.F_SETFL, flags)

        def delayed_owner_require(current, frame):
            delayed_active = mode == 'active-lease-validation-stalled'
            delayed_tail = (mode == 'tail-lease-validation-stalled' and 'child' in child_holder
                            and child_holder['child'].stdin.closed)
            delayed_finish = (mode == 'finish-lease-validation-stalled'
                              and 'manager_finished' in completed_writes)
            delayed_payload_lease = (mode == 'payload-lease-validation-stalled'
                                     and 'payload_exit_precharge' in completed_writes)
            delayed_payload_ack = (mode == 'payload-ack-validation-stalled'
                                   and frame.get('action') == 'payload_exit_precharge_ack')
            delayed_stderr_lease = (mode == 'active-stderr-lease-validation-stalled'
                                    and any(event.get('event') == 'manager_log_precharge' for event in events))
            delayed_stderr_ack = (mode == 'active-stderr-ack-validation-stalled'
                                  and frame.get('action') == 'manager_log_precharge_ack')
            if ((frame.get('action') == 'lease'
                 and (delayed_active or delayed_tail or delayed_finish or delayed_payload_lease
                      or delayed_stderr_lease))
                    or delayed_payload_ack or delayed_stderr_ack):
                time.sleep(1.1)
                result = real_require(current, frame)
                lease_validation_completed.set()
                return result
            return real_require(current, frame)

        def observed(*_args, query):
            self.assertTrue(callable(query))
            return {'DynamicUser': 'yes', 'pid': child_holder['child'].pid, 'startTicks': 123,
                    'uid': 61234, 'gid': 61234, 'unitInvocationId': 'fixture',
                    'bootId': 'fixture-boot', 'sessionId': 42, 'pgid': 42,
                    'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 1234,
                    'unitName': 'fixture.service'}

        def host_peer():
            def stderr_ack(event):
                return {'action': 'manager_log_precharge_ack', **owner.frame(),
                        'sequence': event['sequence'], 'bytes': event['bytes'], 'sha256': event['sha256']}

            def acknowledge_stderr(event):
                ack = stderr_ack(event)
                acknowledged_stderr.append(ack)
                host.send(ack)

            try:
                host.send({'action': 'deadline_sample_request', **owner.frame(), 'sampleNonce': 'sample',
                           'logGrant': {'manager_bytes': 400000, 'native_bytes': 4096,
                                        'log_bytes': 404096}})
                sample = host.receive()
                if sample.get('event') != 'deadline_sample':
                    raise AssertionError('missing manager clock sample')
                host.send({'action': 'deadline_grant', **owner.frame(), 'sampleNonce': 'sample',
                           'guestDeadline_s': end})
                root_saved = native_finished = False
                next_lease = 0.0
                binding_sent = False
                startup_log_bytes = 0
                owner_forwarded = False
                partial_lease = b''
                cancel_sent = False
                initial_tail_lease_sent = tail_fragment_completed = False
                active_initial_lease_sent = False
                active_wait_finished = False
                held_origin_ack = None
                held_native_ack = None
                while True:
                    now = time.monotonic()
                    host.deadline.remaining(now)
                    if (root_saved and not native_finished and not cancel_sent and not mode.startswith('backpressure')
                            and not mode.startswith('active-write-')
                            and mode not in ('active-fragment-native-eof', 'active-fragment-native-overflow',
                                             'active-fragment-native-exact',
                                             'active-closed-native-input')
                            and (mode not in ('active-fragment-native-stderr', 'active-fragment-native-cancel')
                                 or owner_forwarded)
                            and (mode != 'tail-fragment-host-stderr'
                                 or (owner_forwarded and (not initial_tail_lease_sent or tail_fragment_completed)))
                            and (not mode.startswith('active-stderr-') and mode != 'tail-stderr-racy'
                                 or not active_initial_lease_sent or active_wait_finished)
                            and not partial_lease and now >= next_lease):
                        host.send({'action': 'lease', **owner.frame()})
                        if mode.startswith('active-stderr-') or mode == 'tail-stderr-racy':
                            active_initial_lease_sent = True
                        if mode == 'tail-fragment-host-stderr':
                            initial_tail_lease_sent = True
                        next_lease = now + .2
                    if b'\n' not in host.pending and not real_select([response_read], [], [], .05)[0]:
                        continue
                    event = host.receive()
                    events.append(event)
                    if event.get('event') == 'ownership_ready':
                        if mode.startswith('root-binding-cancel'):
                            cancel_end.append(time.monotonic() + 2)
                            raw = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                     'guestDeadline_s': cancel_end[0]})
                            raw += contracts.encoded({'action': 'cancel', **owner.frame()})
                            if mode == 'root-binding-cancel-fragment':
                                os.write(control_write, raw[:10])
                                time.sleep(.1)
                                os.write(control_write, raw[10:])
                            else:
                                os.write(control_write, raw)
                            return
                        elif mode == 'root-binding-interleaved':
                            startup_marker.touch()
                        elif mode != 'root-binding-stderr' or startup_log_bytes == 262144:
                            host.send({'action': 'root_binding', **owner.frame(),
                                       'rootBindingSha256': 'a' * 64})
                            binding_sent = True
                    elif event.get('event') == 'log_precharge' and mode.startswith('native-log-'):
                        ack = {'action': 'native_log_precharge_ack', **owner.frame(),
                               **{key: event[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}}
                        if mode == 'native-log-stderr-interleave':
                            held_native_ack = ack
                            startup_marker.touch()
                        elif mode == 'native-log-cancel':
                            cancel_end.append(time.monotonic() + 2)
                            host.send({'action': 'cancel_deadline', **owner.frame(),
                                       'guestDeadline_s': cancel_end[0]})
                            host.send({'action': 'cancel', **owner.frame()})
                            return
                        else:
                            if mode == 'native-log-wrong-ack':
                                ack['bytes'] += 1
                            raw = contracts.encoded(ack)
                            if mode == 'native-log-replayed-ack':
                                raw += raw
                            os.write(control_write, raw)
                            if mode not in ('native-log-success', 'native-log-journal-before-stage'):
                                return
                    elif event.get('event') == 'manager_log_precharge' and mode == 'native-log-stderr-interleave':
                        self.assertIsNotNone(held_native_ack)
                        ack = stderr_ack(event)
                        acknowledged_stderr.append(ack)
                        os.write(control_write, contracts.encoded(held_native_ack) + contracts.encoded(ack))
                        held_native_ack = None
                    elif event.get('event') == 'manager_log_precharge' and mode.startswith('stderr-') and mode != 'stderr-success':
                        ack = stderr_ack(event)
                        if mode == 'stderr-no-ack':
                            return
                        if mode == 'stderr-partial-ack':
                            os.write(control_write, contracts.encoded(ack)[:10])
                            return
                        if mode == 'stderr-wrong-owner':
                            ack['nonce'] = str(uuid.uuid4())
                        elif mode == 'stderr-wrong-sequence':
                            ack['sequence'] += 1
                        elif mode == 'stderr-sequence-alias':
                            ack['sequence'] = float(ack['sequence'])
                        elif mode == 'stderr-wrong-bytes':
                            ack['bytes'] += 1
                        elif mode == 'stderr-bytes-alias':
                            ack['bytes'] = float(ack['bytes'])
                        elif mode == 'stderr-wrong-hash':
                            ack['sha256'] = '0' * 64
                        elif mode == 'stderr-missing-hash':
                            del ack['sha256']
                        elif mode == 'stderr-extra-field':
                            ack['unexpected'] = True
                        elif mode == 'stderr-unexpected-action':
                            ack['action'] = 'unexpected'
                        raw = contracts.encoded(ack)
                        if mode == 'stderr-replay-ack':
                            raw += contracts.encoded(ack)
                        elif mode in ('stderr-cancel-before-ack', 'stderr-ack-then-cancel'):
                            cancel_end.append(time.monotonic() + 2)
                            cancel = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': cancel_end[0]})
                            cancel += contracts.encoded({'action': 'cancel', **owner.frame()})
                            raw = cancel + raw if mode == 'stderr-cancel-before-ack' else raw + cancel
                        os.write(control_write, raw)
                        return
                    elif event.get('event') == 'manager_log_precharge' and mode.startswith('commit-'):
                        acknowledge_stderr(event)
                    elif event.get('event') == 'manager_log_precharge' and mode == 'root-binding-interleaved':
                        ack = stderr_ack(event)
                        acknowledged_stderr.append(ack)
                        root_frame = {'action': 'root_binding', **owner.frame(), 'rootBindingSha256': 'a' * 64}
                        os.write(control_write, contracts.encoded(root_frame) + contracts.encoded(ack))
                        interleaved_startup.append('root_binding')
                        binding_sent = True
                    elif event.get('event') == 'manager_log_precharge' and mode == 'origin-ack-interleaved':
                        self.assertIsNotNone(held_origin_ack)
                        ack = stderr_ack(event)
                        acknowledged_stderr.append(ack)
                        os.write(control_write, contracts.encoded(held_origin_ack) + contracts.encoded(ack))
                        interleaved_startup.append('seal_origin_precharge_ack')
                    elif event.get('event') == 'manager_log_precharge' and mode == 'root-binding-stderr' and not binding_sent:
                        startup_log_bytes += event['bytes']
                        if startup_log_bytes == 262144 and any(e.get('event') == 'ownership_ready' for e in events):
                            host.send({'action': 'root_binding', **owner.frame(),
                                       'rootBindingSha256': 'a' * 64})
                            binding_sent = True
                        acknowledge_stderr(event)
                    elif event.get('event') == 'manager_log_precharge' and mode.startswith('pre-hello-cancel'):
                        cancel_deadline = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                             'guestDeadline_s': time.monotonic() + 2})
                        cancel = contracts.encoded({'action': 'cancel', **owner.frame()})
                        if mode == 'pre-hello-cancel-incomplete':
                            os.write(control_write, cancel_deadline[:10])
                        elif mode == 'pre-hello-cancel-fragment':
                            os.write(control_write, cancel_deadline[:10])
                            time.sleep(.1)
                            os.write(control_write, cancel_deadline[10:] + cancel)
                        else:
                            os.write(control_write, cancel_deadline + cancel)
                        return
                    elif event.get('event') == 'seal_origin_precharge':
                        ack = {'action': 'seal_origin_precharge_ack', **owner.frame(),
                               'rootBindingSha256': event['rootBindingSha256'],
                               'bytes': event['bytes'], 'sha256': event['sha256']}
                        if mode == 'origin-no-ack':
                            return
                        if mode in ('origin-cancel-before-ack', 'origin-ack-then-cancel'):
                            cancel_end.append(time.monotonic() + 2)
                            cancel = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': cancel_end[0]})
                            cancel += contracts.encoded({'action': 'cancel', **owner.frame()})
                            os.write(control_write, (contracts.encoded(ack) if mode == 'origin-ack-then-cancel'
                                                     else b'') + cancel)
                            return
                        if mode == 'origin-ack-interleaved':
                            held_origin_ack = ack
                            startup_marker.touch()
                            continue
                        host.send(ack)
                    elif event.get('event') == 'root_binding_saved':
                        root_saved = True
                        if mode == 'active-lease-validation-stalled':
                            host.send({'action': 'lease', **owner.frame()})
                            return
                        if mode == 'active-fragment-host-overflow':
                            raw = b'x' * 1048577
                            while raw:
                                raw = raw[os.write(control_write, raw[:4096]):]
                            return
                        if mode == 'active-fragment-host-exact':
                            raw = contracts.encoded({'action': 'lease', **owner.frame()})
                            raw = raw[:1] + b' ' * (1048576 - len(raw)) + raw[1:]
                            self.assertEqual(len(raw), 1048576)
                            while raw:
                                raw = raw[os.write(control_write, raw[:4096]):]
                            next_lease = time.monotonic() + .2
                        if mode in ('active-fragment-host-stderr', 'active-fragment-host-cancel',
                                    'active-fragment-host-stalled'):
                            if mode == 'active-fragment-host-cancel':
                                cancel_end.append(time.monotonic() + 2)
                                raw = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                         'guestDeadline_s': cancel_end[0]})
                            else:
                                raw = contracts.encoded({'action': 'lease', **owner.frame()})
                            os.write(control_write, raw[:10])
                            partial_lease = raw[10:]
                            if mode == 'active-fragment-host-cancel':
                                partial_lease += contracts.encoded({'action': 'cancel', **owner.frame()})
                    elif event.get('event') == 'owner':
                        owner_forwarded = True
                        if mode == 'active-only-deadline':
                            cancel_end.append(time.monotonic() + .5)
                            host.send({'action': 'cancel_deadline', **owner.frame(),
                                       'guestDeadline_s': cancel_end[0]})
                            return
                        elif mode.startswith('active-write-'):
                            blocked_fd = (response_write if mode in ('active-write-host', 'active-write-host-event')
                                          else child_holder['child'].stdin.fileno())
                            fill_pipe(blocked_fd)
                            if mode in ('active-write-host', 'active-write-host-event', 'active-write-native'):
                                host.send({'action': 'lease', **owner.frame()})
                            elif mode in ('active-write-cancel', 'active-write-cancel-short'):
                                cancel_end.append(time.monotonic() + (.12 if mode.endswith('-short') else .4))
                                host.send({'action': 'cancel_deadline', **owner.frame(),
                                           'guestDeadline_s': cancel_end[0]})
                            return
                    elif event.get('event') == 'manager_log_precharge' and partial_lease:
                        if mode == 'active-fragment-host-stalled':
                            return
                        ack = stderr_ack(event)
                        acknowledged_stderr.append(ack)
                        os.write(control_write, partial_lease + contracts.encoded(ack))
                        partial_lease = b''
                        cancel_sent = mode == 'active-fragment-host-cancel'
                        tail_fragment_completed = mode == 'tail-fragment-host-stderr'
                        next_lease = time.monotonic() + .2
                        if cancel_sent:
                            continue
                    elif (event.get('event') == 'manager_log_precharge'
                          and mode in ('active-stderr-lease-renew', 'tail-stderr-lease-renew', 'tail-stderr-racy')):
                        stderr_ack_times.append(time.monotonic())
                        for _ in range(3):
                            time.sleep(.45)
                            host.send({'action': 'lease', **owner.frame()})
                        stderr_ack_times.append(time.monotonic())
                        acknowledge_stderr(event)
                        active_wait_finished = True
                    elif (event.get('event') == 'manager_log_precharge'
                          and (mode.startswith('active-stderr-') or mode == 'tail-stderr-no-ack')):
                        ack = stderr_ack(event)
                        if mode in ('active-stderr-no-ack', 'tail-stderr-no-ack'):
                            return
                        if mode == 'active-stderr-partial-ack':
                            os.write(control_write, contracts.encoded(ack)[:10])
                        elif mode == 'active-stderr-mismatched-ack':
                            ack['sha256'] = '0' * 64
                            host.send(ack)
                        elif mode == 'active-stderr-ack-validation-stalled':
                            acknowledge_stderr(event)
                        elif mode == 'active-stderr-lease-validation-stalled':
                            host.send({'action': 'lease', **owner.frame()})
                        elif mode == 'active-stderr-persist-stalled':
                            acknowledge_stderr(event)
                        elif mode == 'active-stderr-cancel-during-write':
                            acknowledge_stderr(event)
                            if not stderr_write_started.wait(2):
                                raise TimeoutError('stderr fixture did not enter append')
                            cancel_end.append(time.monotonic() + .5)
                            host.send({'action': 'cancel_deadline', **owner.frame(),
                                       'guestDeadline_s': cancel_end[0]})
                            host.send({'action': 'cancel', **owner.frame()})
                            stderr_write_release.set()
                        elif mode in ('active-stderr-cancel-before-ack', 'active-stderr-ack-then-cancel'):
                            cancel_end.append(time.monotonic() + .5)
                            cancel = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': cancel_end[0]})
                            cancel += contracts.encoded({'action': 'cancel', **owner.frame()})
                            raw = contracts.encoded(ack)
                            acknowledged_stderr.append(ack)
                            os.write(control_write, cancel + raw if mode == 'active-stderr-cancel-before-ack'
                                     else raw + cancel)
                        elif mode == 'active-stderr-cancel-flood':
                            cancel_end.append(time.monotonic() + 2)
                            cancel = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': cancel_end[0]})
                            cancel += contracts.encoded({'action': 'cancel', **owner.frame()})
                            acknowledged_stderr.append(ack)
                            os.write(control_write, contracts.encoded(ack) + cancel)
                        elif mode.startswith('active-stderr-suspend-'):
                            cancel_end.append(time.monotonic() + .7)
                            cancel = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': cancel_end[0]})
                            cancel += contracts.encoded({'action': 'cancel', **owner.frame()})
                            raw = contracts.encoded(ack)
                            acknowledged_stderr.append(ack)
                            if mode == 'active-stderr-suspend-stale-stderr-ack':
                                os.write(control_write, cancel + raw + raw)
                            elif mode == 'active-stderr-suspend-missing-stderr-ack':
                                os.write(control_write, cancel)
                            else:
                                os.write(control_write, raw + cancel)
                        if mode in ('active-stderr-cancel-during-write', 'active-stderr-cancel-before-ack',
                                    'active-stderr-ack-then-cancel', 'active-stderr-cancel-flood') or mode.startswith('active-stderr-suspend-'):
                            cancel_sent = True
                            continue
                        return
                    elif (event.get('event') == 'manager_log_precharge' and root_saved
                          and mode in ('active-fragment-native-eof', 'active-fragment-native-overflow',
                                       'active-fragment-native-exact')):
                        acknowledge_stderr(event)
                    elif (event.get('event') == 'manager_log_precharge' and root_saved
                          and mode == 'active-closed-native-input'):
                        host.send({'action': 'lease', **owner.frame()})
                        return
                    elif (event.get('event') == 'manager_log_precharge' and root_saved
                          and mode == 'active-fragment-native-cancel' and not cancel_sent):
                        cancel_end.append(time.monotonic() + 2)
                        ack = stderr_ack(event)
                        acknowledged_stderr.append(ack)
                        raw = contracts.encoded(ack)
                        raw += contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                 'guestDeadline_s': cancel_end[0]})
                        raw += contracts.encoded({'action': 'cancel', **owner.frame()})
                        os.write(control_write, raw)
                        cancel_sent = True
                    elif event.get('event') == 'manager_cleanup_begin' and cancel_sent:
                        precharge = next(item for item in events if item.get('event') == 'manager_log_precharge')
                        identity = {key: precharge[key] for key in ('sequence', 'bytes', 'sha256')}
                        self.assertEqual(event.get('stderrPrecharge'), identity)
                        self.assertLessEqual(event['guestDeadline_s'], cancel_end[0])
                        ack = {'action': 'manager_cleanup_begin_ack', **owner.frame(),
                               'guestDeadline_s': event['guestDeadline_s'], 'stderrPrecharge': dict(identity)}
                        fault = mode.removeprefix('active-stderr-suspend-')
                        if fault == 'missing':
                            return
                        if fault == 'wrong-owner':
                            ack['nonce'] = str(uuid.uuid4())
                        elif fault == 'wrong-sequence':
                            ack['stderrPrecharge']['sequence'] += 1
                        elif fault == 'boolean-sequence':
                            ack['stderrPrecharge']['sequence'] = True
                        elif fault == 'wrong-bytes':
                            ack['stderrPrecharge']['bytes'] += 1
                        elif fault == 'wrong-hash':
                            ack['stderrPrecharge']['sha256'] = '0' * 64
                        elif fault == 'missing-field':
                            del ack['stderrPrecharge']['sha256']
                        elif fault == 'extra-field':
                            ack['stderrPrecharge']['unexpected'] = True
                        elif fault == 'extended-deadline':
                            ack['guestDeadline_s'] += 1
                        raw = contracts.encoded(ack)
                        if fault == 'partial':
                            raw = raw[:10]
                        elif fault == 'duplicate':
                            raw += raw
                        os.write(control_write, raw)
                        return
                    elif event.get('event') == 'solver_slot_reserved' and mode == 'tail-fragment-host-stderr':
                        raw = contracts.encoded({'action': 'lease', **owner.frame()})
                        os.write(control_write, raw[:10])
                        partial_lease = raw[10:]
                    elif event.get('event') == 'solver_slot_reserved' and mode == 'tail-lease-validation-stalled':
                        until = time.monotonic() + 2
                        while not child_holder['child'].stdin.closed and time.monotonic() < until:
                            time.sleep(.005)
                        if not child_holder['child'].stdin.closed:
                            raise TimeoutError('manager did not enter launcher tail')
                        host.send({'action': 'lease', **owner.frame()})
                        return
                    elif event.get('event') == 'solver_slot_reserved' and mode.startswith('backpressure'):
                        import fcntl
                        flags = fcntl.fcntl(response_write, fcntl.F_GETFL)
                        fcntl.fcntl(response_write, fcntl.F_SETFL, flags | os.O_NONBLOCK)
                        try:
                            while True:
                                os.write(response_write, b'x' * 4096)
                        except BlockingIOError:
                            pass
                        finally:
                            fcntl.fcntl(response_write, fcntl.F_SETFL, flags)
                        host.send({'action': 'lease', **owner.frame()})
                        return
                    elif event.get('event') == 'manager_log_precharge' and root_saved and mode == 'partial-control':
                        os.write(control_write, b'{"action":')
                        return
                    elif event.get('event') == 'manager_log_precharge':
                        acknowledge_stderr(event)
                    elif event.get('event') == 'manager_log_commit':
                        ack = {'action': 'manager_log_commit_ack', **owner.frame(),
                               **{key: event[key] for key in ('sequence', 'bytes', 'sha256',
                                                              'segmentIndex', 'device', 'inode', 'spoolBytes')}}
                        if mode.startswith('commit-'):
                            if mode == 'commit-no-ack':
                                return
                            if mode == 'commit-wrong-owner':
                                ack['nonce'] = str(uuid.uuid4())
                            elif mode == 'commit-wrong-sequence':
                                ack['sequence'] += 1
                            elif mode == 'commit-bytes-alias':
                                ack['bytes'] = float(ack['bytes'])
                            elif mode == 'commit-wrong-hash':
                                ack['sha256'] = '0' * 64
                            elif mode == 'commit-wrong-segment':
                                ack['segmentIndex'] += 1
                            elif mode == 'commit-wrong-inode':
                                ack['inode'] += 1
                            elif mode == 'commit-wrong-size':
                                ack['spoolBytes'] += 1
                            elif mode == 'commit-missing-field':
                                del ack['device']
                            elif mode == 'commit-extra-field':
                                ack['unexpected'] = True
                            raw = contracts.encoded(ack)
                            if mode == 'commit-partial-ack':
                                raw = raw[:10]
                            elif mode == 'commit-replay':
                                raw += raw
                            elif mode == 'commit-cancel':
                                cancel_end.append(time.monotonic() + 2)
                                raw = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                         'guestDeadline_s': cancel_end[0]})
                                raw += contracts.encoded({'action': 'cancel', **owner.frame()})
                            os.write(control_write, raw)
                            return
                        host.send(ack)
                        if mode in ('active-fragment-native-eof', 'active-fragment-native-overflow',
                                    'active-fragment-native-exact'):
                            return
                    elif event.get('event') == 'finished':
                        native_finished = True
                        if mode == 'finish-precharge-write-block':
                            fill_pipe(response_write)
                            finish_barrier.set()
                            return
                        if mode == 'finish-persist-stalled':
                            time.sleep(.2)
                            host.send({'action': 'lease', **owner.frame()})
                    elif event.get('event') == 'payload_exit_precharge':
                        payload_times.append(time.monotonic())
                        ack = {'action': 'payload_exit_precharge_ack', **owner.frame(),
                               'rootBindingSha256': event['rootBindingSha256'],
                               'bytes': event['bytes'], 'sha256': event['sha256']}
                        if mode == 'payload-no-ack':
                            return
                        if mode == 'payload-partial-ack':
                            os.write(control_write, contracts.encoded(ack)[:10])
                            return
                        if mode == 'payload-invalid-ack':
                            ack['sha256'] = '0' * 64
                        if mode in ('payload-cancel-before-ack', 'payload-ack-then-cancel'):
                            cancel_end.append(time.monotonic() + .5)
                            cancel = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                        'guestDeadline_s': cancel_end[0]})
                            cancel += contracts.encoded({'action': 'cancel', **owner.frame()})
                            os.write(control_write, (contracts.encoded(ack) if mode == 'payload-ack-then-cancel'
                                                     else b'') + cancel)
                            return
                        if mode in ('payload-invalid-lease', 'payload-stale-lease',
                                    'payload-lease-validation-stalled'):
                            lease = {'action': 'lease', **owner.frame()}
                            if mode == 'payload-invalid-lease':
                                lease['unexpected'] = True
                            elif mode == 'payload-stale-lease':
                                lease['nonce'] = str(uuid.uuid4())
                            host.send(lease)
                            return
                        if mode == 'payload-lease-renew':
                            for _ in range(3):
                                time.sleep(.45)
                                host.send({'action': 'lease', **owner.frame()})
                            payload_times.append(time.monotonic())
                        host.send(ack)
                        if mode == 'finish-terminal-write-block':
                            fill_pipe(response_write)
                            finish_barrier.set()
                            return
                        if mode in ('finish-persist-stalled', 'payload-ack-validation-stalled',
                                    'payload-invalid-ack'):
                            return
                    elif event.get('event') == 'manager_finished':
                        finish_times.append(time.monotonic())
                        ack = {'action': 'manager_finish_ack', **owner.frame(),
                               'payloadExitBytes': event['payloadExitBytes'],
                               'payloadExitSha256': event['payloadExitSha256']}
                        if mode == 'finish-no-ack':
                            return
                        if mode == 'finish-partial-ack':
                            os.write(control_write, contracts.encoded(ack)[:10])
                            return
                        if mode == 'finish-invalid-lease':
                            host.send({'action': 'lease', **owner.frame(), 'unexpected': True})
                            return
                        if mode == 'finish-stale-lease':
                            host.send({'action': 'lease', **owner.frame(), 'nonce': str(uuid.uuid4())})
                            return
                        if mode == 'finish-lease-validation-stalled':
                            host.send({'action': 'lease', **owner.frame()})
                            return
                        if mode == 'finish-cancel':
                            cancel_end.append(time.monotonic() + .5)
                            host.send({'action': 'cancel_deadline', **owner.frame(),
                                       'guestDeadline_s': cancel_end[0]})
                            host.send({'action': 'cancel', **owner.frame()})
                            return
                        if mode == 'finish-lease-renew':
                            for _ in range(3):
                                time.sleep(.45)
                                host.send({'action': 'lease', **owner.frame()})
                            finish_times.append(time.monotonic())
                        host.send(ack)
                        return
            except BaseException as exc:
                failures.append(exc)

        peer = threading.Thread(target=host_peer, name='fixture-host')
        started = time.monotonic()

        def stop_original(_config, identity, cutoff, *, query):
            self.assertTrue(callable(query))
            stop_calls.append((identity, cutoff.end, time.monotonic()))
            if mode == 'active-stderr-cancel-flood':
                unit = 'cfdjob' + uuid.UUID(owner.run_id).hex + '.service'
                query(['/usr/bin/systemctl', 'show', unit,
                       *('--property=' + field for field in UNIT_IDENTITY_FIELDS)])
            child_holder['child'].terminate()

        def fake_helper(_args, _logs, _deadline, *, program, pulse, **_kwargs):
            self.assertEqual(program['sha256'], 'a' * 64)
            stderr_fd = child_holder['child'].stderr.fileno()
            self.assertIn(stderr_fd, real_select([stderr_fd], [], [], 0)[0])
            pulse()
            self.assertIn(stderr_fd, real_select([stderr_fd], [], [], 0)[0])
            helper_pulses.append(True)
            return b'fixture'

        def persist_payload(_config, body, _deadline, *, precharged_payload):
            self.assertEqual(precharged_payload, contracts.encoded(body))
            if mode == 'finish-persist-stalled':
                time.sleep(1.3)
            if mode == 'finish-terminal-write-block' and not finish_barrier.wait(2):
                raise TimeoutError('host did not fill response pipe')
            payloads.append(body)
            return len(precharged_payload)

        def persist_origin(*_args, precharged_origin, **_kwargs):
            persisted_origins.append(precharged_origin)
            return len(precharged_origin)

        def append_stderr(_config, raw, write_deadline, *, previous):
            write_deadline.remaining(time.monotonic())
            expected = {'action': 'manager_log_precharge_ack', **owner.frame(),
                        'sequence': len(acknowledged_stderr), 'bytes': len(raw), 'sha256': contracts.digest(raw)}
            self.assertEqual(acknowledged_stderr[-1], expected)
            path = root / 'manager.stderr'
            if previous is not None:
                before = path.stat()
                self.assertEqual((before.st_dev, before.st_ino, before.st_size),
                                 (previous['device'], previous['inode'], previous['bytes']))
            with path.open('ab' if previous is not None else 'xb') as stream:
                self.assertEqual(stream.write(raw), len(raw))
                stream.flush()
                os.fsync(stream.fileno())
            if mode == 'active-stderr-persist-stalled':
                time.sleep(1.1)
            elif mode == 'active-stderr-cancel-during-write':
                stderr_write_started.set()
                if not stderr_write_release.wait(2):
                    raise TimeoutError('host did not send cancellation during append')
            entry = path.stat()
            return {'device': entry.st_dev, 'inode': entry.st_ino, 'bytes': entry.st_size,
                    'segment': 0, 'total': entry.st_size, 'identities': [[entry.st_dev, entry.st_ino]],
                    'segments': [{'segmentIndex': 0, 'device': entry.st_dev,
                                  'inode': entry.st_ino, 'spoolBytes': entry.st_size}]}

        try:
            patches = [
                patch.object(execution, 'load_configuration', return_value=config),
                patch.multiple(execution, require_accounted_unit_clients=DEFAULT, verify_dependencies=DEFAULT),
                patch.object(execution, 'verify_loaded_closure'),
                patch.object(linux_job, 'installed_adapter'),
                patch.object(execution, 'aggregate_scope', return_value={}),
                patch.object(execution, 'unit_argv', return_value=argv),
                patch.object(execution, 'bounded_launcher', launch),
                patch.object(execution, 'stop_original', side_effect=stop_original),
                patch.object(execution, 'unit_identity', side_effect=observed),
                patch.object(execution, 'handover_root', return_value={'beforeOwner': 0, 'afterMode': 0o700,
                                                                      'afterOwner': 61234, 'afterGid': 61234}),
                patch.object(execution, 'FdChannel', side_effect=channel_factory),
                patch.object(FdChannel, 'send', new=capture_send),
                patch.object(Owner, 'require', new=delayed_owner_require),
                patch.object(execution.select, 'select', side_effect=select_manager),
                patch('tools.cfd.task20_manager.seal_origin_bytes', return_value=b'fixture-origin'),
                patch('tools.cfd.task20_manager.persist_seal_origin', side_effect=persist_origin),
                patch('tools.cfd.task20_manager.append_manager_stderr', side_effect=append_stderr),
                patch('tools.cfd.task20_manager.persist_payload_exit', side_effect=persist_payload),
            ]
            if mode == 'active-stderr-cancel-flood':
                patches.append(patch('tools.cfd.task20_initialization.run_helper', side_effect=fake_helper))
            with ExitStack() as patch_stack:
                for patcher in patches:
                    patch_stack.enter_context(patcher)
                peer.start()
                if mode == 'active-closed-native-input':
                    with self.assertRaises(BrokenPipeError):
                        execution.enter_configured_manager(value, binding, root)
                elif mode in ('partial-control', 'active-fragment-host-stalled', 'active-fragment-host-overflow',
                            'active-lease-validation-stalled', 'tail-lease-validation-stalled',
                            'finish-no-ack', 'finish-partial-ack', 'finish-persist-stalled', 'finish-invalid-lease',
                            'finish-stale-lease', 'finish-lease-validation-stalled', 'finish-cancel',
                            'finish-precharge-write-block',
                            'finish-terminal-write-block', 'origin-no-ack', 'origin-cancel-before-ack',
                            'origin-ack-then-cancel', 'stderr-no-ack',
                            'active-only-deadline',
                            'active-fragment-native-cancel', 'active-fragment-host-cancel',
                            'payload-no-ack', 'payload-partial-ack', 'payload-invalid-ack',
                            'payload-cancel-before-ack', 'payload-ack-then-cancel',
                            'payload-invalid-lease', 'payload-stale-lease', 'payload-lease-validation-stalled',
                            'payload-ack-validation-stalled',
                            'active-fragment-native-eof', 'active-fragment-native-overflow',
                            'active-fragment-native-exact', 'tail-stderr-no-ack') or (
                        mode.startswith('stderr-') and mode != 'stderr-success') or mode.startswith('commit-') or (
                        mode in ('native-log-wrong-ack', 'native-log-replayed-ack', 'native-log-cancel')) or (
                        mode.startswith('active-stderr-') and mode != 'active-stderr-lease-renew') or mode.startswith(
                        ('active-write-', 'backpressure', 'pre-hello-cancel', 'root-binding-cancel')):
                    with self.assertRaises(contracts.ContractError) as caught:
                        execution.enter_configured_manager(value, binding, root)
                    failure_code = caught.exception.code
                    failure_message = str(caught.exception)
                    failure = caught.exception
                else:
                    result = execution.enter_configured_manager(value, binding, root)
                peer.join(timeout=5)
        finally:
            os.close(response_write)
            os.close(control_read)
            if peer.ident is not None:
                peer.join(timeout=5)
            os.close(response_read)
            os.close(control_write)
            child = child_holder.get('child')
            if child is not None and child.returncode is None:
                try:
                    child.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
        self.assertFalse(peer.is_alive())
        self.assertEqual(failures, [])
        if mode.startswith('native-log-'):
            marker = startup_marker.with_name('native-write-after-ack')
            self.assertEqual(sum(event.get('event') == 'log_precharge' for event in events), 1)
            if mode in ('native-log-success', 'native-log-stderr-interleave', 'native-log-journal-before-stage'):
                self.assertEqual(result, 0)
                self.assertEqual(marker.read_bytes(), b'abc')
                if mode == 'native-log-journal-before-stage':
                    precharge = next(event for event in events if event.get('event') == 'log_precharge')
                    stage = next(event for event in events if event.get('event') == 'stage_started')
                    self.assertEqual(precharge['stream'], 'native.events.jsonl')
                    self.assertLess(events.index(precharge), events.index(stage))
                if mode == 'native-log-stderr-interleave':
                    self.assertEqual((root / 'manager.stderr').read_bytes(), b'L')
                    self.assertTrue(any(event.get('event') == 'manager_log_commit' for event in events))
            else:
                self.assertEqual(failure_code, 'OwnershipOrRecoveryUnknown', failure_message)
                self.assertFalse(any(event.get('event') in ('finished', 'manager_finished',
                                                            'manager_cleanup_begin') for event in events))
                if mode != 'native-log-replayed-ack':
                    self.assertFalse(marker.exists())
            return
        if mode.startswith('commit-'):
            self.assertEqual((root / 'manager.stderr').read_bytes(), b'X')
            self.assertEqual(sum(event.get('event') == 'manager_log_precharge' for event in events), 1)
            self.assertEqual(sum(event.get('event') == 'manager_log_commit' for event in events), 1)
            self.assertFalse(any(event.get('event') in ('root_binding_saved', 'finished', 'manager_finished',
                                                        'manager_cleanup_started') for event in events))
            causes = []
            while failure is not None:
                causes.append(failure)
                failure = failure.__cause__ or failure.__context__
            expected = ('BlockBudgetExceeded' if mode in ('commit-no-ack', 'commit-partial-ack')
                        else 'Cancelled' if mode == 'commit-cancel'
                        else 'MissingField' if mode == 'commit-missing-field'
                        else 'UnknownField' if mode == 'commit-extra-field'
                        else 'OwnershipOrRecoveryUnknown')
            self.assertTrue(any(isinstance(exc, contracts.ContractError) and exc.code == expected for exc in causes),
                            failure_message)
            self.assertEqual(stop_calls, [])
            return
        if mode.startswith('stderr-') and mode != 'stderr-success':
            self.assertFalse((root / 'manager.stderr').exists())
            self.assertFalse(any(event.get('event') in ('root_binding_saved', 'finished', 'manager_finished')
                                 for event in events))
            causes = []
            while failure is not None:
                causes.append(failure)
                failure = failure.__cause__ or failure.__context__
            expected = ('BlockBudgetExceeded' if mode in ('stderr-no-ack', 'stderr-partial-ack')
                        else 'Cancelled' if mode in ('stderr-cancel-before-ack', 'stderr-ack-then-cancel')
                        else 'MissingField' if mode == 'stderr-missing-hash'
                        else 'UnknownField' if mode == 'stderr-extra-field'
                        else 'OwnershipOrRecoveryUnknown')
            self.assertTrue(any(isinstance(exc, contracts.ContractError) and exc.code == expected for exc in causes),
                            failure_message)
            self.assertEqual(stop_calls, [])
            return
        if (mode.startswith('active-stderr-') and mode != 'active-stderr-lease-renew'
                or mode == 'tail-stderr-no-ack'):
            if mode.startswith('active-stderr-suspend-'):
                self.assertEqual(failure_code, 'OwnershipOrRecoveryUnknown', failure_message)
                self.assertEqual(stop_calls, [])
                self.assertEqual(sum(event.get('event') == 'manager_cleanup_begin' for event in events), 1)
                self.assertEqual(sum(event.get('event') == 'manager_log_precharge' for event in events), 1)
                self.assertFalse(any(event.get('event') in ('manager_log_commit', 'finished', 'manager_finished')
                                     for event in events))
                self.assertEqual(len(cancel_end), 1)
                return
            if expect_unconfirmed:
                self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
                if stop_calls:
                    self.assertEqual(len(stop_calls), 1)
                    self.assertEqual(len(cancel_end), 1)
                    self.assertLessEqual(stop_calls[0][1], cancel_end[0])
                    return
                self.assertEqual(failure_code, 'OwnershipOrRecoveryUnknown', failure_message)
                causes = []
                while failure is not None:
                    causes.append(failure)
                    failure = failure.__cause__ or failure.__context__
                self.assertTrue(any(isinstance(exc, contracts.ContractError) and exc.code == 'Cancelled'
                                    for exc in causes), failure_message)
                self.assertTrue(any('stderr transaction remains unresolved' in str(exc)
                                    for exc in causes), failure_message)
                self.assertTrue(any(event.get('event') == 'manager_log_precharge' for event in events))
                self.assertFalse(any(event.get('event') in ('manager_log_commit', 'manager_cleanup_begin',
                                                            'finished', 'manager_finished') for event in events))
                self.assertEqual((root / 'manager.stderr').exists(),
                                 mode == 'active-stderr-cancel-during-write')
                self.assertEqual(stop_calls, [])
                return
            expected = ('Cancelled' if mode in ('active-stderr-cancel-before-ack', 'active-stderr-ack-then-cancel',
                                               'active-stderr-cancel-during-write', 'active-stderr-cancel-flood')
                        else 'OwnershipOrRecoveryUnknown' if mode == 'active-stderr-mismatched-ack'
                        else 'BlockBudgetExceeded')
            self.assertEqual(failure_code, expected, failure_message)
            if mode in ('active-stderr-persist-stalled', 'active-stderr-cancel-during-write'):
                self.assertEqual((root / 'manager.stderr').read_bytes(), b'L')
            else:
                self.assertFalse((root / 'manager.stderr').exists())
            self.assertLess(time.monotonic() - started, 3)
            self.assertEqual(len(stop_calls), 1, failure_message)
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            if expected == 'Cancelled':
                self.assertEqual(len(cancel_end), 1)
                self.assertLessEqual(stop_calls[0][1], cancel_end[0])
                self.assertIn('cancel_deadline', completed_writes)
            if mode == 'active-stderr-cancel-flood':
                self.assertEqual(helper_pulses, [True])
            if mode.endswith('validation-stalled'):
                self.assertTrue(lease_validation_completed.is_set())
                self.assertEqual(reads_after_lease_validation, [])
            return
        if mode.startswith('origin-') and mode != 'origin-ack-interleaved':
            self.assertEqual(persisted_origins, [])
            self.assertFalse(any(event.get('event') in ('root_binding_saved', 'finished', 'manager_finished')
                                 for event in events))
            if mode == 'origin-no-ack':
                self.assertIn(failure_code, ('BlockBudgetExceeded', 'OwnershipOrRecoveryUnknown'))
                self.assertLess(time.monotonic() - started, 9)
            else:
                causes = []
                while failure is not None:
                    causes.append(failure)
                    failure = failure.__cause__ or failure.__context__
                self.assertTrue(any(isinstance(exc, contracts.ContractError) and exc.code == 'Cancelled'
                                    for exc in causes), failure_message)
                self.assertLess(time.monotonic() - started, 3)
                self.assertEqual(len(stop_calls), 1)
                self.assertLessEqual(stop_calls[0][1], cancel_end[0])
            return
        if mode in ('active-lease-validation-stalled', 'tail-lease-validation-stalled'):
            self.assertTrue(lease_validation_completed.is_set())
            self.assertEqual(failure_code, 'BlockBudgetExceeded')
            self.assertEqual(reads_after_lease_validation, [])
            self.assertEqual(len(stop_calls), 1)
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode in ('finish-precharge-write-block', 'finish-terminal-write-block'):
            self.assertLess(time.monotonic() - started, 3)
            self.assertIn(failure_code, ('BlockBudgetExceeded', 'OwnershipOrRecoveryUnknown'))
            self.assertEqual(len(payloads), 0 if mode == 'finish-precharge-write-block' else 1)
            self.assertEqual(stop_calls, [])
            self.assertNotIn('manager_finished', completed_writes)
            target = ('payload_exit_precharge' if mode == 'finish-precharge-write-block'
                      else 'manager_finished')
            matching_limits = [(end, when) for name, end, when in write_limits if name == target]
            self.assertTrue(matching_limits)
            end, when = matching_limits[-1]
            self.assertLessEqual(end - when, binding['lease_s'])
            return
        if mode.startswith('payload-') and mode != 'payload-lease-renew':
            self.assertLess(time.monotonic() - started, 3)
            if mode == 'payload-invalid-lease':
                self.assertEqual(failure_code, 'UnknownField')
            elif mode in ('payload-cancel-before-ack', 'payload-ack-then-cancel'):
                self.assertEqual(failure_code, 'Cancelled')
                self.assertEqual(len(cancel_end), 1)
            else:
                self.assertIn(failure_code, ('BlockBudgetExceeded', 'OwnershipOrRecoveryUnknown'))
            self.assertEqual(payloads, [])
            self.assertEqual(stop_calls, [])
            self.assertFalse(any(event.get('event') == 'manager_finished' for event in events))
            return
        if mode == 'payload-lease-renew':
            self.assertEqual(result, 0)
            self.assertEqual(len(payload_times), 2)
            self.assertGreater(payload_times[1] - payload_times[0], binding['lease_s'])
            self.assertEqual(len(payloads), 1)
            return
        if mode in ('finish-no-ack', 'finish-partial-ack', 'finish-persist-stalled', 'finish-invalid-lease',
                    'finish-stale-lease', 'finish-lease-validation-stalled', 'finish-cancel'):
            self.assertLess(time.monotonic() - started, 3)
            if mode == 'finish-invalid-lease':
                self.assertEqual(failure_code, 'UnknownField')
            elif mode == 'finish-cancel':
                self.assertEqual(failure_code, 'Cancelled')
                self.assertEqual(len(cancel_end), 1)
            else:
                self.assertIn(failure_code, ('BlockBudgetExceeded', 'OwnershipOrRecoveryUnknown'))
            self.assertEqual(len(payloads), 1)
            self.assertEqual(stop_calls, [])
            self.assertEqual('manager_finished' in completed_writes, mode != 'finish-persist-stalled')
            return
        if mode == 'finish-lease-renew':
            self.assertEqual(result, 0)
            self.assertEqual(len(finish_times), 2)
            self.assertGreater(finish_times[1] - finish_times[0], binding['lease_s'])
            self.assertEqual(len(payloads), 1)
            return
        if mode == 'active-only-deadline':
            self.assertEqual(failure_code, 'Cancelled', failure_message)
            self.assertEqual(len(cancel_end), 1)
            self.assertEqual(len(stop_calls), 1)
            self.assertLess(stop_calls[0][2], cancel_end[0])
            self.assertIn('cancel_deadline', completed_writes)
            self.assertNotIn('cancel', completed_writes)
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode.startswith('active-write-'):
            self.assertLess(time.monotonic() - started, 1.4 if mode in ('active-write-cancel', 'active-write-cancel-short') else 3)
            self.assertIn(failure_code, ('BlockBudgetExceeded', 'OwnershipOrRecoveryUnknown'))
            if expect_unconfirmed:
                if stop_calls:
                    self.assertEqual(len(stop_calls), 1)
                    self.assertEqual(len(cancel_end), 1)
                    self.assertLessEqual(stop_calls[0][1], cancel_end[0])
                    return
                self.assertEqual(failure_code, 'OwnershipOrRecoveryUnknown', failure_message)
                self.assertEqual(stop_calls, [])
                self.assertFalse(any(event.get('event') in ('manager_cleanup_begin', 'finished',
                                                            'manager_finished') for event in events))
                self.assertEqual(len(cancel_end), 1)
                return
            self.assertEqual(len(stop_calls), 1, failure_message)
            target = {'active-write-host': 'manager_log_precharge',
                      'active-write-host-event': 'solver_slot_reserved',
                      'active-write-native': 'lease',
                      'active-write-solver': 'solver_deadline_ack',
                      'active-write-cancel': 'cancel_deadline',
                      'active-write-cancel-short': 'cancel_deadline'}[mode]
            matching_limits = [(end, when) for name, end, when in write_limits if name == target]
            self.assertTrue(matching_limits)
            end, when = matching_limits[-1]
            if mode in ('active-write-cancel', 'active-write-cancel-short'):
                self.assertEqual(len(cancel_end), 1)
                self.assertEqual(stop_calls[0][1], cancel_end[0])
                self.assertLess(end, cancel_end[0])
                self.assertLessEqual(end - when, .05)
                self.assertLessEqual(end - when, (cancel_end[0] - when) / 4 + .005)
                self.assertLess(stop_calls[0][2], cancel_end[0])
                self.assertNotIn('cancel_deadline', completed_writes)
            else:
                self.assertLessEqual(end - when, binding['lease_s'])
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode == 'active-closed-native-input':
            self.assertEqual(len(stop_calls), 1)
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode in ('active-fragment-host-overflow', 'active-fragment-native-eof',
                    'active-fragment-native-overflow', 'active-fragment-native-exact'):
            self.assertEqual(failure_code, 'LogBudgetExceeded' if mode == 'active-fragment-native-exact'
                             else 'OwnershipOrRecoveryUnknown', failure_message)
            self.assertIn('Manager spool and transport share one grant' if mode == 'active-fragment-native-exact'
                          else 'Private frame EOF/overflow', failure_message)
            self.assertEqual(len(stop_calls), 1)
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode == 'active-fragment-host-stalled':
            self.assertEqual(failure_code, 'BlockBudgetExceeded')
            self.assertLess(time.monotonic() - started, 3)
            self.assertEqual(len(stop_calls), 1)
            self.assertFalse((root / 'manager.stderr').exists())
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode in ('active-fragment-native-cancel', 'active-fragment-host-cancel'):
            if expect_unconfirmed:
                if stop_calls:
                    self.assertEqual(len(stop_calls), 1)
                    self.assertEqual(len(cancel_end), 1)
                    self.assertLessEqual(stop_calls[0][1], cancel_end[0])
                    return
                self.assertEqual(failure_code, 'OwnershipOrRecoveryUnknown', failure_message)
                self.assertEqual(len(cancel_end), 1)
                self.assertEqual(stop_calls, [])
                self.assertFalse(any(event.get('event') in ('manager_cleanup_begin', 'finished',
                                                            'manager_finished') for event in events))
                return
            self.assertEqual(failure_code, 'Cancelled', failure_message)
            self.assertLess(time.monotonic() - started, 3)
            self.assertFalse((root / 'manager.stderr').exists())
            self.assertEqual(len(cancel_end), 1)
            self.assertEqual(len(stop_calls), 1)
            self.assertLessEqual(stop_calls[0][1], cancel_end[0])
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode.startswith('root-binding-cancel'):
            causes = []
            while failure is not None:
                causes.append(failure)
                failure = failure.__cause__ or failure.__context__
            self.assertTrue(any(isinstance(exc, contracts.ContractError) and exc.code == 'Cancelled'
                                for exc in causes), failure_message)
            self.assertLess(time.monotonic() - started, 3)
            self.assertEqual(len(stop_calls), 1)
            self.assertEqual(stop_calls[0][0]['pid'], child_holder['child'].pid)
            self.assertLessEqual(stop_calls[0][1], cancel_end[0])
            self.assertFalse(any(event.get('event') in ('root_binding_saved', 'finished', 'manager_finished')
                                 for event in events))
            return
        if mode.startswith('pre-hello-cancel'):
            causes = []
            while failure is not None:
                causes.append(failure)
                failure = failure.__cause__ or failure.__context__
            code = 'BlockBudgetExceeded' if mode == 'pre-hello-cancel-incomplete' else 'Cancelled'
            self.assertTrue(any(isinstance(exc, contracts.ContractError) and exc.code == code
                                for exc in causes), failure_message)
            self.assertLess(time.monotonic() - started, 9 if mode == 'pre-hello-cancel-incomplete' else 3)
            self.assertFalse((root / 'manager.stderr').exists())
            self.assertFalse(any(event.get('event') in ('ownership_ready', 'finished', 'manager_finished')
                                 for event in events))
            return
        if mode == 'partial-control' or mode.startswith('backpressure'):
            self.assertEqual(failure_code, 'BlockBudgetExceeded', failure_message)
            self.assertLess(time.monotonic() - started, 6)
            self.assertFalse((root / 'manager.stderr').exists())
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            self.assertIsNotNone(child_holder['child'].returncode)
            return
        self.assertEqual(result, 0)
        saved = next(i for i, event in enumerate(events) if event.get('event') == 'root_binding_saved')
        finished = next(i for i, event in enumerate(events) if event.get('event') == 'finished')
        tail_bytes = sum(event['bytes'] for event in events[saved + 1:finished]
                         if event.get('event') == 'manager_log_precharge')
        if mode == 'pre-hello-stderr-eof':
            self.assertTrue(early_stderr_eof)
            self.assertFalse((root / 'manager.stderr').exists())
            self.assertEqual(tail_bytes, 0)
        elif mode in ('root-binding-interleaved', 'origin-ack-interleaved'):
            expected = b'R' if mode == 'root-binding-interleaved' else b'O'
            self.assertEqual((root / 'manager.stderr').read_bytes(), expected)
            self.assertEqual(interleaved_startup, ['root_binding' if mode == 'root-binding-interleaved'
                                                   else 'seal_origin_precharge_ack'])
            self.assertEqual(tail_bytes, 0)
        elif mode in ('active-stderr-lease-renew', 'tail-stderr-lease-renew', 'tail-stderr-racy'):
            self.assertEqual((root / 'manager.stderr').read_bytes(),
                             b'L' if mode == 'active-stderr-lease-renew' else b'T')
            self.assertEqual(len(stderr_ack_times), 2)
            self.assertGreater(stderr_ack_times[1] - stderr_ack_times[0], binding['lease_s'])
            self.assertEqual(tail_bytes, 1)
        elif mode in ('pre-hello-partial', 'root-binding-stderr'):
            self.assertEqual((root / 'manager.stderr').read_bytes(), b'x' * 262144)
            ownership = next(i for i, event in enumerate(events) if event.get('event') == 'ownership_ready')
            early_bytes = sum(event['bytes'] for event in events[:ownership]
                              if event.get('event') == 'manager_log_precharge')
            if mode == 'pre-hello-partial':
                self.assertGreater(early_bytes, 0)
            charged = sum(event['bytes'] for event in events[:finished]
                          if event.get('event') == 'manager_log_precharge')
            self.assertEqual(charged, 262144)
            self.assertEqual(next(event['bytes'] for event in events[:finished]
                                  if event.get('event') == 'seal_origin_precharge'), len(b'fixture-origin'))
        elif mode == 'stderr-success':
            self.assertEqual((root / 'manager.stderr').read_bytes(), b'X' + b'x' * 262144)
            self.assertEqual(tail_bytes, 262144)
            self.assertEqual(acknowledged_stderr[0]['sha256'], contracts.digest(b'X'))
        else:
            self.assertEqual((root / 'manager.stderr').read_bytes(), b'x' * 262144)
            self.assertEqual(tail_bytes, 262144)
        self.assertEqual(events[finished + 1]['event'], 'payload_exit_precharge')
        self.assertEqual(events[finished + 2]['event'], 'manager_finished')
        self.assertEqual(payloads[0]['nativeLauncherWait4']['pid'], child_holder['child'].pid)
        self.assertEqual(payloads[0]['nativeLauncherWait4']['uid'], os.geteuid())
        self.assertEqual(payloads[0]['nativeLauncherWait4']['cpuScope'], 'child-and-waited-descendants')
        self.assertEqual(payloads[0]['nativeLauncherWait4']['executableScope'], 'sampled-at-bind')
        self.assertEqual(payloads[0]['nativeLauncherWait4']['cgroupScope'], 'sampled-at-bind')
        self.assertIs(payloads[0]['scopeCoverage']['allNativeTransportAndUnitActors'], False)


if __name__ == '__main__':
    unittest.main()
