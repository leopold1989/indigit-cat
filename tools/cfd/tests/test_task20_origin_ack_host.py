"""Host seal-origin precharge checks with a real journal and a fixture channel."""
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


class OriginAckHostTests(unittest.TestCase):
    def exercise(self, mode: str) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-origin-host-') as directory:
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
            origin = {'event': 'seal_origin_precharge', **owner.frame(), 'rootBindingSha256': root_hash,
                      'bytes': 23, 'sha256': 'c' * 64}
            saved = {'event': 'root_binding_saved', **owner.frame(), 'rootBindingSha256': root_hash,
                     'originBytes': 23, 'originSha256': 'c' * 64}
            if mode == 'wrong-owner':
                origin['nonce'] = str(uuid.uuid4())
            elif mode == 'wrong-root':
                origin['rootBindingSha256'] = '0' * 64
            elif mode == 'zero-bytes':
                origin['bytes'] = 0
            elif mode == 'bytes-alias':
                origin['bytes'] = 23.0
            elif mode == 'invalid-hash':
                origin['sha256'] = 'C' * 64
            elif mode == 'saved-bytes':
                saved['originBytes'] += 1
            elif mode == 'saved-alias':
                saved['originBytes'] = 23.0
            elif mode == 'saved-hash':
                saved['originSha256'] = '0' * 64

            class FixtureChannel:
                def __init__(self) -> None:
                    self.sent = []
                    self.index = 0

                def send(self, frame, *, pulse=None, **_kwargs) -> None:
                    if pulse is not None:
                        pulse()
                    if frame['action'] == 'seal_origin_precharge_ack':
                        rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                        self_outer.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                                  and row['bytes'] == 23 for row in rows))
                        event_file = writer.root / 'control' / 'native-event-2.json'
                        self_outer.assertEqual(contracts.strict_json(event_file.read_bytes()), origin)
                    self.sent.append(frame)

                def receive(self, *, pulse=None):
                    if pulse is not None:
                        pulse()
                    self.index += 1
                    if self.index == 1:
                        return {'event': 'deadline_sample', **owner.frame(),
                                'sampleNonce': self.sent[0]['sampleNonce'], 'guestMonotonic_s': time.monotonic(),
                                'bootId': 'fixture-boot', 'timeNamespaceInode': 1234}
                    if self.index == 2:
                        if mode == 'before-owner':
                            return origin
                        return {'event': 'ownership_ready', **owner.frame(), 'nativeOwner': {'pid': 42}}
                    if self.index == 3:
                        return saved if mode == 'missing-precharge' else origin
                    if self.index == 4:
                        return origin if mode == 'replay' else saved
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
                if mode == 'cancel-before-ack' and 'control/native-event-2.json' in writer.paths:
                    raise contracts.ContractError('Cancelled', '', 'fixture cancellation before origin ack')

            context.check = check
            actual_write = writer.write

            def failing_write(relative, raw, **kwargs):
                if relative == 'control/native-event-2.json':
                    raise OSError('fixture origin event persistence failed')
                return actual_write(relative, raw, **kwargs)

            write_failure = (patch.object(writer, 'write', side_effect=failing_write)
                             if mode == 'event-write-failure' else nullcontext())
            with write_failure:
                if mode == 'success':
                    with self.assertRaises(_FixtureComplete):
                        task20_dispatch.run_started(context)
                elif mode == 'event-write-failure':
                    with self.assertRaisesRegex(OSError, 'fixture origin event persistence failed'):
                        task20_dispatch.run_started(context)
                else:
                    with self.assertRaises(contracts.ContractError) as caught:
                        task20_dispatch.run_started(context)
                    self.assertEqual(caught.exception.code,
                                     'Cancelled' if mode == 'cancel-before-ack' else 'OwnershipOrRecoveryUnknown')

            acks = [frame for frame in channel.sent if frame['action'] == 'seal_origin_precharge_ack']
            if mode in ('success', 'replay', 'saved-bytes', 'saved-alias', 'saved-hash'):
                self.assertEqual(acks, [{'action': 'seal_origin_precharge_ack', **owner.frame(),
                                         'rootBindingSha256': root_hash, 'bytes': 23, 'sha256': 'c' * 64}])
            else:
                self.assertEqual(acks, [])
            if mode in ('event-write-failure', 'cancel-before-ack'):
                rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                self.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                    and row['bytes'] == 23 for row in rows))

    def test_host_ack_follows_durable_origin_charge_and_event(self) -> None:
        self.exercise('success')

    def test_host_rejects_unbound_replayed_or_mismatched_origin(self) -> None:
        for mode in ('before-owner', 'missing-precharge', 'wrong-owner', 'wrong-root', 'zero-bytes',
                     'bytes-alias', 'invalid-hash', 'replay', 'saved-bytes', 'saved-alias', 'saved-hash'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_host_does_not_ack_failed_origin_event_write(self) -> None:
        self.exercise('event-write-failure')

    def test_host_does_not_ack_after_cancellation(self) -> None:
        self.exercise('cancel-before-ack')


if __name__ == '__main__':
    unittest.main()
