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
        storage = SimpleNamespace(verify=lambda: {'hardLimitVerified': True, 'logicalBoundVerified': True})
        return linux_job.OwnedSupervisor(
            cgroup=SimpleNamespace(verify=lambda: {}), storage=storage,
            programs={'blockMesh': program, 'simpleFoam': program},
            case_root=root, output_root=root, block_wall_s=30, solver_wall_s=10,
            log_bytes=1000, stop_seal_reserve_s=2, cancel_grace_s=1,
            journal=lambda _: None, cancelled=lambda: False, lease_valid=lease_valid,
            mesh_verdict=lambda _: True, verify_generated_case=lambda: {},
            trusted_environment={})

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
