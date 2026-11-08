"""Host payload precharge checks with the original journal and a fixture channel."""
from __future__ import annotations

from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_dispatch
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_protocol import Deadline, Owner


class _FixtureComplete(Exception):
    pass


class PayloadAckHostTests(unittest.TestCase):
    def exercise(self, mode: str) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-payload-host-') as directory:
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(Path(directory) / 'run', 1000000, 1000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 200000)
            logs.allocate(150000)
            started = time.monotonic()
            deadline = Deadline(started + 30, 5)
            budget = dict(job.MAXIMA, wall_s=30, solverWall_s=10, log_bytes=200000,
                          cumulativeWall_s=0, cumulativeSolverCalls=0)
            roots = {'fixture': 'original-root-binding'}
            root_hash = contracts.digest(contracts.encoded(roots))
            identity = {'pid': 42, 'startTicks': 123, 'uid': 61234, 'bootId': 'fixture-boot',
                        'cgroupPath': '/fixture/original/supervisor', 'cgroupInode': 34,
                        'unitInvocationId': 'fixture-invocation'}
            origin = {'event': 'seal_origin_precharge', **owner.frame(), 'rootBindingSha256': root_hash,
                      'bytes': 23, 'sha256': 'c' * 64}
            saved = {'event': 'root_binding_saved', **owner.frame(), 'rootBindingSha256': root_hash,
                     'originBytes': 23, 'originSha256': 'c' * 64}
            payload = {'event': 'payload_exit_precharge', **owner.frame(), 'rootBindingSha256': root_hash,
                       'bytes': 31, 'sha256': 'd' * 64}
            terminal = {'event': 'manager_finished', **owner.frame(), 'nativeUnitWaitExit': 1,
                        'managerContractExit': 1, 'payloadExitBytes': 31, 'payloadExitSha256': 'd' * 64}
            if mode == 'wrong-owner':
                payload['nonce'] = str(uuid.uuid4())
            elif mode == 'wrong-root':
                payload['rootBindingSha256'] = '0' * 64
            elif mode == 'zero-bytes':
                payload['bytes'] = 0
            elif mode == 'bytes-alias':
                payload['bytes'] = 31.0
            elif mode == 'invalid-hash':
                payload['sha256'] = 'D' * 64
            elif mode == 'over-budget':
                payload['bytes'] = 150001
            elif mode == 'terminal-bytes':
                terminal['payloadExitBytes'] += 1
            elif mode == 'terminal-alias':
                terminal['payloadExitBytes'] = 31.0
            elif mode == 'terminal-hash':
                terminal['payloadExitSha256'] = '0' * 64

            events = [
                {'event': 'ownership_ready', **owner.frame(), 'nativeOwner': identity},
                origin, saved, {'event': 'owner', **owner.frame(), **identity},
                {'event': 'finished', **owner.frame(), 'contractExit': 1, 'solverCalls': 0, 'log_bytes': 0},
            ]
            if mode == 'before-root':
                events.insert(1, payload)
            elif mode == 'without-native-finish':
                events.pop()
                events.append(payload)
            elif mode == 'missing-precharge':
                events.append(terminal)
            else:
                events.append(payload)
                if mode == 'replay':
                    events.append(payload)
                events.append(terminal)

            class FixtureChannel:
                def __init__(self) -> None:
                    self.sent = []
                    self.index = -1

                def send(self, frame, *, pulse=None, **_kwargs) -> None:
                    if pulse is not None:
                        pulse()
                    if frame['action'] == 'payload_exit_precharge_ack':
                        rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                        self_outer.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                                  and row['bytes'] == 31 for row in rows))
                        name = 'native-event-5.json' if mode == 'without-native-finish' else 'native-event-6.json'
                        self_outer.assertEqual(contracts.strict_json((writer.root / 'control' / name).read_bytes()),
                                               payload)
                    if frame['action'] == 'manager_finish_ack':
                        self_outer.assertEqual(
                            contracts.strict_json((writer.root / 'control' / 'native-event-7.json').read_bytes()),
                            terminal)
                    self.sent.append(frame)

                def receive(self, *, pulse=None):
                    if pulse is not None:
                        pulse()
                    self.index += 1
                    if self.index == 0:
                        return {'event': 'deadline_sample', **owner.frame(),
                                'sampleNonce': self.sent[0]['sampleNonce'], 'guestMonotonic_s': time.monotonic(),
                                'bootId': 'fixture-boot', 'timeNamespaceInode': 1234}
                    if self.index <= len(events):
                        return events[self.index - 1]
                    raise _FixtureComplete()

                def finish(self, *, pulse=None):
                    raise _FixtureComplete()

            self_outer = self
            channel = FixtureChannel()
            context = SimpleNamespace(
                value={'budget': budget}, binding={'lease_s': 1, 'stopSealReserve_s': 5},
                writer=writer, logs=logs, owner=owner, started=started, deadline=deadline, read_deadline=deadline,
                configuration=SimpleNamespace(manager_log_bytes=150000, clock_error_s=0),
                native_owner=None, native_clock=None, native_actors={}, root_binding_hash=None,
                native_finished=False, manager_started=False, solver_slots=0, solver_launches=0,
                cancel_endpoint=SimpleNamespace(poll=lambda: None), _cancel=threading.Event(),
                caller=SimpleNamespace(check_job=lambda: None),
                root_bindings=lambda: roots, exchange=lambda *_args: channel)

            def check() -> None:
                name = ('control/native-event-6.json' if mode == 'cancel-before-payload-ack'
                        else 'control/native-event-7.json')
                if mode in ('cancel-before-payload-ack', 'cancel-before-finish-ack') and name in writer.paths:
                    raise contracts.ContractError('Cancelled', '', 'fixture cancellation before acknowledgement')

            context.check = check
            actual_write = writer.write

            def failing_write(relative, raw, **kwargs):
                name = ('control/native-event-6.json' if mode == 'payload-event-write-failure'
                        else 'control/native-event-7.json')
                if relative == name:
                    raise OSError('fixture event persistence failed')
                return actual_write(relative, raw, **kwargs)

            write_failure = (patch.object(writer, 'write', side_effect=failing_write)
                             if mode in ('payload-event-write-failure', 'finish-event-write-failure')
                             else nullcontext())
            with write_failure:
                if mode in ('success', 'without-native-finish'):
                    with self.assertRaises(_FixtureComplete):
                        task20_dispatch.run_started(context)
                elif mode in ('payload-event-write-failure', 'finish-event-write-failure'):
                    with self.assertRaisesRegex(OSError, 'fixture event persistence failed'):
                        task20_dispatch.run_started(context)
                else:
                    with self.assertRaises(contracts.ContractError) as caught:
                        task20_dispatch.run_started(context)
                    self.assertEqual(caught.exception.code,
                                     'Cancelled' if mode.startswith('cancel-')
                                     else 'LogBudgetExceeded' if mode == 'over-budget'
                                     else 'OwnershipOrRecoveryUnknown')

            payload_acks = [frame for frame in channel.sent if frame['action'] == 'payload_exit_precharge_ack']
            finish_acks = [frame for frame in channel.sent if frame['action'] == 'manager_finish_ack']
            expected = {'action': 'payload_exit_precharge_ack', **owner.frame(),
                        'rootBindingSha256': root_hash, 'bytes': 31, 'sha256': 'd' * 64}
            acked = ('success', 'without-native-finish', 'replay', 'terminal-bytes', 'terminal-alias',
                     'terminal-hash', 'finish-event-write-failure', 'cancel-before-finish-ack')
            self.assertEqual(payload_acks, [expected] if mode in acked else [])
            if mode == 'success':
                self.assertEqual(finish_acks, [{'action': 'manager_finish_ack', **owner.frame(),
                                                'payloadExitBytes': 31, 'payloadExitSha256': 'd' * 64}])
            else:
                self.assertEqual(finish_acks, [])
            if mode in ('payload-event-write-failure', 'cancel-before-payload-ack'):
                rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                self.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                    and row['bytes'] == 31 for row in rows))

    def test_host_ack_follows_durable_payload_charge_and_event(self) -> None:
        self.exercise('success')

    def test_host_can_ack_diagnostic_payload_without_native_finish(self) -> None:
        self.exercise('without-native-finish')

    def test_host_rejects_unbound_replayed_or_mismatched_payload(self) -> None:
        for mode in ('before-root', 'missing-precharge', 'wrong-owner', 'wrong-root', 'zero-bytes',
                     'bytes-alias', 'invalid-hash', 'over-budget', 'replay', 'terminal-bytes',
                     'terminal-alias', 'terminal-hash'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_host_does_not_ack_failed_payload_or_finish_event_write(self) -> None:
        for mode in ('payload-event-write-failure', 'finish-event-write-failure'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_host_does_not_ack_after_cancellation(self) -> None:
        for mode in ('cancel-before-payload-ack', 'cancel-before-finish-ack'):
            with self.subTest(mode=mode):
                self.exercise(mode)


if __name__ == '__main__':
    unittest.main()
