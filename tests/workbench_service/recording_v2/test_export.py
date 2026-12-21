from __future__ import annotations
from contextlib import closing
from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import unittest
from tools.workbench_service.recording_v2.export import Expected, Intent, boundary, publish, stage
from tools.workbench_service.recording_v2.ledger import Ledger
from tools.workbench_service.recording_v2.supplement import parse
from tools.workbench_service.recording_v2.wire import Rejected, decode, digest, encode, storage_bytes
from tests.workbench_service.recording_v2.fixtures import BASE, fixture, initialize, prefix_fixture, rehash


class ExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = BASE / 'verification' / os.environ['SUPPLEMENT_ATTEMPT'] / self._testMethodName
        self.directory.mkdir(parents=True)

    def expected(self, ledger: Ledger, run: str = 'software-run') -> Expected:
        _, value = boundary(ledger, run, 1)
        return Expected(1, value['acceptedStep'], value['lastCommandSequence'], value['journalSha256'])

    def test_actual_csv_and_manifest_bytes_when_each_source_format_is_serialized(self) -> None:
        # Given full-column software-only specimens across all seven format identities and both demo powertrains.
        cases = [(i, power) for i in range(5) for power in ['electric', 'combustion']] + [(5, 'combustion'), (6, 'combustion')]
        receipts = []
        for index, power in cases:
            with self.subTest(index=index, power=power):
                ledger, capture = initialize(self.directory / f'{index}-{power}', index, power)
                prepared = stage(ledger, Intent(capture.run, 'A', self.expected(ledger)))
                manifest = decode(prepared.template)
                manifest.update(csv_file='A.csv', csv_bytes=prepared.csv_bytes, csv_sha256=prepared.csv_sha256)
                if index >= 5:
                    manifest['csv_rows'] = 2
                native_fixture = encode(manifest)
                # When actual CSV and manifest files, not package labels, are published.
                target = publish(ledger, prepared, native_fixture)
                # Then every formatted byte and the manifest hash match independent fixture bytes.
                side = json.loads(capture.supplement)['sides'][0]
                expected_csv = (side['header'] + ''.join(side['rows'])).encode()
                self.assertEqual((target.parent / 'A.csv').read_bytes(), expected_csv)
                self.assertEqual((target.parent / 'A.csv.manifest.json').read_bytes(), native_fixture)
                self.assertEqual(json.loads(target.read_bytes())['csvSha256'], digest(expected_csv))
                receipts.append(str(target.relative_to(BASE)))
        (self.directory / 'case-artifacts.json').write_text(json.dumps(receipts, indent=2), encoding='utf-8')

    def test_types_when_native_motion_changes_to_bool_string_null_or_missing(self) -> None:
        # Given matching-hash software tamper copies at the semantic admission boundary.
        outcomes = []
        for label, value in [('bool', False), ('string', '0'), ('null', None), ('missing', None)]:
            capture, raw_input, _ = fixture()
            p, s = json.loads(capture.payload), json.loads(capture.supplement)
            p[0]['sides'][0]['motion']['speedMps'] = value
            if label == 'missing':
                del p[0]['sides'][0]['motion']['speedMps']
            payload = encode(p)
            s['payloadSha256'] = digest(payload)
            altered = rehash(capture, raw_input, payload, encode(s))
            ledger = Ledger(self.directory / label)
            ledger.initialize(capture.run, 1, raw_input)
            # When semantic validation sees invalid numbers, despite matching P hash.
            with self.assertRaises(Rejected) as caught:
                ledger.capture(altered)
            # Then raw invalid bytes remain evidence, and no batch/semantic ACK is admitted.
            self.assertEqual(ledger.origin(capture.run, 1, '1.P').read_bytes(), payload)
            with closing(sqlite3.connect(ledger.path)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0], 0)
            outcomes.append({'case': label, 'rejected': caught.exception.field})
        (self.directory / 'observations.json').write_bytes(encode(outcomes))

    def test_zero_when_valid_numeric_data_is_present(self) -> None:
        # Given an actual numeric zero in a full, correctly bound software fixture.
        ledger, capture = initialize(self.directory)
        # When the original semantic data is parsed and staged.
        parsed = parse(capture.supplement, capture.payload, capture.scope)
        target = stage(ledger, Intent(capture.run, 'A', self.expected(ledger)))
        # Then the zero remains in original P and CSV, without a missing-value substitution.
        self.assertIs(type(json.loads(capture.payload)[0]['sides'][0]['motion']['speedMps']), int)
        self.assertEqual(target.rows, 2)
        self.assertEqual(len(parsed.sides[0].columns), 18)

    def test_metadata_when_unit_frame_point_or_source_definition_changes(self) -> None:
        # Given independently rehashed P mutations while H metadata remains native-original.
        for field in ['unit', 'frame', 'point', 'meaning']:
            capture, _, _ = fixture()
            payload = json.loads(capture.payload)
            payload[0]['sides'][0]['quantities'][0][field] = 'changed'
            raw = encode(payload)
            sup = json.loads(capture.supplement)
            sup['payloadSha256'] = digest(raw)
            # When the semantic source definition contradicts its native H.
            with self.subTest(field=field), self.assertRaises(Rejected):
                parse(encode(sup), raw, replace(capture.scope, payload_hash=digest(raw)))
        # Then no guessed replacement metadata is published.
        (self.directory / 'rejected-fields.json').write_bytes(encode(['unit', 'frame', 'point', 'meaning']))

    def test_database_tamper_when_all_caller_hashes_are_recomputed(self) -> None:
        # Given retained native-origin copies independent of SQLite's projected export rows.
        ledger, capture = initialize(self.directory)
        altered = json.loads(capture.supplement)
        altered['sides'][0]['rows'][0] = altered['sides'][0]['rows'][0].replace('0.0', '-0.0', 1)
        raw = encode(altered)
        with closing(sqlite3.connect(ledger.path)) as db, db:
            db.execute('UPDATE batches SET S=?', (raw,))
        # When a valid, rehashed-looking source copy is exported.
        with self.assertRaisesRegex(Rejected, 'native-origin-byte-mismatch'):
            stage(ledger, Intent(capture.run, 'A', self.expected(ledger)))
        # Then immutable original S remains separate and no complete receipt exists.
        self.assertEqual(ledger.origin(capture.run, 1, '1.S').read_bytes(), capture.supplement)
        self.assertEqual(list(self.directory.rglob('export-receipt.json')), [])

    def test_state_guards_when_pending_reset_failed_cancelled_or_stale(self) -> None:
        # Given a confirmed numeric prefix and an initially matched intent.
        failures = []
        for label, change in [('pending', {'pending': 'held-native-batch'}), ('reset', {'resetPending': True}),
                              ('failed', {'status': 'failed'}), ('cancelled', {'status': 'cancelled'}),
                              ('unknown', {'status': 'unknown'}), ('running', {'status': 'running'}),
                              ('command', {'lastCommandSequence': 2}), ('prefix', {'acceptedStep': 2})]:
            ledger, capture = initialize(self.directory / label)
            expected = self.expected(ledger)
            _, state = boundary(ledger, capture.run, 1)
            state.update(change)
            ledger.observe_from_actor(capture.run, 1, state)
            # When the actor state changes independently of old caller expectations.
            with self.subTest(label=label), self.assertRaises(Rejected):
                stage(ledger, Intent(capture.run, 'A', expected))
            failures.append(label)
        (self.directory / 'refused.json').write_bytes(encode(failures))

    def test_stable_prefix_when_legacy_is_paused_but_dynamic_is_incomplete(self) -> None:
        # Given matching real store boundaries with stable paused prefixes.
        for index in range(7):
            ledger = Ledger(self.directory / str(index))
            capture, raw_input, nack = prefix_fixture(index)
            ledger.initialize(capture.run, 1, raw_input)
            ledger.capture(capture)
            ledger.confirm(capture, nack)
            state = {'generation': 1, 'acceptedStep': 1, 'committedStep': 1, 'confirmedStep': 1,
                     'lastCommandSequence': 1, 'journalSha256': json.loads(capture.public_ack)['journalSha256'],
                     'status': 'paused', 'error': None, 'pending': None, 'resetPending': False}
            ledger.observe_from_actor(capture.run, 1, state)
            # When CSV export is requested at the same stable durable prefix.
            if index < 5:
                result = stage(ledger, Intent(capture.run, 'A', self.expected(ledger)))
                self.assertEqual(result.rows, 2)
                native_manifest = decode(result.template)
                native_manifest.update(csv_file='A.csv', csv_bytes=result.csv_bytes, csv_sha256=result.csv_sha256)
                receipt = publish(ledger, result, encode(native_manifest))
                self.assertEqual(json.loads(receipt.read_bytes())['completeness'], 'partial')
            else:
                with self.assertRaisesRegex(Rejected, 'dynamic-completed-only'):
                    stage(ledger, Intent(capture.run, 'A', self.expected(ledger)))
        # Then legacy retains its prefix guard and dynamic retains Completed-only.
        (self.directory / 'guard-observation.json').write_bytes(encode({'demoPrefixIdentities': 5,
            'demoPartialCsvAndManifestPublished': True, 'dynamicIdentitiesRefused': 2, 'dynamicCompletedOnly': True,
            'scope': 'software specimens; not native Qt execution'}))

    def test_publication_when_state_drifts_after_materialization(self) -> None:
        # Given a fully staged immutable numeric CSV.
        ledger, capture = initialize(self.directory)
        prepared = stage(ledger, Intent(capture.run, 'A', self.expected(ledger)))
        _, state = boundary(ledger, capture.run, 1)
        state['resetPending'] = True
        ledger.observe_from_actor(capture.run, 1, state)
        # When native finalization returns after an authoritative reset intent.
        with self.assertRaisesRegex(Rejected, 'state-drift-during-finalization'):
            publish(ledger, prepared, prepared.template)
        # Then the staged evidence exists but no published CSV receipt authorizes download.
        self.assertTrue((prepared.directory / 'A.csv.partial').is_file())
        self.assertEqual(list(self.directory.rglob('export-receipt.json')), [])

    def test_csv_refuses_external_growth_before_writing_the_complete_batch(self) -> None:
        budget = 2 * 1048576
        capture, raw_input, native_ack = fixture()
        request = decode(raw_input)
        request['resources']['packageBytes'] = budget
        raw_input = encode(request)
        capture = rehash(capture, raw_input, capture.payload, capture.supplement)
        public = self.directory / 'public.sqlite3'
        ledger = Ledger(self.directory / 'run', public_store=public)
        ledger.initialize(capture.run, 1, raw_input)
        ledger.capture(capture)
        ledger.confirm(capture, native_ack)
        ledger.observe_from_actor(capture.run, 1, {'generation': 1, 'acceptedStep': 1, 'committedStep': 1,
            'confirmedStep': 1, 'lastCommandSequence': 1, 'journalSha256': decode(capture.public_ack)['journalSha256'],
            'status': 'completed', 'error': None, 'pending': None, 'resetPending': False})
        count = 0
        with public.open('xb', buffering=0) as external:
            def grow_before_append() -> None:
                nonlocal count
                count += 1
                if count == 5:  # After the item, header and two rows, just before append.
                    external.write(bytes(budget - storage_bytes(ledger.budget_root, public) - 1))

            with self.assertRaisesRegex(Rejected, 'package-budget'):
                stage(ledger, Intent(capture.run, 'A', self.expected(ledger)), progress=grow_before_append)
        self.assertEqual(count, 5)
        self.assertGreater(public.stat().st_size, 0)
        self.assertEqual(list(self.directory.rglob('A.csv*')), [])
        self.assertEqual(list(self.directory.rglob('export-receipt.json')), [])
        (self.directory / 'budget-rejection.json').write_bytes(encode({'remainingBytesOnAppend': 1,
            'externalBytes': public.stat().st_size, 'nativeRows': 2, 'published': False}))
