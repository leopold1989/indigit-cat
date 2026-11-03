"""Private actor-side supplement ledger. No HTTP endpoint accepts these capture bytes."""
from __future__ import annotations
from contextlib import closing
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3
from .supplement import Supplement, parse
from .wire import Json, Rejected, Scope, closed, decode, digest, encode, integer, number, storage_bytes
from tools.workbench_service.contracts import parse as public_document, ContractError
from tools.workbench_service.store import Store


@dataclass(frozen=True, slots=True)
class Capture:
    run: str
    scope: Scope
    public_batch: bytes
    payload: bytes
    supplement: bytes
    public_ack: bytes
    native_batch: bytes


class Ledger:
    """The actor mutates this ledger; source files retain exact pipe/store bytes.

    Integration must use a new explicitly registered store schema. Existing v1
    recordings never gain v2 authority or supplements through an implicit migration.
    """
    def __init__(self, directory: Path, *, budget_root: Path | None = None, public_store: Path | None = None):
        self.directory = directory
        self.budget_root = budget_root or directory
        self.public_store = public_store
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / 'recording-v2.sqlite3'
        with closing(sqlite3.connect(self.path)) as db, db:
            app, version = db.execute('PRAGMA application_id').fetchone()[0], db.execute('PRAGMA user_version').fetchone()[0]
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            if (app, version) != (1465008946, 3) and (app != 0 or tables or version != 0):
                raise Rejected('store-schema-no-implicit-migration')
            if not tables:
                db.executescript('''BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS inputs(run TEXT,generation INTEGER,raw BLOB,PRIMARY KEY(run,generation));
                CREATE TABLE IF NOT EXISTS batches(run TEXT,generation INTEGER,first INTEGER,last INTEGER,
                    scope BLOB,B BLOB,P BLOB,S BLOB,ACK BLOB,NB BLOB,NACK BLOB,confirmed INTEGER DEFAULT 0,
                    PRIMARY KEY(run,generation,first));
                CREATE TABLE IF NOT EXISTS boundaries(run TEXT,generation INTEGER,raw BLOB,PRIMARY KEY(run,generation));
                PRAGMA application_id=1465008946; PRAGMA user_version=3; COMMIT;
                ''')
            if db.execute('PRAGMA journal_mode=WAL').fetchone()[0] != 'wal':
                raise Rejected('WAL-required')
            db.execute('PRAGMA synchronous=FULL')

    def origin(self, run: str, generation: int, label: str) -> Path:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', run) or type(generation) is not int or generation < 0 or not re.fullmatch(r'[A-Za-z0-9_.-]+', label):
            raise Rejected('origin-scope')
        directory = self.directory / run / str(generation)
        directory.mkdir(parents=True, exist_ok=True)
        return directory / label

    def retain(self, run: str, generation: int, label: str, raw: bytes) -> None:
        target = self.origin(run, generation, label)
        if target.exists():
            if target.read_bytes() != raw:
                raise Rejected('immutable-origin')
            return
        with target.open('xb') as stream:
            stream.write(raw)
            stream.flush()
            import os
            os.fsync(stream.fileno())

    def initialize(self, run: str, generation: int, input_raw: bytes) -> None:
        if public_document(input_raw).data()['kind'] != 'run':
            raise Rejected('run-input-required')
        self.retain(run, generation, 'input.json', input_raw)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('PRAGMA synchronous=FULL')
            old = db.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', (run, generation)).fetchone()
            if old and old[0] != input_raw:
                raise Rejected('input-drift')
            db.execute('INSERT OR IGNORE INTO inputs VALUES(?,?,?)', (run, generation, input_raw))

    def capture(self, capture: Capture) -> Supplement:
        # Retention precedes semantic admission. Invalid raw evidence gets no ACK authority.
        stem = str(capture.scope.batch)
        if len(capture.native_batch) > 1048576 or len(capture.payload) > 4194304 or len(capture.supplement) > 16777216:
            raise Rejected('native-retention-or-frame-limit')
        if not capture.native_batch.endswith(b'\n') or b'\n' in capture.native_batch[:-1]:
            raise Rejected('native-B-exact-NDJSON-frame')
        with closing(sqlite3.connect(self.path)) as db:
            input_row = db.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', (capture.run, capture.scope.generation)).fetchone()
        if input_row is None:
            raise Rejected('frozen-input-required')
        budget = integer(decode(input_row[0])['resources']['packageBytes'])
        reserved = 4 * sum(len(v) for v in (capture.native_batch, capture.public_batch, capture.payload, capture.supplement, capture.public_ack)) + 1048576
        if storage_bytes(self.budget_root, self.public_store) + reserved > budget:
            raise Rejected('recording-disk-reservation-budget')
        for label, raw in [('B', capture.public_batch), ('P', capture.payload), ('S', capture.supplement), ('ACK', capture.public_ack), ('NB', capture.native_batch)]:
            self.retain(capture.run, capture.scope.generation, stem + '.' + label, raw)
        native = decode(capture.native_batch)
        if not isinstance(native, dict):
            raise Rejected('native-B')
        native = closed(native, 'protocol sessionId seq kind status generation acceptedStep pendingSamples durable scientificStatus batchSequence firstAcceptedStep lastAcceptedStep sampleCount elapsedMs payloadSha256 samplesJson' + (' configuration' if 'configuration' in native else ''))
        if integer(native['seq']) == 0 or not 0 <= number(native['elapsedMs']) <= 20:
            raise Rejected('native-B-sequence-or-batch-deadline')
        if (native['protocol'] != 'workbench-worker-v2' or native['kind'] != 'batch' or native['sessionId'] != capture.scope.session
                or integer(native['generation']) != capture.scope.generation or integer(native['batchSequence']) != capture.scope.batch
                or integer(native['acceptedStep']) != capture.scope.accepted or native['payloadSha256'] != digest(capture.payload)
                or native['durable'] is not False or native['scientificStatus'] != 'unvalidated'
                or not isinstance(native['samplesJson'], str) or native['samplesJson'].encode('utf-8') != capture.payload):
            raise Rejected('native-B-scope-P-bytes')
        parsed = parse(capture.supplement, capture.payload, capture.scope)
        if native['status'] != decode(capture.payload)[-1]['status']:
            raise Rejected('native-B-current-status')
        if integer(native['firstAcceptedStep']) != parsed.first or integer(native['sampleCount']) != parsed.count or integer(native['pendingSamples']) != parsed.count or integer(native['lastAcceptedStep']) != capture.scope.accepted:
            raise Rejected('native-B-count-prefix')
        public_document(capture.public_batch)
        public_document(capture.public_ack)
        batch = closed(decode(capture.public_batch), 'apiVersion kind runId generation batchId firstAcceptedStep acceptedStep sampleCount elapsedMs flushReason payload durable')
        payload = closed(batch['payload'], 'artifactId sha256')
        if (batch['apiVersion'] != 'workbench-api-v1' or batch['kind'] != 'batch' or batch['durable'] is not False
                or batch['runId'] != capture.run or integer(batch['generation']) != capture.scope.generation
                or integer(batch['firstAcceptedStep']) != parsed.first or integer(batch['acceptedStep']) != capture.scope.accepted
                or integer(batch['sampleCount']) != parsed.count or payload['sha256'] != capture.scope.payload_hash
                or payload['artifactId'] != batch['batchId'] or batch['elapsedMs'] != native['elapsedMs']
                or type(batch['elapsedMs']) not in (int, float) or not 0 <= batch['elapsedMs'] <= 20):
            raise Rejected('public-B-binding')
        ack = closed(decode(capture.public_ack), 'apiVersion kind runId generation batchId committedStep batchSha256 journalSha256 durable')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('PRAGMA synchronous=FULL')
            input_row = db.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', (capture.run, capture.scope.generation)).fetchone()
            prior = db.execute('SELECT last,ACK,confirmed FROM batches WHERE run=? AND generation=? ORDER BY first DESC LIMIT 1', (capture.run, capture.scope.generation)).fetchone()
            if input_row is None or parsed.first != (prior[0] + 1 if prior else 0) or (prior and prior[2] != 1):
                raise Rejected('confirmed-contiguous-prefix')
            identity = public_document(input_row[0]).data()['identity']
            for side in parsed.sides:
                manifest = decode(side.manifest)
                if not isinstance(manifest, dict) or any(manifest[k] != identity[v] for k, v in [('model', 'model'), ('model_version', 'modelVersion'), ('integrator', 'integrator')]):
                    raise Rejected('frozen-run-native-identity')
            previous = decode(prior[1])['journalSha256'] if prior else digest(encode(decode(input_row[0])))
            batch_sha = digest(encode(batch))
            journal = digest(encode({'previous': previous, 'batchSha256': batch_sha, 'payloadSha256': digest(capture.payload)}))
            if (ack['apiVersion'] != 'workbench-api-v1' or ack['kind'] != 'ack' or ack['durable'] is not True
                    or ack['runId'] != capture.run or integer(ack['generation']) != capture.scope.generation
                    or ack['batchId'] != batch['batchId'] or integer(ack['committedStep']) != capture.scope.accepted
                    or ack['batchSha256'] != batch_sha or ack['journalSha256'] != journal):
                raise Rejected('public-ACK-binding')
            scope = encode({'session': capture.scope.session, 'generation': capture.scope.generation,
                            'batch': capture.scope.batch, 'accepted': capture.scope.accepted, 'payload_hash': capture.scope.payload_hash})
            db.execute('INSERT INTO batches(run,generation,first,last,scope,B,P,S,ACK,NB) VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (capture.run, capture.scope.generation, parsed.first, capture.scope.accepted, scope,
                        capture.public_batch, capture.payload, capture.supplement, capture.public_ack, capture.native_batch))
        return parsed

    def confirm(self, capture: Capture, native_ack: bytes) -> None:
        if len(native_ack) > 1048576 or not native_ack.endswith(b'\n') or b'\n' in native_ack[:-1]:
            raise Rejected('native-ACK-exact-NDJSON-frame')
        ack = closed(decode(native_ack), 'protocol sessionId seq kind status generation acceptedStep pendingSamples durable scientificStatus acknowledgedBatch recordingSha256')
        if (ack['protocol'] != 'workbench-worker-v2' or ack['sessionId'] != capture.scope.session
                or ack['kind'] != 'ack' or integer(ack['generation']) != capture.scope.generation
                or integer(ack['acceptedStep']) != capture.scope.accepted or integer(ack['pendingSamples']) != 0
                or integer(ack['acknowledgedBatch']) != capture.scope.batch or ack['durable'] is not False
                or ack['status'] != decode(capture.native_batch)['status']
                or ack['recordingSha256'] != digest(capture.supplement) or ack['scientificStatus'] != 'unvalidated'):
            raise Rejected('native-ACK-binding')
        if integer(ack['seq']) <= integer(decode(capture.native_batch)['seq']):
            raise Rejected('native-ACK-sequence')
        self.retain(capture.run, capture.scope.generation, str(capture.scope.batch) + '.NACK', native_ack)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('PRAGMA synchronous=FULL')
            row = db.execute('SELECT S,confirmed FROM batches WHERE run=? AND generation=? AND first=?',
                             (capture.run, capture.scope.generation, parse(capture.supplement, capture.payload, capture.scope).first)).fetchone()
            if row is None or row[0] != capture.supplement or row[1] != 0:
                raise Rejected('native-ACK-transaction')
            db.execute('UPDATE batches SET NACK=?,confirmed=1 WHERE run=? AND generation=? AND last=?',
                       (native_ack, capture.run, capture.scope.generation, capture.scope.accepted))

    def observe_from_actor(self, run: str, generation: int, value: Json) -> None:
        """Private seam: value comes from actor + current Store, never request flags."""
        raw = encode(value)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('INSERT OR REPLACE INTO boundaries VALUES(?,?,?)', (run, generation, raw))

    def originals(self, run: str, generation: int) -> Iterator[Supplement]:
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', (run, generation))
            input_row = db.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', (run, generation)).fetchone()
            if input_row is None or self.origin(run, generation, 'input.json').read_bytes() != input_row[0]:
                raise Rejected('frozen-input-drift')
            previous, expected = digest(encode(decode(input_row[0]))), 0
            for row in rows:
                fields = closed(decode(row['scope']), 'session generation batch accepted payload_hash')
                scope = Scope(fields['session'], integer(fields['generation']), integer(fields['batch']), integer(fields['accepted']), fields['payload_hash'])
                for label in ['B', 'P', 'S', 'ACK', 'NB', 'NACK']:
                    source = self.origin(run, generation, str(scope.batch) + '.' + label)
                    if row[label] is None or source.stat().st_size != len(row[label]) or source.read_bytes() != row[label]:
                        raise Rejected('native-origin-byte-mismatch')
                item = parse(row['S'], row['P'], scope)
                batch, ack = public_document(row['B']).data(), public_document(row['ACK']).data()
                journal = digest(encode({'previous': previous, 'batchSha256': digest(encode(batch)), 'payloadSha256': digest(row['P'])}))
                if (row['confirmed'] != 1 or item.first != expected or ack['journalSha256'] != journal
                        or ack['batchSha256'] != digest(encode(batch)) or batch['payload']['sha256'] != scope.payload_hash):
                    raise Rejected('unconfirmed-or-journal-gap')
                previous, expected = journal, scope.accepted + 1
                yield item
            if expected == 0:
                raise Rejected('missing-v2-recording-no-backfill')

    def verify_public(self, store: Store, scope: tuple[str, int]) -> None:
        """Reconcile exact originals and both confirmation boundaries, read-only."""
        with store.connect() as db, closing(sqlite3.connect(self.path)) as private:
            current = store.run(db, scope)
            if current['pending'] is not None or current['committed'] != current['confirmed'] or current['confirmed'] is None:
                raise ContractError('RecordingFailed', '', 'Export requires a fully confirmed public prefix')
            count = 0
            for row in db.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', scope):
                other = private.execute('SELECT B,P,ACK,confirmed FROM batches WHERE run=? AND generation=? AND first=?',
                                        (*scope, row['first'])).fetchone()
                if other is None or tuple(other) != (row['raw'], row['payload'], row['ack'], 1) or row['confirmed'] != 1:
                    raise ContractError('RecordingFailed', '', 'Public/private original B/P/ACK or confirmation differs')
                count += 1
            if count == 0 or count != private.execute('SELECT count(*) FROM batches WHERE run=? AND generation=?', scope).fetchone()[0]:
                raise ContractError('RecordingFailed', '', 'Public/private batch partition differs')
        for _ in self.originals(*scope):
            pass

    def provenance(self, run: str, generation: int) -> Json:
        """Small rolling binding over exact original row bytes; hashes are not authentication."""
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            raw = db.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', (run, generation)).fetchone()[0]
            request = public_document(raw).data()
            chain, count, journal = digest(raw), 0, None
            for row in db.execute('SELECT B,P,S,ACK,NB,NACK FROM batches WHERE run=? AND generation=? ORDER BY first', (run, generation)):
                s = decode(row['S'])
                headers = [{k: v for k, v in side.items() if k not in ['rows', 'manifest']} for side in s['sides']]
                entry = {label + 'RawSha256': digest(row[label]) for label in ['B', 'P', 'S', 'ACK', 'NB', 'NACK']}
                entry.update(HCanonicalSha256=digest(encode(headers)), BCanonicalSha256=digest(public_document(row['B']).canonical), previous=chain)
                chain = digest(encode(entry))
                journal = public_document(row['ACK']).data()['journalSha256']
                count += 1
            return {'inputRawSha256': digest(raw), 'inputCanonicalSha256': digest(public_document(raw).canonical),
                    'identity': request['identity'], 'supplementChainSha256': chain, 'batchCount': count,
                    'publicJournalSha256': journal, 'nativeFrameConvention': 'Exact UTF8 NDJSON frame including LF and any producer CR; P is exact samplesJson UTF8, not the escaped JSON string token'}
