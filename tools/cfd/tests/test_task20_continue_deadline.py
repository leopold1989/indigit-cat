"""Expired continuation cannot release a parent claim or admit child work."""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import contracts, job, task20_context, task20_continue, task20_dispatch, task20_observer
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_authority import REQUIRED_ROLES
from tools.cfd.task20_protocol import Deadline, Owner, TighteningDeadline
from tools.cfd.task20_writer import reconcile_claim


class ContinueDeadlineTests(unittest.TestCase):
    def test_expired_parent_check_does_not_reconcile_claim(self) -> None:
        clock, callers = {'now': 9}, []

        class FakeCaller:
            def __init__(self, *_args):
                self.deadline = Deadline(10, 0)
                self.closed = False
                callers.append(self)

            def close(self):
                self.closed = True

        def parent(*_args):
            clock['now'] = 10
            return ({'jobId': 'job', 'runId': 'parent', 'generation': 1}, {}, {}, {},
                    {'nonce': 'nonce', 'pid': 42})

        with patch.object(task20_continue, 'CallerLink', FakeCaller), \
                patch.object(task20_continue, 'checked_parent', side_effect=parent), \
                patch('tools.cfd.task20_continue.time.monotonic', side_effect=lambda: clock['now'], create=True), \
                patch('tools.cfd.task20_writer.reconcile_claim') as reconcile, \
                patch('tools.cfd.task20_dispatch.start') as start:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_continue.continue_prepared({}, {'windowsRoot': 'fixture'}, Path('child.json'), 0)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertTrue(callers[0].closed)
        reconcile.assert_not_called()
        start.assert_not_called()

    def test_expiry_after_parent_claim_release_is_unknown(self) -> None:
        clock, callers = {'now': 9}, []

        class FakeCaller:
            def __init__(self, *_args):
                self.deadline = Deadline(10, 0)
                self.closed = False
                callers.append(self)

            def close(self):
                self.closed = True

        parent = {'jobId': 'job', 'runId': 'parent', 'generation': 1}
        result = (parent, {}, {}, {}, {'nonce': 'nonce', 'pid': 42})

        def release(*_args, **_kwargs):
            clock['now'] = 10

        with patch.object(task20_continue, 'CallerLink', FakeCaller), \
                patch.object(task20_continue, 'checked_parent', return_value=result), \
                patch('tools.cfd.task20_continue.time.monotonic', side_effect=lambda: clock['now']), \
                patch('tools.cfd.task20_writer.reconcile_claim', side_effect=release) as reconcile, \
                patch('tools.cfd.task20_dispatch.start') as start:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_continue.continue_prepared({}, {'windowsRoot': 'fixture'}, Path('child.json'), 0)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(callers[0].closed)
        self.assertEqual(reconcile.call_count, 1)
        start.assert_not_called()

    def start_fixture(self, root: Path) -> tuple[dict, dict, object]:
        run = str(uuid.uuid4())
        service = root / 'vehicle-cfd-offline-service'
        service.mkdir()
        value = {'jobId': str(uuid.uuid4()), 'runId': run, 'generation': 1,
                 'parentRunId': None, 'inputArtifacts': [{'role': role} for role in REQUIRED_ROLES]}
        binding = {'windowsRoot': str(service), 'nonce': str(uuid.uuid4()),
                   'windowsPartition_bytes': 100000, 'diagnosticReserve_bytes': 1000}
        caller = SimpleCaller(Deadline(10, 0))
        return value, binding, caller

    def test_expired_start_does_not_create_new_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', return_value=10), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job, 'claim', side_effect=AssertionError('unexpected claim')) as claim:
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0, caller=caller)
        self.assertEqual(code, 124)
        self.assertEqual(result['solverLaunches'], 0)
        claim.assert_not_called()

    def test_claim_admission_finishing_after_deadline_does_not_start_child(self) -> None:
        clock, writer = {'now': 9}, Mock()

        @contextmanager
        def delayed_claim(*_args, **_kwargs):
            clock['now'] = 10
            yield writer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job, 'claim', side_effect=delayed_claim) as claim, \
                    patch.object(task20_dispatch, 'RunContext', side_effect=AssertionError('unexpected context')):
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0, caller=caller)
        self.assertEqual(code, 124)
        self.assertEqual(result['solverLaunches'], 0)
        self.assertEqual(claim.call_count, 1)
        writer.write.assert_not_called()

    def test_expired_claim_open_does_not_start_bootstrap(self) -> None:
        from tools.cfd.task20_writer import exclusive_claim
        clock = {'now': 9}

        def delayed_claim_open(path):
            stream = exclusive_claim(path)
            clock['now'] = 10
            return stream

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch('tools.cfd.task20_writer.exclusive_claim', side_effect=delayed_claim_open), \
                    patch.object(job, 'LogicalWriter') as bootstrap:
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0, caller=caller)
            bootstrap.assert_not_called()
            self.assertEqual((Path(binding['windowsRoot']) / 'active.claim').read_bytes(), b'')
            self.assertFalse((Path(binding['windowsRoot']) / value['runId']).exists())
        self.assertEqual(code, 124)
        self.assertEqual(result['solverLaunches'], 0)

    def test_expired_bootstrap_open_does_not_write_header_or_claim(self) -> None:
        clock = {'now': 9}
        original_open = job.LogicalWriter._open_file

        @contextmanager
        def delayed_open(instance, path, **kwargs):
            with original_open(instance, path, **kwargs) as stream:
                if kwargs.get('bootstrap'):
                    clock['now'] = 10
                yield stream

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job.LogicalWriter, '_open_file', delayed_open), \
                    patch.object(task20_dispatch, 'RunContext') as context:
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0, caller=caller)
            context.assert_not_called()
            self.assertEqual((Path(binding['windowsRoot']) / 'active.claim').read_bytes(), b'')
            self.assertEqual((Path(binding['windowsRoot']) / value['runId'] / 'journal.jsonl').read_bytes(), b'')
        self.assertEqual(code, 124)
        self.assertEqual(result['solverLaunches'], 0)

    def test_expired_initialization_phase_does_not_start_the_next_phase(self) -> None:
        for delayed in ('context', 'grant', 'observer', 'endpoint', 'owner', 'request'):
            with self.subTest(delayed=delayed), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                value, binding, caller = self.start_fixture(root)
                caller.control_frames = [b'original']
                clock = {'now': 9}
                writer = Mock()
                context = Mock(original_raw=b'{}', read_deadline=caller.deadline,
                               manager_started=False, native_finished=False,
                               solver_slots=0, solver_launches=0)
                context.configuration.manager_log_bytes = 128
                context.check.side_effect = lambda: caller.deadline.remaining(clock['now'])

                def finish_phase(phase):
                    if delayed == phase:
                        clock['now'] = 10

                def create_context(*_args):
                    finish_phase('context')
                    return context

                def allocate(*_args, **_kwargs):
                    finish_phase('grant')

                def append(*_args, **_kwargs):
                    finish_phase('observer')

                def endpoint(*_args):
                    finish_phase('endpoint')
                    return Mock()

                def write(path, _raw, **_kwargs):
                    finish_phase('owner' if path == 'owner.json' else 'request')

                context.logs.allocate.side_effect = allocate
                context.logs.append.side_effect = append
                writer.write.side_effect = write

                @contextmanager
                def claim(*_args, **_kwargs):
                    yield writer

                with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                        patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                        patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                        patch.object(job, 'native_owner', return_value={}), \
                        patch.object(job, 'claim', side_effect=claim), \
                        patch('tools.cfd.task20_cancel.CancelEndpoint', side_effect=endpoint) as make_endpoint, \
                        patch.object(task20_dispatch, 'RunContext', side_effect=create_context), \
                        patch.object(task20_dispatch, 'run_started', return_value=(0, {})) as run:
                    code, result = task20_dispatch.start(value, binding, root / 'job.json', 0, caller=caller)
                self.assertEqual(code, 124)
                self.assertEqual(result['solverLaunches'], 0)
                context.close.assert_called_once()
                run.assert_not_called()
                if delayed == 'context':
                    context.logs.allocate.assert_not_called()
                elif delayed == 'grant':
                    context.logs.append.assert_not_called()
                elif delayed == 'observer':
                    make_endpoint.assert_not_called()
                elif delayed == 'endpoint':
                    writer.write.assert_not_called()
                elif delayed == 'owner':
                    self.assertEqual([call.args[0] for call in writer.write.call_args_list], ['owner.json'])
                else:
                    context.inspect_start_registration.assert_not_called()

    def test_grant_allocation_stops_after_first_grant_crosses_deadline(self) -> None:
        clock = {'now': 9}
        with tempfile.TemporaryDirectory() as temporary:
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(Path(temporary) / 'run', 100000, 1000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 10000)
            deadline = Deadline(10, 0)
            original_event = logs._event

            def event(kind, stream, count, *, deadline=None):
                original_event(kind, stream, count, deadline=deadline)
                if kind == 'grant' and stream == 'manager':
                    clock['now'] = 10

            with patch('tools.cfd.task20_accounting.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(logs, '_event', side_effect=event):
                with self.assertRaises(contracts.ContractError) as caught:
                    logs.allocate(5000, deadline=deadline)
            self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
            recovered = SharedLogs(writer, 10000)
            self.assertEqual(recovered.capacities, {'manager': 5000})
            with self.assertRaises(contracts.ContractError):
                recovered.allocate(5000)

    def test_expired_context_initialization_stops_before_next_owned_operation(self) -> None:
        for delayed in ('owner', 'identity', 'request', 'claim', 'configuration', 'pin'):
            with self.subTest(delayed=delayed), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
                clock = {'now': 9}
                pins = []
                job_path = root / 'job.json'
                job_path.write_bytes(contracts.encoded({
                    'jobId': owner.job_id, 'runId': owner.run_id, 'generation': owner.generation,
                    'budget': {'cancelGrace_s': 5, 'log_bytes': 4096}}))
                binding = {'nonce': owner.nonce, 'windowsRoot': str(root),
                           'lease_s': 1, 'stopSealReserve_s': 1}

                def finish_phase(phase):
                    if delayed == phase:
                        clock['now'] = 10

                class FakeCaller:
                    def __init__(self):
                        self.owner = owner
                        self.deadline = Deadline(10, 0)
                        self.started = 0
                        self._read_threads = []

                    def check(self):
                        return None

                class FakeWriter:
                    def __init__(self, claim):
                        self.root = root / owner.run_id
                        self.run_id, self.generation, self.nonce = owner.run_id, owner.generation, owner.nonce
                        self.service_handles = {'service-control/active.claim': claim}
                        self.paths = {}

                class TimedClaim:
                    def __init__(self, stream):
                        self.stream = stream
                        self.seeks = self.filenos = 0

                    @property
                    def closed(self):
                        return self.stream.closed

                    def seek(self, offset):
                        self.seeks += 1
                        return self.stream.seek(offset)

                    def read(self, size):
                        raw = self.stream.read(size)
                        finish_phase('claim')
                        return raw

                    def fileno(self):
                        self.filenos += 1
                        return self.stream.fileno()

                real_read = task20_context.read_bytes

                def read_request(*args):
                    raw = real_read(*args)
                    finish_phase('request')
                    return raw

                def owner_identity():
                    finish_phase('owner')
                    return {'fixture': 'owner'}

                def coordinator_identity():
                    finish_phase('identity')
                    return {'fixture': 'identity'}

                def configuration(*_args):
                    finish_phase('configuration')
                    return SimpleNamespace(stop_bound_s=1)

                def pin(_path):
                    pinned = SimpleNamespace(close=Mock())
                    pins.append(pinned)
                    finish_phase('pin')
                    return pinned

                with (root / 'claim').open('w+b') as stream:
                    stream.write(contracts.encoded(owner.frame()))
                    stream.flush()
                    claim = TimedClaim(stream)
                    with patch.object(task20_context, 'CallerLink', FakeCaller), \
                            patch.object(job, 'LogicalWriter', FakeWriter), \
                            patch('tools.cfd.task20_context.time.monotonic', side_effect=lambda: clock['now']), \
                            patch.object(job, 'native_owner', side_effect=owner_identity), \
                            patch.object(task20_observer, 'current_identity', side_effect=coordinator_identity) as identity, \
                            patch.object(task20_context, 'read_bytes', side_effect=read_request) as read, \
                            patch.object(task20_context, 'load_configuration', side_effect=configuration) as load, \
                            patch.object(task20_context, 'PinnedDirectory', side_effect=pin):
                        with self.assertRaises(contracts.ContractError) as caught:
                            task20_context.RunContext(FakeWriter(claim), job_path, binding, FakeCaller())
                    self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                    if delayed == 'owner':
                        identity.assert_not_called()
                    elif delayed == 'identity':
                        read.assert_not_called()
                    elif delayed == 'request':
                        self.assertEqual(claim.seeks, 0)
                    elif delayed == 'claim':
                        self.assertEqual(claim.filenos, 0)
                    elif delayed == 'configuration':
                        self.assertEqual(pins, [])
                    else:
                        self.assertEqual(len(pins), 1)
                        pins[0].close.assert_called_once()

    def test_expired_claim_release_read_does_not_start_identity_check(self) -> None:
        from tools.cfd.task20_writer import exclusive_claim
        clock, late_stats = {'now': 9}, []
        real_fstat = os.fstat

        class DelayedRead:
            def __init__(self, stream):
                self.stream = stream

            def __getattr__(self, name):
                return getattr(self.stream, name)

            def read(self, *args):
                raw = self.stream.read(*args)
                clock['now'] = 10
                return raw

        def claim_open(path):
            return DelayedRead(exclusive_claim(path))

        def fstat(fd):
            if clock['now'] >= 10:
                late_stats.append(fd)
            return real_fstat(fd)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            owner = {'nonce': str(uuid.uuid4())}
            with patch('tools.cfd.job.time.monotonic', side_effect=lambda: clock['now']), \
                    patch('tools.cfd.task20_writer.exclusive_claim', side_effect=claim_open), \
                    patch('tools.cfd.job.os.fstat', side_effect=fstat):
                with self.assertRaises(contracts.ContractError) as caught:
                    with job.claim(root, owner, deadline=Deadline(10, 0)):
                        pass
            self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
            self.assertEqual(late_stats, [])
            self.assertEqual(contracts.strict_json((root / 'active.claim').read_bytes()), owner)

    def test_expired_live_checks_do_not_start_the_next_owned_operation(self) -> None:
        for delayed in ('endpoint', 'request', 'root', 'claim_stat', 'claim_seek'):
            with self.subTest(delayed=delayed), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                clock = {'now': 9}
                raw = b'original'
                real_fstat = os.fstat

                def finish_phase(phase):
                    if delayed == phase:
                        clock['now'] = 10

                class TimedClaim:
                    def __init__(self, stream):
                        self.stream = stream
                        self.seeks = self.reads = 0

                    @property
                    def closed(self):
                        return self.stream.closed

                    def fileno(self):
                        return self.stream.fileno()

                    def seek(self, offset):
                        self.seeks += 1
                        result = self.stream.seek(offset)
                        finish_phase('claim_seek')
                        return result

                    def read(self, size):
                        self.reads += 1
                        return self.stream.read(size)

                def fstat(fd):
                    result = real_fstat(fd)
                    finish_phase('claim_stat')
                    return result

                def read_request(*_args):
                    finish_phase('request')
                    return raw

                with (root / 'claim').open('w+b') as stream:
                    stream.write(raw)
                    stream.flush()
                    claim = TimedClaim(stream)
                    info = real_fstat(stream.fileno())
                    context = task20_context.RunContext.__new__(task20_context.RunContext)
                    context._closed = False
                    context.pid = os.getpid()
                    context.self_owner = {'fixture': True}
                    context.deadline = Deadline(10, 0)
                    context.read_deadline = TighteningDeadline(context.deadline)
                    context.state = task20_context.SealState.UNCHECKED
                    context._cancel = threading.Event()
                    context.cancel_deadline = None
                    context.cancel_endpoint = Mock()
                    context.cancel_endpoint.poll.side_effect = lambda: finish_phase('endpoint')
                    context.caller = Mock()
                    context.job_path = root / 'job.json'
                    context.original_raw = raw
                    pinned = Mock()
                    pinned.identity.side_effect = lambda: finish_phase('root')
                    context.roots = [pinned]
                    context.writer = SimpleNamespace(
                        service_handles={'service-control/active.claim': claim},
                        mutex=threading.Lock(), poisoned=False)
                    context.claim_id = (info.st_dev, info.st_ino)
                    context.claim_raw = raw
                    with patch.object(job, 'native_owner', return_value=context.self_owner), \
                            patch('tools.cfd.task20_context.time.monotonic', side_effect=lambda: clock['now']), \
                            patch.object(task20_context, 'read_bytes', side_effect=read_request), \
                            patch('tools.cfd.task20_context.os.fstat', side_effect=fstat):
                        with self.assertRaises(contracts.ContractError) as caught:
                            context.check()
                    self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                    if delayed == 'endpoint':
                        context.caller.check.assert_not_called()
                    elif delayed == 'request':
                        pinned.identity.assert_not_called()
                    elif delayed == 'claim_stat':
                        self.assertEqual(claim.seeks, 0)
                    elif delayed == 'claim_seek':
                        self.assertEqual(claim.reads, 0)

    def test_claim_release_crossing_deadline_preserves_or_reports_unknown(self) -> None:
        from tools.cfd.task20_writer import exclusive_claim
        real_unlink = Path.unlink
        for delayed in ('close', 'unlink'):
            with self.subTest(delayed=delayed), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                clock = {'now': 9}

                class DelayedClose:
                    def __init__(self, stream):
                        self.stream = stream

                    def __getattr__(self, name):
                        return getattr(self.stream, name)

                    def close(self):
                        self.stream.close()
                        if delayed == 'close':
                            clock['now'] = 10

                def claim_open(path):
                    return DelayedClose(exclusive_claim(path))

                def unlink(path, *args, **kwargs):
                    result = real_unlink(path, *args, **kwargs)
                    if path == root / 'active.claim' and delayed == 'unlink':
                        clock['now'] = 10
                    return result

                with patch('tools.cfd.job.time.monotonic', side_effect=lambda: clock['now']), \
                        patch('tools.cfd.task20_writer.exclusive_claim', side_effect=claim_open), \
                        patch.object(Path, 'unlink', unlink):
                    with self.assertRaises(contracts.ContractError) as caught:
                        with job.claim(root, {'nonce': 'fixture'}, deadline=Deadline(10, 0)):
                            pass
                if delayed == 'close':
                    self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                    self.assertTrue((root / 'active.claim').exists())
                else:
                    self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                    self.assertFalse((root / 'active.claim').exists())

    def test_claim_overrun_retains_owned_claim_without_starting_child(self) -> None:
        clock = {'now': 9}

        class FixtureWriter:
            def __init__(self, *_args, service_handles, **_kwargs):
                self.stream = service_handles['service-control/active.claim']

            def write(self, name, raw, **_kwargs):
                if name != 'service-control/active.claim':
                    raise AssertionError('unexpected write after claim admission')
                self.stream.write(raw)
                clock['now'] = 10

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(job, 'native_owner', return_value={'pid': 42}), \
                    patch.object(job, 'LogicalWriter', FixtureWriter), \
                    patch.object(task20_dispatch, 'RunContext', side_effect=AssertionError('unexpected context')):
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0, caller=caller)
            claim = Path(binding['windowsRoot']) / 'active.claim'
            retained = contracts.strict_json(claim.read_bytes())
            self.assertEqual(retained['runId'], value['runId'])
            self.assertEqual(retained['pid'], 42)
        self.assertEqual(code, 124)
        self.assertEqual(result['solverLaunches'], 0)

    def test_expired_continuation_does_not_write_next_preparation_record(self) -> None:
        clock = {'now': 9}
        writer = Mock()

        def write(_path, _raw, **_kwargs):
            clock['now'] = 10

        writer.write.side_effect = write

        @contextmanager
        def claim(*_args, **_kwargs):
            yield writer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            value['parentRunId'] = 'parent'
            continuation = ({}, {}, {'finalUsage': {}})
            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job, 'claim', side_effect=claim), \
                    patch('tools.cfd.task20_transactions.publish_prepared') as publish, \
                    patch.object(task20_dispatch, 'RunContext', side_effect=AssertionError('unexpected context')):
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0,
                                                     caller=caller, continuation=continuation)
        self.assertEqual(code, 124)
        self.assertEqual(result['solverLaunches'], 0)
        self.assertEqual(writer.write.call_count, 1)
        self.assertEqual(writer.write.call_args.args[0], 'prepared-request.json')
        publish.assert_not_called()

    def test_prepared_publication_does_not_rename_after_flush_overrun(self) -> None:
        clock = {'now': 9}

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            value['parentRunId'] = 'parent'
            partial = Path(binding['windowsRoot']) / (value['runId'] + '.partial')
            partial.mkdir()
            writer = Mock(root=partial, poisoned=False)

            @contextmanager
            def claim(*_args, **_kwargs):
                yield writer

            def delayed_flush(_path):
                clock['now'] = 10

            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job, 'claim', side_effect=claim), \
                    patch.object(job, 'rename_no_replace') as rename, \
                    patch('tools.cfd.task20_writer.flush_owned_directory', side_effect=delayed_flush), \
                    patch.object(task20_dispatch, 'RunContext', side_effect=AssertionError('unexpected context')):
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0,
                    caller=caller, continuation=({}, {}, {'finalUsage': {}}))
            self.assertTrue(partial.is_dir())
            rename.assert_not_called()
        self.assertEqual(code, 124)
        self.assertEqual(result['solverLaunches'], 0)

    def test_expired_continue_intent_does_not_start_tree_scan(self) -> None:
        clock = {'now': 9}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            value['parentRunId'] = 'parent'
            partial = Path(binding['windowsRoot']) / (value['runId'] + '.partial')
            partial.mkdir()
            writer = Mock(root=partial, poisoned=False)

            def write(path, _raw, **_kwargs):
                if path == 'continue-intent.json':
                    clock['now'] = 10

            writer.write.side_effect = write

            @contextmanager
            def claim(*_args, **_kwargs):
                yield writer

            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job, 'claim', side_effect=claim), \
                    patch.object(Path, 'rglob', return_value=[]) as scan, \
                    patch('tools.cfd.task20_writer.flush_owned_directory') as flush, \
                    patch.object(task20_dispatch, 'RunContext') as context:
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0,
                    caller=caller, continuation=({}, {}, {'finalUsage': {}}))
            scan.assert_not_called()
            flush.assert_not_called()
            context.assert_not_called()
        self.assertEqual(code, 124)
        self.assertEqual(result['solverLaunches'], 0)

    def test_published_child_flush_overrun_is_explicit_unknown(self) -> None:
        clock, calls = {'now': 9}, []

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            value['parentRunId'] = 'parent'
            partial = Path(binding['windowsRoot']) / (value['runId'] + '.partial')
            target = Path(binding['windowsRoot']) / value['runId']
            partial.mkdir()
            writer = Mock(root=partial, poisoned=False)

            @contextmanager
            def claim(*_args, **_kwargs):
                yield writer

            def flush(path):
                calls.append(path)
                if len(calls) == 2:
                    clock['now'] = 10

            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', side_effect=lambda: clock['now']), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job, 'claim', side_effect=claim), \
                    patch.object(job, 'rename_no_replace', side_effect=lambda source, dest: source.rename(dest)), \
                    patch('tools.cfd.task20_writer.flush_owned_directory', side_effect=flush), \
                    patch.object(task20_dispatch, 'RunContext', side_effect=AssertionError('unexpected context')):
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0,
                    caller=caller, continuation=({}, {}, {'finalUsage': {}}))
            self.assertFalse(partial.exists())
            self.assertTrue(target.is_dir())
        self.assertEqual(code, 8)
        self.assertEqual(result['solverLaunches'], 0)
        self.assertIn('published', result['reason'].lower())

    def test_published_child_flush_failure_is_explicit_unknown(self) -> None:
        calls = []

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            value['parentRunId'] = 'parent'
            partial = Path(binding['windowsRoot']) / (value['runId'] + '.partial')
            target = Path(binding['windowsRoot']) / value['runId']
            partial.mkdir()
            writer = Mock(root=partial, poisoned=False)

            @contextmanager
            def claim(*_args, **_kwargs):
                yield writer

            def flush(path):
                calls.append(path)
                if len(calls) == 2:
                    raise contracts.ContractError('StorageFailure', '', 'fixture flush failed')

            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', return_value=9), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job, 'claim', side_effect=claim), \
                    patch.object(job, 'rename_no_replace', side_effect=lambda source, dest: source.rename(dest)), \
                    patch('tools.cfd.task20_writer.flush_owned_directory', side_effect=flush), \
                    patch.object(task20_dispatch, 'RunContext', side_effect=AssertionError('unexpected context')):
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0,
                    caller=caller, continuation=({}, {}, {'finalUsage': {}}))
            self.assertFalse(partial.exists())
            self.assertTrue(target.is_dir())
        self.assertEqual(code, 8)
        self.assertIn('StorageFailure', result['reason'])
        self.assertEqual(result['solverLaunches'], 0)

    def test_timely_child_publication_reaches_original_start(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value, binding, caller = self.start_fixture(root)
            caller.control_frames = []
            value['parentRunId'] = 'parent'
            partial = Path(binding['windowsRoot']) / (value['runId'] + '.partial')
            target = Path(binding['windowsRoot']) / value['runId']
            partial.mkdir()
            writer = Mock(root=partial, poisoned=False)
            context = Mock(original_raw=b'{}')
            context.configuration.manager_log_bytes = 128

            @contextmanager
            def claim(*_args, **_kwargs):
                yield writer

            with patch.dict(os.environ, {'LOCALAPPDATA': str(root)}), \
                    patch.object(task20_dispatch, 'CallerLink', SimpleCaller), \
                    patch('tools.cfd.task20_dispatch.time.monotonic', return_value=9), \
                    patch.object(job, 'native_owner', return_value={}), \
                    patch.object(job, 'claim', side_effect=claim), \
                    patch.object(job, 'rename_no_replace', side_effect=lambda source, dest: source.rename(dest)), \
                    patch('tools.cfd.task20_writer.flush_owned_directory') as flush, \
                    patch('tools.cfd.task20_cancel.CancelEndpoint'), \
                    patch.object(task20_dispatch, 'RunContext', return_value=context), \
                    patch.object(task20_dispatch, 'run_started', return_value=(0, {'fixture': True})) as run:
                code, result = task20_dispatch.start(value, binding, root / 'job.json', 0,
                    caller=caller, continuation=({}, {}, {'finalUsage': {}}))
            self.assertFalse(partial.exists())
            self.assertTrue(target.is_dir())
            self.assertEqual(writer.root, target)
            self.assertEqual(flush.call_count, 2)
            context.logs.allocate.assert_called_once_with(128, deadline=context.read_deadline)
            context.logs.append.assert_called_once_with('manager', 'control/original-observer-bind.raw',
                                                        b'', deadline=context.read_deadline)
            for call in writer.write.call_args_list:
                expected_deadline = caller.deadline if call.args[0] in (
                    'prepared-request.json', 'control/parent-final-usage.json',
                    'control/parent-live-observation.json', 'continue-intent.json') else context.read_deadline
                self.assertIs(call.kwargs['deadline'], expected_deadline)
            run.assert_called_once_with(context)
            context.close.assert_called_once()
        self.assertEqual((code, result), (0, {'fixture': True}))

    def test_cli_preserves_runtime_contract_exit_codes(self) -> None:
        for error_code, expected in (('RuntimeBlocked', 3), ('OwnershipOrRecoveryUnknown', 8),
                                     ('BlockBudgetExceeded', 124), ('HashMismatch', 2)):
            with self.subTest(error_code=error_code):
                sent = []

                def write(_fd, raw):
                    sent.append(raw)
                    return len(raw)

                with patch.object(job.sys, 'argv', ['job', 'continue', '--job', 'fixture.json']), \
                        patch.object(job, 'execute', side_effect=contracts.ContractError(error_code, '', 'fixture')), \
                        patch.object(job.os, 'write', side_effect=write):
                    result = job.main()
                self.assertEqual(result, expected)
                self.assertEqual(contracts.strict_json(sent[0])['code'], error_code)


class SimpleCaller:
    def __init__(self, deadline: Deadline):
        self.deadline = deadline


@unittest.skipUnless(os.name == 'nt', 'Windows retained claim boundary')
class ContinueClaimDeadlineTests(unittest.TestCase):
    def claim_fixture(self, root: Path):
        parent = root / 'parent'
        parent.mkdir()
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        expected = {**owner.frame(), 'pid': 42}
        raw = contracts.encoded(expected)
        source = root / 'active.claim'
        source.write_bytes(raw)
        info = source.stat()
        history = {'fileIds': {'service-control/active.claim': [info.st_dev, info.st_ino]},
                   'paths': {'service-control/active.claim': {'bytes': len(raw), 'sha256': contracts.digest(raw)}}}
        return parent, expected, raw, source, history

    def test_timely_owned_claim_is_moved_with_its_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            parent, expected, raw, source, history = self.claim_fixture(root)
            with patch('tools.cfd.task20_writer.flush_owned_directory'):
                reconcile_claim(root, parent, expected, history, check=lambda: 1.0)
            target = parent / 'service-control' / 'active.claim'
            self.assertFalse(source.exists())
            self.assertEqual(target.read_bytes(), raw)
            info = target.stat()
            self.assertEqual([info.st_dev, info.st_ino], history['fileIds']['service-control/active.claim'])

    def test_expiry_before_claim_rename_preserves_original(self) -> None:
        calls = []

        def check():
            calls.append(True)
            if len(calls) == 2:
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline')
            return 1.0

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            parent, expected, raw, source, history = self.claim_fixture(root)
            with patch('tools.cfd.task20_writer.flush_owned_directory'):
                with self.assertRaises(contracts.ContractError) as caught:
                    reconcile_claim(root, parent, expected, history, check=check)
            self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
            self.assertEqual(source.read_bytes(), raw)
            self.assertFalse((parent / 'service-control' / 'active.claim').exists())

    def test_expiry_after_claim_rename_is_explicit_unknown(self) -> None:
        for stop_at in (3, 4):
            with self.subTest(stop_at=stop_at), tempfile.TemporaryDirectory() as temporary:
                calls = []

                def check():
                    calls.append(True)
                    if len(calls) == stop_at:
                        raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline')
                    return 1.0

                root = Path(temporary)
                parent, expected, raw, source, history = self.claim_fixture(root)
                with patch('tools.cfd.task20_writer.flush_owned_directory'):
                    with self.assertRaises(contracts.ContractError) as caught:
                        reconcile_claim(root, parent, expected, history, check=check)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertFalse(source.exists())
                self.assertEqual((parent / 'service-control' / 'active.claim').read_bytes(), raw)

    def test_post_rename_flush_failure_is_explicit_unknown(self) -> None:
        for fail_at in (3, 4):
            with self.subTest(fail_at=fail_at), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                parent, expected, raw, source, history = self.claim_fixture(root)
                calls = []

                def flush(path):
                    calls.append(path)
                    if len(calls) == fail_at:
                        raise contracts.ContractError('StorageFailure', '', 'fixture flush failed')

                with patch('tools.cfd.task20_writer.flush_owned_directory', side_effect=flush):
                    with self.assertRaises(contracts.ContractError) as caught:
                        reconcile_claim(root, parent, expected, history, check=lambda: 1.0)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertEqual(caught.exception.__cause__.code, 'StorageFailure')
                self.assertFalse(source.exists())
                self.assertEqual((parent / 'service-control' / 'active.claim').read_bytes(), raw)


if __name__ == '__main__':
    unittest.main()
