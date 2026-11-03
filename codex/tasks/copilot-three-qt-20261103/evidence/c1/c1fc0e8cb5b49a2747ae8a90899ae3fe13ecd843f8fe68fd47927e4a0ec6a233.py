"""One local job owner; native acceptance, disk commit and ACK are distinct.

The trusted registry contains complete frozen run templates and native prepare
messages. HTTP callers select these identities; they cannot supply launch paths.
"""
# noqa: SIZE_OK — the six-file lease keeps lifecycle and its adapter together.
from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass
from enum import StrEnum
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import threading
import time
from typing import Final, Literal, assert_never
from uuid import uuid4

import win32api
import win32con
import win32event
import win32file
import win32job

from tools.mcp_lab.errors import LabError
from tools.mcp_lab.native_process import stored_bytes
from tools.mcp_lab.native_rpc import NativeRpc
from tools.mcp_lab.guard_wire import strict as native_json
from tools.mcp_lab.windows_security import ServiceMutex, protect_directory
from .contracts import ContractError, Document, Kind, Record, SCHEMA, encoded, digest, parse, strict_json
from .records import Records, expected_last
from .store import Store

API: Final = 'workbench-api-v1'
PROTOCOL: Final = 'workbench-worker-v1'
TERMINAL: Final = {'completed', 'cancelled', 'failed', 'unknown'}
FROZEN: Final = ('identity', 'timing', 'domain', 'seed', 'sources', 'units', 'coordinates', 'resources', 'profile')
DDL: Final = '''
CREATE TABLE IF NOT EXISTS application_jobs(
 id TEXT PRIMARY KEY, raw BLOB NOT NULL, state TEXT NOT NULL, observation BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS application_requests(
 scope TEXT NOT NULL, key TEXT NOT NULL, hash TEXT NOT NULL, response BLOB NOT NULL,
 PRIMARY KEY(scope,key));
'''

type Operation = Literal['prepare', 'submit', 'status', 'command', 'artifact', 'replay', 'shutdown',
    'configure', 'configuration', 'capabilities', 'template']


class Command(StrEnum):
    START = 'start'
    PAUSE = 'pause'
    RESUME = 'resume'
    STEP = 'singleStep'
    ADVANCE = 'advance'
    RESET = 'reset'
    CANCEL = 'cancel'


def error_document(error: ContractError) -> Record:
    """Return the closed v1 typed error, including transport rejections."""
    return parse(encoded({'apiVersion': API, 'kind': 'error', 'error': {
        'code': error.code, 'pointer': error.pointer, 'reason': error.reason[:2048],
        'retryable': False, 'evidenceRefs': []}})).data()


@dataclass(frozen=True, slots=True)
class Approved:
    run: Document
    prepare: bytes
    configuration_path: Path | None = None
    configuration_hash: str | None = None
    readback: bytes | None = None

    def check_configuration(self) -> None:
        """Recheck immutable dynamic bytes before admission and every launch."""
        if self.configuration_path is not None:
            if self.configuration_path.is_symlink() or digest(self.configuration_path.read_bytes()) != self.configuration_hash:
                raise ContractError('HashMismatch', '/identity/configSha256', 'Frozen dynamic configuration changed')


class Registry:
    """Trusted launcher-only binary/configuration registry, never an HTTP input."""

    def __init__(self, path: Path):
        value = strict_json(path.read_bytes())
        self.binary = Path(value['binary']).resolve(strict=True)
        self.binary_hash = value['binarySha256']
        self.runtime_dlls = value.get('runtimeDlls', [])
        self.entries: dict[str, Approved] = {}
        for entry in value['entries']:
            run = parse(encoded(entry['run']))
            prepare = encoded(entry['prepare'])
            identity = run.data()['identity']
            if (run.kind != Kind.RUN or digest(prepare) != identity['configSha256']
                    or identity['binarySha256'] != self.binary_hash
                    or entry['prepare'].get('model') != identity['model']
                    or entry['prepare'].get('units') != 'SI'):
                raise ContractError('HashMismatch', '/identity', 'Registry preparation/identity binding differs')
            # This adapter exposes only the worker's path-free parameter bridge.
            # Dynamic/mapped configurations require a separate approved bridge.
            if identity['model'] == 'dynamic' or run.data()['domain']['mappedAero']:
                raise ContractError('UnsupportedCombination', '/identity', 'No registered dynamic/map bridge in this launcher')
            data = run.data()
            params = entry['prepare']['parameters']
            domain = data['domain']
            required = {'durationS': data['timing']['durationS']['value'],
                'stepS': data['timing']['stepS']['value'], 'powertrain': domain['powertrain'],
                'roadGrade': domain['roadGrade']['value']}
            if identity['model'] == 'extended':
                required.update(steerAngleRad=domain['steerAngleRad']['value'], crossWindMps=domain['crossWindMps']['value'])
            if any(params.get(key) != val for key, val in required.items()):
                raise ContractError('HashMismatch', '/domain', 'Frozen public/native parameters differ')
            if domain['paired'] != ('paired' in entry['prepare']):
                raise ContractError('HashMismatch', '/domain/paired', 'Frozen pair differs')
            if identity['configId'] in self.entries:
                raise ContractError('IdempotencyConflict', '/identity/configId', 'Repeated registry identity')
            self.entries[identity['configId']] = Approved(run, prepare)
        if not self.entries:
            raise ContractError('MissingValue', '/entries', 'At least one approved configuration required')
        self.check_binary()

    def check_binary(self) -> None:
        if self.binary.is_symlink() or digest(self.binary.read_bytes()) != self.binary_hash:
            raise ContractError('HashMismatch', '/identity/binarySha256', 'Approved native binary changed')
        for entry in self.runtime_dlls:
            if digest(Path(entry['path']).read_bytes()) != entry['sha256']:
                raise ContractError('HashMismatch', '', 'Approved native runtime DLL changed')

    def admit(self, raw: bytes) -> Document:
        document = parse(raw)
        if document.kind != Kind.RUN:
            raise ContractError('InvalidType', '/kind', 'Run request required')
        data = document.data()
        entry = self.entries.get(data['identity']['configId'])
        if entry is None:
            raise ContractError('UnknownModel', '/identity/configId', 'Configuration is not registered')
        frozen = entry.run.data()
        for key in FROZEN:
            if data[key] != frozen[key]:
                raise ContractError('HashMismatch', '/' + key, 'Request differs from approved frozen configuration')
        entry.check_configuration()
        if data['caseCount'] != 1 or data['resources']['cancelGraceS'] != 5:
            raise ContractError('UnsupportedCombination', '/resources', 'One case and five-second cleanup grace required')
        return document

    def capabilities(self) -> Record:
        operations = ['capabilities', 'schema', 'run', 'command', 'status', 'artifact', 'validate', 'replay', 'assessment']
        entries = []
        for approved in self.entries.values():
            data = approved.run.data()
            for operation in operations:
                supported = operation not in ('validate', 'assessment')
                entries.append({'operation': operation, 'model': data['identity']['model'],
                    'domain': data['domain'], 'supported': supported,
                    'reason': None if supported else 'UnsupportedCombination'})
        return parse(encoded({'apiVersion': API, 'kind': 'capabilities', 'operations': operations,
            'profiles': list(SCHEMA['x-resourceProfiles']), 'nativeModels': [x.run.data()['identity'] for x in self.entries.values()],
            'thirdModel': 'disabled', 'scientificStatus': 'unvalidated', 'entries': entries})).data()

    def public_run(self, config_id: str) -> Record:
        """Read the registered frozen public template; never expose native launch input."""
        approved = self.entries.get(config_id)
        if approved is None:
            raise ContractError('MissingValue', '/configId', 'Unknown registered configuration')
        return approved.run.data()


@dataclass(slots=True)  # Exception traceback/context must remain mutable.
class NativeRejection(ContractError):
    """Keep bounded native fields separate from the safe public failure message."""
    native_code: str = ''
    native_reason: str = ''


class Worker(NativeRpc):
    """Lab Job ownership/cleanup with workload-bounded native journal streaming.

    MCP's lifetime 4MiB/256KiB exchange limits do not describe a finite simulation.
    Keep its 1MiB frame/stderr bounds, stream originals to disk, and charge the
    frozen package budget instead. No transcript or writer list grows per step.
    """

    def __init__(self, registry: Registry, directory: Path, resources: Record, approved: Approved | None = None):
        self.session_id = uuid4().hex
        self.resources = resources
        self.limit_applied = False
        self.sequence = self.generation = self.step = 0
        self.accepted_sequence: int | None = None
        self.closed = False
        self.peak_pending = 0
        self.run_deadline = time.monotonic() + resources['solverWallS']
        runtime_path = ';'.join(dict.fromkeys(str(Path(entry['path']).parent) for entry in registry.runtime_dlls))
        environment = dict(os.environ, PYTHONNOUSERSITE='1')
        environment['PATH'] = runtime_path + ';' + environment.get('PATH', '')
        argv = [str(registry.binary), '--session-id', self.session_id]
        if approved is not None and approved.configuration_path is not None:
            approved.check_configuration()
            argv.extend(['--config', json.loads(approved.prepare)['configId'],
                str(approved.configuration_path), approved.configuration_hash])
        super().__init__(argv, directory,
            environment, self.limits, wall_s=120)

    def limits(self) -> None:
        if not self.limit_applied and self.job is not None:
            limits = win32job.QueryInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation)
            limits['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            limits['BasicLimitInformation']['ActiveProcessLimit'] = 2
            limits['JobMemoryLimit'] = self.resources['jobMemoryBytes']
            win32job.SetInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation, limits)
            self.receipt['effectiveLimits'] = {'jobMemoryBytes': limits['JobMemoryLimit'], 'activeProcessLimit': 2}
            self.limit_applied = True
        if stored_bytes(self.directory.parent) > self.resources['packageBytes']:
            raise LabError('resource_exhausted', 'Owned job storage budget exceeded')
        if time.monotonic() >= self.run_deadline:
            raise LabError('deadline_exceeded', 'Native job wall budget exceeded')

    def drain(self, handle):
        data = super().drain(handle)
        if data:
            if stored_bytes(self.directory.parent) + len(data) > self.resources['packageBytes']:
                raise LabError('resource_exhausted', 'Owned job storage budget exceeded by native journal')
            name = 'stdout.ndjson' if handle == self.stdout else 'stderr.bin'
            with (self.directory / name).open('ab') as stream:
                stream.write(data)
        return data

    def send(self, message: Record) -> None:
        """Write one bounded native command; retain only the live writer handle."""
        self.check()
        raw = encoded(message)
        if len(raw) > 65536 or self.sent_bytes + self.read_bytes + len(raw) > self.resources['packageBytes']:
            raise LabError('resource_exhausted', 'Native command or frozen transport byte budget exceeded')
        self.sent_bytes += len(raw)
        failures: list[str] = []
        def write() -> None:
            try:
                if win32file.WriteFile(self.stdin, raw)[1] != len(raw):
                    failures.append('short-write')
            except win32api.error:
                failures.append('pipe-write-failed')
        writer = threading.Thread(target=write, name='workbench-native-write')
        self.writers = [writer]
        writer.start()
        writer.join(min(2, max(0, self.deadline - time.monotonic())))
        if writer.is_alive() or failures:
            raise LabError('recording_failed', 'Native bounded pipe write failed')
        self.records = [{'direction': 'sent', 'seq': self.sequence, 'op': message['op']}]

    def message(self) -> Record:
        """Read a bounded frame while charging cumulative bytes to frozen storage."""
        while True:
            self.check()
            self.errors.extend(self.drain(self.stderr))
            if len(self.errors) > 1048576:
                raise LabError('resource_exhausted', 'Native stderr exceeds 1 MiB')
            if b'\n' in self.pending:
                line, _, remainder = self.pending.partition(b'\n')
                self.pending = bytearray(remainder)
                response = native_json(bytes(line))
                self.records.append({'direction': 'received', 'seq': response.get('seq'),
                    'kind': response.get('kind'), 'bytes': len(line)})
                return response
            chunk = self.drain(self.stdout)
            self.read_bytes += len(chunk)
            self.pending.extend(chunk)
            self.peak_pending = max(self.peak_pending, len(self.pending))
            if (len(self.pending) > 1048576 or
                    self.read_bytes + self.sent_bytes + len(self.errors) > self.resources['packageBytes']):
                raise LabError('resource_exhausted', 'Native frame or frozen transport byte budget exceeded')
            if not chunk:
                if win32event.WaitForSingleObject(self.process, 0) == win32con.WAIT_OBJECT_0:
                    raise LabError('host_incompatible', 'Native worker exited before response')
                time.sleep(.01)

    def receive(self) -> Record:
        self.deadline = min(self.run_deadline, time.monotonic() + 2)
        response = self.message()
        self.deadline = self.run_deadline
        if response.get('protocol') != PROTOCOL or response.get('sessionId') != self.session_id:
            raise ContractError('HashMismatch', '', 'Native session/protocol differs')
        is_error = response.get('kind') == 'error'
        sequence = response.get('seq')
        # Native errors retain the last successfully dispatched sequence.
        expected_sequence = self.accepted_sequence if is_error else self.sequence
        if type(sequence) is not int or sequence != expected_sequence:
            raise ContractError('StaleSequence', '', 'Native response sequence differs')
        if is_error:
            code, reason = response.get('code'), response.get('reason')
            if (not isinstance(code, str) or not re.fullmatch(r'[A-Z][A-Za-z]{0,63}', code)
                    or not isinstance(reason, str) or not 1 <= len(reason) <= 1024
                    or not reason.isprintable()):
                raise ContractError('ExecutionFailed', '', 'Malformed native error diagnostic')
            raise NativeRejection('ExecutionFailed', '', 'Native worker rejected the request; diagnostic withheld',
                native_code=code, native_reason=reason)
        self.generation, self.step = response['generation'], response['acceptedStep']
        self.accepted_sequence = sequence
        return response

    def __exit__(self, kind, error, traceback) -> None:
        if not self.closed:
            self.closed = True
            self.receipt['transport'] = {'readBytes': self.read_bytes, 'sentBytes': self.sent_bytes,
                'peakPendingBytes': self.peak_pending, 'stderrBytes': len(self.errors),
                'frameLimitBytes': 1048576, 'byteBudget': self.resources['packageBytes'],
                'originals': ['stdin.ndjson', 'stdout.ndjson', 'stderr.bin'],
                'rpcJson': 'bounded last-exchange summary; original bytes are streamed journals'}
            super().__exit__(kind, error, traceback)

    def call(self, operation: str, fields: Record | None = None) -> Record:
        self.sequence += 1
        message = {'protocol': PROTOCOL, 'sessionId': self.session_id, 'seq': self.sequence,
            'op': operation, 'expectedGeneration': self.generation, 'expectedAcceptedStep': self.step, **(fields or {})}
        raw = encoded(message)
        if len(raw) > 65536:
            raise ContractError('ResourceExceeded', '', 'Native input exceeds 64 KiB')
        self.deadline = min(self.run_deadline, time.monotonic() + 2)
        with (self.directory / 'stdin.ndjson').open('ab') as stream:
            stream.write(raw)
        self.send(message)
        return self.receive()


@dataclass(frozen=True, slots=True)
class Call:
    operation: Operation
    run_id: str
    raw: bytes
    future: Future[Record]


class Application:
    """One actor serializes all mutation; SQLite is the durable job truth."""

    def __init__(self, directory: Path, registry: Registry):
        self.directory, self.registry = directory.resolve(), registry
        protect_directory(self.directory)
        self.mutex = ServiceMutex(self.directory)
        self.mutex.__enter__()
        try:
            self.store = Store(self.directory)
            with self.store.connect() as db:
                db.executescript(DDL)
                # An old process has no authority to resume after service death.
                rows = db.execute("SELECT id,observation FROM application_jobs WHERE state NOT IN ('completed','cancelled','failed','unknown')").fetchall()
                for row in rows:
                    observation = json.loads(row['observation'])
                    observation.update(state='unknown', error='Service restarted; explicit new submission required')
                    if observation.get('status'):
                        observation['status'].update(status='unknown', recordingStatus='unknown')
                    db.execute('UPDATE application_jobs SET state=?,observation=? WHERE id=?',
                        ('unknown', encoded(observation), row['id']))
            from .configurations import Configurations
            self.configurations = Configurations(self)
        except (ContractError, LabError, OSError):
            self.mutex.__exit__(None, None, None)
            raise
        self.calls: Queue[Call] = Queue(maxsize=128)
        self.active: str | None = None
        self.worker: Worker | None = None
        self.automatic = False
        self.stopping = False
        self.thread = threading.Thread(target=self._loop, name='workbench-job-owner')
        self.thread.start()

    def invoke(self, operation: Operation, run_id: str = '', raw: bytes = b'') -> Record:
        future: Future[Record] = Future()
        self.calls.put(Call(operation, run_id, raw, future), timeout=1)
        return future.result(timeout=15)

    def _job(self, run_id: str) -> Record:
        with self.store.connect() as db:
            row = db.execute('SELECT observation FROM application_jobs WHERE id=?', (run_id,)).fetchone()
        if row is None:
            raise ContractError('MissingValue', '/runId', 'Unknown run')
        return json.loads(row[0])

    def _save(self, job: Record) -> None:
        with self.store.connect(transaction=True) as db:
            db.execute('UPDATE application_jobs SET state=?,observation=? WHERE id=?',
                (job['state'], encoded(job), job['runId']))

    def _cached(self, scope: str, document: Record, raw: bytes) -> Record | None:
        with self.store.connect() as db:
            row = db.execute('SELECT hash,response FROM application_requests WHERE scope=? AND key=?',
                (scope, document['idempotencyKey'])).fetchone()
        if row is None:
            return None
        if row['hash'] != digest(encoded(document)):
            raise ContractError('IdempotencyConflict', '/idempotencyKey', 'Same key with different canonical input')
        return json.loads(row['response'])

    def _remember(self, scope: str, document: Record, result: Record) -> None:
        with self.store.connect(transaction=True) as db:
            db.execute('INSERT INTO application_requests VALUES(?,?,?,?)',
                (scope, document['idempotencyKey'], digest(encoded(document)), encoded(result)))

    def _submit(self, raw: bytes, source: str = '') -> Record:
        document = self.registry.admit(raw)
        data = document.data()
        scope = 'replay:' + source if source else 'submit'
        cached = self._cached(scope, data, raw)
        if cached is not None:
            return cached
        with self.store.connect() as db:
            count = db.execute("SELECT count(*) FROM application_jobs WHERE state='queued'").fetchone()[0]
        if count >= data['resources']['queueLimit']:
            raise ContractError('ResourceExceeded', '/resources/queueLimit', 'Single native slot queue is full')
        run_id = 'run_' + uuid4().hex
        job: Record = {'runId': run_id, 'state': 'queued', 'status': None, 'process': None,
            'cleanup': None, 'error': None, 'artifacts': [], 'replayOf': source or None, 'replay': None}
        with self.store.connect(transaction=True) as db:
            db.execute('INSERT INTO application_jobs VALUES(?,?,?,?)', (run_id, raw, 'queued', encoded(job)))
            db.execute('INSERT INTO application_requests VALUES(?,?,?,?)',
                (scope, data['idempotencyKey'], document.sha256, encoded(job)))
        return job

    def _input(self, run_id: str) -> bytes:
        with self.store.connect() as db:
            return db.execute('SELECT raw FROM application_jobs WHERE id=?', (run_id,)).fetchone()[0]

    def _status(self, job: Record, response: Record, sample: Record | None = None) -> Record:
        request = parse(self._input(job['runId'])).data()
        with self.store.connect() as db:
            row = self.store.run(db, (job['runId'], response['generation']))
        previous = job.get('status')
        # Native nullable points and scalar frames cannot be blessed into the
        # narrower public quantity schema. All originals remain artifact-readable.
        sides = previous['sides'] if sample is None else [
            {'id': side['id'], 'quantities': []} for side in sample['sides']]
        value = {'apiVersion': API, 'kind': 'status', 'runId': job['runId'],
            'generation': response['generation'], 'acceptedStep': response['acceptedStep'],
            'committedStep': row['committed'], 'lastCommandSequence': previous['lastCommandSequence'] if previous else 0,
            'status': response['status'], 'recordingStatus': 'recording', 'engineeringValidation': 'pending',
            'scientificStatus': 'unvalidated', 'scientificEvidence': None, 'seal': None,
            'identity': request['identity'], 'sides': sides, 'units': 'SI',
            'coordinates': request['coordinates'], 'durable': row['committed'] == response['acceptedStep']}
        return parse(encoded(value)).data()

    def _batch(self, job: Record, response: Record, reason: str, *, publish: bool = True) -> None:
        worker = self.worker
        payload = response['samplesJson'].encode('utf-8')
        if digest(payload) != response['payloadSha256']:
            raise ContractError('HashMismatch', '/payload', 'Native payload bytes differ from native hash')
        batch_id = 'batch_' + str(response['batchSequence'])
        batch = {'apiVersion': API, 'kind': 'batch', 'runId': job['runId'], 'generation': worker.generation,
            'batchId': batch_id, 'firstAcceptedStep': response['firstAcceptedStep'],
            'acceptedStep': response['lastAcceptedStep'], 'sampleCount': response['sampleCount'],
            'elapsedMs': response['elapsedMs'], 'flushReason': reason,
            'payload': {'artifactId': batch_id, 'sha256': digest(payload)}, 'durable': False}
        records = Records(self.store, job['runId'], worker.generation)
        ack = records.persist(encoded(batch), payload)
        native_ack = worker.call('ack', {'batchSequence': response['batchSequence'],
            'payloadSha256': digest(payload), 'durable': True})
        if (native_ack['kind'] != 'ack' or native_ack.get('acknowledgedBatch') != response['batchSequence']
                or native_ack['generation'] != batch['generation']
                or native_ack['pendingSamples'] != 0 or native_ack['acceptedStep'] != batch['acceptedStep']):
            raise ContractError('RecordingFailed', '', 'Positive native ACK does not match disk transaction')
        records.confirm_ack(ack.canonical)
        job['artifacts'].append(batch['payload'])
        with (worker.directory / 'store-ack.ndjson').open('ab') as stream:
            stream.write(encoded({'publicAck': ack.data(), 'nativeAck': native_ack,
                'nativePayloadSha256': digest(payload), 'batchSha256': digest(parse(encoded(batch)).canonical)}))
        job['status'] = self._status(job, response, json.loads(payload)[-1])
        job['state'] = response['status']
        if publish:
            self._save(job)

    def _launch(self, job: Record) -> None:
        self.registry.check_binary()
        raw = self._input(job['runId'])
        data = parse(raw).data()
        self.active = job['runId']
        self.store.create(self.active, 1, raw)
        approved = self.registry.entries[data['identity']['configId']]
        approved.check_configuration()
        self.worker = Worker(self.registry, self.directory / self.active / 'native', data['resources'], approved)
        worker = self.worker
        worker.__enter__()
        job['process'] = worker.receipt
        self._save(job)
        hello = worker.receive()
        if hello['kind'] != 'hello' or hello['maxPendingSamples'] != 128:
            raise ContractError('HashMismatch', '', 'Native worker handshake differs')
        response = worker.call('prepare', json.loads(self.registry.entries[data['identity']['configId']].prepare))
        if approved.readback is not None and encoded(response.get('configuration')) != approved.readback:
            raise ContractError('HashMismatch', '/identity/configSha256', 'Native consumed configuration differs from frozen admission')
        if 'configuration' in response:
            job['configuration'] = response['configuration']
        self._batch(job, response, 'singleStep')
        self.automatic = bool(job['replayOf'])

    def _close_worker(self, job: Record, failure: LabError | ContractError | None = None) -> None:
        worker = self.worker
        try:
            if worker is not None:
                worker.__exit__(type(failure) if failure else None, failure, None)
        finally:
            if worker is not None:
                job['cleanup'] = worker.receipt
                if not worker.receipt.get('cleanupConfirmed'):
                    job['state'] = 'unknown'
                    if job['status']:
                        job['status'].update(status='unknown', recordingStatus='unknown')
            self.worker = None
            self.active = None
            self.automatic = False
            self._save(job)

    def _finish(self, job: Record, state: str) -> None:
        response = self.worker.call('close')
        job['status'] = self._status(job, response)
        job['state'] = state
        job['status']['status'] = state
        self._close_worker(job)
        if job['state'] == 'unknown':
            return
        records = Records(self.store, job['runId'], job['status']['generation'])
        path = (records.seal(encoded(job['status'])) if state == 'completed' else
                records.export_partial(encoded(job['status']), state))
        ref = {'artifactId': 'package', 'sha256': digest(path.read_bytes())}
        job['artifacts'].append(ref)
        job['packageName'] = path.relative_to(self.directory).as_posix()
        job['status']['recordingStatus'] = 'sealed' if state == 'completed' else 'partial'
        job['status']['seal'] = ref if state == 'completed' else None
        self._save(job)

    def _advance(self, job: Record, maximum: int = 8, reason: str = 'capacity') -> None:
        source = self._job(job['replayOf']) if job['replayOf'] else None
        if source is not None:
            remaining = source['status']['acceptedStep'] - self.worker.step
            if remaining <= 0:
                self._finish_replay(job, source)
                return
            maximum = min(maximum, remaining)
        self._batch(job, self.worker.call('advance', {'maxSamples': maximum}), reason)
        if source is not None and self.worker.step == source['status']['acceptedStep']:
            self._finish_replay(job, source)
        elif job['state'] == 'completed':
            self._finish(job, 'completed')

    def _finish_replay(self, job: Record, source: Record) -> None:
        with self.store.connect() as db:
            def samples(run: Record) -> list[Record]:
                rows = db.execute('SELECT payload FROM batches WHERE run=? AND generation=? ORDER BY first',
                    (run['runId'], run['status']['generation'])).fetchall()
                return [sample for row in rows for sample in json.loads(row[0])]
            original, replayed = samples(source), samples(job)
        # Exact deterministic native serialization is a stronger software oracle
        # here than rounding endpoints to manufacture a numerical pass.
        def physical(samples: list[Record]) -> list[Record]:
            return [{key: value for key, value in sample.items() if key not in ('status', 'generation')} for sample in samples]
        same = physical(original) == physical(replayed)
        job['replay'] = {'result': 'pass' if same else 'fail', 'sampleCount': len(replayed),
            'maxNormalizedDifference': 0 if same else None, 'scientificStatus': 'unvalidated',
            'comparison': 'exact native sample fields excluding lifecycle status and generation metadata'}
        self._finish(job, 'completed' if source['state'] == 'completed' else 'cancelled')

    def _reset(self, job: Record, value: Record) -> Record:
        """Publish replacement only after its initial batch is committed and ACKed.

        The old public observation/artifact list survives all prepublication
        failures. A pending new-generation row remains available for explicit
        reconciliation; it never authorizes restart or automatic continuation.
        """
        status = job['status']
        generation = status['generation'] + 1
        if generation > 2147483647:
            raise ContractError('ResourceExceeded', '/expectedGeneration', 'Recording generation exhausted')
        with self.store.connect() as db:
            parent = self.store.run(db, (job['runId'], status['generation']))
            if parent['pending'] is not None or parent['committed'] != parent['confirmed'] or parent['confirmed'] != status['acceptedStep']:
                raise ContractError('RecordingFailed', '', 'Reset requires a fully confirmed parent prefix')
        self.store.create(job['runId'], generation, self._input(job['runId']))
        response = self.worker.call('reset')
        if response['generation'] != generation or response['acceptedStep'] != 0 or response['kind'] != 'batch':
            raise ContractError('RecordingFailed', '', 'Native reset did not return the next generation initial batch')
        replacement = json.loads(encoded(job))
        replacement['status']['lastCommandSequence'] = value['commandSequence']
        self._batch(replacement, response, 'singleStep', publish=False)
        with self.store.connect() as db:
            current = self.store.run(db, (job['runId'], generation))
        replacement['reset'] = parse(encoded({'apiVersion': API, 'kind': 'resetAck', 'runId': job['runId'],
            'idempotencyKey': value['idempotencyKey'], 'commandSequence': value['commandSequence'],
            'parentGeneration': status['generation'], 'parentAcceptedStep': status['acceptedStep'],
            'parentJournalSha256': parent['journal'], 'generation': generation,
            'acceptedStep': 0, 'committedStep': 0, 'journalSha256': current['journal'],
            'durable': True, 'nativeAcknowledged': True})).data()
        # Public status and retry result form one durable publication. A lost
        # HTTP reply can be retried without executing another native reset.
        with self.store.connect(transaction=True) as db:
            db.execute('UPDATE application_jobs SET state=?,observation=? WHERE id=?',
                (replacement['state'], encoded(replacement), replacement['runId']))
            db.execute('INSERT INTO application_requests VALUES(?,?,?,?)',
                ('command:' + job['runId'], value['idempotencyKey'], digest(encoded(value)), encoded(replacement)))
        self.automatic = False
        return replacement

    def _command(self, raw: bytes, run_id: str) -> Record:
        document = parse(raw)
        value = document.data()
        if document.kind != Kind.COMMAND or value['runId'] != run_id:
            raise ContractError('InvalidType', '/runId', 'Command scope differs')
        cached = self._cached('command:' + run_id, value, raw)
        if cached is not None:
            return cached
        job = self._job(run_id)
        status = job['status']
        if job['state'] == 'queued' and value['command'] == 'cancel':
            job['state'] = 'cancelled'
            self._save(job)
        else:
            if run_id != self.active or status is None:
                raise ContractError('InvalidTransition', '/runId', 'Run does not own the single native slot')
            command = Command(value['command'])
            if value['expectedGeneration'] != status['generation']:
                raise ContractError('StaleGeneration', '/expectedGeneration', 'Generation changed')
            # Pause/cancel are actor-serialized lifecycle intents only while the
            # automatic clock owns step drift. Manual/step/reset/advance remain
            # exact, and future snapshots are never accepted.
            drifting = self.automatic and job['state'] == 'running' and command in (Command.PAUSE, Command.CANCEL)
            expected_step = value['expectedAcceptedStep']
            if expected_step != status['acceptedStep'] and not (drifting and expected_step < status['acceptedStep']):
                raise ContractError('StaleStep', '/expectedAcceptedStep', 'Accepted boundary changed')
            if value['commandSequence'] <= status['lastCommandSequence']:
                raise ContractError('StaleSequence', '/commandSequence', 'Sequence must increase')
            allowed = {Command.START: {'ready'}, Command.RESUME: {'paused'},
                Command.PAUSE: {'running'}, Command.STEP: {'ready', 'paused'},
                Command.ADVANCE: {'ready', 'paused', 'running'}, Command.RESET: {'ready', 'paused'},
                Command.CANCEL: {'ready', 'paused', 'running'}}
            if job['state'] not in allowed[command]:
                raise ContractError('InvalidTransition', '/command', 'Command is unavailable at this lifecycle boundary')
            status['lastCommandSequence'] = value['commandSequence']
            match command:
                case Command.PAUSE:
                    response = self.worker.call('pause')
                    job['status'] = self._status(job, response)
                    job['state'] = response['status']
                    self.automatic = False
                    self._save(job)
                case Command.STEP:
                    self._batch(job, self.worker.call('step'), 'singleStep')
                    if job['state'] == 'completed':
                        self._finish(job, 'completed')
                case Command.ADVANCE | Command.START | Command.RESUME:
                    self._advance(job)
                    self.automatic = value['command'] != 'advance' and self.active is not None
                case Command.CANCEL:
                    self._finish(job, 'cancelled')
                case Command.RESET:
                    return self._reset(job, value)
                case unreachable:
                    assert_never(unreachable)
        self._remember('command:' + run_id, value, job)
        return job

    def _artifact(self, run_id: str, raw: bytes) -> Record:
        value = strict_json(raw)
        if set(value) != {'artifactId', 'offset', 'limit'}:
            raise ContractError('InvalidType', '', 'Artifact ID and bounded page required')
        artifact_id, offset, limit = value['artifactId'], value['offset'], value['limit']
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', artifact_id):
            raise ContractError('UnsafePath', '/artifactId', 'Only opaque artifact IDs accepted')
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 65536:
            raise ContractError('ResourceExceeded', '/limit', 'Artifact chunk must be 1..65536 bytes')
        job = self._job(run_id)
        if artifact_id == 'package':
            reference = next((ref for ref in job['artifacts'] if ref['artifactId'] == 'package'), None)
            if reference is None:
                raise ContractError('MissingValue', '/artifactId', 'No published package')
            path = self.directory / job['packageName']
            if path.is_symlink() or not path.resolve().is_relative_to(self.directory):
                raise ContractError('UnsafePath', '/artifactId', 'Artifact escaped owned store')
            payload = path.read_bytes()
            if digest(payload) != reference['sha256']:
                raise ContractError('HashMismatch', '/artifactId', 'Published package changed')
        else:
            with self.store.connect() as db:
                row = db.execute('SELECT payload FROM batches WHERE run=? AND id=?', (run_id, artifact_id)).fetchone()
            if row is None:
                raise ContractError('MissingValue', '/artifactId', 'Unknown artifact ID')
            payload = row[0]
        if offset > len(payload):
            raise ContractError('ResourceExceeded', '/offset', 'Offset exceeds artifact')
        import base64
        end = min(len(payload), offset + limit)
        return {'artifactId': artifact_id, 'sha256': digest(payload), 'offset': offset,
            'nextOffset': end if end < len(payload) else None, 'totalBytes': len(payload),
            'data': base64.b64encode(payload[offset:end]).decode('ascii')}

    def _dispatch(self, call: Call) -> Record:
        match call.operation:
            case 'configure':
                if self.active is not None:
                    raise ContractError('InvalidTransition', '', 'Preparation requires the single native slot; active frozen run unchanged')
                return self.configurations.prepare(call.raw)
            case 'configuration':
                return self.configurations.read(call.run_id)
            case 'capabilities':
                return self.registry.capabilities()
            case 'template':
                return self.registry.public_run(call.run_id)
            case 'prepare':
                document = self.registry.admit(call.raw)
                return {'prepared': True, 'requestSha256': document.sha256, 'nativeLaunched': False,
                    'identity': document.data()['identity']}
            case 'submit':
                return self._submit(call.raw)
            case 'status':
                return self._job(call.run_id)
            case 'command':
                return self._command(call.raw, call.run_id)
            case 'artifact':
                return self._artifact(call.run_id, call.raw)
            case 'replay':
                value = strict_json(call.raw)
                if set(value) != {'idempotencyKey'} or not isinstance(value['idempotencyKey'], str):
                    raise ContractError('InvalidType', '', 'Replay requires only an idempotencyKey')
                source = self._job(call.run_id)
                if source['state'] not in TERMINAL or source['status'] is None:
                    raise ContractError('InvalidTransition', '/runId', 'Replay requires a terminal recorded prefix')
                data = parse(self._input(call.run_id)).data()
                data['idempotencyKey'] = value['idempotencyKey']
                return self._submit(encoded(data), call.run_id)
            case 'shutdown':
                self.stopping = True
                return {'stopping': True}
            case unreachable:
                assert_never(unreachable)

    def _failure(self, error: ContractError | LabError | OSError) -> None:
        if self.active is None:
            return
        job = self._job(self.active)
        job.update(state='unknown', error=str(error))
        if job['status']:
            job['status'].update(status='unknown', recordingStatus='partial')
        self._close_worker(job, error if isinstance(error, (ContractError, LabError)) else LabError('recording_failed', str(error)))

    def _loop(self) -> None:
        while not self.stopping:
            try:
                call = self.calls.get(timeout=.01)
            except Empty:
                call = None
            if call is not None:
                try:
                    result = self._dispatch(call)
                except (ContractError, LabError, OSError) as error:
                    if isinstance(error, (LabError, OSError)) or (isinstance(error, ContractError) and error.code in {'ExecutionFailed', 'RecordingFailed'}):
                        self._failure(error)
                    call.future.set_exception(error)
                else:
                    call.future.set_result(result)
            try:
                if self.active is not None:
                    self.worker.check()
                    if self.automatic:
                        self._advance(self._job(self.active))
                elif not self.stopping:
                    with self.store.connect() as db:
                        row = db.execute("SELECT id FROM application_jobs WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
                    if row is not None:
                        self._launch(self._job(row[0]))
            except (ContractError, LabError, OSError) as error:
                self._failure(error)
        if self.active is not None:
            self._failure(LabError('cancelled', 'Service shutdown'))
        with self.store.connect() as db:
            queued = db.execute("SELECT id FROM application_jobs WHERE state='queued'").fetchall()
        for row in queued:
            job = self._job(row[0])
            job.update(state='cancelled', error='Service shutdown before native launch')
            self._save(job)

    def close(self) -> None:
        self.invoke('shutdown')
        self.thread.join(7)
        if self.thread.is_alive():
            raise ContractError('ExecutionFailed', '', 'Application owner did not join')
        self.mutex.__exit__(None, None, None)
        (self.directory / 'service-cleanup.json').write_bytes(encoded({
            'ownerJoined': True, 'activeRun': self.active, 'modelCalls': 0, 'scientificStatus': 'unvalidated'}))
