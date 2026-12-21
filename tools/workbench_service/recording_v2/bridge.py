"""Exact actor seam for the opt-in v2 worker. No network transport or solver code."""
from __future__ import annotations
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Protocol
import re
from .export import Expected, Intent, publish, stage
from .ledger import Capture, Ledger
from .wire import Json, ManifestScope, PAGE, Rejected, Scope, closed, decode, digest, integer, reassemble, text
from pathlib import Path
from contextlib import closing
import json
import sqlite3
from typing import TYPE_CHECKING
from ..contracts import ContractError, Record, encoded
from ..records import Records
from . import ExportStore
from .manifest import RecordedAdmission, recorded_admission

if TYPE_CHECKING:
    from ..application import Application, Worker


class WorkerPort(Protocol):
    session_id: str
    last_raw: bytes
    def call(self, operation: str, fields: dict[str, Json]) -> dict[str, Json]: ...
    def check(self) -> None: ...


class RecordingBridge:
    """Constructed by the application with a trusted ledger; never request bytes.

    Existing Registry.admit/check_binary and _launch's consumed-configuration
    equality check remain mandatory before this bridge can capture anything.
    """
    def __init__(self, ledger: Ledger):
        self.ledger = ledger

    def before_ack(self, worker: WorkerPort, pending: Capture) -> Capture:
        if pending.supplement or worker.session_id != pending.scope.session:
            raise Rejected('supplement-must-come-from-owned-native-pipe')
        if pending.native_batch != worker.last_raw:
            raise Rejected('native-B-must-be-original-pipe-frame')
        def pages() -> Iterator[bytes]:
            offset = 0
            for _ in range(256):
                worker.check()
                response = worker.call('recording', {'batchSequence': pending.scope.batch,
                    'payloadSha256': pending.scope.payload_hash, 'offset': offset, 'limit': PAGE})
                yield worker.last_raw
                if response['nextOffset'] is None:
                    return
                offset = integer(response['nextOffset'])
            raise Rejected('recording-page-count')
        raw = reassemble(pages(), pending.scope)
        capture = replace(pending, supplement=raw)
        self.ledger.capture(capture)
        worker.check()
        return capture

    def after_ack(self, capture: Capture, worker: WorkerPort) -> None:
        self.ledger.confirm(capture, worker.last_raw)
        worker.check()

    def export(self, worker: WorkerPort, request_raw: bytes, export_id: str | None = None, *,
               progress: Callable[[], None] | None = None) -> str:
        if len(request_raw) > 1048576:
            raise Rejected('http-body-limit')
        request = closed(decode(request_raw), 'apiVersion kind runId generation sideId expectedAcceptedStep expectedCommandSequence expectedJournalSha256 idempotencyKey')
        if request['apiVersion'] != 'workbench-export-v1' or request['kind'] != 'nativeExport':
            raise Rejected('export-version')
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', text(request['idempotencyKey'])):
            raise Rejected('export-idempotency-key')
        expected = Expected(integer(request['generation']), integer(request['expectedAcceptedStep']),
                            integer(request['expectedCommandSequence']), text(request['expectedJournalSha256']))
        selected = stage(self.ledger, Intent(text(request['runId']), text(request['sideId']), expected, export_id),
                         worker.check, progress=progress)
        scope = ManifestScope(worker.session_id, selected.generation, expected.accepted,
                              selected.side, selected.csv_sha256, selected.csv_bytes)
        def pages() -> Iterator[bytes]:
            offset = 0
            for _ in range(256):
                worker.check()
                response = worker.call('manifest', {'sideId': selected.side, 'csvFile': selected.side + '.csv',
                    'csvBytes': selected.csv_bytes, 'csvSha256': selected.csv_sha256, 'offset': offset, 'limit': PAGE})
                yield worker.last_raw
                if response['nextOffset'] is None:
                    return
                offset = integer(response['nextOffset'])
            raise Rejected('manifest-page-count')
        manifest = reassemble(pages(), scope)
        worker.check()
        return str(publish(self.ledger, selected, manifest))


class CheckedPort:
    """An owned pipe plus actor cancellation/queue/storage checks at every page."""
    def __init__(self, owner: PublicExports, worker: Worker, automatic: bool, job: Record):
        self.owner, self.worker, self.automatic = owner, worker, automatic
        self.job = job
    @property
    def session_id(self) -> str:
        return self.worker.session_id
    @property
    def last_raw(self) -> bytes:
        return self.worker.last_raw
    def call(self, operation: str, fields: dict[str, Json]) -> dict[str, Json]:  # noqa: DICT_OK — owned pipe
        return self.worker.call(operation, fields)
    def check(self) -> None:
        self.worker.check()
        self.owner.guard(self.automatic)

    def check_progress(self) -> None:
        self.worker.check_export_progress()
        self.owner.guard(self.automatic)
        if self.automatic:
            self.owner.app._answer_finalizing_status(self.job)


class PublicExports:
    """Serialized actor export operation; public values are CAS preconditions only."""
    def __init__(self, app: Application):
        self.app, self.storage = app, ExportStore(app)

    def guard(self, automatic: bool = False) -> None:
        if not automatic:
            with self.app.calls.mutex:
                if any(call.operation == 'command' for call in self.app.calls.queue):
                    raise ContractError('InvalidTransition', '', 'Queued command/reset excludes export')

    def ledger(self, run: str) -> Ledger:
        directory = self.app.directory / run / 'recording-v2'
        if not (directory / 'recording-v2.sqlite3').is_file():
            raise ContractError('UnsupportedCombination', '', 'Original v2 recording absent; old records cannot be backfilled')
        return Ledger(directory, budget_root=directory.parent, public_store=self.app.store.path)

    def admission(self, ledger: Ledger, scope: tuple[str, int]) -> RecordedAdmission:
        """Require original domain proof before any cached or new export action."""
        try:
            admission = recorded_admission(ledger, scope)
            admission.require()
            return admission
        except (Rejected, OSError) as error:
            raise ContractError('RecordingFailed', '/domain', str(error)) from error

    def observe(self, job: Record, ledger: Ledger) -> bytes:
        status = job['status']
        if status is None or job['state'] not in ('ready', 'paused', 'completed') or status['status'] != job['state']:
            raise ContractError('InvalidTransition', '', 'CSV requires a stable nonfailed current boundary')
        run, generation = job['runId'], status['generation']
        Records(self.app.store, run, generation).verify_native_export(ledger)
        with self.app.store.connect() as db, closing(sqlite3.connect(ledger.path)) as private:
            current = self.app.store.run(db, (run, generation))
            count = 0
            for row in db.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', (run, generation)):
                other = private.execute('SELECT B,P,ACK,confirmed FROM batches WHERE run=? AND generation=? AND first=?', (run, generation, row['first'])).fetchone()
                if other is None or tuple(other) != (row['raw'], row['payload'], row['ack'], 1) or row['confirmed'] != 1:
                    raise ContractError('RecordingFailed', '', 'Public/private original bytes or ACK confirmations differ')
                count += 1
            if count == 0 or count != private.execute('SELECT count(*) FROM batches WHERE run=? AND generation=?', (run, generation)).fetchone()[0]:
                raise ContractError('RecordingFailed', '', 'Public/private batch partition differs')
            value = {'generation': generation, 'acceptedStep': status['acceptedStep'], 'committedStep': current['committed'],
                'confirmedStep': current['confirmed'], 'lastCommandSequence': status['lastCommandSequence'],
                'journalSha256': current['journal'], 'status': job['state'], 'error': job['error'],
                'pending': 'unconfirmed' if current['pending'] is not None else None, 'resetPending': False}
        ledger.observe_from_actor(run, generation, value)
        return encoded(value)

    def request(self, run: str, raw: bytes, automatic: bool = False) -> Record:
        if len(raw) > 1048576:
            raise ContractError('ResourceExceeded', '', 'Export body exceeds existing 1 MiB bound')
        value = closed(decode(raw), 'apiVersion kind runId generation sideId expectedAcceptedStep expectedCommandSequence expectedJournalSha256 idempotencyKey')
        if value['apiVersion'] != 'workbench-export-v1' or value['kind'] != 'nativeExport' or value['runId'] != run:
            raise ContractError('VersionUnsupported', '', 'Explicit scoped native export required')
        for key in ('generation', 'expectedAcceptedStep', 'expectedCommandSequence'):
            integer(value[key])
        if value['sideId'] not in ('A', 'B') or not re.fullmatch('[0-9a-f]{64}', text(value['expectedJournalSha256'])) or not re.fullmatch('[A-Za-z0-9_.-]{1,128}', text(value['idempotencyKey'])):
            raise ContractError('InvalidType', '', 'Typed export side/hash/idempotency key required')
        job, ledger = self.app._job(run), self.ledger(run)
        admission = self.admission(ledger, (run, value['generation']))
        cached = self.storage.cached(value)
        if cached is not None:
            return cached
        self.guard(automatic)
        boundary = self.observe(job, ledger)
        state = json.loads(boundary)
        if value['sideId'] not in [side['id'] for side in job['status']['sides']]:
            raise ContractError('UnsupportedCombination', '/sideId', 'Side is not present in this original recording')
        if admission.model == 'dynamic' and state['status'] != 'completed':
            raise ContractError('InvalidTransition', '', 'Dynamic CSV requires Completed; accepted recording remains intact')
        if (value['generation'], value['expectedAcceptedStep'], value['expectedCommandSequence'], value['expectedJournalSha256']) != (state['generation'], state['acceptedStep'], state['lastCommandSequence'], state['journalSha256']):
            raise ContractError('StaleGeneration', '', 'Export CAS does not match current actor/public journal')
        existing = self.storage.existing(value, boundary)
        if existing is not None:
            return self.storage.link(value, existing)
        if self.app.active != run or self.app.worker is None:
            raise ContractError('UnsupportedCombination', '', 'No retained native finalizer/export; never rerun an old record')
        export_id = self.storage.reserve(value, boundary)
        port = CheckedPort(self, self.app.worker, automatic, job)
        try:
            RecordingBridge(ledger).export(port, raw, export_id, progress=port.check_progress)
        except Rejected as error:
            raise ContractError('RecordingFailed', '/nativeExport', error.field) from error
        port.check()
        if self.observe(self.app._job(run), ledger) != boundary:
            raise ContractError('InvalidTransition', '', 'Actor boundary drifted during export')
        self.app.store.checkpoint('export_after_files')
        return self.storage.publish(export_id)

    def context(self, run: str) -> Record:
        self.guard()
        job = self.app._job(run)
        ledger = self.ledger(run)
        status = job['status']
        if status is None:
            raise ContractError('InvalidTransition', '', 'CSV requires a stable nonfailed current boundary')
        try:
            admission = self.admission(ledger, (run, status['generation']))
        except ContractError as error:
            # Denied contexts expose CAS fields only; they cannot authorize export.
            with self.app.store.connect() as db:
                current = self.app.store.run(db, (run, status['generation']))
            state = {'generation': status['generation'], 'acceptedStep': status['acceptedStep'],
                'lastCommandSequence': status['lastCommandSequence'], 'journalSha256': current['journal']}
            eligible, reason = False, str(error)
        else:
            state = json.loads(self.observe(job, ledger))
            eligible = admission.model != 'dynamic' or state['status'] == 'completed'
            reason = None if eligible else 'Dynamic CSV requires successfully Completed and full recording'
        identity = json.loads(self.app._input(run))['identity']
        return {'apiVersion': 'workbench-export-v1', 'kind': 'nativeExportContext', 'runId': run,
            'generation': state['generation'], 'expectedAcceptedStep': state['acceptedStep'],
            'expectedCommandSequence': state['lastCommandSequence'], 'expectedJournalSha256': state['journalSha256'],
            'identity': identity, 'sideIds': [s['id'] for s in job['status']['sides']], 'eligible': eligible,
            'reason': reason, 'scientificStatus': 'unvalidated'}

    def finalize_before_close(self, job: Record) -> None:
        ledger = self.ledger(job['runId'])
        state = json.loads(self.observe(job, ledger))
        self.app._answer_finalizing_status(job)
        for side in job['status']['sides']:
            value = {'apiVersion': 'workbench-export-v1', 'kind': 'nativeExport', 'runId': job['runId'],
                'generation': state['generation'], 'sideId': side['id'], 'expectedAcceptedStep': state['acceptedStep'],
                'expectedCommandSequence': state['lastCommandSequence'], 'expectedJournalSha256': state['journalSha256'],
                'idempotencyKey': 'native-final-' + str(state['generation']) + '-' + side['id']}
            self.request(job['runId'], encoded(value), True)
            self.app._answer_finalizing_status(job)

    def recover(self, selected_run: str | None = None) -> Record:
        """Reconcile only durable original ACK evidence; never resend an uncertain ACK."""
        reconciled, unresolved = 0, []
        with self.app.store.connect() as db:
            runs = db.execute('SELECT run,generation FROM runs' + (' WHERE run=?' if selected_run is not None else ''),
                              (selected_run,) if selected_run is not None else ()).fetchall()
        for run, generation in runs:
            directory = self.app.directory / run / 'recording-v2'
            if not (directory / 'recording-v2.sqlite3').exists():
                continue
            try:
                ledger = Ledger(directory)
                with closing(sqlite3.connect(ledger.path)) as db:
                    db.row_factory = sqlite3.Row
                    rows = db.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', (run, generation)).fetchall()
                for row in rows:
                    scope = json.loads(row['scope'])
                    capture = Capture(run, Scope(scope['session'], scope['generation'], scope['batch'], scope['accepted'], scope['payload_hash']), row['B'], row['P'], row['S'], row['ACK'], row['NB'])
                    ack_path = ledger.origin(run, generation, str(scope['batch']) + '.NACK')
                    if not row['confirmed'] and ack_path.is_file():
                        ledger.confirm(capture, ack_path.read_bytes())
                for _ in ledger.originals(run, generation):
                    pass
                with self.app.store.connect() as public:
                    for row in rows:
                        p = public.execute('SELECT raw,payload,ack FROM batches WHERE run=? AND generation=? AND first=?', (run, generation, row['first'])).fetchone()
                        if p is None or tuple(p) != (row['B'], row['P'], row['ACK']):
                            raise Rejected('recovery-public-original-byte-mismatch')
                for row in rows:
                    Records(self.app.store, run, generation).confirm_ack(row['ACK'])
                    reconciled += 1
            except (OSError, sqlite3.Error, ValueError, ContractError) as error:
                unresolved.append({'runId': run, 'generation': generation, 'reason': str(error)[:256]})
        self.storage.recover(selected_run)
        return {'apiVersion': 'workbench-export-v1', 'kind': 'exportReconciliation', 'reconciledBatches': reconciled,
                'unresolved': unresolved, 'nativeLaunched': False, 'scientificStatus': 'unvalidated'}
