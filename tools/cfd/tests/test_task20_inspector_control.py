"""Private inspector preserves original control frames across handoff."""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, task20_initialization, task20_native_seal
from tools.cfd.task20_protocol import FdChannel, Owner


class InspectorExited(Exception):
    pass


def frames(owner: Owner, end: float, trailing: dict | None) -> bytes:
    sample = {'action': 'deadline_sample_request', **owner.frame(), 'sampleNonce': 'fixture'}
    grant = {'action': 'deadline_grant', **owner.frame(), 'sampleNonce': 'fixture', 'guestDeadline_s': end}
    request = {'action': 'seal_authority_check', **owner.frame()}
    return b''.join(contracts.encoded(frame) for frame in (sample, grant, request, trailing) if frame is not None)


def fixture(owner: Owner, end: float) -> tuple[dict, dict, dict]:
    value = {**owner.frame(), 'budget': {'cpuWorkers': 1, 'memory_bytes': 268435456}}
    binding = {'nonce': owner.nonce}
    original = {'guestDeadline_s': end, 'bootId': 'fixture', 'timeNamespaceInode': 1}
    return value, binding, original


def identity(owner: Owner) -> SimpleNamespace:
    nonce = uuid.UUID(owner.run_id).hex
    group = '/sys/fs/cgroup/cfdr2' + nonce + '.slice/cfdinspect' + nonce + '.service'
    return SimpleNamespace(uid=0, cgroup_path=group)


def reader_identity(owner: Owner) -> dict:
    return {'bootId': 'fixture', 'pid': 42, 'startTicks': 123, 'uid': 0, 'gid': 0,
            'sessionId': 42, 'pgid': 42, 'cgroupPath': identity(owner).cgroup_path,
            'cgroupInode': 456, 'timeNamespaceInode': 1}


LIMITS = {'cpu.max': '100000 100000', 'memory.max': '268435456',
          'memory.swap.max': '0', 'memory.oom.group': '1'}


class InspectorAckRouterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        self.deadline = task20_native_seal.Deadline(time.monotonic() + 5, 0)
        self.expected = {'action': 'manager_helper_precharge_ack', **self.owner.frame(),
                         'sequence': 1, 'stream': 'events', 'bytes': 5, 'sha256': 'a' * 64}
        self.frame = {'event': 'manager_helper_precharge', **self.owner.frame()}
        self.channel = SimpleNamespace(send=lambda *_args, **_kwargs: None)
        self.guard = task20_native_seal.TighteningDeadline(self.deadline)
        self.router = task20_native_seal.InspectorAckRouter(self.owner, self.channel, self.guard)

    def test_matching_helper_ack_during_send_is_delivered_once(self) -> None:
        def send(frame, *, pulse):
            self.assertEqual(frame, self.frame)
            pulse()
            self.router.accept(dict(self.expected))
        self.channel.send = send
        self.assertEqual(self.router.exchange(self.frame, self.expected, self.deadline), self.expected)
        self.router.require_idle()

    def test_unsolicited_or_malformed_helper_ack_invalidates_router(self) -> None:
        with self.assertRaises(contracts.ContractError):
            self.router.accept(dict(self.expected))
        with self.assertRaises(contracts.ContractError):
            self.router.exchange(self.frame, self.expected, self.deadline)

    def test_wrong_owner_type_sequence_or_extra_ack_is_never_delivered(self) -> None:
        changes = ({'nonce': str(uuid.uuid4())}, {'sequence': True}, {'sequence': 2},
                   {'bytes': 5.0}, {'action': 'manager_helper_commit_ack'}, {'extra': 1})
        for change in changes:
            with self.subTest(change=change):
                router = task20_native_seal.InspectorAckRouter(self.owner, self.channel)
                self.channel.send = lambda _frame, *, pulse: router.accept(dict(self.expected, **change))
                with self.assertRaises(contracts.ContractError):
                    router.exchange(self.frame, self.expected, self.deadline)
                with self.assertRaises(contracts.ContractError):
                    router.require_idle()

    def test_duplicate_ack_before_consumption_invalidates_router(self) -> None:
        def send(_frame, *, pulse):
            self.router.accept(dict(self.expected))
            self.router.accept(dict(self.expected))
        self.channel.send = send
        with self.assertRaises(contracts.ContractError):
            self.router.exchange(self.frame, self.expected, self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.router.require_idle()

    def test_cancel_during_ack_wait_is_not_an_acknowledgement(self) -> None:
        for action in ('cancel', 'cancel_deadline'):
            with self.subTest(action=action):
                router = task20_native_seal.InspectorAckRouter(self.owner, self.channel)
                frame = {'action': action, **self.owner.frame()}
                if action == 'cancel_deadline':
                    frame['guestDeadline_s'] = time.monotonic() + 1
                self.channel.send = lambda _frame, *, pulse: router.accept(frame)
                with self.assertRaises(contracts.ContractError) as caught:
                    router.exchange(self.frame, self.expected, self.deadline)
                self.assertEqual(caught.exception.code, 'Cancelled')
                with self.assertRaises(contracts.ContractError):
                    router.require_idle()

    def test_timeout_cannot_reopen_ack_wait_or_return_a_late_ack(self) -> None:
        deadline = task20_native_seal.Deadline(time.monotonic() + .03, 0)
        with self.assertRaises(contracts.ContractError) as caught:
            self.router.exchange(self.frame, self.expected, deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        with self.assertRaises(contracts.ContractError):
            self.router.accept(dict(self.expected))
        with self.assertRaises(contracts.ContractError):
            self.router.exchange(self.frame, self.expected, self.deadline)

    def test_cancel_deadline_only_shrinks_active_query_stop_window(self) -> None:
        self.router.begin_query(self.deadline)
        now = time.monotonic()
        for end in (now + 3, now + 4, now + 1):
            with self.assertRaises(contracts.ContractError) as caught:
                self.router.accept({'action': 'cancel_deadline', **self.owner.frame(), 'guestDeadline_s': end})
            self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(self.router.query_stop_deadline(self.deadline).end, now + 1)
        self.assertEqual(self.guard.end, now + 1)
        with self.assertRaises(contracts.ContractError):
            self.router.accept({'action': 'cancel', **self.owner.frame()})
        self.assertEqual(self.router.query_stop_deadline(self.deadline).end, now + 1)
        self.router.end_query()
        self.assertIsNone(self.router.query_stop_deadline(self.deadline))
        with self.assertRaises(contracts.ContractError):
            self.router.begin_query(self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.router.require_idle()

    def test_untrusted_cancel_deadline_cannot_change_original_stop_bound(self) -> None:
        for changes in ({'nonce': str(uuid.uuid4())}, {'guestDeadline_s': True}, {'extra': 1}):
            with self.subTest(changes=changes):
                router = task20_native_seal.InspectorAckRouter(self.owner, self.channel)
                router.begin_query(self.deadline)
                frame = {'action': 'cancel_deadline', **self.owner.frame(),
                         'guestDeadline_s': time.monotonic() + 1, **changes}
                with self.assertRaises(contracts.ContractError):
                    router.accept(frame)
                self.assertEqual(router.query_stop_deadline(self.deadline).end, self.deadline.end)
                router.end_query()
                with self.assertRaises(contracts.ContractError):
                    router.begin_query(self.deadline)

    def test_idle_requires_the_original_active_query_to_finish(self) -> None:
        self.router.begin_query(self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.router.require_idle()
        with self.assertRaises(contracts.ContractError):
            self.router.begin_query(self.deadline)
        self.router.end_query()
        self.router.require_idle()

    def test_control_read_failure_unblocks_only_the_active_query(self) -> None:
        self.router.begin_query(self.deadline)
        failure = contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture EOF')
        self.channel.send = lambda _frame, *, pulse: self.router.fail_control(failure)
        with self.assertRaises(contracts.ContractError) as caught:
            self.router.exchange(self.frame, self.expected, self.deadline)
        self.assertIs(caught.exception, failure)
        self.assertEqual(self.router.query_stop_deadline(self.deadline).end, self.deadline.end)
        self.router.end_query()
        self.assertIsNone(self.router.query_stop_deadline(self.deadline))


class InspectorHelperStrategyTests(unittest.TestCase):
    def test_direct_stop_requires_one_original_cancellation_strategy_before_launch(self) -> None:
        deadline = task20_native_seal.Deadline(time.monotonic() + 5, 0)
        for kwargs in ({'stop_direct_on_cancel': 1},
                       {'stop_direct_on_cancel': True},
                       {'stop_direct_on_cancel': True, 'stop_deadline': lambda: deadline,
                        'cancel_cleanup': lambda: None}):
            with self.subTest(kwargs=kwargs), \
                    patch.object(task20_initialization, 'bounded_launcher') as launcher:
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_initialization.run_helper([], None, deadline, program={}, **kwargs)
                self.assertEqual(caught.exception.code, 'InvalidType')
                launcher.assert_not_called()


class InspectorControlTests(unittest.TestCase):
    def run_fixture(self, trailing: dict | None, *, fragmented: bool = False,
                    separate: bool = False, postflight: str = '',
                    expected: str | None = None) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        end = time.monotonic() + 5
        value, binding, original = fixture(owner, end)
        if trailing is not None:
            trailing = {**owner.frame(), **trailing}
        if postflight:
            chunks = [frames(owner, end, None)]
        elif fragmented:
            raw = contracts.encoded(trailing)
            chunks = [frames(owner, end, None) + raw[:5], raw[5:]]
        elif separate:
            chunks = [frames(owner, end, None), contracts.encoded(trailing)]
        else:
            chunks = [frames(owner, end, trailing)]

        def ready(readers, _writers, _errors, _timeout):
            if chunks:
                return readers, [], []
            time.sleep(.001)
            return [], [], []

        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {'INVOCATION_ID': 'fixture'}))
            stack.enter_context(patch('tools.cfd.linux_job.process_identity', return_value=identity(owner)))
            stack.enter_context(patch.object(task20_native_seal, 'read_origin', return_value=original))
            stack.enter_context(patch.object(task20_native_seal, 'load_configuration',
                                             return_value=SimpleNamespace(file_bytes=65536, manager_helper=None)))
            stack.enter_context(patch.object(task20_native_seal, 'verify_loaded_closure'))
            stack.enter_context(patch.object(task20_native_seal, 'clock_identity',
                                      return_value={'bootId': 'fixture', 'timeNamespaceInode': 1}))
            stack.enter_context(patch.object(task20_native_seal, 'reader_identity',
                                      return_value=reader_identity(owner)))
            stack.enter_context(patch.object(Path, 'read_text', autospec=True,
                                      side_effect=lambda path, *_args, **_kwargs: LIMITS[path.name]))
            stack.enter_context(patch('tools.cfd.task20_protocol.select.select', side_effect=ready))
            stack.enter_context(patch('tools.cfd.task20_protocol.os.read', side_effect=lambda *_: chunks.pop(0)))
            sent = stack.enter_context(patch.object(FdChannel, 'send'))
            payload = stack.enter_context(patch.object(task20_native_seal, 'native_payload_originals',
                                                       return_value={'event': 'fixture-originals'}))
            reply = stack.enter_context(patch.object(task20_native_seal, 'native_seal_reply',
                                                     return_value={'event': 'fixture-reply'}))
            if postflight:
                channels = []
                original_init = FdChannel.__init__
                def remember(channel, *args):
                    original_init(channel, *args)
                    channels.append(channel)
                stack.enter_context(patch.object(FdChannel, '__init__', new=remember))
                class DormantWatcher:
                    def __init__(self, *, target, name, daemon):
                        self.target = target
                    def start(self):
                        pass
                    def join(self, timeout=None):
                        if postflight == 'reader-error':
                            stopped = channels[1].interrupted.__self__
                            stopped.clear()
                            try:
                                self.target()
                            finally:
                                stopped.set()
                    def is_alive(self):
                        return False
                stack.enter_context(patch.object(task20_native_seal.threading, 'Thread', DormantWatcher))
                def queue_cancel(*_args, **_kwargs):
                    if postflight == 'pending':
                        channels[1].pending = contracts.encoded(trailing)
                    elif postflight == 'pipe':
                        chunks.append(contracts.encoded(trailing))
                    return {'event': 'fixture-originals'}
                payload.side_effect = queue_cancel
                if postflight == 'reader-error':
                    original_receive = FdChannel.receive
                    def fail_after_stop(channel):
                        if len(channels) > 1 and channel is channels[1]:
                            channel.interrupted.__self__.set()
                            raise OSError('injected control read failure')
                        return original_receive(channel)
                    stack.enter_context(patch.object(FdChannel, 'receive', new=fail_after_stop))
                    exit_process = stack.enter_context(
                        patch.object(task20_native_seal.os, '_exit', side_effect=InspectorExited))
            if postflight == 'reader-error':
                with self.assertRaises(InspectorExited):
                    task20_native_seal.serve_private_inspection(value, binding, Path('.'))
                exit_process.assert_called_once_with(8)
                self.assertEqual(sent.call_count, 1)
                payload.assert_called_once()
                reply.assert_called_once()
            elif trailing is None:
                self.assertEqual(task20_native_seal.serve_private_inspection(value, binding, Path('.')), 0)
                self.assertEqual(sent.call_count, 3)
                payload.assert_called_once()
                reply.assert_called_once()
            else:
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_native_seal.serve_private_inspection(value, binding, Path('.'))
                expected_code = expected or (
                    'OwnershipOrRecoveryUnknown'
                    if trailing.get('nonce') != owner.nonce or trailing.get('action') not in ('cancel', 'cancel_deadline')
                    else 'Cancelled')
                self.assertEqual(caught.exception.code, expected_code)
                self.assertEqual(sent.call_count, 1)
                if postflight:
                    payload.assert_called_once()
                    reply.assert_called_once()
                else:
                    payload.assert_not_called()
                    reply.assert_not_called()
            self.assertEqual(sent.call_args_list[0].args[0].get('readerIdentity'), reader_identity(owner))

    def test_buffered_cancel_refuses_before_inspection(self) -> None:
        self.run_fixture({'action': 'cancel'})

    def test_buffered_foreign_cancel_refuses_before_inspection(self) -> None:
        self.run_fixture({'action': 'cancel', 'nonce': str(uuid.uuid4())})

    def test_fragmented_buffered_cancel_refuses_before_inspection(self) -> None:
        self.run_fixture({'action': 'cancel'}, fragmented=True)

    def test_cancel_still_in_pipe_refuses_before_inspection(self) -> None:
        self.run_fixture({'action': 'cancel'}, separate=True)

    def test_buffered_cancel_deadline_refuses_before_inspection(self) -> None:
        self.run_fixture({'action': 'cancel_deadline', 'guestDeadline_s': time.monotonic() + 1})

    def test_buffered_cancel_deadline_rejects_invalid_time(self) -> None:
        self.run_fixture({'action': 'cancel_deadline', 'guestDeadline_s': True}, expected='InvalidType')

    def test_buffered_cancel_rejects_extra_fields(self) -> None:
        self.run_fixture({'action': 'cancel', 'guestDeadline_s': 1}, expected='UnknownField')

    def test_unexpected_buffered_control_refuses_before_inspection(self) -> None:
        self.run_fixture({'action': 'lease'})

    def test_queued_cancel_after_inspection_prevents_reply(self) -> None:
        self.run_fixture({'action': 'cancel'}, postflight='pipe')

    def test_buffered_cancel_after_reader_stops_prevents_reply(self) -> None:
        self.run_fixture({'action': 'cancel'}, postflight='pending')

    def test_reader_failure_during_shutdown_cannot_be_silenced(self) -> None:
        self.run_fixture(None, postflight='reader-error')

    def test_control_limit_is_not_relaxed_for_large_replies(self) -> None:
        self.run_fixture({'action': 'cancel', 'padding': 'x' * 5000}, postflight='pipe',
                         expected='OwnershipOrRecoveryUnknown')

    def test_no_buffered_control_completes_fixture(self) -> None:
        self.run_fixture(None)

    def test_invalid_inspector_identity_is_rejected_before_sampling(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        end = time.monotonic() + 5
        value, binding, original = fixture(owner, end)
        sample_request = {'action': 'deadline_sample_request', **owner.frame(), 'sampleNonce': 'fixture'}
        for field, invalid in (('uid', 1000), ('gid', False), ('pid', 0),
                               ('startTicks', None), ('bootId', 'other'),
                               ('timeNamespaceInode', True), ('cgroupPath', '/other')):
            with self.subTest(field=field), ExitStack() as stack:
                reported = reader_identity(owner)
                if invalid is None:
                    del reported[field]
                else:
                    reported[field] = invalid
                stack.enter_context(patch.dict(os.environ, {'INVOCATION_ID': 'fixture'}))
                stack.enter_context(patch('tools.cfd.linux_job.process_identity', return_value=identity(owner)))
                stack.enter_context(patch.object(task20_native_seal, 'read_origin', return_value=original))
                stack.enter_context(patch.object(task20_native_seal, 'load_configuration',
                                                 return_value=SimpleNamespace(file_bytes=65536, manager_helper=None)))
                stack.enter_context(patch.object(task20_native_seal, 'verify_loaded_closure'))
                stack.enter_context(patch.object(task20_native_seal, 'reader_identity', return_value=reported))
                stack.enter_context(patch.object(task20_native_seal, 'clock_identity',
                                                 return_value={'bootId': 'fixture', 'timeNamespaceInode': 1}))
                stack.enter_context(patch.object(Path, 'read_text', autospec=True,
                                                 side_effect=lambda path, *_args, **_kwargs: LIMITS[path.name]))
                stack.enter_context(patch.object(FdChannel, 'receive',
                                                 side_effect=[sample_request,
                                                              contracts.ContractError('RuntimeBlocked', '', 'fixture')]))
                sent = stack.enter_context(patch.object(FdChannel, 'send'))
                with self.assertRaises(contracts.ContractError):
                    task20_native_seal.serve_private_inspection(value, binding, Path('.'))
                sent.assert_not_called()


class InspectorGuestQueryTests(unittest.TestCase):
    def run_guest(self, mode: str) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        end = time.monotonic() + 5
        value, binding, original = fixture(owner, end)
        helper = SimpleNamespace(path='/usr/bin/systemctl', resolved='/usr/bin/systemctl',
                                 size=1234, sha256='a' * 64)
        configuration = SimpleNamespace(manager_helper=None if mode == 'no-pin' else helper, file_bytes=65536)
        unit = 'cfdjob' + uuid.UUID(owner.run_id).hex + '.service'
        argv = ['/usr/bin/systemctl', 'show', unit,
                '--property=InvocationID', '--property=ActiveState',
                '--property=ControlGroup', '--property=LoadState']
        first = {'action': 'deadline_sample_request', **owner.frame(), 'sampleNonce': 'fixture'}
        grant = {'action': 'deadline_grant', **owner.frame(), 'sampleNonce': 'fixture', 'guestDeadline_s': end}
        request = {'action': 'seal_authority_check', **owner.frame()}
        queries = []

        class DormantWatcher:
            def __init__(self, *, target, name, daemon):
                pass
            def start(self):
                pass
            def join(self, timeout=None):
                pass
            def is_alive(self):
                return False

        def inspect(*_args, query=None, pulse=None, **_kwargs):
            self.assertTrue(callable(query))
            self.assertTrue(callable(pulse))
            pulse()
            queries.append(query)
            actual = argv if mode != 'foreign-client' else ['/usr/bin/systemctl', 'kill', unit]
            return {'event': 'fixture-originals', 'output': query(actual).decode()}

        def reply(*_args, query=None, pulse=None, **_kwargs):
            self.assertTrue(callable(query))
            self.assertTrue(callable(pulse))
            pulse()
            queries.append(query)
            output = query(argv)
            if mode == 'third-query':
                query(argv)
            return {'event': 'fixture-reply', 'output': output.decode()}

        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {'INVOCATION_ID': 'fixture'}))
            stack.enter_context(patch('tools.cfd.linux_job.process_identity', return_value=identity(owner)))
            stack.enter_context(patch.object(task20_native_seal, 'read_origin', return_value=original))
            stack.enter_context(patch.object(task20_native_seal, 'load_configuration', return_value=configuration))
            stack.enter_context(patch.object(task20_native_seal, 'verify_loaded_closure'))
            stack.enter_context(patch.object(task20_native_seal, 'reader_identity', return_value=reader_identity(owner)))
            stack.enter_context(patch.object(task20_native_seal, 'clock_identity',
                                             return_value={'bootId': 'fixture', 'timeNamespaceInode': 1}))
            stack.enter_context(patch.object(Path, 'read_text', autospec=True,
                                             side_effect=lambda path, *_args, **_kwargs: LIMITS[path.name]))
            stack.enter_context(patch.object(FdChannel, 'receive', side_effect=[first, grant, request]))
            sent = stack.enter_context(patch.object(FdChannel, 'send'))
            stack.enter_context(patch.object(task20_native_seal.select, 'select', return_value=([], [], [])))
            stack.enter_context(patch.object(task20_native_seal.threading, 'Thread', DormantWatcher))
            payload = stack.enter_context(patch.object(task20_native_seal, 'native_payload_originals',
                                                       side_effect=inspect))
            answer = stack.enter_context(patch.object(task20_native_seal, 'native_seal_reply', side_effect=reply))
            runner = stack.enter_context(patch('tools.cfd.task20_initialization.run_helper',
                                               return_value=b'fixture-output'))
            if mode == 'success':
                self.assertEqual(task20_native_seal.serve_private_inspection(value, binding, Path('.')), 0)
                self.assertEqual(sent.call_count, 3)
                self.assertEqual(runner.call_count, 2)
                self.assertIs(queries[0], queries[1])
                self.assertIs(runner.call_args_list[0].args[1], runner.call_args_list[1].args[1])
                for call in runner.call_args_list:
                    self.assertEqual(call.args[0], argv)
                    self.assertEqual(call.args[2].end, end)
                    self.assertIsInstance(call.args[2], task20_native_seal.TighteningDeadline)
                    self.assertEqual(call.kwargs['program'],
                                     {'path': helper.path, 'resolved': helper.resolved,
                                      'bytes': helper.size, 'sha256': helper.sha256})
                    self.assertTrue(callable(call.kwargs['pulse']))
                    self.assertIsNone(call.kwargs['stop_deadline']())
                    self.assertIs(call.kwargs['stop_direct_on_cancel'], True)
                payload.assert_called_once()
                answer.assert_called_once()
            else:
                with self.assertRaises(contracts.ContractError):
                    task20_native_seal.serve_private_inspection(value, binding, Path('.'))
                self.assertEqual(sent.call_count, 1)
                payload.assert_called_once()
                if mode == 'third-query':
                    answer.assert_called_once()
                    self.assertEqual(runner.call_count, 2)
                else:
                    answer.assert_not_called()
                    runner.assert_not_called()

    def test_both_native_checks_use_one_pinned_accounted_query(self) -> None:
        self.run_guest('success')

    def test_missing_inspector_helper_pin_cannot_launch(self) -> None:
        self.run_guest('no-pin')

    def test_foreign_inspector_client_cannot_launch(self) -> None:
        self.run_guest('foreign-client')

    def test_third_inspector_query_cannot_launch(self) -> None:
        self.run_guest('third-query')


INSPECTOR = r"""
import json, os, sys, time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from tools.cfd import contracts, task20_native_seal as seal
from tools.cfd.task20_protocol import Owner

owner = Owner(*json.loads(sys.argv[2]))
end = float(sys.argv[3])
value = {**owner.frame(), 'budget': {'cpuWorkers': 1, 'memory_bytes': 268435456}}
binding = {'nonce': owner.nonce}
group = '/sys/fs/cgroup/cfdr2' + owner.run_id.replace('-', '') + '.slice/cfdinspect' + owner.run_id.replace('-', '') + '.service'
limits = {'cpu.max': '100000 100000', 'memory.max': '268435456',
          'memory.swap.max': '0', 'memory.oom.group': '1'}
def started(*args, **kwargs):
    print('PAYLOAD_STARTED', file=sys.stderr, flush=True)
    time.sleep(3)
    return {'event': 'fixture-originals'}

with ExitStack() as stack:
    stack.enter_context(patch.dict(os.environ, {'INVOCATION_ID': 'fixture'}))
    stack.enter_context(patch('tools.cfd.linux_job.process_identity',
                              return_value=SimpleNamespace(uid=0, cgroup_path=group)))
    clock = {'bootId': 'fixture', 'timeNamespaceInode': 1}
    reader = {**clock, 'pid': 42, 'startTicks': 123, 'uid': 0, 'gid': 0,
              'sessionId': 42, 'pgid': 42, 'cgroupPath': group, 'cgroupInode': 456}
    stack.enter_context(patch.object(seal, 'read_origin', return_value={'guestDeadline_s': end, **clock}))
    stack.enter_context(patch.object(seal, 'load_configuration',
                                     return_value=SimpleNamespace(file_bytes=65536, manager_helper=None)))
    stack.enter_context(patch.object(seal, 'verify_loaded_closure'))
    stack.enter_context(patch.object(seal, 'clock_identity',
                              return_value=clock))
    stack.enter_context(patch.object(seal, 'reader_identity', return_value=reader))
    stack.enter_context(patch.object(Path, 'read_text', autospec=True,
                              side_effect=lambda path, *args, **kwargs: limits[path.name]))
    stack.enter_context(patch.object(seal, 'native_payload_originals', side_effect=started))
    stack.enter_context(patch.object(seal, 'native_seal_reply', return_value={'event': 'fixture-reply'}))
    print('ACTUAL_UID=' + str(os.getuid()), file=sys.stderr, flush=True)
    try:
        result = seal.serve_private_inspection(value, binding, Path('.'))
    except contracts.ContractError as exc:
        print('CONTROL_ERROR=' + exc.code, file=sys.stderr, flush=True)
        sys.exit(4 if exc.code == 'Cancelled' else 8)
    sys.exit(result)
"""


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires an ordinary non-root Linux process and pipes')
class InspectorControlPipeTests(unittest.TestCase):
    def test_coalesced_cancel_is_not_lost_by_real_pipe_handoff(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        end = time.monotonic() + 8
        raw = frames(owner, end, {'action': 'cancel', **owner.frame()})
        child = subprocess.Popen(
            [sys.executable, '-I', '-S', '-B', '-c', INSPECTOR, str(Path.cwd()),
             json.dumps([owner.job_id, owner.run_id, owner.generation, owner.nonce]), str(end)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            child.stdin.write(raw)
            child.stdin.flush()
            code = child.wait(timeout=6)
            stdout = child.stdout.read()
            stderr = child.stderr.read()
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=3)
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None:
                    stream.close()
        self.assertIn(b'ACTUAL_UID=', stderr)
        self.assertNotIn(b'ACTUAL_UID=0\n', stderr)
        self.assertEqual(code, 4, stderr.decode('utf-8', errors='replace'))
        self.assertIn(b'CONTROL_ERROR=Cancelled', stderr)
        self.assertEqual(contracts.strict_json(stdout.splitlines()[0]).get('readerIdentity'), reader_identity(owner))
        self.assertNotIn(b'PAYLOAD_STARTED', stderr)
        self.assertNotIn(b'fixture-originals', stdout)
        self.assertNotIn(b'fixture-reply', stdout)

    def test_active_cancel_stops_real_inspector_process(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        end = time.monotonic() + 8
        child = subprocess.Popen(
            [sys.executable, '-I', '-S', '-B', '-c', INSPECTOR, str(Path.cwd()),
             json.dumps([owner.job_id, owner.run_id, owner.generation, owner.nonce]), str(end)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stderr = b''
        try:
            child.stdin.write(frames(owner, end, None))
            child.stdin.flush()
            until = time.monotonic() + 5
            while b'PAYLOAD_STARTED\n' not in stderr and time.monotonic() < until:
                if select.select([child.stderr], [], [], max(0, until - time.monotonic()))[0]:
                    chunk = os.read(child.stderr.fileno(), 4096)
                    if not chunk:
                        break
                    stderr += chunk
            self.assertIn(b'PAYLOAD_STARTED\n', stderr)
            child.stdin.write(contracts.encoded({'action': 'cancel', **owner.frame()}))
            child.stdin.flush()
            code = child.wait(timeout=3)
            stdout = child.stdout.read()
            stderr += child.stderr.read()
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=3)
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None:
                    stream.close()
        self.assertIn(b'ACTUAL_UID=', stderr)
        self.assertNotIn(b'ACTUAL_UID=0\n', stderr)
        self.assertEqual(code, 4)
        self.assertEqual(contracts.strict_json(stdout.splitlines()[0]).get('readerIdentity'), reader_identity(owner))
        self.assertNotIn(b'fixture-originals', stdout)
        self.assertNotIn(b'fixture-reply', stdout)


if __name__ == '__main__':
    unittest.main()
