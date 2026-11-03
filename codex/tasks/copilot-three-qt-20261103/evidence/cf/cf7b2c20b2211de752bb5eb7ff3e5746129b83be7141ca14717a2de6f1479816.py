from __future__ import annotations
from contextlib import closing
from dataclasses import replace
import csv
import io
import json
import math
import os
from pathlib import Path
import sqlite3
import unittest
from tools.workbench_service.recording_v2.export import Expected, Intent, boundary, publish, stage
from tools.workbench_service.recording_v2.ledger import Ledger
from tools.workbench_service.recording_v2.supplement import parse
from tools.workbench_service.recording_v2.wire import Rejected, decode, digest, encode
from tests.workbench_service.recording_v2.fixtures import BASE, fixture, initialize, rehash


class ContinuationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = BASE / 'verification' / os.environ['SUPPLEMENT_ATTEMPT'] / self._testMethodName
        self.directory.mkdir(parents=True)

    def test_originals_when_native_frames_have_crlf_and_noncanonical_whitespace(self) -> None:
        capture, input_raw, nack = fixture()
        p = json.loads(capture.payload)
        payload = (json.dumps(p, indent=1) + '\r\n  ').encode()
        s = json.loads(capture.supplement)
        s['payloadSha256'] = digest(payload)
        altered = rehash(capture, input_raw, payload, encode(s))
        native = b' \t' + json.dumps(json.loads(altered.native_batch), separators=(', ', ': ')).encode() + b'\r\n'
        public_b = (json.dumps(json.loads(altered.public_batch), indent=2) + '\n \t').encode()
        public_ack = (json.dumps(json.loads(altered.public_ack), indent=1) + '\n').encode()
        altered = replace(altered, native_batch=native, public_batch=public_b, public_ack=public_ack)
        ack = json.loads(nack)
        ack['recordingSha256'] = digest(altered.supplement)
        native_ack = b'\t' + json.dumps(ack, separators=(', ', ': ')).encode() + b'\r\n'
        ledger = Ledger(self.directory)
        ledger.initialize(altered.run, 1, input_raw)
        ledger.capture(altered)
        ledger.confirm(altered, native_ack)
        self.assertEqual(len(list(ledger.originals(altered.run, 1))), 1)
        expected = {'B': public_b, 'P': payload, 'S': altered.supplement, 'ACK': public_ack,
                    'NB': native, 'NACK': native_ack}
        observed = []
        with closing(sqlite3.connect(ledger.path)) as db:
            db.row_factory = sqlite3.Row
            row = db.execute('SELECT * FROM batches').fetchone()
            for label, raw in expected.items():
                self.assertEqual(row[label], raw)
                self.assertEqual(ledger.origin(altered.run, 1, '1.' + label).read_bytes(), raw)
                observed.append({'record': label, 'bytes': len(raw), 'sha256': digest(raw),
                                 'sqliteEqualsProducer': True, 'fileEqualsProducer': True})
        self.assertNotEqual(public_b, encode(decode(public_b)))
        (self.directory / 'byte-comparison.json').write_bytes(encode({'origin': 'software-only producer specimens, not native execution',
            'records': observed, 'nativeFraming': 'complete original CRLF frames', 'payload': 'exact decoded samplesJson UTF8 bytes'}))

    def test_types_when_a_column_descriptor_tries_to_weaken_a_numeric_cell(self) -> None:
        outcomes = []
        for index in range(7):
            capture, _, _ = fixture(index)
            for field, replacement in [('type', 'text'), ('optional', True)]:
                s = json.loads(capture.supplement)
                column = next(c for c in s['sides'][0]['columns'] if c['type'] == 'number' and c['optional'] is False)
                column[field] = replacement
                with self.subTest(index=index, field=field), self.assertRaisesRegex(Rejected, 'native-column-type-optionality'):
                    parse(encode(s), capture.payload, capture.scope)
                outcomes.append({'formatIndex': index, 'field': field, 'rejected': True})
        (self.directory / 'descriptor-rejections.json').write_bytes(encode(outcomes))

    def test_signed_zero_when_original_payload_and_csv_disagree_or_agree(self) -> None:
        capture, input_raw, _ = fixture()
        p, s = json.loads(capture.payload), json.loads(capture.supplement)
        p[0]['sides'][0]['motion']['speedMps'] = -0.0
        payload = encode(p)
        s['payloadSha256'] = digest(payload)
        scope = replace(capture.scope, payload_hash=digest(payload))
        with self.assertRaisesRegex(Rejected, 'exact-native-legacy-value'):
            parse(encode(s), payload, scope)
        fields = next(csv.reader([s['sides'][0]['rows'][0]]))
        fields[2] = '-0'
        out = io.StringIO(newline='')
        csv.writer(out, lineterminator='\n').writerow(fields)
        s['sides'][0]['rows'][0] = out.getvalue()
        exact = rehash(capture, input_raw, payload, encode(s))
        self.assertEqual(math.copysign(1, decode(exact.payload)[0]['sides'][0]['motion']['speedMps']), -1)
        self.assertEqual(parse(exact.supplement, exact.payload, scope).sides[0].rows[0], out.getvalue().encode())
        (self.directory / 'P.software.json').write_bytes(payload)
        (self.directory / 'S.software.json').write_bytes(exact.supplement)
        (self.directory / 'observable.json').write_bytes(encode({'positiveZeroRejected': True, 'negativeZeroPreserved': True}))

    def test_manual_dynamic_when_qt_status_is_missing_even_at_a_complete_boundary(self) -> None:
        capture, input_raw, nack = fixture(5)
        p, s = json.loads(capture.payload), json.loads(capture.supplement)
        # A software-only three-row completed journal containing a real class of
        # manual-step Paused record. This does not claim the worker ran it.
        last = json.loads(json.dumps(p[-1]))
        last.update(acceptedStep=2)
        last['sides'][0]['motion']['timeS'] = .002
        last['sides'][0]['extended']['fuel']['generation'] = 2
        p[-1]['status'] = 'paused'
        p.append(last)
        first_row = s['sides'][0]['rows'][-1].replace('completed', 'paused')
        last_fields = next(csv.reader([s['sides'][0]['rows'][-1]]))
        last_fields[0], last_fields[4] = '0.002', '2'
        out = io.StringIO(newline='')
        csv.writer(out, lineterminator='\n').writerow(last_fields)
        s['sides'][0]['rows'][-1] = first_row
        s['sides'][0]['rows'].append(out.getvalue())
        s.update(lastAcceptedStep=2, sampleCount=3, payloadSha256=digest(encode(p)))
        s['sides'][0]['acceptedStatuses'] = ['ready', 'paused', 'completed']
        s['sides'][0]['manifest']['csv_rows'] = 3
        request = json.loads(input_raw)
        request['timing']['durationS']['value'] = .002
        original = replace(capture, scope=replace(capture.scope, accepted=2))
        batch, public_ack, nb = map(json.loads, [original.public_batch, original.public_ack, original.native_batch])
        batch.update(acceptedStep=2, sampleCount=3)
        public_ack.update(committedStep=2)
        nb.update(acceptedStep=2, lastAcceptedStep=2, sampleCount=3, pendingSamples=3)
        original = replace(original, public_batch=encode(batch), public_ack=encode(public_ack), native_batch=encode(nb))
        altered = rehash(original, encode(request), encode(p), encode(s))
        ack = json.loads(nack)
        ack.update(acceptedStep=2, recordingSha256=digest(altered.supplement))
        ledger = Ledger(self.directory)
        ledger.initialize(altered.run, 1, encode(request))
        ledger.capture(altered)
        ledger.confirm(altered, encode(ack))
        journal = json.loads(altered.public_ack)['journalSha256']
        ledger.observe_from_actor(altered.run, 1, {'generation': 1, 'acceptedStep': 2, 'committedStep': 2,
            'confirmedStep': 2, 'lastCommandSequence': 2, 'journalSha256': journal, 'status': 'completed',
            'error': None, 'pending': None, 'resetPending': False})
        with self.assertRaisesRegex(Rejected, 'qt-pre-pause-accepted-status-missing-no-inference'):
            stage(ledger, Intent(altered.run, 'A', Expected(1, 2, 2, journal)))
        self.assertEqual(ledger.origin(altered.run, 1, '1.P').read_bytes(), altered.payload)
        self.assertEqual(list(self.directory.rglob('export-receipt.json')), [])
        (self.directory / 'gap-observation.json').write_bytes(encode({'softwareOnly': True, 'confirmedRows': 3,
            'completedBoundary': True, 'nativePausedPreserved': True, 'qtCsvRefused': True,
            'requiredProducerData': 'true pre-pause accepted status; cannot be inferred in formatter'}))
        # A distinct new-producer specimen supplies the actually captured status.
        # The refused record above remains immutable and receives no backfill.
        s['sides'][0]['acceptedStatuses'][1] = 'running'
        s['sides'][0]['rows'][1] = s['sides'][0]['rows'][1].replace(',paused,', ',running,')
        positive = replace(altered, supplement=encode(s))
        accepted = Ledger(self.directory / 'new-producer')
        accepted.initialize(positive.run, 1, encode(request))
        accepted.capture(positive)
        ack['recordingSha256'] = digest(positive.supplement)
        accepted.confirm(positive, encode(ack))
        accepted.observe_from_actor(positive.run, 1, {'generation':1,'acceptedStep':2,'committedStep':2,
            'confirmedStep':2,'lastCommandSequence':2,'journalSha256':journal,'status':'completed',
            'error':None,'pending':None,'resetPending':False})
        prepared = stage(accepted, Intent(positive.run, 'A', Expected(1,2,2,journal)))
        final = decode(prepared.template)
        final.update(csv_file='A.csv', csv_bytes=prepared.csv_bytes, csv_sha256=prepared.csv_sha256)
        target = publish(accepted, prepared, encode(final))
        self.assertEqual(accepted.origin(positive.run, 1, '1.P').read_bytes(), altered.payload)
        (self.directory / 'producer-capture-positive.json').write_bytes(encode({'softwareOnly':True,
            'trueAcceptedStatusSuppliedSeparately':True,'publicPUnchanged':True,'exportReceipt':str(target)}))

    def test_finalization_when_new_audit_event_is_native_and_publication_is_atomic(self) -> None:
        ledger, capture = initialize(self.directory)
        _, state = boundary(ledger, capture.run, 1)
        expected = Expected(1, 1, 1, state['journalSha256'])
        prepared = stage(ledger, Intent(capture.run, 'A', expected))
        manifest = decode(prepared.template)
        manifest.update(csv_file='A.csv', csv_bytes=prepared.csv_bytes, csv_sha256=prepared.csv_sha256)
        manifest['events'] = [{'sim_time_s': .001, 'accepted_step': 1, 'command': 'Pause'}]
        self.assertEqual(list((self.directory / 'exports').glob('*')), [])
        receipt = publish(ledger, prepared, encode(manifest))
        self.assertEqual(receipt.parent.parent.name, 'exports')
        self.assertFalse(prepared.directory.exists())
        self.assertEqual({p.name for p in receipt.parent.iterdir()},
                         {'A.csv', 'A.csv.manifest.json', 'manifest.native-source', 'export-receipt.json'})
        (self.directory / 'publication-observation.json').write_bytes(encode({'unpublishedStaging': True,
            'directoryCommit': True, 'completeSet': True, 'receipt': str(receipt.relative_to(BASE))}))

    def test_store_when_a_prior_candidate_schema_must_remain_unchanged(self) -> None:
        path = self.directory / 'recording-v2.sqlite3'
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript('CREATE TABLE old_records(original BLOB); PRAGMA application_id=1465008946; PRAGMA user_version=1;')
            db.execute('INSERT INTO old_records VALUES(?)', (b'old-original-no-backfill',))
        before = digest(path.read_bytes())
        with self.assertRaisesRegex(Rejected, 'store-schema-no-implicit-migration'):
            Ledger(self.directory)
        self.assertEqual(digest(path.read_bytes()), before)
        (self.directory / 'migration-refusal.json').write_bytes(encode({'schema1Refused': True,
            'beforeSha256': before, 'afterSha256': digest(path.read_bytes()), 'unchanged': True}))

    def test_native_envelopes_when_elapsed_status_or_ack_sequence_are_not_typed(self) -> None:
        outcomes = []
        for label, change in [('elapsed-bool', {'elapsedMs': True}), ('elapsed-string', {'elapsedMs': '0'}),
                              ('elapsed-overrun', {'elapsedMs': 20.01}), ('sequence-bool', {'seq': True}),
                              ('status', {'status': 'running'})]:
            capture, raw_input, _ = fixture()
            native = json.loads(capture.native_batch)
            native.update(change)
            ledger = Ledger(self.directory / label)
            ledger.initialize(capture.run, 1, raw_input)
            with self.subTest(label=label), self.assertRaises(Rejected):
                ledger.capture(replace(capture, native_batch=encode(native)))
            outcomes.append({'case': label, 'rejected': True})
        for label, change in [('ack-status', {'status': 'running'}), ('ack-sequence', {'seq': 1})]:
            capture, raw_input, nack = fixture()
            ledger = Ledger(self.directory / label)
            ledger.initialize(capture.run, 1, raw_input)
            ledger.capture(capture)
            ack = json.loads(nack)
            ack.update(change)
            with self.subTest(label=label), self.assertRaises(Rejected):
                ledger.confirm(capture, encode(ack))
            outcomes.append({'case': label, 'rejected': True})
        (self.directory / 'typed-envelope-rejections.json').write_bytes(encode(outcomes))
