"""Ordinary Linux child exercises the manager tail; privileged boundaries are fixtures."""
from __future__ import annotations

from contextlib import contextmanager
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
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, linux_job, task20_execution as execution
from tools.cfd.task20_configuration import parse_configuration
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner
from tools.cfd.tests.test_job_contract import preserved_root
from tools.cfd.tests.test_task20_runtime import config_fixture


NATIVE = r"""
import json, os, sys, time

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
if mode in ('pre-hello-partial', 'pre-hello-stderr-eof',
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
if mode == 'root-binding-stderr':
    sys.stderr.buffer.write(b'x' * 262144)
    sys.stderr.flush()
assert read()['action'] == 'ownership_ready'
send({'event': 'owner', **owner, **{k: identity[k] for k in ('pid', 'startTicks', 'uid', 'unitInvocationId')},
      'bootId': 'fixture-boot', 'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 1234})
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
elif mode in ('active-write-native', 'active-write-cancel'):
    time.sleep(10)
elif mode == 'active-write-solver':
    time.sleep(.3)
    send(solver)
    time.sleep(10)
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
if mode == 'tail-fragment-host-stderr':
    time.sleep(.3)
if mode not in ('backpressure-finish', 'pre-hello-partial', 'pre-hello-stderr-eof', 'root-binding-stderr',
                'active-fragment-native-stderr', 'active-fragment-host-stderr'):
    sys.stderr.buffer.write(b'x' if mode == 'partial-control' else b'x' * 262144)
    sys.stderr.flush()
if mode == 'partial-control':
    time.sleep(10)
"""


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires an ordinary non-root Linux child and pipes')
class LauncherTailIntegrationTests(unittest.TestCase):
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

    def _run_case(self, mode: str) -> None:
        root = preserved_root(self._testMethodName)
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        end = time.monotonic() + (7 if mode.startswith(
            ('pre-hello-', 'root-binding-', 'active-fragment-', 'active-closed-', 'active-write-',
             'tail-fragment-')) else 20)
        budget = dict(job.MAXIMA, log_bytes=404096)
        config = parse_configuration(contracts.encoded(config_fixture(owner.run_id)), budget)
        config = replace(config, manager_log_bytes=400000,
                         stop_bound_s=3 if mode == 'active-write-cancel' else config.stop_bound_s)
        value = {**owner.frame(), 'budget': budget}
        binary_sha = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
        binding = {'nonce': owner.nonce, 'lease_s': 2 if mode == 'active-write-cancel' else 1, 'stopSealReserve_s': 0,
                   'managerSha256': binary_sha, 'storage': {}}
        argv = [sys.executable, '-I', '-S', '-B', '-u', '-c', NATIVE,
                json.dumps(owner.frame()), str(end), mode]
        control_read, control_write = os.pipe()
        response_read, response_write = os.pipe()
        host = FdChannel(response_read, control_write, Deadline(end, 0))
        events: list[dict] = []
        failures: list[BaseException] = []
        payloads: list[dict] = []
        child_holder = {}
        stop_calls = []
        cancel_end = []
        write_limits = []
        early_stderr_eof = False
        original_launcher = execution.bounded_launcher
        real_select = select.select
        real_send = FdChannel.send

        @contextmanager
        def launch(command, deadline, **kwargs):
            with original_launcher(command, deadline, **kwargs) as child:
                child_holder['child'] = child
                yield child

        def select_manager(reads, writes, errors, timeout):
            nonlocal early_stderr_eof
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

        def capture_send(channel, frame):
            if mode.startswith('active-write-') and 'child' in child_holder:
                child = child_holder['child']
                if channel.write_fd == response_write or channel.write_fd == child.stdin.fileno():
                    write_limits.append((frame.get('event') or frame.get('action'),
                                         channel.deadline.end, time.monotonic()))
            return real_send(channel, frame)

        def observed(*_args):
            return {'DynamicUser': 'yes', 'pid': child_holder['child'].pid, 'startTicks': 123,
                    'uid': 61234, 'gid': 61234, 'unitInvocationId': 'fixture',
                    'bootId': 'fixture-boot', 'sessionId': 42, 'pgid': 42,
                    'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 1234,
                    'unitName': 'fixture.service'}

        def host_peer():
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
                            and not partial_lease and now >= next_lease):
                        host.send({'action': 'lease', **owner.frame()})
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
                        elif mode != 'root-binding-stderr' or startup_log_bytes == 262144:
                            host.send({'action': 'root_binding', **owner.frame(),
                                       'rootBindingSha256': 'a' * 64})
                            binding_sent = True
                    elif event.get('event') == 'manager_log_precharge' and mode == 'root-binding-stderr' and not binding_sent:
                        startup_log_bytes += event['bytes']
                        if startup_log_bytes == 262144 and any(e.get('event') == 'ownership_ready' for e in events):
                            host.send({'action': 'root_binding', **owner.frame(),
                                       'rootBindingSha256': 'a' * 64})
                            binding_sent = True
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
                    elif event.get('event') == 'root_binding_saved':
                        root_saved = True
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
                        if mode.startswith('active-write-'):
                            import fcntl
                            blocked_fd = (response_write if mode in ('active-write-host', 'active-write-host-event')
                                          else child_holder['child'].stdin.fileno())
                            flags = fcntl.fcntl(blocked_fd, fcntl.F_GETFL)
                            fcntl.fcntl(blocked_fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
                            try:
                                while True:
                                    os.write(blocked_fd, b'x' * 4096)
                            except BlockingIOError:
                                pass
                            finally:
                                fcntl.fcntl(blocked_fd, fcntl.F_SETFL, flags)
                            if mode in ('active-write-host', 'active-write-host-event', 'active-write-native'):
                                host.send({'action': 'lease', **owner.frame()})
                            elif mode == 'active-write-cancel':
                                cancel_end.append(time.monotonic() + .4)
                                host.send({'action': 'cancel_deadline', **owner.frame(),
                                           'guestDeadline_s': cancel_end[0]})
                            return
                    elif event.get('event') == 'manager_log_precharge' and partial_lease:
                        if mode == 'active-fragment-host-stalled':
                            return
                        os.write(control_write, partial_lease)
                        partial_lease = b''
                        cancel_sent = mode == 'active-fragment-host-cancel'
                        tail_fragment_completed = mode == 'tail-fragment-host-stderr'
                        next_lease = time.monotonic() + .2
                    elif (event.get('event') == 'manager_log_precharge' and root_saved
                          and mode in ('active-fragment-native-eof', 'active-fragment-native-overflow',
                                       'active-fragment-native-exact')):
                        return
                    elif (event.get('event') == 'manager_log_precharge' and root_saved
                          and mode == 'active-closed-native-input'):
                        host.send({'action': 'lease', **owner.frame()})
                        return
                    elif (event.get('event') == 'manager_log_precharge' and root_saved
                          and mode == 'active-fragment-native-cancel' and not cancel_sent):
                        cancel_end.append(time.monotonic() + 2)
                        raw = contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                 'guestDeadline_s': cancel_end[0]})
                        raw += contracts.encoded({'action': 'cancel', **owner.frame()})
                        os.write(control_write, raw)
                        cancel_sent = True
                    elif event.get('event') == 'solver_slot_reserved' and mode == 'tail-fragment-host-stderr':
                        raw = contracts.encoded({'action': 'lease', **owner.frame()})
                        os.write(control_write, raw[:10])
                        partial_lease = raw[10:]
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
                    elif event.get('event') == 'finished':
                        native_finished = True
                    elif event.get('event') == 'manager_finished':
                        host.send({'action': 'manager_finish_ack', **owner.frame(),
                                   'payloadExitBytes': event['payloadExitBytes'],
                                   'payloadExitSha256': event['payloadExitSha256']})
                        return
            except BaseException as exc:
                failures.append(exc)

        peer = threading.Thread(target=host_peer, name='fixture-host')
        started = time.monotonic()

        def stop_original(_config, identity, cutoff):
            stop_calls.append((identity, cutoff.end))
            child_holder['child'].terminate()

        try:
            with patch.object(execution, 'load_configuration', return_value=config), \
                    patch.object(execution, 'verify_dependencies'), \
                    patch.object(execution, 'verify_loaded_closure'), \
                    patch.object(linux_job, 'installed_adapter'), \
                    patch.object(execution, 'aggregate_scope', return_value={}), \
                    patch.object(execution, 'unit_argv', return_value=argv), \
                    patch.object(execution, 'bounded_launcher', launch), \
                    patch.object(execution, 'stop_original', side_effect=stop_original), \
                    patch.object(execution, 'unit_identity', side_effect=observed), \
                    patch.object(execution, 'handover_root', return_value={'beforeOwner': 0, 'afterMode': 0o700,
                                                                          'afterOwner': 61234, 'afterGid': 61234}), \
                    patch.object(execution, 'FdChannel', side_effect=channel_factory), \
                    patch.object(FdChannel, 'send', new=capture_send), \
                    patch.object(execution.select, 'select', side_effect=select_manager), \
                    patch.object(execution, 'Path', return_value=root), \
                    patch('tools.cfd.task20_manager.seal_origin_bytes', return_value=b'fixture-origin'), \
                    patch('tools.cfd.task20_manager.persist_seal_origin'), \
                    patch('tools.cfd.task20_manager.persist_payload_exit',
                          side_effect=lambda _config, body, _deadline: payloads.append(body)):
                peer.start()
                if mode == 'active-closed-native-input':
                    with self.assertRaises(BrokenPipeError):
                        execution.enter_configured_manager(value, binding, root)
                elif mode in ('partial-control', 'active-fragment-host-stalled', 'active-fragment-host-overflow',
                            'active-fragment-native-eof', 'active-fragment-native-overflow',
                            'active-fragment-native-exact') or mode.startswith(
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
        if mode.startswith('active-write-'):
            self.assertLess(time.monotonic() - started, 1.4 if mode == 'active-write-cancel' else 3)
            self.assertIn(failure_code, ('BlockBudgetExceeded', 'OwnershipOrRecoveryUnknown'))
            self.assertEqual(len(stop_calls), 1)
            target = {'active-write-host': 'manager_log_precharge',
                      'active-write-host-event': 'solver_slot_reserved',
                      'active-write-native': 'lease',
                      'active-write-solver': 'solver_deadline_ack',
                      'active-write-cancel': 'cancel_deadline'}[mode]
            matching_limits = [(end, when) for name, end, when in write_limits if name == target]
            self.assertTrue(matching_limits)
            end, when = matching_limits[-1]
            if mode == 'active-write-cancel':
                self.assertEqual(len(cancel_end), 1)
                self.assertEqual(stop_calls[0][1], cancel_end[0])
                self.assertEqual(end, cancel_end[0])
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
                             else 'OwnershipOrRecoveryUnknown')
            self.assertIn('Manager spool and transport share one grant' if mode == 'active-fragment-native-exact'
                          else 'Private frame EOF/overflow', failure_message)
            self.assertEqual(len(stop_calls), 1)
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode == 'active-fragment-host-stalled':
            self.assertEqual(failure_code, 'OwnershipOrRecoveryUnknown')
            self.assertIn('Host lease lost; no new native phase', failure_message)
            self.assertLess(time.monotonic() - started, 3)
            self.assertEqual(len(stop_calls), 1)
            self.assertFalse(any(event.get('event') in ('finished', 'manager_finished') for event in events))
            return
        if mode in ('active-fragment-native-cancel', 'active-fragment-host-cancel'):
            self.assertEqual(result, 1)
            self.assertLess(time.monotonic() - started, 3)
            self.assertEqual((root / 'manager.stderr').read_bytes(), b'AB')
            self.assertEqual(len(cancel_end), 1)
            self.assertEqual(next(event for event in events if event.get('event') == 'finished')['contractExit'], 1)
            self.assertEqual(stop_calls, [])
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
            self.assertEqual((root / 'manager.stderr').read_bytes(), b'x')
            self.assertFalse(any(event.get('event') in ('ownership_ready', 'finished', 'manager_finished')
                                 for event in events))
            return
        if mode == 'partial-control' or mode.startswith('backpressure'):
            if mode == 'partial-control' and failure_code == 'OwnershipOrRecoveryUnknown':
                self.assertIn('Host lease lost during launcher tail', failure_message)
            else:
                self.assertEqual(failure_code, 'BlockBudgetExceeded', failure_message)
            self.assertLess(time.monotonic() - started, 6)
            if mode == 'partial-control':
                self.assertEqual((root / 'manager.stderr').read_bytes(), b'x')
            else:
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
        elif mode in ('pre-hello-partial', 'root-binding-stderr'):
            self.assertEqual((root / 'manager.stderr').read_bytes(), b'x' * 262144)
            ownership = next(i for i, event in enumerate(events) if event.get('event') == 'ownership_ready')
            early_bytes = sum(event['bytes'] for event in events[:ownership]
                              if event.get('event') == 'manager_log_precharge')
            if mode == 'pre-hello-partial':
                self.assertGreater(early_bytes, 0)
            charged = sum(event['bytes'] for event in events[:finished]
                          if event.get('event') == 'manager_log_precharge')
            self.assertEqual(charged, 262144 + len(b'fixture-origin'))
        else:
            self.assertEqual((root / 'manager.stderr').read_bytes(), b'x' * 262144)
            self.assertEqual(tail_bytes, 262144)
        self.assertEqual(events[finished + 1]['event'], 'manager_log_precharge')
        self.assertEqual(events[finished + 2]['event'], 'manager_finished')
        self.assertEqual(payloads[0]['nativeLauncherWait4']['pid'], child_holder['child'].pid)
        self.assertEqual(payloads[0]['nativeLauncherWait4']['uid'], os.geteuid())
        self.assertIs(payloads[0]['scopeCoverage']['allNativeTransportAndUnitActors'], False)


if __name__ == '__main__':
    unittest.main()
