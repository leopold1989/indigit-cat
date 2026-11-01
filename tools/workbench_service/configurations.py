"""Immutable native configuration admissions; the application actor owns writes.

No solver semantics live here. The closed wire schema owns UI input domains;
the existing native parser/session owns model admission and consumed defaults.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
from pathlib import Path
from typing import Final, TYPE_CHECKING
from uuid import uuid4

from .contracts import ContractError, Document, Kind, Record, SCHEMA, digest, encoded, parse, strict_json

if TYPE_CHECKING:
    from .application import Application, Approved

DDL: Final = '''CREATE TABLE IF NOT EXISTS configuration_admissions(
 key TEXT PRIMARY KEY, hash TEXT NOT NULL, config_id TEXT UNIQUE NOT NULL,
 receipt BLOB NOT NULL, prepare BLOB NOT NULL, dynamic BLOB, readback BLOB NOT NULL);'''


class Configurations:
    """Durable admissions, bounded validation attempts, no simulation job creation."""

    def __init__(self, application: Application):
        self.app = application
        self.directory = application.directory / 'configurations'
        self.directory.mkdir(exist_ok=True)
        with application.store.connect() as db:
            db.execute(DDL)
            rows = db.execute('SELECT * FROM configuration_admissions').fetchall()
        for row in rows:
            receipt = json.loads(row['receipt'])
            approved = self._approved(receipt, row['prepare'], row['dynamic'])
            if (digest(approved.prepare) != approved.run.data()['identity']['configSha256']
                    or approved.run.data()['identity']['binarySha256'] != application.registry.binary_hash
                    or encoded(receipt['nativeReadback']) != row['readback']
                    or row['config_id'] in application.registry.entries):
                raise ContractError('HashMismatch', '/identity', 'Persisted configuration identity differs')
            application.registry.entries[row['config_id']] = approved

    def _materialize(self, raw: bytes) -> Path:
        path = self.directory / ('dynamic_' + digest(raw) + '.json')
        if path.exists():
            if path.is_symlink() or path.read_bytes() != raw:
                raise ContractError('HashMismatch', '/dynamicConfigBase64', 'Immutable dynamic bytes changed; never overwrite')
        else:
            with path.open('xb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        return path

    def _approved(self, receipt: Record, preparation: bytes, dynamic: bytes | None) -> Approved:
        from .application import Approved
        return Approved(parse(encoded(receipt['run'])), preparation,
            self._materialize(dynamic) if dynamic is not None else None,
            digest(dynamic) if dynamic is not None else None, encoded(receipt['nativeReadback']))

    def read(self, config_id: str) -> Record:
        with self.app.store.connect() as db:
            row = db.execute('SELECT receipt FROM configuration_admissions WHERE config_id=?', (config_id,)).fetchone()
        if row is None:
            raise ContractError('MissingValue', '/configId', 'Unknown admitted configuration')
        self.app.registry.entries[config_id].check_configuration()
        return json.loads(row['receipt'])

    def prepare(self, raw: bytes) -> Record:
        """Validate, observe native consumption, clean worker, then freeze atomically."""
        document = parse(raw)
        if document.kind != Kind.CONFIGURATION:
            raise ContractError('InvalidType', '/kind', 'Configuration request required')
        value = document.data()
        with self.app.store.connect() as db:
            prior = db.execute('SELECT hash,config_id FROM configuration_admissions WHERE key=?',
                (value['idempotencyKey'],)).fetchone()
        if prior is not None:
            if prior['hash'] != document.sha256:
                raise ContractError('IdempotencyConflict', '/idempotencyKey', 'Configuration intent changed')
            return self.read(prior['config_id'])
        if len(self.app.registry.entries) >= 32 or len(list(self.directory.glob('validation_*'))) >= 64:
            raise ContractError('ResourceExceeded', '', 'Configuration/validation capacity exhausted; explicit store lifecycle required')
        template = self.app.registry.public_run(value['templateId'])
        self.app.registry.check_binary()
        dynamic: bytes | None = None
        path: Path | None = None
        native = {'model': value['model'], 'units': 'SI'}
        if value['dynamicConfigBase64'] is not None:
            try:
                dynamic = base64.b64decode(''.join(value['dynamicConfigBase64']), validate=True)
            except binascii.Error as exc:
                raise ContractError('InvalidType', '/dynamicConfigBase64', 'Strict base64 required') from exc
            if len(dynamic) > 65536:
                raise ContractError('ResourceExceeded', '/dynamicConfigBase64', 'Native configuration exceeds 64 KiB')
            strict_json(dynamic)
            path = self._materialize(dynamic)
            native['configId'] = 'dyn_' + digest(dynamic)
        else:
            native['parameters'] = {key: quantity['value'] for key, quantity in value['parameters'].items() if quantity is not None}
            native['parameters']['powertrain'] = value['powertrain']
            if value['paired'] is not None:
                native['paired'] = {key: quantity['value'] for key, quantity in value['paired'].items()}
        from .application import Approved, NativeRejection, Worker
        preparation = encoded(native)
        approved = Approved(parse(encoded(template)), preparation, path, digest(dynamic) if dynamic is not None else None)
        resources = dict(template['resources'], solverWallS=min(10, template['resources']['solverWallS']))
        directory = self.directory / ('validation_' + uuid4().hex)
        directory.mkdir()
        worker = Worker(self.app.registry, directory / 'native', resources, approved)
        try:
            with worker:
                try:
                    worker.receive()
                    response = worker.call('prepare', native)
                except NativeRejection as exc:
                    pointer = '/dynamicConfigBase64' if dynamic is not None else '/parameters'
                    reason = exc.reason
                    # Only verified fixed unit diagnostics can cross the public boundary;
                    # other native reasons may contain caller-supplied configuration text.
                    if dynamic is not None and exc.native_code == 'InvalidInput' and exc.native_reason in (
                            'prepareDynamic: dynamic JSON: missing field: siUnits',
                            'prepareDynamic: dynamic config: source SI units mismatch'):
                        reason = exc.native_code + ': ' + exc.native_reason
                    raise ContractError('UnsupportedCombination', pointer, reason) from exc
                consumed = response['configuration']
                # Persist the temporary initial sample before releasing its native
                # journal. This is validation evidence, never a simulation record.
                with (directory / 'initial.samples.json').open('xb') as stream:
                    stream.write(response['samplesJson'].encode('utf-8'))
                    stream.flush()
                    os.fsync(stream.fileno())
                worker.call('ack', {'batchSequence': response['batchSequence'],
                    'payloadSha256': response['payloadSha256'], 'durable': True})
                observed = worker.call('configuration')['configuration']
                if observed != consumed:
                    raise ContractError('HashMismatch', '', 'Native configuration changed at the accepted boundary')
                worker.call('close')
        finally:
            (directory / 'cleanup.json').write_bytes(encoded(worker.receipt))
        if not worker.receipt.get('cleanupConfirmed') or worker.receipt.get('activeAfterCleanup') != 0:
            raise ContractError('ExecutionFailed', '', 'Validation worker cleanup unconfirmed; admission refused')
        config_id = 'cfg_' + uuid4().hex
        run = self._run(document, template, consumed, preparation, config_id)
        receipt = {'configured': True, 'configId': config_id, 'run': run.data(), 'inputs': value,
            'nativeReadback': consumed, 'nativeReadbackSha256': digest(encoded(consumed)),
            'initialSample': json.loads(response['samplesJson'])[0],
            'validation': {'nativeLaunched': True, 'simulationJobCreated': False, 'pid': worker.receipt['pid'],
                'cleanupConfirmed': True, 'activeAfterCleanup': 0}, 'scientificStatus': 'unvalidated'}
        final = self._approved(receipt, preparation, dynamic)
        with self.app.store.connect(transaction=True) as db:
            db.execute('INSERT INTO configuration_admissions VALUES(?,?,?,?,?,?,?)',
                (value['idempotencyKey'], document.sha256, config_id, encoded(receipt), preparation, dynamic, encoded(consumed)))
        self.app.registry.entries[config_id] = final
        return receipt

    def _run(self, request: Document, template: Record, consumed: Record, preparation: bytes, config_id: str) -> Document:
        value = request.data()
        run = dict(template, requestId=value['requestId'], idempotencyKey=value['idempotencyKey'], sources=value['sources'])
        run['identity'] = dict(template['identity'], model=consumed['model'], modelVersion=consumed['modelVersion'],
            integrator=consumed['integrator'], configId=config_id, configSha256=digest(preparation))
        if consumed['dynamic'] is not None:
            config = consumed['dynamic']['configuration']
            base, chassis = config['chassis']['base'], config['chassis']
            duration, step, grade = base['durationS'], base['stepS'], 0
            steer, crosswind = chassis['steerAngleRad'], chassis['crossWindMps']
            identity = config['applicableIdentity']
            if not any(source['sha256'] == consumed['dynamic']['rawSha256'] for source in value['sources']):
                raise ContractError('HashMismatch', '/sources', 'Dynamic raw source hash must be declared')
        else:
            options = consumed['sides'][0]['options']
            duration, step = float(options['--duration']), float(options['--step-s'])
            grade = float(options.get('--road-grade', '0'))
            steer, crosswind = float(options.get('--steer-rad', '0')), float(options.get('--crosswind', '0'))
            identity = 'assumed-demo-only'
        run['timing'] = {'durationS': {'value': duration, 'unit': 's'}, 'stepS': {'value': step, 'unit': 's'}}
        run['domain'] = {'powertrain': value['powertrain'], 'paired': value['paired'] is not None,
            'roadGrade': {'value': grade, 'unit': '1'}, 'steerAngleRad': {'value': steer, 'unit': 'rad'},
            'crossWindMps': {'value': crosswind, 'unit': 'm/s'}, 'mappedAero': False, 'applicableIdentity': identity}
        return parse(encoded(run))
