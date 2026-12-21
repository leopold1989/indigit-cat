# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# noqa: SIZE_OK -- caller assigns this one integration file exclusively; protocol proof and child-only fault seams stay with its scenarios.
# How to run: explicit methods through the registered OwnedJob packet, never discovery execution.
"""Real HTTP/native export scenarios; historical mapped specimens are negative-only.

No import or collection starts a process. Execution requires the parent-owned
runtime marker. Reuse the existing registry, HTTP client, service and cleanup.
"""
from __future__ import annotations

import base64
from contextlib import closing
import csv
import errno
import io
import json
import os
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch
from typing import Final
from uuid import uuid4

from tests.workbench_service import test_http_api as h
from tests.workbench_service.test_configurations import draft
from tools.workbench_service.contracts import Record, digest, encoded, parse

CONTRACTS: Final = json.loads((h.ROOT / 'tools/workbench_service/recording_v2/data/format-identities.json').read_bytes())
COUNTS: Final = {'legacy_flat': 1, 'legacy_grade': 1, 'extended_flat': 1, 'extended_grade': 1,
    'dynamic_bsfc': 2, 'dynamic_rate': 2, 'mapped_history': 0, 'files_recovery': 1,
    'lost_ack': 1, 'corrupt_recovery': 1, 'reset_cache': 1}


class NativeExportHttpTests(unittest.TestCase):
    """Accumulate real HTTP assertions and retain every owned process/store artifact."""

    def setUp(self) -> None:
        self.assertEqual(os.environ.get('WB_EXPORT_OWNED_RUNTIME'), 'registered-owned-job')
        self.http = h.HttpTests('test_happy_export_when_real_native_ready_prefix_and_bytes_are_downloaded')
        self.http.directory = Path(os.environ['WB_HTTP_EVIDENCE']) / uuid4().hex[:8]
        self.http.directory.mkdir(parents=True)
        self.http.registry, self.http.run = h.make_registry(self.http.directory)
        self.http.processes, self.http.assertions, self.http.http_counter = [], [], 0
        self.addCleanup(self.finish)
        (self.http.directory / 'scenario.json').write_bytes(encoded({'method': self._testMethodName,
            'nativeChildrenExpected': COUNTS[self._testMethodName.removeprefix('test_')],
            'historicalNegativeOnly': self._testMethodName == 'test_mapped_history'}))

    def finish(self) -> None:
        """Existing service cleanup checks exits, ports, tokens and nonterminal rows."""
        try:
            for process in self.http.processes:
                if not process.stdout.closed:
                    self.close_service(process)
            self.http.tearDown()
        finally:
            journals = sorted(self.http.directory.rglob('native/stdin.ndjson'))
            count = COUNTS[self._testMethodName.removeprefix('test_')]
            (self.http.directory / 'launch-counts.json').write_bytes(encoded({'expectedNative': count,
                'observedNativeJournalRoots': [str(p.parent) for p in journals],
                'observedServiceProcesses': len(self.http.processes), 'cliSolvers': 0,
                'scope': 'actual runtime journal roots; parent Job receipts independently retain OS identities'}))
            self.assertEqual(len(journals), count, 'unexpected/missing native validation or run launch')

    def close_service(self, process: h.Process) -> None:
        """Assert each actual close before restart, including handled job-fault cases.

        Faults make the job unknown; the service handles them and still owes a
        normal shutdown exit0. A service crash is not an expected success here.
        """
        receipt = process.close()
        with (self.http.directory / 'service-closures.ndjson').open('ab') as stream:
            stream.write(encoded({'processDirectory': str(process.directory), 'expectedServiceExit': 0,
                'faultScope': 'job fault handled by service; shutdown must succeed', 'receipt': receipt}) + b'\n')
        self.http.check(receipt['exitCode'], 0, 'every service actual close exit')
        self.http.check(receipt['rootExitConfirmed'], True, 'every service actual close root exit')
        self.http.check(receipt['portClosed'], True, 'every service actual close port closed')
        self.http.check(receipt['tokenRemoved'], True, 'every service actual close token removed')
        self.http.check(receipt.get('databaseRenameAfterExit'), True, 'every service actual close DB handle probe')

    def launch(self, fault: str = '') -> None:
        directory = self.http.directory / 'process-0'
        directory.mkdir()
        with patch.dict(os.environ, {'WB_NATIVE_EXPORT_FAULT': fault}):
            self.http.service = h.Process(directory, self.http.registry, self.http.directory / 'store',
                launcher=__name__ if fault else 'tools.workbench_service')
        self.http.processes.append(self.http.service)

    def route(self, run: str) -> str:
        return '/api/v1/runs/' + run + '/exports'

    def intent(self, context: Record) -> Record:
        return {**{k: context[k] for k in ('runId', 'generation', 'expectedAcceptedStep',
            'expectedCommandSequence', 'expectedJournalSha256')}, 'apiVersion': 'workbench-export-v1',
            'kind': 'nativeExport', 'sideId': 'A', 'idempotencyKey': uuid4().hex}

    def ready(self) -> Record:
        job = self.http.wait(self.http.submit()['runId'], {'ready', 'unknown', 'failed'})
        self.assertEqual(job['state'], 'ready')
        return job

    def native_bytes(self) -> Record:
        """Compare complete immutable transcripts, not a cached call counter."""
        return {str(p.relative_to(self.http.service.store)): digest(p.read_bytes())
            for p in self.http.service.store.rglob('*.ndjson')}

    def originals(self, job: Record) -> list[Record]:
        """Independently bind pipe originals, both DBs, files, ACKs and hash chain."""
        run, generation = job['runId'], job['status']['generation']
        directory = self.http.service.store / run
        wire = (directory / 'native/stdout.ndjson').read_bytes().splitlines(keepends=True)
        messages = [json.loads(raw) for raw in wire]
        ledger = directory / 'recording-v2'
        scope = (run, generation)
        with closing(sqlite3.connect(self.http.service.store / 'workbench-records-v1.sqlite3')) as public, closing(sqlite3.connect(ledger / 'recording-v2.sqlite3')) as private:
            public.row_factory = private.row_factory = sqlite3.Row
            self.assertEqual(private.execute('PRAGMA user_version').fetchone()[0], 3)
            frozen = public.execute('SELECT * FROM runs WHERE run=? AND generation=?', scope).fetchone()
            self.assertEqual(private.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', scope).fetchone()[0], frozen['raw'])
            rows = public.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', scope).fetchall()
            other = private.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', scope).fetchall()
        self.assertTrue(rows)
        previous, accepted, supplements = digest(parse(frozen['raw']).canonical), -1, []
        for left, right in zip(rows, other, strict=True):
            self.assertEqual((left['raw'], left['payload'], left['ack'], left['confirmed']),
                             (right['B'], right['P'], right['ACK'], right['confirmed']))
            self.assertEqual(right['confirmed'], 1)
            nb, nack, supplement = (json.loads(right[k]) for k in ('NB', 'NACK', 'S'))
            origin = ledger / run / str(generation)
            for label in ('B', 'P', 'ACK', 'NB', 'NACK', 'S'):
                self.assertEqual((origin / (str(nb['batchSequence']) + '.' + label)).read_bytes(), right[label])
            self.assertIn(right['NB'], wire)
            self.assertIn(right['NACK'], wire)
            self.assertEqual(nb['samplesJson'].encode('utf-8'), right['P'])
            self.assertEqual(nb['payloadSha256'], digest(right['P']))
            pages = [m for m in messages if m['kind'] == 'recording' and m['batchSequence'] == nb['batchSequence']]
            self.assertEqual(b''.join(bytes.fromhex(m['dataHex']) for m in pages), right['S'])
            self.assertEqual(nack['recordingSha256'], digest(right['S']))
            self.assertEqual((nb['protocol'], nack['protocol']), ('workbench-worker-v2', 'workbench-worker-v2'))
            self.assertEqual((nack['generation'], nack['acceptedStep'], nack['acknowledgedBatch']),
                             (generation, left['last'], nb['batchSequence']))
            self.assertEqual(supplement['payloadSha256'], digest(right['P']))
            self.assertEqual((nack['pendingSamples'], nack['durable']), (0, False))
            self.assertEqual(left['first'], accepted + 1)
            previous = digest(encoded({'previous': previous, 'batchSha256': digest(parse(left['raw']).canonical),
                                      'payloadSha256': digest(left['payload'])}))
            self.assertEqual(json.loads(left['ack'])['journalSha256'], previous)
            self.assertTrue(json.loads(left['ack'])['durable'])
            accepted = left['last']
            supplements.append(supplement)
        self.assertEqual((frozen['committed'], frozen['confirmed'], frozen['pending'], frozen['journal']),
                         (accepted, accepted, None, previous))
        (self.http.directory / 'original-journal-proof.json').write_bytes(encoded({'runId': run,
            'generation': generation, 'batches': len(rows), 'confirmedStep': accepted, 'journalSha256': previous}))
        return supplements

    def download(self, receipt: Record) -> None:
        """Compare paged bytes to captured native sources, not just receipt hashes."""
        job = self.http.request('GET', '/api/v1/runs/' + receipt['runId'])
        supplements = self.originals(job)
        source_csv = supplements[0]['sides'][0]['header'] + ''.join(row
            for supplement in supplements for row in supplement['sides'][0]['rows'])
        native = self.http.service.store / receipt['runId'] / 'native/stdout.ndjson'
        messages = [json.loads(raw) for raw in native.read_bytes().splitlines()]
        csv_ref = next(ref for ref in receipt['artifacts'] if ref['mediaType'] == 'text/csv')
        native_manifest = b''.join(bytes.fromhex(m['dataHex']) for m in messages
            if m['kind'] == 'manifest' and m['csvSha256'] == csv_ref['sha256'] and m['sideId'] == 'A')
        self.assertTrue(native_manifest)
        manifest = json.loads(native_manifest)
        self.assertEqual((manifest['csv_sha256'], manifest['csv_bytes']), (digest(source_csv.encode()), len(source_csv.encode())))
        for ref in receipt['artifacts']:
            offset, parts = 0, []
            while offset < ref['bytes']:
                page = self.http.request('GET', '/api/v1/runs/' + receipt['runId'] + '/artifacts/' + ref['artifactId'] + '?offset=' + str(offset) + '&limit=4096')
                self.assertEqual((page['runId'], page['generation'], page['exportId'], page['artifactId']),
                    (receipt['runId'], receipt['generation'], receipt['exportId'], ref['artifactId']))
                self.assertEqual((page['sha256'], page['mediaType'], page['totalBytes'], page['offset']),
                    (ref['sha256'], ref['mediaType'], ref['bytes'], offset))
                raw = base64.b64decode(page['data'], validate=True)
                self.assertEqual(len(raw), min(4096, ref['bytes'] - offset))
                parts.append(raw)
                offset += len(raw)
                self.assertEqual(page['nextOffset'], offset if offset < ref['bytes'] else None)
            raw = b''.join(parts)
            self.assertEqual((len(raw), digest(raw)), (ref['bytes'], ref['sha256']))
            (self.http.directory / (ref['artifactId'] + '.download')).write_bytes(raw)
            match ref['artifactId'].rsplit('_', 1)[1]:  # noqa: MATCH_OK -- unknown wire artifact kinds fail the integration test.
                case 'csv': self.assertEqual(raw, source_csv.encode('utf-8'))
                case 'manifest': self.assertEqual(raw, native_manifest)
                case 'receipt':
                    source = self.http.service.store / receipt['runId'] / 'recording-v2/exports' / receipt['exportId'] / 'export-receipt.json'
                    self.assertEqual(raw, source.read_bytes())
                case unexpected: self.fail('Unknown artifact kind: ' + unexpected)
        self.assertEqual(len(receipt['artifacts']), 3)

    def completed(self, index: int) -> None:
        contract = CONTRACTS[index]
        if index < 4:
            registry = json.loads(self.http.registry.read_bytes())
            entry = registry['entries'][0]
            params = entry['prepare']['parameters']
            params.update(powertrain='combustion', roadGrade=.1 if contract['grade'] else 0)
            entry['prepare']['model'] = contract['model']
            if index >= 2:
                params.update(steerAngleRad=0, crossWindMps=0)
            self.http.run = entry['run']
            self.http.run['domain'].update(powertrain='combustion')
            self.http.run['domain']['roadGrade']['value'] = params['roadGrade']
            self.http.run['identity'].update({key: contract[key] for key in ('model', 'modelVersion', 'integrator')})
            self.http.run['identity']['configSha256'] = digest(encoded(entry['prepare']))
            self.http.registry.write_bytes(encoded(registry))
        self.launch()
        if index >= 5:
            raw = (h.ROOT / 'tests/data/dynamic-d1.json').read_bytes()
            if index == 6:
                config = json.loads(raw.replace(b'des004-synthetic-only', b'generic-rwd-epa-honda-l15b7-tier2-rate-v1'))
                config['schema'] = 'vehicle-dynamic-fuel-config-2'
                rate = config['fuelModel'].pop('bsfc')
                del rate['bsfcKgJ']
                rate['fuelRateKgS'] = [.001, .002, .003, .005]
                rate['source'].update(originalUnits='rad/s;N*m;K;kg/s', siUnits='rad/s;N*m;K;kg/s')
                config['fuelModel']['directRate'] = rate
                raw = encoded(config)
            request = draft(self.http.run['identity']['configId'])
            text = base64.b64encode(raw).decode('ascii')
            request.update(model='dynamic', parameters=None, dynamicConfigBase64=[text[i:i + 4096] for i in range(0, len(text), 4096)])
            request['sources'][0]['sha256'] = digest(raw)
            admitted = self.http.request('POST', '/api/v1/configurations', request)
            self.assertEqual(admitted['nativeReadback']['dynamic']['rawSha256'], digest(raw))
            self.assertTrue(admitted['validation']['cleanupConfirmed'])
            self.http.run = admitted['run']
        ready = self.ready()
        stepped = self.http.command(ready, 'singleStep', 1)
        if index >= 5:
            context = self.http.request('GET', self.route(ready['runId']))
            self.assertFalse(context['eligible'])
            refused = self.http.request('POST', self.route(ready['runId']), self.intent(context), expected=409)
            self.assertEqual(refused['error']['code'], 'InvalidTransition')
            supplements = self.originals(stepped)
            side = supplements[-1]['sides'][0]
            self.assertEqual((stepped['state'], side['acceptedStatuses']), ('paused', ['running']))
            row = next(csv.DictReader(io.StringIO(','.join(c['name'] for c in side['columns']) + '\n' + side['rows'][0])))
            self.assertEqual(row['run_status'], 'running')
            native = self.http.service.store / ready['runId'] / 'native/stdout.ndjson'
            batch = [json.loads(line) for line in native.read_bytes().splitlines() if json.loads(line)['kind'] == 'batch'][-1]
            sample = json.loads(batch['samplesJson'])[-1]
            self.assertEqual(sample['status'], 'paused')
            self.assertAlmostEqual(float(row['consumed_fuel_kg']), sample['sides'][0]['extended']['fuel']['consumedFuelKg'], places=12)
        self.http.command(stepped, 'resume', 2)
        done = self.http.wait(ready['runId'], {'completed', 'unknown', 'failed'})
        self.assertEqual(done['state'], 'completed')
        context = self.http.request('GET', self.route(done['runId']))
        self.assertTrue(context['eligible'])
        value, before = self.intent(context), self.native_bytes()
        receipt = self.http.request('POST', self.route(done['runId']), value)
        response = self.response_bytes()
        self.assertEqual((receipt['completeness'], receipt['scientificStatus']), ('complete', 'unvalidated'))
        self.assertEqual(self.http.request('POST', self.route(done['runId']), value), receipt)
        self.assertEqual(self.response_bytes(), response)
        self.assertEqual(self.http.request('GET', self.route(done['runId']) + '/' + receipt['exportId']), receipt)
        stale = dict(value, idempotencyKey=uuid4().hex, expectedAcceptedStep=value['expectedAcceptedStep'] + 1)
        self.assertEqual(self.http.request('POST', self.route(done['runId']), stale, expected=409)['error']['code'], 'StaleGeneration')
        self.assertEqual(self.http.request('POST', self.route(done['runId']), dict(value, sideId='B'), expected=409)['error']['code'], 'IdempotencyConflict')
        self.download(receipt)
        self.assertEqual(self.native_bytes(), before, 'sealed retrieval must not launch or call native')

    def response_bytes(self) -> bytes:
        """Existing client records status, headers and lossless UTF8 body text."""
        stem = self.http.directory / f'http-{self.http.http_counter:03d}.response.json'
        raw = json.loads(stem.read_bytes())['body'].encode('utf-8')
        stem.with_suffix('.body').write_bytes(raw)
        return raw

    def test_legacy_flat(self) -> None:
        # Given legacy flat; when Completed exports; then original native bytes survive HTTP.
        self.completed(0)

    def test_legacy_grade(self) -> None:
        # Given legacy grade; when Completed exports; then original native bytes survive HTTP.
        self.completed(1)

    def test_extended_flat(self) -> None:
        # Given extended flat ICE; when Completed exports; then original native bytes survive HTTP.
        self.completed(2)

    def test_extended_grade(self) -> None:
        # Given extended grade ICE; when Completed exports; then original native bytes survive HTTP.
        self.completed(3)

    def test_dynamic_bsfc(self) -> None:
        # Given unchanged BSFC source; when manual then Completed; then true recording survives.
        self.completed(5)

    def test_dynamic_rate(self) -> None:
        # Given existing direct-rate fixture transform; when Completed; then source bytes survive.
        self.completed(6)

    def test_mapped_history(self) -> None:
        # Given negative-only historical mapped rows, never native-positive evidence.
        from tests.workbench_service.recording_v2.fixtures import actor_fixture
        from tests.workbench_service.recording_v2.test_mapped_admission import MappedAdmissionTests
        from tools.workbench_service.records import Records
        seed, capture = actor_fixture(self.http.directory / 'store', index=4)
        job = seed._job(capture.run)
        status = job['status']
        package = Records(seed.store, capture.run, status['generation']).seal(encoded(status))
        verified = Records.read_package(package)
        self.assertEqual((verified['complete'], verified['confirmedStep']), (True, 1))
        ref = {'artifactId': 'package', 'sha256': digest(package.read_bytes())}
        job['artifacts'].append(ref)
        job['packageName'] = package.relative_to(seed.directory).as_posix()
        status.update(recordingStatus='sealed', seal=ref)
        seed._save(job)

        helper = MappedAdmissionTests()
        value = helper.intent(seed, capture.run)
        self.launch()
        before = self.snapshot()
        self.assertTrue(all(not rows for rows in before['rows'].values()))
        restored = self.http.request('GET', '/api/v1/runs/' + capture.run)
        self.assertEqual((restored['state'], restored['status']['seal']), ('completed', ref))
        # When actual HTTP handles a fresh create with no existing cache/receipt.
        context = self.http.request('GET', self.route(capture.run))
        self.assertFalse(context['eligible'])
        refused = self.http.request('POST', self.route(capture.run), value, expected=422)
        self.assertEqual((refused['error']['code'], refused['error']['pointer']), ('UnsupportedCombination', '/domain/mappedAero'))
        self.assertEqual(self.snapshot(), before)
        self.close_service(self.http.service)
        # Seed pre-policy success only while the actual service/store owner is closed.
        helper.seed_historical_receipt(seed, capture.run, value)
        self.http.service = self.http.start()
        before = self.snapshot()
        for intent in (value, dict(value, idempotencyKey='new-historical-link')):
            refused = self.http.request('POST', self.route(capture.run), intent, expected=422)
            self.assertEqual((refused['error']['code'], refused['error']['pointer']), ('UnsupportedCombination', '/domain/mappedAero'))
        # Then no new intent, publication, file or native call exists.
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.native_bytes(), {})

    def snapshot(self) -> Record:
        with closing(sqlite3.connect(self.http.service.store / 'workbench-records-v1.sqlite3')) as db:
            rows = {table: [[v.hex() if isinstance(v, bytes) else v for v in row] for row in db.execute('SELECT * FROM ' + table)]
                for table in ('recording_export_intents', 'recording_exports', 'recording_export_files')}
        files = {str(p.relative_to(self.http.service.store)): digest(p.read_bytes()) for p in self.http.service.store.rglob('*')
            if p.is_file() and not any(suffix in p.name for suffix in ('.sqlite3', 'session.json'))}
        return {'rows': rows, 'files': files}

    def interrupted_export(self, corrupt: bool) -> None:
        self.launch('export_after_files')
        ready = self.ready()
        value = self.intent(self.http.request('GET', self.route(ready['runId'])))
        # When the real native writer commits files and the existing checkpoint fails.
        self.http.request('POST', self.route(ready['runId']), value, expected=503)
        unknown = self.http.wait(ready['runId'], {'unknown'})
        self.assertEqual(unknown['cleanup']['activeAfterCleanup'], 0)
        self.assertEqual(self.snapshot()['rows']['recording_exports'], [])
        self.close_service(self.http.service)
        before = self.native_bytes()
        if corrupt:
            csv_path = next(self.http.service.store.glob('run_*/recording-v2/exports/*/A.csv'))
            csv_path.write_bytes(csv_path.read_bytes() + b'corrupt-negative-fixture\n')
        self.http.service = self.http.start()
        recovery = self.http.request('POST', self.route(ready['runId']) + '/reconcile', {})
        self.assertFalse(recovery['nativeLaunched'])
        # Then only a conclusive immutable set becomes a cached receipt; no native resend.
        result = self.http.request('POST', self.route(ready['runId']), value, expected=409 if corrupt else 200)
        if corrupt:
            self.assertEqual(result['error']['code'], 'InvalidTransition')
            self.assertEqual(self.snapshot()['rows']['recording_exports'], [])
            self.assertEqual(self.snapshot()['rows']['recording_export_intents'][0][6], 'unknown')
        else:
            self.assertEqual(result['completeness'], 'partial')
            response = self.response_bytes()
            self.assertEqual(self.http.request('POST', self.route(ready['runId']), value), result)
            self.assertEqual(self.response_bytes(), response)
            self.download(result)
        self.assertEqual(self.native_bytes(), before)

    def test_files_recovery(self) -> None:
        # Given native files before public index; when checkpoint fails; then restart reconciles.
        self.interrupted_export(False)

    def test_corrupt_recovery(self) -> None:
        # Given interrupted files then explicit negative tamper; when recovered; then unknown.
        self.interrupted_export(True)

    def test_lost_ack(self) -> None:
        self.launch('lost_ack')
        # Given real native initial capture; when actual ACK delivery is lost before confirmation.
        unknown = self.http.wait(self.http.submit()['runId'], {'unknown', 'ready'})
        self.assertEqual(unknown['state'], 'unknown')
        self.assertEqual(unknown['cleanup']['activeAfterCleanup'], 0)
        directory = self.http.service.store / unknown['runId'] / 'recording-v2'
        self.assertTrue(list(directory.rglob('*.S')))
        self.assertEqual(list(directory.rglob('*.NACK')), [])
        self.close_service(self.http.service)
        before = self.native_bytes()
        self.http.service = self.http.start()
        recovery = self.http.request('POST', self.route(unknown['runId']) + '/reconcile', {})
        # Then uncertain originals stay pending; no auto ACK resend or solver launch occurs.
        self.assertTrue(recovery['unresolved'])
        self.assertFalse(recovery['nativeLaunched'])
        with closing(sqlite3.connect(self.http.service.store / 'workbench-records-v1.sqlite3')) as db:
            committed, confirmed, pending, journal = db.execute('SELECT committed,confirmed,pending,journal FROM runs WHERE run=?', (unknown['runId'],)).fetchone()
        self.assertEqual((committed, confirmed), (0, None))
        self.assertIsNotNone(pending)
        with closing(sqlite3.connect(directory / 'recording-v2.sqlite3')) as db:
            self.assertEqual(db.execute('SELECT confirmed,NACK FROM batches').fetchall(), [(0, None)])
        value = {'apiVersion': 'workbench-export-v1', 'kind': 'nativeExport', 'runId': unknown['runId'],
            'generation': 1, 'sideId': 'A', 'expectedAcceptedStep': 0, 'expectedCommandSequence': 0,
            'expectedJournalSha256': journal, 'idempotencyKey': 'uncertain-ack'}
        self.assertEqual(self.http.request('POST', self.route(unknown['runId']), value, expected=507)['error']['code'], 'RecordingFailed')
        self.assertEqual(self.native_bytes(), before)

    def test_reset_cache(self) -> None:
        self.launch()
        ready = self.ready()
        context = self.http.request('GET', self.route(ready['runId']))
        value = self.intent(context)
        receipt = self.http.request('POST', self.route(ready['runId']), value)
        response = self.response_bytes()
        # When the actual same worker resets and the service subsequently restarts.
        reset = self.http.command(ready, 'reset', 1)
        self.assertEqual(reset['status']['generation'], 2)
        self.assertEqual(self.http.request('POST', self.route(ready['runId']), value), receipt)
        self.assertEqual(self.response_bytes(), response)
        stale = dict(value, idempotencyKey='new-intent-old-generation')
        self.http.request('POST', self.route(ready['runId']), stale, expected=409)
        self.close_service(self.http.service)
        before = self.native_bytes()
        self.http.service = self.http.start()
        # Then the exact historical success survives, never masquerading as generation2.
        self.assertEqual(self.http.request('POST', self.route(ready['runId']), value), receipt)
        self.assertEqual(self.response_bytes(), response)
        self.assertEqual(receipt['generation'], 1)
        self.assertEqual(self.native_bytes(), before)


def fault_service() -> None:
    """Child-only faults at existing Store checkpoints and native ACK receive seam."""
    from tools.workbench_service import application as app
    from tools.workbench_service.__main__ import main
    from tools.workbench_service.store import Store
    from tools.mcp_lab.errors import LabError
    original = app.Worker.receive

    def receive(worker: app.Worker) -> Record:
        response = original(worker)
        if (os.environ['WB_NATIVE_EXPORT_FAULT'] == 'lost_ack' and worker.protocol == 'workbench-worker-v2'
                and response.get('kind') == 'ack'):
            (worker.directory / 'injected-lost-ack.json').write_bytes(encoded(response))
            raise LabError('recording_failed', 'Injected delivery loss after actual native ACK before ledger confirmation')
        return response

    class FaultStore(Store):
        def __init__(self, directory: Path):
            super().__init__(directory, checkpoint=self.barrier)

        def barrier(self, stage: str) -> None:
            if stage == os.environ['WB_NATIVE_EXPORT_FAULT']:
                (self.directory / 'injected-checkpoint.json').write_bytes(encoded({'stage': stage}))
                raise OSError(errno.ENOSPC, 'Injected checkpoint failure after real native files')

    app.Worker.receive = receive
    app.Store = FaultStore
    main()


if __name__ == '__main__':
    if os.environ.get('WB_EXPORT_OWNED_RUNTIME') != 'registered-owned-job':
        raise SystemExit('Registered owned runtime grant required')
    fault_service()
