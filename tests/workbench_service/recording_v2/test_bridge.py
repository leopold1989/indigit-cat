from __future__ import annotations
from dataclasses import replace
import json
import os
from pathlib import Path
import unittest
from tools.workbench_service.recording_v2.bridge import RecordingBridge
from tools.workbench_service.recording_v2.ledger import Capture, Ledger
from tools.workbench_service.recording_v2.wire import Json, Rejected, decode, digest, encode
from tests.workbench_service.recording_v2.fixtures import BASE, fixture, pages, actor_fixture
from tools.workbench_service.contracts import ContractError
import base64
from email.message import Message
import io
from types import SimpleNamespace


class PipeFixture:
    """Mutable in-memory pipe fake; never launches a native process or opens a socket."""
    def __init__(self, capture: Capture):
        self.capture = capture
        self.session_id = capture.scope.session
        self.last_raw = capture.native_batch
        self.calls = []
        self.checks = 0
        self.receipt = {'cleanupConfirmed':True, 'activeAfterCleanup':0, 'softwareFixture':True}
        self.closed = False

    def check(self) -> None:
        self.checks += 1

    def check_export_progress(self) -> None:
        self.check()

    def call(self, operation: str, fields: dict[str, Json] | None = None) -> dict[str, Json]:  # noqa: DICT_OK — pipe fake
        fields = fields or {}
        self.calls.append({'op': operation, 'fields': fields})
        if operation == 'recording':
            wire = pages(self.capture.supplement, self.capture.scope)
            self.last_raw = wire[fields['offset'] // 65536]
        elif operation == 'manifest':
            value = json.loads(self.capture.supplement)['sides'][0]['manifest']
            value.update(csv_file=fields['csvFile'], csv_bytes=fields['csvBytes'], csv_sha256=fields['csvSha256'])
            raw = encode(value)
            self.last_raw = encode({'protocol': 'workbench-worker-v2', 'sessionId': self.session_id, 'seq': len(self.calls) + 1,
                'kind': 'manifest', 'status': 'completed', 'generation': 1, 'acceptedStep': 1, 'pendingSamples': 0, 'durable': False,
                'scientificStatus': 'unvalidated', 'format': 'qt-csv-manifest-1', 'sideId': 'A', 'csvSha256': fields['csvSha256'],
                'csvBytes': fields['csvBytes'], 'offset': fields['offset'], 'nextOffset': None, 'totalBytes': len(raw),
                'manifestSha256': digest(raw), 'dataHex': raw.hex()})
        elif operation == 'close':
            self.last_raw = encode({'protocol':'workbench-worker-v2','sessionId':self.session_id,'seq':len(self.calls)+1,
                'kind':'closed','status':'completed','generation':1,'acceptedStep':1,'pendingSamples':0,'durable':False,
                'scientificStatus':'unvalidated'})
        else:
            raise AssertionError('No solver operation permitted in export fixture')
        return json.loads(self.last_raw)

    def __exit__(self, *_exc) -> None:
        self.closed = True


class BridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = BASE / 'verification' / os.environ['SUPPLEMENT_ATTEMPT'] / self._testMethodName
        self.directory.mkdir(parents=True)

    def test_numeric_api_when_capture_ack_and_native_manifest_are_bound(self) -> None:
        # Given an owner-side pipe fixture and actual SQLite/filesystem adapters.
        capture, raw_input, nack = fixture()
        ledger, pipe = Ledger(self.directory), PipeFixture(capture)
        ledger.initialize(capture.run, 1, raw_input)
        bridge = RecordingBridge(ledger)
        # When the private API captures before ACK, confirms and exports via bounded native pages.
        recorded = bridge.before_ack(pipe, replace(capture, supplement=b''))
        pipe.last_raw = nack
        bridge.after_ack(recorded, pipe)
        journal = json.loads(capture.public_ack)['journalSha256']
        ledger.observe_from_actor(capture.run, 1, {'generation': 1, 'acceptedStep': 1, 'committedStep': 1,
            'confirmedStep': 1, 'lastCommandSequence': 1, 'journalSha256': journal, 'status': 'completed',
            'error': None, 'pending': None, 'resetPending': False})
        request = encode({'apiVersion': 'workbench-export-v1', 'kind': 'nativeExport', 'runId': capture.run, 'generation': 1,
            'sideId': 'A', 'expectedAcceptedStep': 1, 'expectedCommandSequence': 1, 'expectedJournalSha256': journal,
            'idempotencyKey': 'software-only-export-intent'})
        receipt = Path(bridge.export(pipe, request))
        # Then actual numeric CSV/manifest bytes exist and no physics command or package label substitutes.
        self.assertEqual((receipt.parent / 'A.csv').read_bytes(), (json.loads(capture.supplement)['sides'][0]['header'] + ''.join(json.loads(capture.supplement)['sides'][0]['rows'])).encode())
        self.assertTrue((receipt.parent / 'A.csv.manifest.json').stat().st_size > 0)
        self.assertEqual({c['op'] for c in pipe.calls}, {'recording', 'manifest'})
        self.assertGreater(pipe.checks, 3)
        (self.directory / 'request.json').write_bytes(request)
        (self.directory / 'pipe-calls.json').write_bytes(encode(pipe.calls))

    def test_authority_flags_when_untrusted_api_requests_try_to_promote_state(self) -> None:
        # Given an API body without access to owner-side captures or state writes.
        capture, _, _ = fixture()
        ledger, pipe = Ledger(self.directory), PipeFixture(capture)
        bridge = RecordingBridge(ledger)
        request = {'apiVersion': 'workbench-export-v1', 'kind': 'nativeExport', 'runId': capture.run, 'generation': 1,
            'sideId': 'A', 'expectedAcceptedStep': 1, 'expectedCommandSequence': 1, 'expectedJournalSha256': '0' * 64,
            'idempotencyKey': 'software-intent'}
        for field in ['complete', 'nativeApproved', 'stable', 'scientificStatus']:
            copy = dict(request, **{field: True})
            # When a caller supplies an extra authority claim.
            with self.subTest(field=field), self.assertRaises(Rejected):
                bridge.export(pipe, encode(copy))
        # Then no native request is issued.
        self.assertEqual(pipe.calls, [])
        (self.directory / 'rejected-flags.json').write_bytes(encode(['complete', 'nativeApproved', 'stable', 'scientificStatus']))

    def test_native_ack_when_supplement_hash_is_wrong(self) -> None:
        # Given a committed but unconfirmed supplement and original native B/P.
        capture, raw_input, nack = fixture()
        ledger = Ledger(self.directory)
        ledger.initialize(capture.run, 1, raw_input)
        ledger.capture(capture)
        altered = json.loads(nack)
        altered['recordingSha256'] = '0' * 64
        # When an ACK confirms another supplement hash.
        with self.assertRaisesRegex(Rejected, 'native-ACK-binding'):
            ledger.confirm(capture, encode(altered))
        # Then the unconfirmed prefix remains, with originals retained.
        with self.assertRaises(Rejected):
            list(ledger.originals(capture.run, 1))
        (self.directory / 'wrong-native-ack.json').write_bytes(encode(altered))

    def route(self, app, method: str, path: str, body: bytes = b''):
        from tools.workbench_service.http_api import Handler
        handler = Handler.__new__(Handler)
        handler.command, handler.path = method, path
        handler.server = SimpleNamespace(application=app, authority='127.0.0.1:1', origin='http://127.0.0.1:1', token='software-only')
        handler.headers = Message()
        for key, value in {'Host':'127.0.0.1:1', 'Origin':'http://127.0.0.1:1', 'Authorization':'Bearer software-only',
                           'Content-Type':'application/json','Content-Length':str(len(body))}.items():
            handler.headers[key] = value
        handler.rfile = io.BytesIO(body)
        return handler._route()

    def intent(self, context, key='user-export'):
        return {k: context[k] for k in ['runId','generation','expectedAcceptedStep','expectedCommandSequence','expectedJournalSha256']} | {
            'apiVersion':'workbench-export-v1','kind':'nativeExport','sideId':'A','idempotencyKey':key}

    def test_actor_http_when_real_export_idempotency_and_multi_page_bytes_are_delivered(self) -> None:
        app, capture = actor_fixture(self.directory, padding=70000)
        route = '/api/v1/runs/' + capture.run + '/exports'
        context = self.route(app, 'GET', route)
        value = self.intent(context)
        result = self.route(app, 'POST', route, encode(value))
        calls = len(app.worker.calls)
        self.assertEqual(self.route(app, 'POST', route, encode(value)), result)
        self.assertEqual(len(app.worker.calls), calls)
        self.assertEqual(self.route(app, 'GET', route + '/' + result['exportId']), result)
        self.assertEqual(result['completeness'], 'complete')
        ref = result['artifacts'][0]
        chunks, offset = [], 0
        while True:
            page = self.route(app, 'GET', '/api/v1/runs/' + capture.run + '/artifacts/' + ref['artifactId'] + '?offset=' + str(offset) + '&limit=65536')
            self.assertEqual((page['runId'], page['generation'], page['exportId'], page['sha256']),
                             (capture.run, 1, result['exportId'], ref['sha256']))
            chunk = base64.b64decode(page['data'], validate=True)
            self.assertLessEqual(len(chunk), 65536)
            (self.directory / ('page-' + str(offset) + '.json')).write_bytes(encode(page))
            chunks.append(chunk)
            offset += len(chunk)
            if page['nextOffset'] is None:
                break
            self.assertEqual(page['nextOffset'], offset)
        downloaded = b''.join(chunks)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(digest(downloaded), ref['sha256'])
        self.assertEqual(len(downloaded), ref['bytes'])
        (self.directory / 'download.csv').write_bytes(downloaded)
        for name, obj in [('context',context),('request',value),('receipt',result)]:
            (self.directory / (name + '.json')).write_bytes(encode(obj))
        from jsonschema import Draft202012Validator
        from tools.workbench_service.contracts import SCHEMA
        for name, obj in [('nativeExportContext',context),('nativeExportRequest',value),('nativeExportReceipt',result),('nativeExportPage',page)]:
            Draft202012Validator(SCHEMA).evolve(schema={'$ref':'#/$defs/' + name}).validate(obj)
        with self.assertRaises(ContractError):
            self.route(app, 'POST', route, encode(dict(value, sideId='B')))
        target = self.directory / capture.run / 'recording-v2/exports' / result['exportId'] / 'A.csv'
        raw = target.read_bytes()
        target.write_bytes(raw[:-1] + b'x')
        with self.assertRaisesRegex(ContractError, 'Immutable file identity changed'):
            self.route(app, 'GET', '/api/v1/runs/' + capture.run + '/artifacts/' + ref['artifactId'] + '?offset=0&limit=65536')

    def test_actor_export_when_reset_is_queued_or_cas_or_authority_flags_are_wrong(self) -> None:
        from tools.workbench_service.application import Call
        from concurrent.futures import Future
        app, capture = actor_fixture(self.directory)
        value = self.intent(app.exports.context(capture.run))
        for key, new in [('generation',True), ('expectedAcceptedStep',2), ('expectedCommandSequence',2), ('complete',True)]:
            with self.subTest(key=key), self.assertRaises((ContractError, Rejected)):
                app.invoke('export', capture.run, encode(dict(value, **{key:new})))
        app.calls.put(Call('command', capture.run, b'{}', Future()))
        with self.assertRaisesRegex(ContractError, 'Queued command/reset'):
            app.invoke('export', capture.run, encode(value))
        self.assertEqual(app.worker.calls, [])
        (self.directory / 'refusals.json').write_bytes(encode({'casAuthorityAndQueuedResetRefused':True,'nativeCalls':0}))

    def test_actor_recovery_when_files_commit_before_index_or_ack_is_missing(self) -> None:
        app, capture = actor_fixture(self.directory / 'files')
        value = self.intent(app.exports.context(capture.run))
        def fault(stage: str) -> None:
            if stage == 'export_after_files':
                raise OSError('injected after directory commit before public export index')
        app.store.checkpoint = fault
        with self.assertRaises(OSError):
            app.invoke('export', capture.run, encode(value))
        native_calls = len(app.worker.calls)
        app.store.checkpoint = lambda stage: None
        app.active, app.worker = None, None
        recovered = app.invoke('exportRecover', capture.run, b'{}')
        receipt = app.invoke('export', capture.run, encode(value))
        self.assertEqual(receipt['kind'], 'nativeExportReceipt')
        self.assertEqual(native_calls, 1)
        other, pending = actor_fixture(self.directory / 'lost-ack', confirm=False)
        other.active, other.worker = None, None
        unresolved = other.invoke('exportRecover', pending.run, b'{}')
        with other.store.connect() as db:
            row = other.store.run(db, (pending.run, 1))
            self.assertIsNotNone(row['pending'])
            self.assertIsNone(row['confirmed'])
        self.assertTrue(unresolved['unresolved'])
        (self.directory / 'recovery.json').write_bytes(encode({'completeFileSetReconciled':recovered,
            'missingAckPreserved':unresolved,'recoveredReceipt':receipt,'nativeRelaunched':False}))

    def test_completed_when_native_finalizer_is_captured_before_worker_close(self) -> None:
        app, capture = actor_fixture(self.directory)
        pipe = app.worker
        app._finish(app._job(capture.run), 'completed')
        self.assertEqual([v['op'] for v in pipe.calls], ['manifest','close'])
        self.assertIsNone(app.worker)
        self.assertTrue(pipe.closed)
        context = app.exports.context(capture.run)
        result = app.invoke('export', capture.run, encode(self.intent(context, 'after-close-download')))
        self.assertEqual(result['completeness'], 'complete')
        self.assertEqual(len(pipe.calls), 2)
        (self.directory / 'completed-before-close.json').write_bytes(encode({'operations':pipe.calls,
            'laterExport':result,'solverRelaunched':False,'scope':'real actor finalization/real stores, software-only pipe'}))

    def test_finalizer_only_services_head_status_before_the_package_is_sealed(self) -> None:
        from concurrent.futures import Future
        from tools.workbench_service.application import Call
        app, capture = actor_fixture(self.directory)
        first = Call('status', capture.run, b'', Future())
        foreign = Call('status', 'another-run', b'', Future())
        reset = Call('command', capture.run, b'{}', Future())
        last = Call('status', capture.run, b'', Future())
        for call in (foreign, first, reset, last):
            app.calls.put(call)
        finalizing = app._job(capture.run)
        finalizing['replay'] = {'result': 'pass'}
        app._answer_finalizing_status(finalizing)
        self.assertFalse(first.future.done())
        self.assertFalse(foreign.future.done())
        self.assertIs(app.calls.get_nowait(), foreign)
        app._finish(finalizing, 'completed')
        interim = first.future.result(timeout=0)
        self.assertEqual((interim['state'], interim['status']['status'], interim['status']['recordingStatus']),
                         ('running', 'running', 'recording'))
        self.assertEqual((interim['status']['acceptedStep'], interim['status']['committedStep']), (1, 1))
        self.assertIsNone(interim['status']['seal'])
        self.assertIsNone(interim['replay'])
        self.assertEqual(interim['artifacts'], [])
        self.assertEqual([app.calls.get_nowait(), app.calls.get_nowait()], [reset, last])
        self.assertFalse(last.future.done())
        completed = app._job(capture.run)
        self.assertEqual((completed['state'], completed['status']['recordingStatus']), ('completed', 'sealed'))
        self.assertTrue((app.directory / completed['packageName']).is_file())
        (self.directory / 'status-publication.json').write_bytes(encode({'interim': interim, 'completed': completed}))
