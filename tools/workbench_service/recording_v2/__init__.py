"""Durable export intent/artifact registry in the existing public SQLite store."""
from __future__ import annotations
import base64
import hashlib
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING
from uuid import uuid4
from ..contracts import ContractError, Record, digest, encoded
from ..records import Records
from .wire import storage_bytes

if TYPE_CHECKING:
    from ..application import Application

DDL = '''CREATE TABLE IF NOT EXISTS recording_export_intents(
 run TEXT,key TEXT,hash TEXT,request BLOB,boundary BLOB,id TEXT UNIQUE,state TEXT,response BLOB,
 PRIMARY KEY(run,key));
 CREATE TABLE IF NOT EXISTS recording_exports(
 run TEXT,generation INTEGER,id TEXT,side TEXT,receipt BLOB,PRIMARY KEY(run,id));
 CREATE TABLE IF NOT EXISTS recording_export_files(run TEXT,artifact TEXT,size INTEGER,mtime INTEGER,ctime INTEGER,PRIMARY KEY(run,artifact));'''


class ExportStore:
    """Only the actor reserves/publishes; interrupted intents never rerun native."""
    def __init__(self, app: Application):
        self.app = app
        with app.store.connect() as db:
            db.executescript(DDL)

    def cached(self, value: Record) -> Record | None:
        with self.app.store.connect() as db:
            row = db.execute('SELECT * FROM recording_export_intents WHERE run=? AND key=?',
                             (value['runId'], value['idempotencyKey'])).fetchone()
        if row is None:
            return None
        if row['hash'] != digest(encoded(value)):
            raise ContractError('IdempotencyConflict', '/idempotencyKey', 'Export intent changed')
        if row['state'] != 'ready':
            raise ContractError('InvalidTransition', '/idempotencyKey', 'Interrupted/failed export is preserved, not automatically retried')
        return json.loads(row['response'])

    def reserve(self, value: Record, boundary: bytes) -> str:
        budget = json.loads(self.app._input(value['runId']))['resources']['packageBytes']
        used = storage_bytes(self.app.directory / value['runId'], self.app.store.path)
        with self.app.store.connect() as db:
            indexed = db.execute('SELECT coalesce(sum(length(request)+length(boundary)+coalesce(length(response),0)+1024),0) FROM recording_export_intents WHERE run=?', (value['runId'],)).fetchone()[0]
        if used + indexed + 4 * (len(encoded(value)) + len(boundary) + 4096) > budget:
            raise ContractError('ResourceExceeded', '', 'Frozen export storage budget exhausted')
        export_id = uuid4().hex
        with self.app.store.connect(transaction=True) as db:
            db.execute('INSERT INTO recording_export_intents VALUES(?,?,?,?,?,?,?,NULL)',
                (value['runId'], value['idempotencyKey'], digest(encoded(value)), encoded(value), boundary, export_id, 'pending'))
        return export_id

    def existing(self, value: Record, boundary: bytes) -> Record | None:
        with self.app.store.connect() as db:
            rows = db.execute('SELECT receipt FROM recording_exports WHERE run=? AND generation=? AND side=?',
                              (value['runId'], value['generation'], value['sideId'])).fetchall()
        for row in rows:
            receipt = json.loads(row['receipt'])
            if receipt['boundarySha256'] == digest(boundary):
                return receipt
        return None

    def link(self, value: Record, result: Record) -> Record:
        reserved = self.reserve(value, b'')
        with self.app.store.connect(transaction=True) as db:
            db.execute("UPDATE recording_export_intents SET state='ready',response=? WHERE id=?", (encoded(result), reserved))
        return result

    def publish(self, export_id: str) -> Record:
        with self.app.store.connect() as db:
            intent = db.execute('SELECT * FROM recording_export_intents WHERE id=?', (export_id,)).fetchone()
        if intent is None:
            raise ContractError('MissingValue', '/exportId', 'Unknown reserved export')
        request = json.loads(intent['request'])
        run, generation, side = request['runId'], request['generation'], request['sideId']
        directory = self.app.directory / run / 'recording-v2/exports' / export_id
        if directory.is_symlink() or not directory.resolve().is_relative_to(self.app.directory / run):
            raise ContractError('UnsafePath', '', 'Export escaped the owned run')
        receipt = json.loads((directory / 'export-receipt.json').read_bytes())
        if ((receipt['runId'], receipt['generation'], receipt['sideId']) != (run, generation, side)
                or receipt['boundarySha256'] != digest(intent['boundary'])):
            raise ContractError('HashMismatch', '', 'Export scope/boundary differs')
        from .ledger import Ledger
        from .manifest import recorded_admission
        ledger = Ledger(self.app.directory / run / 'recording-v2', public_store=self.app.store.path)
        Records(self.app.store, run, generation).verify_native_export(ledger)
        recorded_admission(ledger, (run,generation)).require()
        if receipt['provenance'] != ledger.provenance(run, generation):
            raise ContractError('HashMismatch', '', 'Export provenance no longer matches original recording')
        with self.app.store.connect() as db:
            current = self.app.store.run(db, (run, generation))
            if (current['pending'] is not None or current['committed'] != request['expectedAcceptedStep']
                    or current['confirmed'] != current['committed'] or current['journal'] != request['expectedJournalSha256']):
                raise ContractError('RecordingFailed', '', 'Export requires exact confirmed public prefix')
        references = []
        for label, name, media in [('csv', side + '.csv', 'text/csv'), ('manifest', side + '.csv.manifest.json', 'application/json'),
                                    ('receipt', 'export-receipt.json', 'application/json')]:
            path = directory / name
            if path.is_symlink() or not 0 < path.stat().st_size <= 2147483648:
                raise ContractError('UnsafePath', '', 'Invalid immutable export file')
            hasher = hashlib.sha256()
            with path.open('rb') as stream:
                while chunk := stream.read(65536):
                    hasher.update(chunk)
            actual = hasher.hexdigest()
            if label == 'csv' and (actual != receipt['csvSha256'] or path.stat().st_size != receipt['csvBytes']):
                raise ContractError('HashMismatch', '', 'Export CSV changed')
            if label == 'manifest' and (actual != receipt['manifestSha256'] or path.read_bytes() != (directory / 'manifest.native-source').read_bytes()):
                raise ContractError('HashMismatch', '', 'Original native manifest changed')
            references.append({'artifactId': 'export_' + export_id + '_' + label, 'sha256': actual,
                               'bytes': path.stat().st_size, 'mediaType': media})
        result = {'apiVersion': 'workbench-export-v1', 'kind': 'nativeExportReceipt', 'runId': run,
            'generation': generation, 'sideId': side, 'exportId': export_id, 'acceptedStep': request['expectedAcceptedStep'],
            'commandSequence': request['expectedCommandSequence'], 'journalSha256': request['expectedJournalSha256'],
            'boundarySha256': receipt['boundarySha256'], 'completeness': receipt['completeness'],
            'scientificStatus': 'unvalidated', 'artifacts': references}
        with self.app.store.connect(transaction=True) as db:
            db.execute('INSERT OR REPLACE INTO recording_exports VALUES(?,?,?,?,?)', (run, generation, export_id, side, encoded(result)))
            for ref, name in zip(references, (side + '.csv', side + '.csv.manifest.json', 'export-receipt.json'), strict=True):
                stat = (directory / name).stat()
                db.execute('INSERT OR REPLACE INTO recording_export_files VALUES(?,?,?,?,?)', (run, ref['artifactId'], stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
            db.execute("UPDATE recording_export_intents SET state='ready',response=? WHERE id=?", (encoded(result), export_id))
        return result

    def recover(self, run: str | None = None) -> None:
        with self.app.store.connect() as db:
            pending = db.execute("SELECT id FROM recording_export_intents WHERE state IN ('pending','unknown')" +
                                 (' AND run=?' if run is not None else ''), (run,) if run is not None else ()).fetchall()
        for row in pending:
            try:
                self.publish(row['id'])
            except (OSError, ValueError, KeyError, ContractError):
                with self.app.store.connect(transaction=True) as db:
                    db.execute("UPDATE recording_export_intents SET state='unknown' WHERE id=?", (row['id'],))

    def read(self, run: str, export_id: str) -> Record:
        if not re.fullmatch('[0-9a-f]{32}', export_id):
            raise ContractError('UnsafePath', '/exportId', 'Opaque export identity required')
        with self.app.store.connect() as db:
            row = db.execute('SELECT receipt FROM recording_exports WHERE run=? AND id=?', (run, export_id)).fetchone()
        if row is None:
            raise ContractError('MissingValue', '/exportId', 'Export is not published')
        return json.loads(row['receipt'])

    def page(self, run: str, artifact_id: str, offset: int, limit: int) -> Record:
        match = re.fullmatch('export_([0-9a-f]{32})_(csv|manifest|receipt)', artifact_id)
        if match is None:
            raise ContractError('UnsafePath', '/artifactId', 'Opaque export artifact required')
        export_id, label = match.groups()
        receipt = self.read(run, export_id)
        ref = next(v for v in receipt['artifacts'] if v['artifactId'] == artifact_id)
        if offset > ref['bytes']:
            raise ContractError('ResourceExceeded', '/offset', 'Offset exceeds immutable artifact')
        side = receipt['sideId']
        name = {'csv': side + '.csv', 'manifest': side + '.csv.manifest.json', 'receipt': 'export-receipt.json'}[label]
        path = self.app.directory / run / 'recording-v2/exports' / export_id / name
        if path.is_symlink() or not path.resolve().is_relative_to(self.app.directory / run) or path.stat().st_size != ref['bytes']:
            raise ContractError('HashMismatch', '/artifactId', 'Published artifact changed')
        with self.app.store.connect() as db:
            stamp = db.execute('SELECT size,mtime,ctime FROM recording_export_files WHERE run=? AND artifact=?', (run, artifact_id)).fetchone()
        stat = path.stat()
        if stamp is None or tuple(stamp) != (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns):
            raise ContractError('HashMismatch', '/artifactId', 'Immutable file identity changed; byte hash remains mandatory at readback')
        with path.open('rb') as stream:
            stream.seek(offset)
            chunk = stream.read(limit)
        end = offset + len(chunk)
        return {'apiVersion': 'workbench-export-v1', 'kind': 'nativeExportPage', 'runId': run,
            'generation': receipt['generation'], 'exportId': export_id, 'artifactId': artifact_id,
            'sha256': ref['sha256'], 'mediaType': ref['mediaType'], 'offset': offset,
            'totalBytes': ref['bytes'], 'nextOffset': end if end < ref['bytes'] else None,
            'data': base64.b64encode(chunk).decode('ascii')}
