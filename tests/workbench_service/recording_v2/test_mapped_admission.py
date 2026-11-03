"""Admission at the real actor/HTTP seam; owned software pipe, never native launch."""
from __future__ import annotations

from email.message import Message
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.workbench_service.recording_v2.fixtures import BASE, actor_fixture, prefix_fixture
from tools.workbench_service.application import Application
from tools.workbench_service.contracts import Record, encoded
from tools.workbench_service.http_api import Handler
from tools.workbench_service.recording_v2.bridge import RecordingBridge
from tools.workbench_service.recording_v2.wire import digest


class MappedAdmissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = BASE / 'verification' / os.environ['SUPPLEMENT_ATTEMPT'] / self._testMethodName
        self.directory.mkdir(parents=True)

    def route(self, app: Application, method: str, run: str, body: bytes = b'') -> tuple[int, Record]:
        """Use the actual response/error serializer without a listener or connection."""
        handler = Handler.__new__(Handler)
        handler.command, handler.path = method, '/api/v1/runs/' + run + '/exports'
        handler.server = SimpleNamespace(application=app, authority='127.0.0.1:1',
            origin='http://127.0.0.1:1', token='software-only')
        handler.headers = Message()
        for key, value in {'Host': '127.0.0.1:1', 'Origin': 'http://127.0.0.1:1',
                'Authorization': 'Bearer software-only', 'Content-Type': 'application/json',
                'Content-Length': str(len(body))}.items():
            handler.headers[key] = value
        handler.rfile, handler.wfile = io.BytesIO(body), io.BytesIO()
        handler.body_consumed = True
        statuses: list[int] = []
        handler.send_response = statuses.append
        handler.send_header = lambda *_args: None
        handler.end_headers = lambda: None
        handler._handle()
        return statuses[0], json.loads(handler.wfile.getvalue())

    def intent(self, app: Application, run: str, key: str = 'mapped-regression') -> Record:
        """Take CAS fields from actual recorded public rows, independent of eligibility."""
        with app.store.connect() as db:
            row = app.store.run(db, (run, 1))
        return {'apiVersion': 'workbench-export-v1', 'kind': 'nativeExport', 'runId': run,
            'generation': 1, 'sideId': 'A', 'expectedAcceptedStep': 1, 'expectedCommandSequence': 1,
            'expectedJournalSha256': row['journal'], 'idempotencyKey': key}

    def snapshot(self, app: Application) -> Record:
        """Capture original files, durable intent/export rows and pipe calls."""
        with app.store.connect() as db:
            rows = {table: [list(row) for row in db.execute('SELECT * FROM ' + table)]
                for table in ('recording_export_intents', 'recording_exports', 'recording_export_files')}
        serial = {k: [[value.hex() if isinstance(value, bytes) else value for value in row]
                      for row in values] for k, values in rows.items()}
        return {'rows': serial, 'files': {str(p.relative_to(app.directory)): digest(p.read_bytes())
            for p in app.directory.rglob('*') if p.is_file() and p.suffix not in ('.sqlite3', '-wal', '-shm')},
            'pipeCalls': list(app.worker.calls)}

    def save(self, name: str, value: Record) -> None:
        (self.directory / name).write_bytes(encoded(value))

    def test_context_when_historical_mapped_identity_is_extended(self) -> None:
        # Given the actual reviewed mapped fixture, not an identity.model proxy.
        app, capture = actor_fixture(self.directory / 'actor', index=4)
        before = self.snapshot(app)
        # When the real public context handler responds.
        status, context = self.route(app, 'GET', capture.run)
        self.save('context.json', {'httpStatus': status, 'context': context, 'before': before,
            'after': self.snapshot(app)})
        # Then the original mapped format is ineligible without side effects.
        self.assertEqual(status, 200)
        self.assertEqual(context['identity']['model'], 'extended')
        self.assertEqual(context['identity']['modelVersion'], 'assumed-fixed-split-slip-thermal-aeromap-v0.5')
        self.assertIs(context['eligible'], False)
        self.assertTrue(context['reason'])
        self.assertEqual(self.snapshot(app), before)

    def test_create_when_historical_mapped_identity_has_no_approved_route(self) -> None:
        # Given a fully confirmed mapped recording and a valid public request.
        app, capture = actor_fixture(self.directory / 'actor', index=4)
        value, before = self.intent(app, capture.run), self.snapshot(app)
        # When create reaches the real public handler.
        status, response = self.route(app, 'POST', capture.run, encoded(value))
        after = self.snapshot(app)
        self.save('create.json', {'httpStatus': status, 'request': value, 'response': response,
            'before': before, 'after': after})
        # Then admission refuses before any cache link, reservation or pipe call.
        self.assertEqual(status, 422)
        self.assertEqual(response['error']['code'], 'UnsupportedCombination')
        self.assertEqual(response['error']['pointer'], '/domain/mappedAero')
        self.assertEqual(after, before)

    def seed_historical_receipt(self, app: Application, run: str, value: Record) -> None:
        """Build original bytes at the private seam and seed pre-policy public rows.

        This is a historical cache specimen, never an approved mapped route.
        No admission helper or browser authority flag is mocked.
        """
        ledger = app.exports.ledger(run)
        boundary = app.exports.observe(app._job(run), ledger)
        export_id = app.exports.storage.reserve(value, boundary)
        path = Path(RecordingBridge(ledger).export(app.worker, encoded(value), export_id))
        native = json.loads(path.read_bytes())
        receipt = {'apiVersion': 'workbench-export-v1', 'kind': 'nativeExportReceipt', 'runId': run,
            'generation': 1, 'sideId': 'A', 'exportId': export_id, 'acceptedStep': 1, 'commandSequence': 1,
            'journalSha256': value['expectedJournalSha256'], 'boundarySha256': native['boundarySha256'],
            'completeness': native['completeness'], 'scientificStatus': 'unvalidated', 'artifacts': []}
        with app.store.connect(transaction=True) as db:
            db.execute('INSERT INTO recording_exports VALUES(?,?,?,?,?)', (run, 1, export_id, 'A', encoded(receipt)))
            db.execute("UPDATE recording_export_intents SET state='ready',response=? WHERE id=?", (encoded(receipt), export_id))

    def test_replay_when_historical_mapped_ready_intent_exists(self) -> None:
        # Given genuine mapped artifact bytes plus a pre-policy ready intent.
        app, capture = actor_fixture(self.directory / 'actor', index=4)
        value = self.intent(app, capture.run)
        self.seed_historical_receipt(app, capture.run, value)
        before = self.snapshot(app)
        # When the exact idempotency key is replayed.
        status, response = self.route(app, 'POST', capture.run, encoded(value))
        after = self.snapshot(app)
        self.save('replay.json', {'httpStatus': status, 'response': response, 'before': before, 'after': after})
        # Then cached success is refused and immutable history stays intact.
        self.assertEqual(status, 422)
        self.assertEqual(response['error']['code'], 'UnsupportedCombination')
        self.assertEqual(after, before)

    def test_link_when_historical_mapped_receipt_exists_for_new_key(self) -> None:
        # Given an existing mapped export at the same boundary.
        app, capture = actor_fixture(self.directory / 'actor', index=4)
        value = self.intent(app, capture.run)
        self.seed_historical_receipt(app, capture.run, value)
        value['idempotencyKey'] = 'new-key-same-recording'
        before = self.snapshot(app)
        # When a new key would otherwise link the historical receipt.
        status, response = self.route(app, 'POST', capture.run, encoded(value))
        after = self.snapshot(app)
        self.save('link.json', {'httpStatus': status, 'response': response, 'before': before, 'after': after})
        # Then no second intent, artifact or worker call is produced.
        self.assertEqual(status, 422)
        self.assertEqual(response['error']['code'], 'UnsupportedCombination')
        self.assertEqual(after, before)

    def test_context_when_frozen_domain_is_unproven(self) -> None:
        # Given a new software specimen with mismatched public/private raw input.
        app, capture = actor_fixture(self.directory / 'actor', index=4)
        with app.store.connect(transaction=True) as db:
            raw = app._input(capture.run)
            db.execute('UPDATE runs SET raw=? WHERE run=?', (raw + b' ', capture.run))
        before = self.snapshot(app)
        # When context assesses domain proof (without rewriting any source history).
        status, context = self.route(app, 'GET', capture.run)
        self.save('unproven-context.json', {'httpStatus': status, 'context': context,
            'before': before, 'after': self.snapshot(app)})
        # Then the UI receives ineligible with the typed failure, never eligibility.
        self.assertEqual(status, 200)
        self.assertIs(context['eligible'], False)
        self.assertIn('HashMismatch', context['reason'])
        self.assertEqual(self.snapshot(app), before)

    def test_request_when_recorded_domain_bytes_are_missing(self) -> None:
        # Given a copied software recording whose original supplement is absent.
        app, capture = actor_fixture(self.directory / 'actor', index=4)
        ledger = app.exports.ledger(capture.run)
        ledger.origin(capture.run, 1, '1.S').unlink()
        value, before = self.intent(app, capture.run), self.snapshot(app)
        # When a request attempts admission without original domain evidence.
        status, response = self.route(app, 'POST', capture.run, encoded(value))
        after = self.snapshot(app)
        self.save('missing-domain.json', {'httpStatus': status, 'response': response, 'before': before, 'after': after})
        # Then the failure is typed and no native work or intent is created.
        self.assertEqual(response['kind'], 'error')
        self.assertEqual(response['error']['code'], 'RecordingFailed')
        self.assertEqual(after, before)

    def test_unmapped_when_extended_export_and_idempotency_remain_available(self) -> None:
        # Given a fully confirmed nonmapped extended control.
        app, capture = actor_fixture(self.directory / 'actor', index=2)
        # When normal context/create/replay traverse the actual handlers.
        status, context = self.route(app, 'GET', capture.run)
        value = self.intent(app, capture.run)
        created_status, receipt = self.route(app, 'POST', capture.run, encoded(value))
        before_replay = self.snapshot(app)
        replay_status, replay = self.route(app, 'POST', capture.run, encoded(value))
        self.save('unmapped.json', {'contextStatus': status, 'context': context, 'createStatus': created_status,
            'receipt': receipt, 'replayStatus': replay_status, 'replay': replay, 'after': self.snapshot(app)})
        # Then existing complete export and idempotency semantics are preserved.
        self.assertTrue(context['eligible'])
        self.assertEqual((status, created_status, replay_status), (200, 200, 200))
        self.assertEqual(receipt['completeness'], 'complete')
        self.assertEqual(replay, receipt)
        self.assertEqual(self.snapshot(app), before_replay)

    def test_dynamic_when_original_boundary_is_not_completed(self) -> None:
        # Given the existing paused dynamic specimen, installed only for construction.
        specimen = prefix_fixture(5)
        with patch('tests.workbench_service.recording_v2.fixtures.fixture', return_value=specimen):
            app, capture = actor_fixture(self.directory / 'actor', index=5)
        job = app._job(capture.run)
        job['state'] = job['status']['status'] = 'paused'
        with app.store.connect(transaction=True) as db:
            db.execute('UPDATE application_jobs SET state=?,observation=? WHERE id=?', ('paused', encoded(job), capture.run))
        before = self.snapshot(app)
        # When context and create inspect the real paused recording.
        status, context = self.route(app, 'GET', capture.run)
        request_status, response = self.route(app, 'POST', capture.run, encoded(self.intent(app, capture.run)))
        self.save('dynamic.json', {'httpStatus': status, 'context': context, 'requestStatus': request_status,
            'response': response, 'before': before, 'after': self.snapshot(app)})
        # Then the existing dynamic-before-Completed refusal remains.
        self.assertEqual(status, 200)
        self.assertIs(context['eligible'], False)
        self.assertEqual(response['error']['code'], 'InvalidTransition')
        self.assertEqual(self.snapshot(app), before)
