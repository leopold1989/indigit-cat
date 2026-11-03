"""Task13 real application fixture and independent read-only journal/OS audit.

The registration is assumed software input, never calibrated vehicle evidence.
Run through the fixed Python with PYTHONNOUSERSITE=1 and WORKBENCH_RUNTIME_SITE.
"""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
from __future__ import annotations

from contextlib import closing, ExitStack, contextmanager
from dataclasses import replace
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import sqlite3
import sys
import threading
from collections.abc import Iterator
from typing import Final, TYPE_CHECKING
from unittest.mock import patch

from tools.workbench_service.__main__ import configure_runtime

configure_runtime(Path(os.environ['WORKBENCH_RUNTIME_SITE']))

import win32api
import win32con
import win32event

from tests.workbench_service.test_http_api import make_registry
from tools.mcp_lab.json_types import JsonObject
from tools.mcp_lab.process_identity import process_identity
from tools.workbench_service.contracts import digest, encoded, parse
from tools.workbench_service.store import Store

KEYS: Final = ('pid', 'creationFileTime', 'executableHash')

if TYPE_CHECKING:
    from concurrent.futures import Future
    from types import TracebackType
    from tools.workbench_service.application import Application, Call, Operation, Worker
    from tools.workbench_service.contracts import Document
    from tools.workbench_service.http_api import Handler
    from tools.workbench_service.records import Records
    from tools.three_qa_native_ui import Task15Timing, TimingContext


@contextmanager
def task15_service_timing(output: Path) -> Iterator[Task15Timing]:
    """Wrap the real service methods; restore them and flush only after it exits."""
    from tools.workbench_service import application as app, http_api
    from tools.workbench_service.records import Records
    from tools.three_qa_native_ui import Task15Timing, TimingContext
    trace, local = Task15Timing(), threading.local()
    pending: dict[int, tuple[float, TimingContext]] = {}
    pending_lock = threading.Lock()
    original_call, original_dispatch = app.Call, app.Application._dispatch
    original_invoke, original_http = app.Application.invoke, http_api.Handler._handle
    original_enter, original_native, original_message = app.Worker.__enter__, app.Worker.call, app.Worker.message
    original_exit = app.Worker.__exit__
    original_persist, original_confirm = Records.persist, Records.confirm_ack

    def context() -> TimingContext:
        return replace(getattr(local, 'context', None) or TimingContext())

    def worker_context(worker: Worker, operation: str = '') -> TimingContext:
        value = context()
        value.runId = worker.directory.parent.name
        if not value.requestId:
            value.requestId, value.owner = 'native-' + str(worker.sequence), 'native-background'
        value.generation, value.nativeSequence = worker.generation, worker.sequence
        value.deadlineS, value.operation = worker.run_deadline, operation
        value.frozenWallS = worker.resources['solverWallS']
        return value

    def http(handler: Handler) -> None:
        previous = getattr(local, 'context', None)
        local.context = TimingContext(requestId=(handler.headers.get('X-Task15-Request-Id') or trace.request_id())[:80],
            owner=(handler.headers.get('X-Task15-Owner') or '')[:80], operation=handler.command,
            correlationId=(handler.headers.get('X-Task15-Correlation-Id') or handler.command + ' ' + handler.path)[:512])
        try:
            with trace.span('http.arrival-to-response', local.context):
                return original_http(handler)
        finally:
            local.context = previous

    def invoke(owner: Application, operation: Operation, run_id: str = '', raw: bytes = b'') -> JsonObject:
        previous, value = getattr(local, 'context', None), context()
        value.requestId = value.requestId or trace.request_id()
        value.runId, value.operation = run_id, operation
        if operation == 'command':
            try:
                document = json.loads(raw)
            except (ValueError, UnicodeError):
                document = None  # The actual service still parses/rejects the original raw bytes.
            if isinstance(document, dict):
                key = document.get('idempotencyKey')
                if isinstance(key, str):
                    value.correlationId = key[:512]
                for field, target in [('expectedGeneration', 'generation'), ('commandSequence', 'commandSequence')]:
                    if type(document.get(field)) is int:
                        setattr(value, target, document[field])
        local.context = value
        try:
            with trace.span('actor.invoke', value):
                return original_invoke(owner, operation, run_id, raw)
        finally:
            local.context = previous

    def call(operation: Operation, run_id: str, raw: bytes, future: Future[JsonObject]) -> Call:
        value = original_call(operation, run_id, raw, future)
        with pending_lock:
            if len(pending) < 129:  # Real actor queue128 plus its one blocked producer.
                pending[id(future)] = (trace.clock(), context())
            else:
                trace.record('actor.correlation-overflow', trace.clock(), context(), 'error')
        return value

    def dispatch(owner: Application, value: Call) -> JsonObject:
        with pending_lock:
            queued, metadata = pending.pop(id(value.future), (trace.clock(), TimingContext(operation=value.operation, runId=value.run_id)))
        trace.record('actor.queue', queued, metadata)
        previous = getattr(local, 'context', None)
        local.context = metadata
        try:
            with trace.span('actor.dispatch', metadata):
                return original_dispatch(owner, value)
        finally:
            local.context = previous

    def enter(worker: Worker) -> Worker:
        with trace.span('worker.launch', worker_context(worker, 'launch')):
            return original_enter(worker)

    def native(worker: Worker, operation: str, fields: JsonObject | None = None) -> JsonObject:
        metadata = worker_context(worker, operation)
        with trace.span('native.call', metadata):
            try:
                return original_native(worker, operation, fields)
            finally:
                metadata.generation, metadata.nativeSequence = worker.generation, worker.sequence

    def message(worker: Worker) -> JsonObject:
        metadata = worker_context(worker)
        with trace.span('native.message', metadata):
            response = original_message(worker)
            metadata.kind = str(response.get('kind', ''))[:80]
            metadata.generation = response.get('generation', worker.generation)
            metadata.nativeSequence = response.get('seq', worker.sequence)
            payload = response.get('samplesJson')
            metadata.bytes = len(payload.encode('utf-8')) if isinstance(payload, str) else 0
            return response

    def persist(records: Records, batch_raw: bytes, payload: bytes) -> Document:
        metadata = context()
        metadata.runId, metadata.generation = records.scope
        metadata.bytes = len(payload)
        with trace.span('store.P-B-persist', metadata):
            return original_persist(records, batch_raw, payload)

    def confirm(records: Records, ack_raw: bytes) -> None:
        metadata = context()
        metadata.runId, metadata.generation = records.scope
        with trace.span('store.ACK-confirm', metadata):
            return original_confirm(records, ack_raw)

    def exit_worker(worker: Worker, kind: type[BaseException] | None,
                    error: BaseException | None, traceback: TracebackType | None) -> None:
        with trace.span('worker.cleanup', worker_context(worker, 'close')):
            return original_exit(worker, kind, error, traceback)

    body_completed = False
    try:
        with ExitStack() as patches:
            for owner, name, wrapper in [(http_api.Handler, '_handle', http), (app.Application, 'invoke', invoke),
                    (app, 'Call', call), (app.Application, '_dispatch', dispatch), (app.Worker, '__enter__', enter),
                    (app.Worker, 'call', native), (app.Worker, 'message', message), (app.Worker, '__exit__', exit_worker),
                    (Records, 'persist', persist), (Records, 'confirm_ack', confirm)]:
                patches.enter_context(patch.object(owner, name, wrapper))
            yield trace
        body_completed = True
    finally:
        primary = None if body_completed else sys.exception()
        try:
            trace.flush(output)
        except OSError as flush_error:
            if primary is None:
                raise
            # Keep the primary traceback; the diagnostic write remains visibly incomplete.
            primary.add_note('Task15 timing trace incomplete; flush failed: ' +
                (type(flush_error).__name__ + ': ' + str(flush_error))[:512])


def observe(pid: int) -> JsonObject:
    """Bind a live OS handle to its creation time and actual executable bytes."""
    with closing(win32api.OpenProcess(0x100000 | 0x1000, False, pid)) as handle:
        observed = process_identity(pid, int(handle), allow_unknown_image=True)
        return dict(observed, creationFileTime=str(observed['creationFileTime']),
                    imageProcessExitConfirmed=win32event.WaitForSingleObject(handle, 0) == win32event.WAIT_OBJECT_0)


def inventory(root: int, expected_birth: str | None = None) -> list[JsonObject]:
    """Bind snapshot ancestry to retained parent generations, auditing foreign edges."""
    from tools.three_qa import QaError
    class Entry(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD),
                    ('heap', ctypes.c_size_t), ('module', wintypes.DWORD), ('threads', wintypes.DWORD),
                    ('parent', wintypes.DWORD), ('priority', wintypes.LONG), ('flags', wintypes.DWORD),
                    ('exe', wintypes.WCHAR * 260)]
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    api.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    api.Process32FirstW.argtypes = api.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    with ExitStack() as handles:
        root_handle = handles.enter_context(closing(win32api.OpenProcess(0x100000 | 0x1000, False, root)))
        anchor = process_identity(root, int(root_handle), allow_unknown_image=True)
        if expected_birth is not None and str(anchor['creationFileTime']) != expected_birth:
            raise QaError('inventory root process generation changed; foreign PID not admitted')
        snapshot = api.CreateToolhelp32Snapshot(2, 0)
        if snapshot == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        parents: dict[int, int] = {}
        try:
            entry = Entry()
            entry.size = ctypes.sizeof(entry)
            available = api.Process32FirstW(snapshot, ctypes.byref(entry))
            while available:
                parents[entry.pid] = entry.parent
                available = api.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            api.CloseHandle(snapshot)
        observed = {root: dict(anchor, creationFileTime=str(anchor['creationFileTime']),
                               parentPid=parents.get(root), ownership='root')}
        parent_handles = {root: root_handle}
        pending = dict(parents)
        pending.pop(root, None)
        while children := {pid: parent for pid, parent in pending.items() if parent in observed}:
            for pid, parent in children.items():
                del pending[pid]
                try:
                    handle = handles.enter_context(closing(win32api.OpenProcess(0x100000 | 0x1000, False, pid)))
                    actual = process_identity(pid, int(handle), allow_unknown_image=True)
                except (win32api.error, OSError) as error:
                    observed[pid] = {'pid': pid, 'parentPid': parent, 'creationFileTime': None,
                        'executableHash': None, 'ownership': 'unknown',
                        'state': 'absent_before_handle_open' if getattr(error, 'winerror', None) == 87 else 'observation_unknown',
                        'reason': str(error)}
                    continue
                owner = observed[parent]
                ownership = owner['ownership']
                if ownership in ('root', 'verified_descendant'):
                    ownership = 'external_preexisting'
                    if int(actual['creationFileTime']) >= int(owner['creationFileTime']):
                        ownership = ('verified_descendant' if win32event.WaitForSingleObject(parent_handles[parent], 0)
                                     == win32event.WAIT_TIMEOUT else 'unknown')
                parent_handles[pid] = handle
                observed[pid] = dict(actual, creationFileTime=str(actual['creationFileTime']),
                    parentPid=parent, parentCreationFileTime=owner['creationFileTime'], ownership=ownership)
        return list(observed.values())


def kill(binding: JsonObject) -> JsonObject:
    """Terminate the exact already registered native worker handle, rejecting PID reuse."""
    expected = Path(os.environ['VEHICLE_WORKER_BINARY']).resolve()
    with closing(win32api.OpenProcess(0x100000 | 0x1000 | 1, False, binding['pid'])) as handle:
        actual = process_identity(binding['pid'], int(handle))
        actual['creationFileTime'] = str(actual['creationFileTime'])
        assert all(actual[key] == binding[key] for key in KEYS)
        assert Path(actual['executable']).resolve() == expected
        win32api.TerminateProcess(handle, 73)
        assert win32event.WaitForSingleObject(handle, 5000) == win32con.WAIT_OBJECT_0
        return dict(actual, ownedHandleExited=True, injectedExitCode=73)


def audit(directory: Path, exported: Path) -> JsonObject:
    """Compare exported client samples with original native P, public B/ACK and SQLite."""
    view = json.loads(exported.read_bytes())
    job, observed = view['job'], view['samples']
    run_id, generation = job['runId'], job['status']['generation']
    checks: list[JsonObject] = []

    def check(actual, expected, name: str) -> None:
        checks.append({'name': name, 'passed': actual == expected,
                       'observed': actual, 'expected': expected})
        assert actual == expected, name

    with closing(sqlite3.connect((directory / 'workbench-records-v1.sqlite3').as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        check(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok', 'SQLite integrity')
        run = db.execute('SELECT * FROM runs WHERE run=? AND generation=?', (run_id, generation)).fetchone()
        rows = db.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', (run_id, generation)).fetchall()
    check(json.loads(run['raw'])['identity'], job['status']['identity'], 'frozen request identity')
    check(run['committed'], job['status']['committedStep'], 'SQLite committed prefix')
    check(run['confirmed'], run['committed'], 'public ACK confirmed prefix')
    check(run['pending'], None, 'no unresolved pending batch')
    wire = [json.loads(line) for line in (directory / run_id / 'native/stdout.ndjson').read_bytes().splitlines()]
    batches = [row for row in wire if row['kind'] == 'batch']
    acks = [row for row in wire if row['kind'] == 'ack']
    check(len(rows), len(batches), 'native batch count equals SQLite')
    check(len(acks), len(rows), 'native positive ACK count')
    samples, journal = [], parse(run['raw']).sha256
    for row, native, native_ack in zip(rows, batches, acks, strict=True):
        raw_p = native['samplesJson'].encode('utf-8')
        public, ack = parse(row['raw']), json.loads(row['ack'])
        check(digest(row['payload']), digest(raw_p), 'original P bytes hash')
        check(row['payload'] == raw_p, True, 'P bytes untouched')
        check(native['payloadSha256'], digest(raw_p), 'native P declared hash')
        check(public.data()['durable'], False, 'public batch before ACK is nondurable')
        check(ack['durable'], True, 'public durable ACK separate from P')
        check(ack['batchSha256'], digest(row['canonical']), 'public ACK binds B')
        check(ack['batchSha256'] != digest(raw_p), True, 'B identity is distinct from P')
        journal = Store.chain(journal, public, raw_p)
        check(ack['journalSha256'], journal, 'exact journal hash chain')
        check(native_ack['acknowledgedBatch'], native['batchSequence'], 'native ACK binds batch')
        check(row['confirmed'], 1, 'native ACK confirmation persisted')
        samples.extend(json.loads(raw_p))
    check(journal, run['journal'], 'final SQLite journal identity')
    check(samples, observed, 'client samples equal actual committed native P')
    check([s['acceptedStep'] for s in samples], list(range(run['committed'] + 1)), 'gapless rendered prefix')
    check(all(s['durable'] is False for s in samples), True, 'raw native durable false retained')
    check(all(s['scientificStatus'] == 'unvalidated' for s in samples), True, 'no science promotion')
    return {'runId': run_id, 'generation': generation, 'committedStep': run['committed'],
            'journalSha256': journal, 'assertions': checks, 'scope': 'process crash/software only; no power-loss/science claim'}


def main() -> None:
    match sys.argv[1:]:  # noqa: MATCH_OK -- CLI shapes fail explicitly.
        case ['--serve-timed', output, *arguments]:
            from tools.workbench_service.__main__ import main as serve
            original = sys.argv
            try:
                sys.argv = [original[0], *arguments]
                with task15_service_timing(Path(output)):
                    serve()
            finally:
                sys.argv = original
        case ['--fixture', target]:
            directory = Path(target).resolve()
            registry, run = make_registry(directory)
            print(json.dumps({'registry': str(registry), 'configId': run['identity']['configId']}))
        case ['--inventory', pid]:
            print(json.dumps(inventory(int(pid))))
        case ['--inventory', pid, birth]:
            print(json.dumps(inventory(int(pid), birth)))
        case ['--kill', binding]:
            print(json.dumps(kill(json.loads(Path(binding).read_bytes()))))
        case ['--audit', store, exported, output]:
            result = audit(Path(store).resolve(), Path(exported))
            Path(output).write_bytes(encoded(result))
            print(json.dumps({'runId': result['runId'], 'assertions': len(result['assertions']), 'artifact': output}))
        case _:
            raise SystemExit('Expected --fixture, --inventory, --kill or --audit')


if __name__ == '__main__':
    main()
