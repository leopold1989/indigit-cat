"""Host precharge events must not outlive their original control boundary."""
from __future__ import annotations

from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_dispatch
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_protocol import Deadline, Owner, TighteningDeadline


class HostPrechargeBoundaryTests(unittest.TestCase):
    def exercise(self, kind: str, boundary: str) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-host-precharge-') as directory:
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(Path(directory) / 'run', 1000000, 1000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 200000)
            logs.allocate(150000)
            deadline = Deadline(40, 5)
            budget = dict(job.MAXIMA, wall_s=30, solverWall_s=10, log_bytes=200000,
                          cumulativeWall_s=0, cumulativeSolverCalls=0)
            roots = {'fixture': 'original-root-binding'}
            root_hash = contracts.digest(contracts.encoded(roots))
            identity = {'pid': 42, 'startTicks': 123, 'uid': 61234, 'bootId': 'fixture-boot',
                        'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 1234,
                        'unitInvocationId': 'fixture-unit'}
            origin = {'event': 'seal_origin_precharge', **owner.frame(), 'rootBindingSha256': root_hash,
                      'bytes': 23, 'sha256': 'c' * 64}
            saved = {'event': 'root_binding_saved', **owner.frame(), 'rootBindingSha256': root_hash,
                     'originBytes': 23, 'originSha256': 'c' * 64}
            events_by_kind = {
                'origin': ({'event': 'seal_origin_precharge_ack', 'stream': 'manager', 'bytes': 23},
                           [{'event': 'ownership_ready', **owner.frame(), 'nativeOwner': identity}, origin]),
                'payload': ({'event': 'payload_exit_precharge_ack', 'stream': 'manager', 'bytes': 31},
                            [{'event': 'ownership_ready', **owner.frame(), 'nativeOwner': identity},
                             origin, saved,
                             {'event': 'payload_exit_precharge', **owner.frame(), 'rootBindingSha256': root_hash,
                              'bytes': 31, 'sha256': 'd' * 64}]),
                'stderr': ({'event': 'manager_log_precharge_ack', 'stream': 'manager', 'bytes': 5},
                           [{'event': 'manager_log_precharge', **owner.frame(), 'sequence': 1,
                             'bytes': 5, 'sha256': contracts.digest(b'first')}]),
                'native': ({'event': 'native_log_precharge_ack', 'stream': 'native', 'bytes': 7},
                           [{'event': 'ownership_ready', **owner.frame(), 'nativeOwner': identity},
                            origin, saved, {'event': 'owner', **owner.frame(), **identity},
                            {'event': 'stage_started', 'name': 'blockMesh', 'pid': 43,
                             'startTicks': 124, 'pgid': 43},
                            {'event': 'log_precharge', **owner.frame(), 'sequence': 1,
                             'stream': 'blockMesh.stdout', 'bytes': 7,
                             'sha256': contracts.digest(b'fixture')}]),
            }
            target, events = events_by_kind[kind]
            event_path = 'control/native-event-' + str(len(events)) + '.json'
            now = [10.0]

            class FixtureChannel:
                def __init__(self) -> None:
                    self.sent = []
                    self.index = -1

                def send(self, frame, *, pulse=None, **_kwargs) -> None:
                    if pulse is not None:
                        pulse()
                    if boundary == 'ack-failure' and frame.get('action') == target['event']:
                        raise OSError('fixture native ACK delivery failed')
                    self.sent.append(frame)

                def receive(self, *, pulse=None):
                    if pulse is not None:
                        pulse()
                    self.index += 1
                    if self.index == 0:
                        return {'event': 'deadline_sample', **owner.frame(),
                                'sampleNonce': self.sent[0]['sampleNonce'], 'guestMonotonic_s': now[0],
                                'bootId': 'fixture-boot', 'timeNamespaceInode': 1234}
                    return events[self.index - 1]

            channel = FixtureChannel()
            context = SimpleNamespace(
                value={'budget': budget}, binding={'lease_s': 1, 'stopSealReserve_s': 5},
                writer=writer, logs=logs, owner=owner, started=now[0], deadline=deadline,
                read_deadline=TighteningDeadline(deadline),
                configuration=SimpleNamespace(manager_log_bytes=150000, clock_error_s=0, file_bytes=65536),
                native_owner=None, native_clock=None, native_actors={}, root_binding_hash=None,
                native_finished=False, manager_started=False, solver_slots=0, solver_launches=0,
                cancel_endpoint=SimpleNamespace(poll=lambda: None), _cancel=threading.Event(),
                cancel_deadline=None, caller=SimpleNamespace(check_job=lambda: None),
                root_bindings=lambda: roots, exchange=lambda *_args: channel)

            def check() -> None:
                context.deadline.remaining(now[0])
                if context._cancel.is_set():
                    raise contracts.ContractError('Cancelled', '', 'fixture cancellation')

            context.check = check
            original_event, original_write = SharedLogs._event, writer.write

            def charge(logs_instance, event, stream, count, *, deadline=None):
                if (event == 'charge' and stream == target['stream'] and count == target['bytes']
                        and boundary == 'shortened-before-reservation'):
                    context.cancel_deadline = Deadline(15, 0)
                    context.read_deadline.shorten(context.cancel_deadline)
                    context._cancel.set()
                    now[0] = 15.0
                original_event(logs_instance, event, stream, count, deadline=deadline)
                if (event == 'charge' and stream == target['stream'] and count == target['bytes']
                        and boundary in ('expired-charge', 'cancelled-charge')):
                    if boundary == 'expired-charge':
                        now[0] = deadline.end
                    else:
                        context.cancel_deadline = Deadline(15, 0)
                        context._cancel.set()

            def write(path, raw, **kwargs):
                if path == event_path and boundary == 'event-failure':
                    raise OSError('fixture native event persistence failed')
                original_write(path, raw, **kwargs)
                if path == event_path and boundary == 'cancelled-event':
                    context.cancel_deadline = Deadline(15, 0)
                    context._cancel.set()

            with patch.object(task20_dispatch.time, 'monotonic', side_effect=lambda: now[0]), \
                    patch.object(SharedLogs, '_event', charge), \
                    patch.object(writer, 'write', side_effect=write):
                if boundary == 'event-failure':
                    with self.assertRaisesRegex(OSError, 'fixture native event persistence failed'):
                        task20_dispatch.run_started(context)
                else:
                    with self.assertRaises(contracts.ContractError) as caught:
                        task20_dispatch.run_started(context)
                    self.assertEqual(caught.exception.code,
                                     'BlockBudgetExceeded' if boundary in
                                     ('expired-charge', 'shortened-before-reservation') else 'OwnershipOrRecoveryUnknown')
            self.assertEqual(event_path in writer.paths, boundary in ('cancelled-event', 'ack-failure'))
            if target['event'] is not None:
                self.assertFalse(any(frame.get('action') == target['event'] for frame in channel.sent))
            actual = SharedLogs(writer, 200000).charged
            expected = {'manager': 23 if kind in ('payload', 'native') else 0, 'native': 0}
            if boundary != 'shortened-before-reservation':
                expected[target['stream']] += target['bytes']
            expected['manager'] += sum(
                len(contracts.encoded(event)) for index, event in enumerate(events, 1)
                if 'control/native-event-' + str(index) + '.json' in writer.paths)
            if boundary == 'event-failure':
                expected['manager'] += len(contracts.encoded(events[-1]))
            self.assertEqual(actual, expected)
            if boundary.startswith('cancelled'):
                self.assertFalse(any(frame['action'] in ('cancel_deadline', 'cancel') for frame in channel.sent))

    def test_expired_precharge_is_retained_without_event_or_ack(self) -> None:
        for kind in ('origin', 'payload', 'stderr', 'native'):
            with self.subTest(kind=kind):
                self.exercise(kind, 'expired-charge')

    def test_cancel_during_precharge_keeps_partial_transaction_unknown(self) -> None:
        for kind in ('origin', 'payload', 'stderr', 'native'):
            with self.subTest(kind=kind):
                self.exercise(kind, 'cancelled-charge')

    def test_cancel_during_event_keeps_delivery_unknown_without_ack(self) -> None:
        for kind in ('origin', 'payload', 'stderr', 'native'):
            with self.subTest(kind=kind):
                self.exercise(kind, 'cancelled-event')

    def test_native_event_or_ack_failure_never_refunds_the_charge(self) -> None:
        for boundary in ('event-failure', 'ack-failure'):
            with self.subTest(boundary=boundary):
                self.exercise('native', boundary)

    def test_shortened_deadline_prevents_new_precharge_in_every_stream(self) -> None:
        for kind in ('origin', 'payload', 'stderr', 'native'):
            with self.subTest(kind=kind):
                self.exercise(kind, 'shortened-before-reservation')


if __name__ == '__main__':
    unittest.main()
