"""Landlock entry guards and isolated non-root Linux capability checks."""
from __future__ import annotations

from contextlib import ExitStack
import errno
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, linux_job
from tools.cfd.task20_lease import NativeLease
from tools.cfd.task20_manager import native_ready
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner, ReadyGate


PROBE = r"""
import errno, json, os, pathlib, sys, threading
from tools.cfd.contracts import ContractError
from tools.cfd.linux_job import confine_native_writes

case, root_name, outside_name = sys.argv[1:]
root, outside = pathlib.Path(root_name), pathlib.Path(outside_name)

def attempt(action):
    try:
        action()
        return 'allowed'
    except OSError as exc:
        return exc.errno

if case == 'thread':
    ready, stop = threading.Event(), threading.Event()
    def worker():
        ready.set()
        stop.wait()
    thread = threading.Thread(target=worker)
    thread.start()
    ready.wait()
    try:
        confine_native_writes(root)
    except ContractError as exc:
        outcome = exc.code
    else:
        outcome = 'unexpectedly admitted'
    finally:
        stop.set()
        thread.join(timeout=3)
    print(json.dumps({'outcome': outcome, 'threadJoined': not thread.is_alive()}))
elif case == 'preopened':
    path = root / 'preopened'
    path.write_bytes(b'12345678')
    fd = os.open(path, os.O_RDWR)
    try:
        try:
            confine_native_writes(root)
        except ContractError as exc:
            outcome = exc.code
        else:
            outcome = 'unexpectedly admitted'
    finally:
        os.close(fd)
    print(json.dumps({'outcome': outcome}))
elif case == 'regular-stdout':
    try:
        confine_native_writes(root)
    except ContractError as exc:
        outcome = exc.code
    else:
        outcome = 'unexpectedly admitted'
    print(json.dumps({'outcome': outcome}), file=sys.stderr)
elif case == 'descendants':
    inside = root / 'inside'
    inside.write_bytes(b'1234')
    facts = confine_native_writes(root)
    main = attempt(lambda: outside.open('ab').close())
    fd = os.open(inside, os.O_RDWR)
    truncate = attempt(lambda: os.ftruncate(fd, 0))
    os.lseek(fd, 0, os.SEEK_END)
    os.write(fd, b'5')
    os.close(fd)
    (root / 'new').write_bytes(b'allowed')
    other = []
    thread = threading.Thread(target=lambda: other.append(attempt(lambda: outside.open('ab').close())))
    thread.start()
    thread.join(timeout=3)
    pid = os.fork()
    if pid == 0:
        os._exit(0 if attempt(lambda: outside.open('ab').close()) == errno.EACCES else 1)
    _, status = os.waitpid(pid, 0)
    print(json.dumps({'facts': facts, 'main': main, 'newThread': other,
                      'threadJoined': not thread.is_alive(),
                      'newChildExit': os.waitstatus_to_exitcode(status),
                      'truncate': truncate, 'insideSize': inside.stat().st_size,
                      'newFileSize': (root / 'new').stat().st_size}))
"""


class LeaseEntryTests(unittest.TestCase):
    def supervisor(self, root: Path, *, verify_program, lease_valid):
        program = SimpleNamespace(path=Path(sys.executable), verify=verify_program)
        storage = SimpleNamespace(per_file_limit_bytes=1000,
                                  verify=lambda: {'hardLimitVerified': True, 'logicalBoundVerified': True})
        return linux_job.OwnedSupervisor(
            cgroup=SimpleNamespace(verify=lambda: {}), storage=storage,
            programs={'blockMesh': program, 'simpleFoam': program},
            case_root=root, output_root=root, block_wall_s=30, solver_wall_s=10,
            log_bytes=1000, stop_seal_reserve_s=2, cancel_grace_s=1,
            journal=lambda _: None, cancelled=lambda: False, lease_valid=lease_valid,
            mesh_verdict=lambda _: True, verify_generated_case=lambda: {},
            trusted_environment={})

    def solver_pipe_lease(self, lease_s: float = 1.0):
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 8, 0)
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        gate = ReadyGate(owner, deadline)
        gate.ready = True
        session = SimpleNamespace(deadline=deadline, control=FdChannel(reader, 1, deadline), gate=gate)
        lease = NativeLease({'budget': {'solverWall_s': 4, 'cancelGrace_s': 3}},
                            {'lease_s': lease_s}, session)
        lease.record = lambda _: None
        lease.start()
        self.addCleanup(lease.close)
        return lease, owner, writer

    def test_unstarted_lease_is_not_valid_and_can_be_closed(self) -> None:
        deadline = Deadline(time.monotonic() + 10, 0)
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline))
        lease = NativeLease({}, {'lease_s': 5}, session)
        self.assertFalse(lease.valid())
        lease.close()
        self.assertFalse(lease.valid())
        with self.assertRaises(contracts.ContractError):
            lease.start()

    def test_ready_preserves_buffered_cancel_for_preflight(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        end = time.monotonic() + 20
        root = {'beforeOwner': 0, 'afterOwner': 61234, 'afterGid': 61234, 'afterMode': 0o700}
        ready = {'action': 'ownership_ready', **owner.frame(), 'guestDeadline_s': end,
                 'root': root, 'logGrant': {}}
        cancel = {'action': 'cancel', **owner.frame()}
        channel = FdChannel(0, 1, Deadline(end, 0))
        channel.pending = contracts.encoded(ready) + contracts.encoded(cancel)
        value = {**owner.frame(), 'budget': {'cancelGrace_s': 1}}
        binding = {'nonce': owner.nonce, 'lease_s': 5, 'stopSealReserve_s': 1}
        identity = SimpleNamespace(uid=61234, pid=42, start_ticks=123)
        with patch('tools.cfd.task20_manager.FdChannel', return_value=channel), \
                patch.object(channel, 'send'), patch.object(linux_job, 'process_identity', return_value=identity), \
                patch('tools.cfd.task20_manager.os.getuid', return_value=61234, create=True), \
                patch('tools.cfd.task20_manager.os.getgid', return_value=61234, create=True), \
                patch.dict(os.environ, {'INVOCATION_ID': 'fixture-invocation'}):
            session = native_ready(value, binding, None)
        self.assertIs(session.control, channel)
        self.assertEqual(channel.pending, contracts.encoded(cancel))
        lease = NativeLease(value, binding, session)
        with self.assertRaises(contracts.ContractError) as caught:
            lease.poll_before_start()
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertTrue(lease.cancel)
        self.assertFalse(lease.thread.is_alive())
        lease.close()

    def test_fragmented_buffered_cancel_is_consumed_before_start(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 10, 0)
        channel = FdChannel(0, 1, deadline)
        raw = contracts.encoded({'action': 'cancel', **owner.frame()})
        channel.pending = raw[:8]
        session = SimpleNamespace(deadline=deadline, control=channel, gate=ReadyGate(owner, deadline))
        value = {'budget': {'cancelGrace_s': 1}}
        lease = NativeLease(value, {'lease_s': 5}, session)
        with patch('tools.cfd.task20_protocol.select.select', return_value=([0], [], [])), \
                patch('tools.cfd.task20_protocol.os.read', return_value=raw[8:]):
            with self.assertRaises(contracts.ContractError) as caught:
                lease.poll_before_start()
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(channel.pending, b'')
        self.assertFalse(lease.thread.is_alive())
        lease.close()

    def test_fragmented_control_frame_cannot_extend_existing_lease(self) -> None:
        deadline = Deadline(100, 0)
        channel = FdChannel(0, 1, deadline)
        channel.pending = b'fragment'
        session = SimpleNamespace(deadline=deadline, control=channel)
        lease = NativeLease({}, {'lease_s': 5}, session)
        lease.last = 10
        observed = []

        def partial_frame():
            observed.append(channel.deadline.end)
            raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture timeout')

        with patch('tools.cfd.task20_lease.time.monotonic', return_value=14), \
                patch.object(channel, 'receive', side_effect=partial_frame):
            with self.assertRaises(contracts.ContractError) as caught:
                lease.poll_before_start()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(observed, [15])
        self.assertIs(channel.deadline, deadline)
        lease.close()

    def test_preflight_cannot_renew_lease_after_validation_expiry(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(100, 0)
        channel = FdChannel(0, 1, deadline)
        channel.pending = contracts.encoded({'action': 'lease', **owner.frame()})
        session = SimpleNamespace(deadline=deadline, control=channel, gate=ReadyGate(owner, deadline))
        lease = NativeLease({}, {'lease_s': 5}, session)
        lease.last = 10
        clock = {'now': 14}
        require = Owner.require

        def delayed_require(current, frame):
            clock['now'] = 15
            require(current, frame)

        with patch('tools.cfd.task20_lease.time.monotonic', side_effect=lambda: clock['now']), \
                patch('tools.cfd.task20_lease.select.select', return_value=([], [], [])), \
                patch.object(Owner, 'require', new=delayed_require):
            with self.assertRaises(contracts.ContractError) as caught:
                lease.poll_before_start()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(lease.last, 10)
        self.assertIs(channel.deadline, deadline)
        lease.close()

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_late_lease_cannot_revive_live_reader(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 4, 0)
        reader, writer = os.pipe()
        channel = FdChannel(reader, 1, deadline)
        session = SimpleNamespace(deadline=deadline, control=channel, gate=ReadyGate(owner, deadline))
        lease = NativeLease({}, {'lease_s': .35}, session)
        initial = lease.last
        try:
            lease.start()
            time.sleep(.45)
            self.assertFalse(lease.valid())
            os.write(writer, contracts.encoded({'action': 'lease', **owner.frame()}))
            until = time.monotonic() + 1
            while lease.failure is None and lease.last == initial and time.monotonic() < until:
                time.sleep(.005)
            self.assertIsNotNone(lease.failure, 'late lease must fail rather than revive the reader')
            self.assertEqual(lease.failure.code, 'OwnershipOrRecoveryUnknown')
            self.assertEqual(lease.last, initial)
            self.assertFalse(lease.valid())
        finally:
            lease.close()
            os.close(writer)
            os.close(reader)

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_timely_leases_keep_live_reader_valid(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 5, 0)
        reader, writer = os.pipe()
        channel = FdChannel(reader, 1, deadline)
        session = SimpleNamespace(deadline=deadline, control=channel, gate=ReadyGate(owner, deadline))
        lease = NativeLease({}, {'lease_s': 1}, session)
        initial = lease.last
        try:
            lease.start()
            time.sleep(.5)
            os.write(writer, contracts.encoded({'action': 'lease', **owner.frame()}))
            until = time.monotonic() + .4
            while lease.last == initial and lease.failure is None and time.monotonic() < until:
                time.sleep(.005)
            self.assertIsNone(lease.failure)
            self.assertGreater(lease.last, initial)
            time.sleep(.6)
            self.assertGreaterEqual(time.monotonic(), initial + 1)
            self.assertTrue(lease.valid())
            previous = lease.last
            os.write(writer, contracts.encoded({'action': 'lease', **owner.frame()}))
            until = time.monotonic() + .3
            while lease.last == previous and lease.failure is None and time.monotonic() < until:
                time.sleep(.005)
            self.assertIsNone(lease.failure)
            self.assertGreater(lease.last, previous)
            self.assertTrue(lease.valid())
        finally:
            lease.close()
            os.close(writer)
            os.close(reader)

    def test_native_lease_accepts_timely_renewal_but_not_expiry_boundary(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(100, 0)
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline),
                                  gate=ReadyGate(owner, deadline))
        lease = NativeLease({}, {'lease_s': 5}, session)
        lease.last = 10
        frame = {'action': 'lease', **owner.frame()}
        with patch('tools.cfd.task20_lease.time.monotonic', return_value=14.5):
            lease._accept(frame)
        self.assertEqual(lease.last, 14.5)
        with patch('tools.cfd.task20_lease.time.monotonic', return_value=19.5):
            with self.assertRaises(contracts.ContractError) as caught:
                lease._accept(frame)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(lease.last, 14.5)
        lease.close()

    def test_native_lease_cannot_outlive_original_deadline(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(20, 0)
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline),
                                  gate=ReadyGate(owner, deadline))
        lease = NativeLease({}, {'lease_s': 5}, session)
        lease.last = 18
        with patch('tools.cfd.task20_lease.time.monotonic', return_value=20), \
                patch.object(lease.thread, 'is_alive', return_value=True), \
                patch('tools.cfd.task20_lease.select.select', return_value=([], [], [])):
            self.assertFalse(lease.valid())
            with self.assertRaises(contracts.ContractError) as caught:
                lease._accept({'action': 'lease', **owner.frame()})
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(lease.last, 18)
        with patch('tools.cfd.task20_lease.time.monotonic', return_value=20), \
                patch('tools.cfd.task20_lease.select.select', return_value=([], [], [])):
            with self.assertRaises(contracts.ContractError) as preflight:
                lease.poll_before_start()
        self.assertEqual(preflight.exception.code, 'BlockBudgetExceeded')
        lease.close()

    def test_native_lease_cannot_renew_after_cancellation(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(100, 0)
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline),
                                  gate=ReadyGate(owner, deadline))
        lease = NativeLease({'budget': {'cancelGrace_s': 1}}, {'lease_s': 5}, session)
        lease.last = 10
        with patch('tools.cfd.task20_lease.time.monotonic', return_value=11):
            lease._accept({'action': 'cancel', **owner.frame()})
            with self.assertRaises(contracts.ContractError) as caught:
                lease._accept({'action': 'lease', **owner.frame()})
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(lease.last, 10)
        lease.close()

    def test_native_lease_rejects_observed_gate_cancellation(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(100, 0)
        gate = ReadyGate(owner, deadline)
        gate.cancel_deadline = Deadline(12, 0)
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline), gate=gate)
        lease = NativeLease({}, {'lease_s': 5}, session)
        lease.last = 10
        with patch('tools.cfd.task20_lease.time.monotonic', return_value=11), \
                patch.object(lease.thread, 'is_alive', return_value=True):
            self.assertFalse(lease.valid())
            with self.assertRaises(contracts.ContractError) as caught:
                lease._accept({'action': 'lease', **owner.frame()})
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(lease.last, 10)
        lease.close()

    def test_early_solver_ack_does_not_preload_future_authorization(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 10, 0)
        channel = FdChannel(0, 1, deadline)
        channel.pending = contracts.encoded({'action': 'solver_deadline_ack', **owner.frame(),
                                             'guestDeadline_s': deadline.end})
        session = SimpleNamespace(deadline=deadline, control=channel, gate=ReadyGate(owner, deadline))
        lease = NativeLease({}, {'lease_s': 5}, session)
        with self.assertRaises(contracts.ContractError) as caught:
            lease.poll_before_start()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(lease.acks.empty())
        lease.close()

    def test_solver_ack_can_arrive_while_slot_record_is_persisting(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 10, 0)
        channel = FdChannel(0, 1, deadline)
        gate = ReadyGate(owner, deadline)
        gate.ready = True
        session = SimpleNamespace(deadline=deadline, control=channel, gate=gate)
        lease = NativeLease({'budget': {'solverWall_s': 2}}, {'lease_s': 5}, session)
        events = []

        def persist(event: dict) -> None:
            events.append(event)
            self.assertFalse(gate.solver_reserved)
            lease._accept({'action': 'solver_deadline_ack', **owner.frame(),
                           'guestDeadline_s': event['guestDeadline_s']})

        lease.record = persist
        with patch.object(lease.thread, 'is_alive', return_value=True):
            accepted = lease.authorize_solver({'guestStart_s': time.monotonic()})
        self.assertTrue(gate.solver_reserved)
        self.assertEqual(accepted, events[0]['guestDeadline_s'])
        self.assertFalse(lease.solver_reservation_in_progress)
        lease.close()

    def test_solver_ack_cannot_authorize_after_reader_failure(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 10, 0)
        gate = ReadyGate(owner, deadline)
        gate.ready = True
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline), gate=gate)
        lease = NativeLease({'budget': {'solverWall_s': 2}}, {'lease_s': 5}, session)

        def persist(event: dict) -> None:
            lease._accept({'action': 'solver_deadline_ack', **owner.frame(),
                           'guestDeadline_s': event['guestDeadline_s']})
            lease.failure = contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture EOF')

        lease.record = persist
        with patch.object(lease.thread, 'is_alive', return_value=True):
            with self.assertRaises(contracts.ContractError) as caught:
                lease.authorize_solver({'guestStart_s': time.monotonic()})
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(gate.solver_reserved)
        lease.close()

    def test_solver_ack_cannot_replay_after_consumption(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 10, 0)
        gate = ReadyGate(owner, deadline)
        gate.solver_reserved = True
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline), gate=gate)
        lease = NativeLease({}, {'lease_s': 5}, session)
        ack = {'action': 'solver_deadline_ack', **owner.frame(), 'guestDeadline_s': deadline.end}
        lease._accept(ack)
        self.assertEqual(lease.acks.get_nowait(), ack)
        with self.assertRaises(contracts.ContractError) as caught:
            lease._accept(ack)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(lease.acks.empty())
        lease.close()

    def test_solver_ack_cannot_replay_while_queued(self) -> None:
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 10, 0)
        gate = ReadyGate(owner, deadline)
        gate.solver_reserved = True
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline), gate=gate)
        lease = NativeLease({}, {'lease_s': 5}, session)
        ack = {'action': 'solver_deadline_ack', **owner.frame(), 'guestDeadline_s': deadline.end}
        lease._accept(ack)
        with self.assertRaises(contracts.ContractError) as caught:
            lease._accept(ack)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(lease.acks.get_nowait(), ack)
        self.assertTrue(lease.acks.empty())
        lease.close()

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_replayed_solver_ack_invalidates_live_reader(self) -> None:
        lease, owner, writer = self.solver_pipe_lease(lease_s=2)
        ack = {}

        def persist(event: dict) -> None:
            ack.update({'action': 'solver_deadline_ack', **owner.frame(),
                        'guestDeadline_s': event['guestDeadline_s']})
            os.write(writer, contracts.encoded(ack))

        lease.record = persist
        accepted = lease.authorize_solver({'guestStart_s': time.monotonic()})
        self.assertEqual(accepted, ack['guestDeadline_s'])
        self.assertTrue(lease.acks.empty())
        os.write(writer, contracts.encoded(ack))
        end = time.monotonic() + .6
        while lease.failure is None and time.monotonic() < end:
            time.sleep(.005)
        self.assertIsNotNone(lease.failure, 'replayed ACK must fail the live reader')
        self.assertEqual(lease.failure.code, 'OwnershipOrRecoveryUnknown')
        self.assertFalse(lease.valid())

    def test_solver_ack_validation_cannot_outlive_its_guards(self) -> None:
        for mode in ('ack-timeout', 'solver-deadline', 'ack-earlier', 'session-deadline',
                     'cancel', 'reader-failure'):
            with self.subTest(mode=mode):
                owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
                deadline = Deadline(12 if mode == 'session-deadline' else 100, 0)
                gate = ReadyGate(owner, deadline)
                gate.ready = True
                session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline), gate=gate)
                lease_s = 1 if mode == 'ack-timeout' else 10
                lease = NativeLease({'budget': {'solverWall_s': 4}}, {'lease_s': lease_s}, session)
                lease.last = 10
                clock = {'now': 10.0}

                def persist(event: dict) -> None:
                    lease._accept({'action': 'solver_deadline_ack', **owner.frame(),
                                   'guestDeadline_s': 10.5 if mode == 'ack-earlier' else event['guestDeadline_s']})

                lease.record = persist
                accept = gate.accept_solver_ack

                def delayed_accept(frame, reserved, now):
                    accepted = accept(frame, reserved, now)
                    if mode == 'ack-timeout':
                        clock['now'], lease.last = 11.1, 10.9
                    elif mode == 'solver-deadline':
                        clock['now'] = 14.1
                    elif mode == 'ack-earlier':
                        clock['now'] = 10.6
                    elif mode == 'session-deadline':
                        clock['now'] = 12.0
                    elif mode == 'cancel':
                        lease.cancel = True
                    else:
                        lease.failure = contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'reader failure')
                    return accepted

                with patch('tools.cfd.task20_lease.time.monotonic', side_effect=lambda: clock['now']), \
                        patch.object(lease.thread, 'is_alive', return_value=True), \
                        patch.object(gate, 'accept_solver_ack', side_effect=delayed_accept):
                    with self.assertRaises(contracts.ContractError) as caught:
                        lease.authorize_solver({'guestStart_s': 10.0})
                expected = ('Cancelled' if mode == 'cancel' else
                            'BlockBudgetExceeded' if mode == 'session-deadline' else
                            'OwnershipOrRecoveryUnknown')
                self.assertEqual(caught.exception.code, expected)
                self.assertTrue(gate.solver_reserved)
                lease.close()

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_solver_ack_wait_uses_remaining_lease(self) -> None:
        lease, _, _ = self.solver_pipe_lease()
        time.sleep(.65)
        start = time.monotonic()
        with self.assertRaises(contracts.ContractError) as caught:
            lease.authorize_solver({'guestStart_s': start})
        elapsed = time.monotonic() - start
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(lease.session.gate.solver_reserved)
        self.assertLess(elapsed, .7, 'ACK wait exceeded the remaining lease')

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_solver_ack_wait_does_not_restart_lease_after_persistence(self) -> None:
        lease, _, _ = self.solver_pipe_lease(lease_s=.6)
        persisted = {}

        def persist(_: dict) -> None:
            time.sleep(.8)
            persisted['at'] = time.monotonic()

        lease.record = persist
        with self.assertRaises(contracts.ContractError) as caught:
            lease.authorize_solver({'guestStart_s': time.monotonic()})
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(lease.session.gate.solver_reserved)
        self.assertLess(time.monotonic() - persisted['at'], .35, 'expired lease restarted after persistence')

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_solver_ack_wait_uses_reserved_solver_deadline(self) -> None:
        lease, _, _ = self.solver_pipe_lease(lease_s=2)
        lease.value['budget']['solverWall_s'] = 1
        start = time.monotonic()
        with self.assertRaises(contracts.ContractError) as caught:
            lease.authorize_solver({'guestStart_s': start})
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(lease.session.gate.solver_reserved)
        self.assertLess(time.monotonic() - start, 1.5, 'ACK wait exceeded reserved solver deadline')

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_solver_ack_wait_wakes_on_cancel(self) -> None:
        lease, owner, writer = self.solver_pipe_lease()
        reserved = threading.Event()
        lease.record = lambda _: reserved.set()

        def cancel() -> None:
            if reserved.wait(2):
                time.sleep(.1)
                os.write(writer, contracts.encoded({'action': 'cancel', **owner.frame()}))

        sender = threading.Thread(target=cancel)
        sender.start()
        start = time.monotonic()
        try:
            with self.assertRaises(contracts.ContractError) as caught:
                lease.authorize_solver({'guestStart_s': start})
        finally:
            sender.join(timeout=3)
        self.assertFalse(sender.is_alive())
        self.assertTrue(lease.cancel)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertLess(time.monotonic() - start, .7, 'ACK wait ignored observed cancellation')

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_solver_ack_wait_wakes_on_control_failure(self) -> None:
        lease, owner, writer = self.solver_pipe_lease()
        reserved = threading.Event()
        lease.record = lambda _: reserved.set()

        def fail_control() -> None:
            if reserved.wait(2):
                time.sleep(.1)
                os.write(writer, contracts.encoded({'action': 'unexpected', **owner.frame()}))

        sender = threading.Thread(target=fail_control)
        sender.start()
        start = time.monotonic()
        try:
            with self.assertRaises(contracts.ContractError) as caught:
                lease.authorize_solver({'guestStart_s': start})
        finally:
            sender.join(timeout=3)
        self.assertFalse(sender.is_alive())
        self.assertIsNotNone(lease.failure)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertLess(time.monotonic() - start, .7, 'ACK wait ignored control-reader failure')

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_solver_ack_wait_accepts_timely_renewal(self) -> None:
        lease, owner, writer = self.solver_pipe_lease()
        original_last = lease.last
        time.sleep(.65)
        reserved = threading.Event()
        slot = {}

        def record(event: dict) -> None:
            slot.update(event)
            reserved.set()

        lease.record = record

        def renew_and_ack() -> None:
            if reserved.wait(2):
                time.sleep(.15)
                os.write(writer, contracts.encoded({'action': 'lease', **owner.frame()}))
                time.sleep(.3)
                os.write(writer, contracts.encoded({'action': 'solver_deadline_ack', **owner.frame(),
                                                     'guestDeadline_s': slot['guestDeadline_s']}))

        sender = threading.Thread(target=renew_and_ack)
        sender.start()
        try:
            accepted = lease.authorize_solver({'guestStart_s': time.monotonic()})
        finally:
            sender.join(timeout=3)
        self.assertFalse(sender.is_alive())
        self.assertEqual(accepted, slot['guestDeadline_s'])
        self.assertGreater(time.monotonic(), original_last + lease.binding['lease_s'])
        self.assertGreater(lease.last, original_last)
        self.assertTrue(lease.valid())

    @unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                         'requires an ordinary non-root Linux pipe')
    def test_solver_ack_wait_keeps_fixed_timeout_during_renewals(self) -> None:
        lease, owner, writer = self.solver_pipe_lease()
        reserved, stop = threading.Event(), threading.Event()
        renewals = []
        lease.record = lambda _: reserved.set()

        def renew() -> None:
            if reserved.wait(2):
                while not stop.wait(.2):
                    os.write(writer, contracts.encoded({'action': 'lease', **owner.frame()}))
                    renewals.append(time.monotonic())

        sender = threading.Thread(target=renew)
        sender.start()
        start = time.monotonic()
        try:
            with self.assertRaises(contracts.ContractError) as caught:
                lease.authorize_solver({'guestStart_s': start})
        finally:
            stop.set()
            sender.join(timeout=3)
        self.assertFalse(sender.is_alive())
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertGreaterEqual(len(renewals), 3)
        self.assertGreater(lease.last, start)
        self.assertTrue(lease.valid())
        self.assertLess(time.monotonic() - start, 1.7, 'renewals extended the fixed ACK timeout')

    def test_lease_loss_during_program_verification_prevents_launch(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-launch-') as name:
            root = Path(name)
            state = {'valid': True}
            supervisor = self.supervisor(root, verify_program=lambda: state.update(valid=False),
                                         lease_valid=lambda: state['valid'])
            with patch.object(linux_job.subprocess, 'Popen') as launch:
                with self.assertRaises(contracts.ContractError) as caught:
                    supervisor.run_stage('blockMesh')
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            launch.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_lease_loss_after_log_open_prevents_launch(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-launch-') as name:
            root = Path(name)
            observations = iter((True, True, False))
            supervisor = self.supervisor(root, verify_program=lambda: None,
                                         lease_valid=lambda: next(observations))
            with patch.object(linux_job.subprocess, 'Popen') as launch:
                with self.assertRaises(contracts.ContractError) as caught:
                    supervisor.run_stage('blockMesh')
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            launch.assert_not_called()
            self.assertTrue((root / 'blockMesh.stdout').is_file())
            self.assertTrue((root / 'blockMesh.stderr').is_file())

    def test_expired_solver_ack_consumes_slot_without_launch(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-launch-') as name:
            root = Path(name)
            supervisor = self.supervisor(root, verify_program=lambda: None, lease_valid=lambda: True)
            supervisor.stage_runs.extend((object(), object()))
            supervisor.solver_authorize = lambda _: time.monotonic() - 1
            with patch.object(linux_job.subprocess, 'Popen') as launch:
                with self.assertRaises(contracts.ContractError) as caught:
                    supervisor.run_stage('simpleFoam')
            self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
            self.assertEqual(supervisor.solver_calls, 1)
            launch.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_reader_start_failure_is_explicit_and_unstarted_reader_closes(self) -> None:
        deadline = Deadline(time.monotonic() + 10, 0)
        session = SimpleNamespace(deadline=deadline, control=FdChannel(0, 1, deadline))
        lease = NativeLease({}, {'lease_s': 5}, session)
        with patch.object(lease.thread, 'start', side_effect=RuntimeError('thread unavailable')):
            with self.assertRaises(contracts.ContractError) as caught:
                lease.start()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        lease.close()

    def test_dead_or_cancelled_reader_cannot_be_a_valid_lease(self) -> None:
        deadline = Deadline(time.monotonic() + 10, 0)
        channel = FdChannel(0, 1, deadline)
        session = SimpleNamespace(deadline=deadline, control=channel)
        lease = NativeLease({}, {'lease_s': 5}, session)
        with patch.object(channel, 'receive',
                          side_effect=contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture EOF')):
            lease.start()
            lease.thread.join(timeout=3)
        self.assertFalse(lease.thread.is_alive())
        self.assertFalse(lease.valid())
        self.assertEqual(lease.failure.code, 'OwnershipOrRecoveryUnknown')
        with patch.object(lease.thread, 'is_alive', return_value=True):
            lease.failure = None
            lease.cancel = True
            self.assertFalse(lease.valid())
        lease.close()

    def test_snapshot_stops_before_writing_next_chunk_on_cancellation(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-snapshot-') as name:
            root = Path(name)
            source = root / 'source'
            (source / 'case').mkdir(parents=True)
            data = b'a' * 65536
            (source / 'case' / 'input').write_bytes(data)
            target = root / 'native'
            target.mkdir()
            storage = SimpleNamespace(root=target, verify=lambda: {})
            value = {'inputArtifacts': [{'role': 'case_input', 'path': 'case/input',
                                         'bytes': len(data), 'sha256': contracts.digest(data)}]}
            calls = []

            def cancel_after_open() -> None:
                calls.append(None)
                if len(calls) == 3:
                    raise contracts.ContractError('Cancelled', '', 'fixture cancellation')

            with self.assertRaises(contracts.ContractError) as caught:
                linux_job.snapshot_inputs(value, {}, source, storage_guard=storage, quiet=True,
                                          control_check=cancel_after_open)
            self.assertEqual(caught.exception.code, 'Cancelled')
            self.assertEqual((target / 'case' / 'input').read_bytes(), b'')

    def test_snapshot_copies_exact_input_when_control_stays_valid(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-snapshot-') as name:
            root = Path(name)
            source = root / 'source'
            (source / 'case').mkdir(parents=True)
            data = b'a' * 65536
            (source / 'case' / 'input').write_bytes(data)
            target = root / 'native'
            target.mkdir()
            storage = SimpleNamespace(root=target, verify=lambda: {})
            value = {'inputArtifacts': [{'role': 'case_input', 'path': 'case/input',
                                         'bytes': len(data), 'sha256': contracts.digest(data)}]}
            calls = []
            linux_job.snapshot_inputs(value, {}, source, storage_guard=storage, quiet=True,
                                      control_check=lambda: calls.append(None))
            self.assertEqual((target / 'case' / 'input').read_bytes(), data)
            self.assertGreaterEqual(len(calls), 4)

    def _exercise_execution_entry(self, fail_confinement: bool, cancel_before: bool = False) -> list[str]:
        events: list[str] = []
        with tempfile.TemporaryDirectory(prefix='task20-entry-') as name:
            root = Path(name)
            native = root / 'native'
            native.mkdir()
            deadline = SimpleNamespace(end=time.monotonic() + 30, reserve=1,
                                       remaining=lambda _now: 10)
            session = SimpleNamespace(deadline=deadline, invocation_id='fixture-invocation')
            value = {'runId': str(uuid.uuid4()), 'jobId': str(uuid.uuid4()), 'generation': 1,
                     'inputArtifacts': [], 'outputArtifacts': [{'role': 'budget_policy', 'path': 'policy.json'}],
                     'budget': {'wall_s': 20, 'cpuWorkers': 1, 'solverCalls': 1, 'memory_bytes': 1024}}
            binding = {'nonce': str(uuid.uuid4()), 'linuxJobPath': str(root / 'job.json'),
                       'libraries': [], 'stopSealReserve_s': 1}
            identity = SimpleNamespace(cgroup_path='/fixture', cgroup_inode=1, boot_id='boot',
                                       uid=61234, session_id=2, pid=3, start_ticks=4, pgid=3)
            storage = SimpleNamespace(root=native, per_file_limit_bytes=10, verify=lambda: {})
            group = SimpleNamespace(configure_owned_limits=lambda: None,
                                    unit_name='fixture.service', unit_invocation_id='fixture-invocation')

            class StopAfterOwner(Exception):
                pass

            class Lease:
                cancel = False

                def poll_before_start(self) -> None:
                    events.append('poll')
                    if cancel_before:
                        raise contracts.ContractError('Cancelled', '', 'fixture cancellation')

                def start(self) -> None:
                    events.append('start')

                def close(self) -> None:
                    events.append('close')

                def valid(self) -> bool:
                    return True

            def confine(_root: Path) -> dict:
                events.append('confine')
                if fail_confinement:
                    raise contracts.ContractError('RuntimeBlocked', '', 'fixture admission failure')
                return {'monotoneGrowthEnforced': False}

            with ExitStack() as stack:
                stack.enter_context(patch('tools.cfd.task20_lease.NativeLease', return_value=Lease()))
                stack.enter_context(patch('tools.cfd.task20_storage.MappedStorage', return_value=storage))
                stack.enter_context(patch('tools.cfd.task20_configuration.registered_adapter',
                                          return_value={'requiredOutputs': []}))
                stack.enter_context(patch('tools.cfd.task20_cgroup.NativeGroup', return_value=group))
                stack.enter_context(patch('tools.cfd.contracts.read_bytes',
                                          return_value=b'{"parallel":{"nRanks":1}}'))
                stack.enter_context(patch.object(linux_job, 'inspect_configured'))
                stack.enter_context(patch.object(linux_job, 'select_mesh_parser'))
                stack.enter_context(patch.object(linux_job, 'process_identity', return_value=identity))
                stack.enter_context(patch.object(linux_job, 'establish_process_file_limit'))
                stack.enter_context(patch.object(linux_job, 'confine_native_writes', side_effect=confine))
                stack.enter_context(patch.object(linux_job, '_emit', side_effect=StopAfterOwner))
                expected = contracts.ContractError if fail_confinement or cancel_before else StopAfterOwner
                with self.assertRaises(expected):
                    linux_job.execute_configured(value, binding, root, session=session)
        return events

    def test_lease_starts_only_after_confinement_and_is_closed(self) -> None:
        self.assertEqual(self._exercise_execution_entry(False),
                         ['poll', 'poll', 'poll', 'confine', 'poll', 'start', 'close'])

    def test_rejected_confinement_closes_without_starting_lease(self) -> None:
        self.assertEqual(self._exercise_execution_entry(True),
                         ['poll', 'poll', 'poll', 'confine', 'close'])

    def test_preflight_cancellation_precedes_confinement(self) -> None:
        self.assertEqual(self._exercise_execution_entry(False, cancel_before=True), ['poll', 'close'])


@unittest.skipUnless(sys.platform == 'linux', 'Landlock requires a Linux kernel')
class LandlockKernelTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            if linux_job.landlock_abi() < 3:
                self.skipTest('Landlock ABI3+ unavailable')
        except (OSError, contracts.ContractError) as exc:
            self.skipTest('Landlock ABI query unavailable: ' + str(exc))

    def probe(self, case: str, *, regular_stdout: bool = False) -> dict:
        with tempfile.TemporaryDirectory(prefix='task20-landlock-') as name:
            temp = Path(name)
            root = temp / 'owned'
            root.mkdir()
            outside = temp / 'outside'
            outside.write_bytes(b'')
            command = [sys.executable, '-B', '-c', PROBE, case, str(root), str(outside)]
            env = dict(os.environ, PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
            if regular_stdout:
                with (temp / 'stdout').open('wb') as stdout:
                    result = subprocess.run(command, stdout=stdout, stderr=subprocess.PIPE,
                                            text=True, env=env, timeout=10)
                raw = result.stderr
            else:
                result = subprocess.run(command, capture_output=True, text=True, env=env, timeout=10)
                raw = result.stdout
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(raw)

    def test_preexisting_thread_is_rejected(self) -> None:
        self.assertEqual(self.probe('thread'), {'outcome': 'RuntimeBlocked', 'threadJoined': True})

    def test_preopened_writable_file_is_rejected(self) -> None:
        self.assertEqual(self.probe('preopened'), {'outcome': 'RuntimeBlocked'})

    def test_regular_writable_standard_output_is_rejected(self) -> None:
        self.assertEqual(self.probe('regular-stdout', regular_stdout=True), {'outcome': 'RuntimeBlocked'})

    def test_new_threads_children_and_files_inherit_confinement(self) -> None:
        result = self.probe('descendants')
        self.assertEqual(result['main'], errno.EACCES)
        self.assertEqual(result['newThread'], [errno.EACCES])
        self.assertTrue(result['threadJoined'])
        self.assertEqual(result['newChildExit'], 0)
        self.assertEqual(result['truncate'], errno.EACCES)
        self.assertEqual(result['insideSize'], 5)
        self.assertEqual(result['newFileSize'], 7)
        self.assertIs(result['facts']['landlockNoTruncateRemoveRefer'], True)
        self.assertIs(result['facts']['monotoneGrowthEnforced'], False)
