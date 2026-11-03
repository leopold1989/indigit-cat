"""Accepted-prefix persistence and atomic immutable workbench packages."""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING
from pathlib import Path
import json
import os
from uuid import uuid4
import zipfile
from typing import Final, TYPE_CHECKING

if TYPE_CHECKING:
    from .recording_v2.ledger import Ledger

from .contracts import ContractError, Document, Json, Kind, Record, SCHEMA, _shape, digest, encoded, parse, strict_json
from .store import Store

PACKAGE: Final = 'workbench-package-1'

# workbench-worker-v1 serializes WorkbenchSnapshot.coordinates verbatim from
# include/vehicle/workbench_session.hpp. Recognize only these exact wire/public
# pairs; this admission mapping never replaces the stored native payload.
COORDINATE_CONVENTIONS: Final = (
    ('RH_X_FORWARD_Y_LEFT_Z_UP', 'RH_X_FORWARD_Y_LEFT_Z_UP'),
    ('right-handed world Z up; body X forward, Y left; grade uses road tangent/normal; '
     'flat extended uses body longitudinal velocity and yaw-only world path; '
     'scalar projections are not 3D wrenches', 'RH_X_FORWARD_Y_LEFT_Z_UP'),
)


def message(raw: bytes, kind: Kind) -> Document:
    document = parse(raw)
    if document.kind != kind:
        raise ContractError('InvalidType', '/kind', 'Unexpected recording message')
    return document


def native_object(pairs: list[tuple[str, Json]]) -> Record:
    value: Record = {}
    for key, child in pairs:
        if key in value:
            raise ContractError('DuplicateKey', '/payload/' + key, 'Repeated native sample field')
        value[key] = child
    return value


def samples(payload: bytes, batch: Record, request: Record) -> None:
    """Inspect native samplesJson array bytes; NEVER canonicalize stored originals."""
    if len(payload) > 4194304 or payload.startswith(b'\xef\xbb\xbf'):
        raise ContractError('RecordingFailed', '/payload', 'Native worker 4 MiB output bound or BOM exceeded')
    try:
        values = json.loads(payload.decode('utf-8'), object_pairs_hook=native_object)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ContractError('RecordingFailed', '/payload', 'Invalid native samplesJson array') from exc
    if not isinstance(values, list) or len(values) != batch['sampleCount']:
        raise ContractError('RecordingFailed', '/sampleCount', 'Payload count differs from accepted batch')
    for step, item in enumerate(values, batch['firstAcceptedStep']):
        # The shared reader checks finite numbers/depth for each bounded sample.
        # Its canonical scratch bytes never replace the authoritative payload.
        try:
            value = strict_json(encoded(item))
        except (ValueError, RecursionError) as exc:
            raise ContractError('RecordingFailed', '/payload', 'Native sample cannot contain nonfinite numbers') from exc
        for index, side in enumerate(value.get('sides', [])):
            if isinstance(side, dict) and 'spatial' in side:
                _shape(side['spatial'], SCHEMA['$defs']['NativeSpatial'], f'/payload/sides/{index}/spatial')
            if isinstance(side, dict) and 'display' in side:
                _shape(side['display'], SCHEMA['$defs']['NativeDisplayReadings'], f'/payload/sides/{index}/display')
        identity = request['identity']
        if (type(value.get('acceptedStep')) is not int or value['acceptedStep'] != step
                or type(value.get('generation')) is not int or value['generation'] != batch['generation']
                or any(value.get(key) != identity[key] for key in ('model', 'modelVersion', 'integrator'))
                or value.get('units') != request['units']
                or (value.get('coordinates'), request['coordinates']) not in COORDINATE_CONVENTIONS
                or value.get('scientificStatus') not in ('unvalidated', 'blocked') or value.get('durable') is not False):
            raise ContractError('RecordingFailed', '/payload', 'Sample order/scope/identity or native durability differs')


def expected_last(request: Record) -> int:
    timing = request['timing']
    return int((Decimal(str(timing['durationS']['value'])) / Decimal(str(timing['stepS']['value']))).to_integral_value(rounding=ROUND_CEILING))


class Records:
    def __init__(self, store: Store, run_id: str, generation: int):
        self.store = store
        self.scope = (run_id, generation)

    def verify_native_export(self, ledger: Ledger) -> None:
        """Check both original stores without normalizing their bytes."""
        ledger.verify_public(self.store, self.scope)

    def persist(self, batch_raw: bytes, payload: bytes) -> Document:
        """Commit bytes first, then return the cached ACK; never advance physics."""
        batch_doc = message(batch_raw, Kind.BATCH)
        batch = batch_doc.data()
        if (batch['runId'], batch['generation']) != self.scope or digest(payload) != batch['payload']['sha256']:
            raise ContractError('RecordingFailed', '/payload', 'Batch scope or exact payload hash differs')
        with self.store.connect(transaction=True) as db:
            run = self.store.run(db, self.scope)
            request = parse(run['raw']).data()
            samples(payload, batch, request)
            if batch['acceptedStep'] > expected_last(request):
                raise ContractError('InvalidTransition', '/acceptedStep', 'Batch exceeds frozen run horizon')
            old = db.execute('SELECT * FROM batches WHERE run=? AND generation=? AND id=?',
                (*self.scope, batch['batchId'])).fetchone()
            if old is not None:
                if old['canonical'] != batch_doc.canonical or old['payload'] != payload:
                    raise ContractError('IdempotencyConflict', '/batchId', 'Batch ID is immutable')
                return parse(old['ack'])
            expected = 0 if run['committed'] is None else run['committed'] + 1
            if (batch['firstAcceptedStep'] != expected or run['committed'] != run['confirmed']
                    or (run['pending'] is not None and run['pending'] != batch_doc.canonical)):
                raise ContractError('InvalidTransition', '/firstAcceptedStep', 'Gap, overlap or unresolved batch; explicit reconciliation required')
            db.execute('UPDATE runs SET pending=? WHERE run=? AND generation=?', (batch_doc.canonical, *self.scope))
        self.store.checkpoint('before_transaction')
        with self.store.connect(transaction=True) as db:
            run = self.store.run(db, self.scope)
            if (run['pending'] != batch_doc.canonical or
                    batch['firstAcceptedStep'] != (0 if run['committed'] is None else run['committed'] + 1)):
                raise ContractError('InvalidTransition', '/batchId', 'Pending transaction changed; reconciliation required')
            journal = self.store.chain(run['journal'], batch_doc, payload)
            ack = parse(encoded({'apiVersion': 'workbench-api-v1', 'kind': 'ack',
                'runId': self.scope[0], 'generation': self.scope[1], 'batchId': batch['batchId'],
                'committedStep': batch['acceptedStep'], 'batchSha256': batch_doc.sha256,
                'journalSha256': journal, 'durable': True}))
            db.execute('INSERT INTO batches(run,generation,id,first,last,raw,canonical,payload,ack) VALUES(?,?,?,?,?,?,?,?,?)',
                (*self.scope, batch['batchId'], batch['firstAcceptedStep'], batch['acceptedStep'], batch_raw,
                 batch_doc.canonical, payload, ack.canonical))
            db.execute('UPDATE runs SET committed=?,journal=? WHERE run=? AND generation=?',
                (batch['acceptedStep'], journal, *self.scope))
        self.store.checkpoint('before_ack')
        return ack

    def confirm_ack(self, ack_raw: bytes) -> None:
        """Call only after worker accepts this ACK; unresolved delivery stays pending."""
        ack_doc = message(ack_raw, Kind.ACK)
        ack = ack_doc.data()
        if (ack['runId'], ack['generation']) != self.scope:
            raise ContractError('InvalidTransition', '/runId', 'ACK scope differs')
        with self.store.connect(transaction=True) as db:
            row = db.execute('SELECT ack FROM batches WHERE run=? AND generation=? AND id=?',
                (*self.scope, ack['batchId'])).fetchone()
            if row is None or row['ack'] != ack_doc.canonical:
                raise ContractError('RecordingFailed', '/batchSha256', 'ACK does not match committed transaction')
            db.execute('UPDATE batches SET confirmed=1 WHERE run=? AND generation=? AND id=?', (*self.scope, ack['batchId']))
            run = self.store.run(db, self.scope)
            if ack['committedStep'] == run['committed']:
                db.execute('UPDATE runs SET confirmed=?,pending=NULL WHERE run=? AND generation=?',
                    (ack['committedStep'], *self.scope))
        self.store.checkpoint('after_ack')

    def seal(self, final_status_raw: bytes) -> Path:
        return self._publish(final_status_raw, 'completed', complete=True)

    def export_partial(self, final_status_raw: bytes, reason: str) -> Path:
        if not reason.strip():
            raise ContractError('MissingValue', '/reason', 'Partial export requires an exit reason')
        return self._publish(final_status_raw, reason, complete=False)

    def _publish(self, raw: bytes, reason: str, *, complete: bool) -> Path:
        status = message(raw, Kind.STATUS).data()
        with self.store.connect(transaction=True) as db:
            run = self.store.run(db, self.scope)
            request = parse(run['raw']).data()
            if ((status['runId'], status['generation']) != self.scope or status['identity'] != request['identity']
                    or status['acceptedStep'] < (run['committed'] or 0)
                    or status['scientificStatus'] not in ('unvalidated', 'blocked')):
                raise ContractError('RecordingFailed', '/identity', 'Final status scope/identity/prefix differs')
            last = expected_last(request)
            if status['committedStep'] != run['committed']:
                raise ContractError('RecordingFailed', '/committedStep', 'Final observation must reflect actual disk commit')
            if complete and (status['status'] != 'completed' or status['acceptedStep'] != last
                    or run['committed'] != last or run['confirmed'] != last or run['pending'] is not None):
                raise ContractError('RecordingFailed', '/seal', 'Completion requires the full confirmed prefix; unresolved final batch retained')
            rows = db.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', self.scope).fetchall()
            entries = {'input.json': run['raw'], 'status.json': raw}
            batches = []
            for row in rows:
                stem = f"batch-{row['first']}"
                entries[stem + '.json'] = row['raw']
                entries[stem + '.native.json'] = row['payload']
                entries[stem + '.ack.json'] = row['ack']
                batches.append({'stem': stem, 'confirmed': bool(row['confirmed'])})
            manifest = {'format': PACKAGE, 'runId': self.scope[0], 'generation': self.scope[1],
                'complete': complete, 'reason': reason, 'committedStep': run['committed'],
                'confirmedStep': run['confirmed'], 'pending': None if run['pending'] is None else json.loads(run['pending']),
                'journalSha256': run['journal'], 'batches': batches,
                'hashes': {name: digest(value) for name, value in entries.items()}}
            entries['manifest.json'] = encoded(manifest)
            directory = self.store.directory / 'packages'
            directory.mkdir(exist_ok=True)
            target = directory / (digest(entries['manifest.json']) + '.wbpkg')
            temporary = directory / (uuid4().hex + '.partial')
            try:
                with temporary.open('xb') as stream:
                    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as archive:
                        for name, value in entries.items():
                            archive.writestr(name, value)
                    stream.flush()
                    os.fsync(stream.fileno())
                self.store.checkpoint('before_rename')
                if target.exists():
                    self.read_package(target)
                else:
                    os.rename(temporary, target)
                self.store.checkpoint('after_rename')
            finally:
                temporary.unlink(missing_ok=True)
        return target

    @staticmethod
    def read_package(path: Path) -> Record:
        """Verify exact original bytes, immutable batch hashes and the ACK prefix."""
        try:
            with zipfile.ZipFile(path) as archive:
                manifest_raw = archive.read('manifest.json')
                manifest = json.loads(manifest_raw)
                if (path.name != digest(manifest_raw) + '.wbpkg' or manifest['format'] != PACKAGE
                        or len(archive.namelist()) != len(set(archive.namelist()))):
                    raise ContractError('RecordingFailed', '', 'Unknown or ambiguous package')
                entries = {name: archive.read(name) for name in manifest['hashes']}
                if set(archive.namelist()) != set(entries) | {'manifest.json'} or any(
                        digest(raw) != manifest['hashes'][name] for name, raw in entries.items()):
                    raise ContractError('RecordingFailed', '', 'Package bytes/hash mismatch')
                request_doc = message(entries['input.json'], Kind.RUN)
                request = request_doc.data()
                status = message(entries['status.json'], Kind.STATUS).data()
                scope = (manifest['runId'], manifest['generation'])
                if ((status['runId'], status['generation']) != scope or status['identity'] != request['identity']
                        or status['scientificStatus'] not in ('unvalidated', 'blocked')
                        or status['committedStep'] != manifest['committedStep']):
                    raise ContractError('RecordingFailed', '/status', 'Package terminal observation mismatch')
                journal, committed, confirmed = request_doc.sha256, None, None
                for item in manifest['batches']:
                    stem = item['stem']
                    batch_doc = message(entries[stem + '.json'], Kind.BATCH)
                    batch = batch_doc.data()
                    payload = entries[stem + '.native.json']
                    if ((batch['runId'], batch['generation']) != scope
                            or batch['firstAcceptedStep'] != (0 if committed is None else committed + 1)
                            or batch['acceptedStep'] > expected_last(request)
                            or digest(payload) != batch['payload']['sha256']):
                        raise ContractError('RecordingFailed', '/payload', 'Package prefix gap or payload mismatch')
                    samples(payload, batch, request)
                    journal = Store.chain(journal, batch_doc, payload)
                    ack = message(entries[stem + '.ack.json'], Kind.ACK).data()
                    if ((ack['runId'], ack['generation']) != scope or ack['batchId'] != batch['batchId']
                            or ack['journalSha256'] != journal or ack['batchSha256'] != batch_doc.sha256
                            or ack['committedStep'] != batch['acceptedStep']):
                        raise ContractError('RecordingFailed', '/ack', 'Package ACK mismatch')
                    committed = batch['acceptedStep']
                    if item['confirmed']:
                        if confirmed != batch['firstAcceptedStep'] - 1 and batch['firstAcceptedStep'] != 0:
                            raise ContractError('RecordingFailed', '/ack', 'Confirmation cannot jump a prefix')
                        confirmed = committed
                if (journal != manifest['journalSha256'] or committed != manifest['committedStep']
                        or confirmed != manifest['confirmedStep'] or (manifest['complete'] and
                        (committed != expected_last(request) or committed != confirmed or manifest['pending'] is not None
                         or status['status'] != 'completed' or status['acceptedStep'] != committed))):
                    raise ContractError('RecordingFailed', '/seal', 'Package completion/prefix mismatch')
                return manifest
        except (OSError, zipfile.BadZipFile, KeyError, TypeError, ValueError) as exc:
            raise ContractError('RecordingFailed', '', 'Unreadable package: ' + str(exc)) from exc
