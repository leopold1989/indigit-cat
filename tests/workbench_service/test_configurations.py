# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: fixed Python312 -X utf8 -B -m unittest tests.workbench_service.test_configurations -v
"""Actual authenticated HTTP/native admissions; all examples are assumed fixtures."""
# noqa: SIZE_OK — one leased integration suite owns the complete configuration scenarios.
from __future__ import annotations

import base64
from contextlib import closing
import copy
import json
import math
import os
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch
from typing import Final, assert_never
from uuid import uuid4

from tests.workbench_service import test_http_api as h
from tools.workbench_service.contracts import Json, digest, encoded, parse

# Independent values read from Qt controls and native Config, not schema-generated tests.
DEFAULTS: Final = {
    'durationS': (60, 's'), 'stepS': (.001, 's'), 'massKg': (1600, 'kg'),
    'throttle': (.65, '1'), 'brake': (0, '1'), 'initialSpeedMps': (0, 'm/s'),
    'windMps': (0, 'm/s'), 'roadGrade': (0, '1'), 'dragAreaM2': (.65, 'm^2'),
    'steerAngleRad': (0, 'rad'), 'crossWindMps': (0, 'm/s'), 'payloadKg': (0, 'kg'),
    'ambientTemperatureK': (293.15, 'K'), 'roadTemperatureK': (293.15, 'K'),
    'altitudeM': (0, 'm'), 'tirePressurePa': (240000, 'Pa'), 'accessoryPowerW': (1000, 'W'),
    'initialEngineTemperatureK': (313.15, 'K'), 'initialTireTemperatureK': (293.15, 'K'),
    'road': ('dry', '1')}
BASE: Final = {'durationS', 'stepS', 'massKg', 'throttle', 'brake', 'initialSpeedMps', 'windMps', 'roadGrade', 'dragAreaM2'}


def draft(template_id: str, model: str = 'extended', powertrain: str = 'combustion') -> h.Record:
    params = {key: {'value': value, 'unit': unit, 'sourceId': 'assumed-input', 'selection': 'default'}
        if (model == 'extended' or key in BASE) and not (key == 'initialEngineTemperatureK' and powertrain == 'electric')
        else None for key, (value, unit) in DEFAULTS.items()}
    params['durationS'].update(value=.006, selection='explicit')
    return {'apiVersion': 'workbench-api-v1', 'kind': 'configuration',
        'requestId': uuid4().hex, 'idempotencyKey': uuid4().hex, 'templateId': template_id,
        'model': model, 'powertrain': powertrain, 'scenario': 'custom', 'parameters': params,
        'paired': None, 'dynamicConfigBase64': None, 'mappedAero': False,
        'sources': [{'sourceId': 'assumed-input', 'provenance': 'assumed',
            'reference': 'Independent task14 integration fixture; no real vehicle/calibration claim', 'sha256': None}],
        'units': 'SI', 'coordinates': 'RH_X_FORWARD_Y_LEFT_Z_UP'}


def change(value: h.Record, **fields: Json) -> None:
    for key, number in fields.items():
        value['parameters'][key].update(value=number, selection='explicit')


class ConfigurationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.http = h.HttpTests('test_happy_http_lifecycle_when_native_ack_commits_and_cancel_replays')
        # Native std::fstream uses the registered Windows short-path envelope.
        # The receipt binds this short artifact directory to the full scenario.
        self.http._testMethodName = ('test_failure_' if 'failure' in self._testMethodName else 'test_happy_') + uuid4().hex[:8]
        with patch.dict(os.environ, {'WB_HTTP_EVIDENCE': os.environ['WB_CONFIG_EVIDENCE']}):
            self.http.setUp()
        (self.http.directory / 'scenario.json').write_bytes(encoded({'scenario': self._testMethodName}))
        self.template_id = self.http.run['identity']['configId']

    def tearDown(self) -> None:
        self.http.tearDown()

    def configure(self, value: h.Record) -> h.Record:
        admitted = self.http.request('POST', '/api/v1/configurations', value)
        self.http.check(admitted['validation']['simulationJobCreated'], False, 'preparation creates no simulation job')
        self.http.check(admitted['validation']['cleanupConfirmed'], True, 'bounded validation worker cleaned')
        self.http.check(admitted['validation']['activeAfterCleanup'], 0, 'validation Job empty')
        self.http.check(admitted['run']['resources'], self.http.run['resources'], 'server resources preserved')
        self.http.check(admitted['nativeReadbackSha256'], digest(encoded(admitted['nativeReadback'])), 'native readback hash')
        self.http.check(admitted['inputs'], value, 'default/explicit/source declarations preserved separately')
        return admitted

    def run_config(self, admitted: h.Record) -> h.Record:
        run = dict(admitted['run'], requestId=uuid4().hex, idempotencyKey=uuid4().hex)
        job = self.http.request('POST', '/api/v1/runs', run)
        ready = self.http.wait(job['runId'], {'ready', 'unknown', 'failed'})
        self.http.check(ready['state'], 'ready', 'actual run accepts frozen configuration')
        self.http.check(ready['configuration'], admitted['nativeReadback'], 'actual run consumed exact admitted configuration')
        self.http.command(ready, 'start', 1)
        result = self.http.wait(job['runId'], {'completed', 'unknown', 'failed'})
        self.http.check(result['state'], 'completed', 'actual configured native run completed')
        self.http.check(result['cleanup']['activeAfterCleanup'], 0, 'run native Job empty')
        native = self.http.service.store / job['runId'] / 'native/stdout.ndjson'
        messages = [json.loads(line) for line in native.read_bytes().splitlines()]
        self.http.check(next(m['configuration'] for m in messages if 'configuration' in m),
            admitted['nativeReadback'], 'captured native stdout binds consumed configuration')
        return json.loads([m for m in messages if m['kind'] == 'batch'][-1]['samplesJson'])[-1]

    def counts(self) -> tuple[int, int, int]:
        with closing(sqlite3.connect(self.http.service.store / 'workbench-records-v1.sqlite3')) as db:
            return tuple(db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
                for table in ('application_jobs', 'runs', 'batches'))

    def test_happy_every_qt_scalar_when_varied_reaches_actual_native_run(self) -> None:
        # Given independent changes to every current Qt scalar (ambient/road share a control).
        rows = [('massKg', 1850, '--mass-kg'), ('throttle', .4, '--throttle'),
            ('brake', .2, '--brake'), ('initialSpeedMps', 10, '--initial-speed'),
            ('windMps', 7, '--wind'), ('roadGrade', .1, '--road-grade'),
            ('steerAngleRad', .04, '--steer-rad'), ('crossWindMps', 8, '--crosswind'),
            ('payloadKg', 175, '--payload'), ('ambientTemperatureK', 303.15, '--ambient-k'),
            ('altitudeM', 1600, '--altitude'), ('tirePressurePa', 280000, '--tire-pressure-pa'),
            ('accessoryPowerW', 2500, '--accessory'),
            ('initialEngineTemperatureK', 333.15, '--initial-engine-temperature-k'),
            ('initialTireTemperatureK', 313.15, '--initial-tire-temperature-k'),
            ('dragAreaM2', .8, '--drag-area-m2'), ('durationS', .008, '--duration'),
            ('stepS', .002, '--step-s')]
        for field, number, option in rows:
            with self.subTest(field=field):
                request = draft(self.template_id)
                change(request, **{field: number})
                if field == 'ambientTemperatureK':
                    change(request, roadTemperatureK=number)
                if field == 'crossWindMps':
                    change(request, initialSpeedMps=10)
                # When the draft crosses HTTP, temporary native preparation and a real job.
                admitted = self.configure(request)
                self.http.check(float(admitted['nativeReadback']['sides'][0]['options'][option]), number, 'consumed ' + field)
                final = self.run_config(admitted)
                # Then exact native inputs and independently observable initial states agree.
                if field == 'massKg':
                    self.assertAlmostEqual(admitted['initialSample']['sides'][0]['motion']['gravityForceN'], -number * 9.80665)
                if field == 'initialSpeedMps':
                    self.http.check(admitted['initialSample']['sides'][0]['motion']['speedMps'], number, 'native initial speed')
                if field == 'initialEngineTemperatureK':
                    self.http.check(admitted['initialSample']['sides'][0]['extended']['engineTemperatureK'], number, 'native initial engine heat')
                if field == 'initialTireTemperatureK':
                    self.http.check(admitted['initialSample']['sides'][0]['extended']['axles'][0]['tireTemperatureK'], number, 'native initial tire heat')
                if field == 'roadGrade':
                    self.http.check(final['sides'][0]['motion']['roadGrade'], number, 'native grade state')
                if field == 'crossWindMps':
                    self.assertNotEqual(final['sides'][0]['extended']['lateralVelocityMps'], 0)

    def test_happy_models_powertrains_roads_pairs_when_supported(self) -> None:
        # Given each legacy/extended powertrain, both grade signs and the four roads.
        for model in ('legacy', 'extended'):
            for power in ('combustion', 'electric'):
                request = draft(self.template_id, model, power)
                admitted = self.configure(request)
                final = self.run_config(admitted)
                self.http.check((final['model'], final['sides'][0]['powertrain']), (model, power), 'native model/powertrain')
        for model in ('legacy', 'extended'):
            for power in ('combustion', 'electric'):
                for grade in (-.1, .1):
                    request = draft(self.template_id, model, power)
                    change(request, roadGrade=grade)
                    self.run_config(self.configure(request))
        road_effects = []
        for road in ('dry', 'wet', 'snow', 'ice'):
            request = draft(self.template_id)
            change(request, road=road, initialSpeedMps=10)
            admitted = self.configure(request)
            self.http.check(admitted['nativeReadback']['sides'][0]['options']['--road'], road, 'native road enum')
            final = self.run_config(admitted)
            road_effects.append({'road': road, 'effectiveFriction': final['sides'][0]['extended']['axles'][0]['effectiveFriction']})
        self.http.check(len({effect['effectiveFriction'] for effect in road_effects}), 4, 'four roads change native grip')
        (self.http.directory / 'road-effects.json').write_bytes(encoded(road_effects))
        for model, power in (('legacy', 'combustion'), ('legacy', 'electric'),
                             ('extended', 'combustion'), ('extended', 'electric')):
            request = draft(self.template_id, model, power)
            request['paired'] = {key: {'value': number, 'unit': 'm^2', 'sourceId': 'assumed-input', 'selection': 'explicit'}
                for key, number in [('dragAreaAM2', .4), ('dragAreaBM2', .9)]}
            change(request, initialSpeedMps=10)
            admitted = self.configure(request)
            final = self.run_config(admitted)
            self.http.check(len(final['sides']), 2, 'native pair two sides')
            self.http.check([float(side['options']['--drag-area-m2']) for side in admitted['nativeReadback']['sides']], [.4, .9], 'native pair expansion')
            self.http.check(final['sides'][0]['motion']['aeroForceN'] != final['sides'][1]['motion']['aeroForceN'], True, 'pair drag changes actual force')
        capabilities = self.http.request('GET', '/api/v1/capabilities')
        self.http.check(len(parse(encoded(capabilities)).data()['nativeModels']), 21, 'original plus all twenty admitted model/domain configurations remain discoverable')

    def test_automatic_paired_batches_preserve_the_public_grid_and_replay(self) -> None:
        def accepted(run: h.Record) -> list[Json]:
            journal = self.http.service.store / run['runId'] / 'native'
            requests = [json.loads(line) for line in (journal / 'stdin.ndjson').read_bytes().splitlines()]
            limits = [value['maxSamples'] for value in requests if value['op'] == 'advance']
            self.assertTrue(any(limit > 8 for limit in limits))
            self.assertTrue(all(1 <= limit <= 24 for limit in limits))
            replies = (journal / 'stdout.ndjson').read_bytes().splitlines(keepends=True)
            self.assertTrue(all(len(line) <= 1048576 for line in replies))
            parsed = [json.loads(line) for line in replies]
            batches = [record for record in parsed if record['kind'] == 'batch']
            acks = [record['acknowledgedBatch'] for record in parsed if record['kind'] == 'ack']
            self.assertEqual(acks, [batch['batchSequence'] for batch in batches])
            self.assertTrue(all(batch['sampleCount'] <= 24 and 0 <= batch['elapsedMs'] <= 20 for batch in batches))
            samples = [sample for batch in batches for sample in json.loads(batch['samplesJson'])]
            self.assertEqual([sample['acceptedStep'] for sample in samples], list(range(74)))
            self.assertTrue(all([side['id'] for side in sample['sides']] == ['A', 'B'] for sample in samples))
            return samples

        for model in ('legacy', 'extended'):
            for power in ('combustion', 'electric'):
                with self.subTest(model=model, powertrain=power):
                    request = draft(self.template_id, model, power)
                    request['paired'] = {key: {'value': number, 'unit': 'm^2', 'sourceId': 'assumed-input', 'selection': 'explicit'}
                        for key, number in [('dragAreaAM2', .4), ('dragAreaBM2', .9)]}
                    change(request, durationS=.073, initialSpeedMps=10)
                    admitted = self.configure(request)
                    run = dict(admitted['run'], requestId=uuid4().hex, idempotencyKey=uuid4().hex)
                    job = self.http.request('POST', '/api/v1/runs', run)
                    ready = self.http.wait(job['runId'], {'ready', 'unknown', 'failed'})
                    self.assertEqual(ready['state'], 'ready')
                    started = self.http.command(ready, 'start', 1)
                    self.assertGreater(started['status']['acceptedStep'], 0)
                    self.assertLessEqual(started['status']['acceptedStep'], 8)
                    completed = self.http.wait(job['runId'], {'completed', 'unknown', 'failed'})
                    self.assertEqual(completed['state'], 'completed')
                    replay = self.http.request('POST', '/api/v1/runs/' + job['runId'] + '/replay',
                                               {'idempotencyKey': 'paired-batch-replay'})
                    replayed = self.http.wait(replay['runId'], {'completed', 'unknown', 'failed'})
                    self.assertEqual(replayed['state'], 'completed')
                    self.assertEqual((replayed['replay']['result'], replayed['replay']['sampleCount']), ('pass', 74))
                    self.assertEqual(accepted(completed), accepted(replayed))

    def test_happy_thermal_shift_when_native_demo_runs_through_shift_dwell(self) -> None:
        # Given the native assumed combustion demo at an upshift speed. A 10 ms
        # public grid reaches the existing 0.8 s dwell and 0.18 s torque cut
        # without relaxing any sample, transport, or worker budget.
        request = draft(self.template_id)
        change(request, durationS=1.02, stepS=.01, initialSpeedMps=18)
        admitted = self.configure(request)
        final = self.run_config(admitted)
        self.http.check(final['sides'][0]['extended']['engineThermalAndBoostSupported'], True, 'combustion native thermal support')
        self.assertNotEqual(final['sides'][0]['extended']['engineTemperatureK'], 313.15)
        samples = []
        for path in self.http.service.store.glob('run_*/native/stdout.ndjson'):
            for line in path.read_bytes().splitlines():
                message = json.loads(line)
                if message['kind'] == 'batch':
                    samples.extend(json.loads(message['samplesJson']))
        gears = {sample['sides'][0]['extended']['gear'] for sample in samples}
        phases = {sample['sides'][0]['extended']['shiftPhase'] for sample in samples}
        self.assertGreater(len(gears), 1)
        self.http.check(sorted(phases), [0, 1], 'native engaged and torque-cut shift phases observed')
        (self.http.directory / 'thermal-shift.json').write_bytes(encoded({'gears': sorted(gears),
            'shiftPhases': sorted(phases), 'final': final, 'readback': admitted['nativeReadback']}))

    def test_happy_explicit_default_value_when_selection_is_independent_of_value(self) -> None:
        # Given the same numeric mass as the UI initial default.
        initial = self.configure(draft(self.template_id))
        explicit = draft(self.template_id)
        change(explicit, massKg=1600)
        # When the user explicitly enters that same value.
        admitted = self.configure(explicit)
        # Then native consumption is equal while input provenance remains distinct.
        self.http.check(admitted['nativeReadback'], initial['nativeReadback'], 'same physical input has same native readback')
        self.http.check(initial['inputs']['parameters']['massKg']['selection'], 'default', 'initial input labelled default')
        self.http.check(admitted['inputs']['parameters']['massKg']['selection'], 'explicit', 'explicit equal value remains explicit')
        self.http.check(self.counts(), (0, 0, 0), 'preparation alone creates no simulation records')

    def test_happy_five_scenarios_when_effect_fields_are_consumed(self) -> None:
        # Given the five exact Qt source effects, never scenario-name physics.
        rows = [('acceleration', .65, 0, 0, 0, 0), ('coast', 0, 0, 0, 0, 0),
            ('brake', 0, .7, 27.7777777778, 0, 0), ('turn', 0, 0, 18, 4 * math.pi / 180, 0),
            ('crosswind', .35, 0, 0, 0, 12)]
        summaries = []
        for name, throttle, brake, speed, steer, crosswind in rows:
            request = draft(self.template_id)
            request['scenario'] = name
            change(request, throttle=throttle, brake=brake, initialSpeedMps=speed,
                steerAngleRad=steer, crossWindMps=crosswind)
            admitted = self.configure(request)
            final = self.run_config(admitted)
            options = admitted['nativeReadback']['sides'][0]['options']
            self.http.check([float(options[key]) for key in ('--throttle', '--brake', '--initial-speed', '--steer-rad', '--crosswind')],
                [throttle, brake, speed, steer, crosswind], 'scenario actual effect fields ' + name)
            side = final['sides'][0]
            summaries.append({'scenario': name, 'motion': side['motion'], 'extended': side['extended']})
            if name == 'brake':
                self.assertLess(side['motion']['speedMps'], speed)
            if name == 'turn':
                self.assertNotEqual(side['extended']['yawRateRadS'], 0)
            if name == 'crosswind':
                # Exact Qt preset begins at rest: the existing lateral model is
                # unavailable below 0.5 m/s. The separate wind field scenario
                # above proves its physical effect at an applicable speed.
                self.assertLess(side['motion']['speedMps'], .5)
                self.http.check(side['extended']['lateralVelocityMps'], 0, 'native crosswind low-speed guard retained')
        self.assertNotEqual(summaries[0]['motion']['speedMps'], summaries[1]['motion']['speedMps'])
        (self.http.directory / 'scenario-effects.json').write_bytes(encoded(summaries))

    def test_happy_dynamic_both_identities_when_immutable_bytes_survive_restart(self) -> None:
        # Given complete synthetic schema1 and generic schema2 test data, explicitly assumed.
        saved = []
        for schema in (1, 2):
            raw = (h.ROOT / 'tests/data/dynamic-d1.json').read_bytes()
            if schema == 2:
                # Exact assumed fixture transformation from direct_rate_tests.cpp::fixture.
                config = json.loads(raw.replace(b'des004-synthetic-only', b'generic-rwd-epa-honda-l15b7-tier2-rate-v1'))
                config['schema'] = 'vehicle-dynamic-fuel-config-2'
                rate = config['fuelModel'].pop('bsfc')
                del rate['bsfcKgJ']
                rate['fuelRateKgS'] = [.001, .002, .003, .005]
                rate['source'].update(originalUnits='rad/s;N*m;K;kg/s', siUnits='rad/s;N*m;K;kg/s')
                config['fuelModel']['directRate'] = rate
                raw = encoded(config)
            request = draft(self.template_id)
            request.update(model='dynamic', parameters=None)
            text = base64.b64encode(raw).decode('ascii')
            request['dynamicConfigBase64'] = [text[i:i + 4096] for i in range(0, len(text), 4096)]
            request['sources'][0]['sha256'] = digest(raw)
            admitted = self.configure(request)
            self.http.check(admitted['nativeReadback']['dynamic']['rawSha256'], digest(raw), 'actual dynamic raw hash')
            dynamic = admitted['nativeReadback']['dynamic']
            self.http.check(digest(dynamic['canonicalJson'].encode('utf-8')), dynamic['canonicalSha256'], 'actual native canonical bytes bind hash')
            self.http.check(json.loads(dynamic['canonicalJson']), dynamic['configuration'], 'native canonical projection')
            coverage = []
            def leaves(original: Json, consumed: Json, pointer: str = '') -> None:
                match original:
                    case dict():
                        for key, child in original.items():
                            leaves(child, consumed[key], pointer + '/' + key)
                    case list():
                        for index, child in enumerate(original):
                            leaves(child, consumed[index], pointer + '/' + str(index))
                    case str() | int() | float() | bool() | None:
                        coverage.append({'pointer': pointer, 'input': original, 'native': consumed, 'passed': original == consumed})
                        self.http.check(consumed, original, 'native dynamic leaf ' + pointer)
                    case unreachable:
                        assert_never(unreachable)
            leaves(json.loads(raw), dynamic['configuration'])
            (self.http.directory / ('dynamic-leaf-coverage-' + str(schema) + '.json')).write_bytes(encoded(coverage))
            # Keep native fixture timing short only where fixture already declares it;
            # run_config requires <=8 accepted public samples, so use start/wait here.
            run = dict(admitted['run'], requestId=uuid4().hex, idempotencyKey=uuid4().hex)
            job = self.http.request('POST', '/api/v1/runs', run)
            ready = self.http.wait(job['runId'], {'ready', 'unknown', 'failed'})
            self.http.check(ready['state'], 'ready', 'dynamic actual native prepare')
            self.http.check(ready['configuration'], admitted['nativeReadback'], 'dynamic actual consumed configuration')
            self.http.command(ready, 'start', 1)
            done = self.http.wait(job['runId'], {'completed', 'unknown', 'failed'})
            self.http.check(done['state'], 'completed', 'dynamic actual native completion')
            saved.append(admitted)
        # When the service exits and reconnects the same durable store.
        self.http.service.close()
        self.http.service = self.http.start()
        # Then all frozen admissions and the original registered template remain available.
        self.http.request('GET', '/api/v1/templates/' + self.template_id)
        for admitted in saved:
            reread = self.http.request('GET', '/api/v1/configurations/' + admitted['configId'])
            self.http.check(reread, admitted, 'durable immutable admission rebound on restart')
            run = dict(admitted['run'], requestId=uuid4().hex, idempotencyKey=uuid4().hex)
            job = self.http.request('POST', '/api/v1/runs', run)
            ready = self.http.wait(job['runId'], {'ready', 'unknown', 'failed'})
            self.http.check(ready['configuration'], admitted['nativeReadback'], 'restart consumes same bytes/source identity')
            self.http.command(ready, 'cancel', 1)

    def test_failure_invalid_drafts_when_no_job_record_or_batch_exists(self) -> None:
        authorized = draft(self.template_id)
        self.http.request('POST', '/api/v1/configurations', authorized,
            headers={'Authorization': 'Bearer denied'}, expected=401)
        self.http.request('POST', '/api/v1/configurations', authorized,
            headers={'Origin': 'http://other.invalid'}, expected=403)
        self.http.request('POST', '/api/v1/configurations', authorized,
            headers={'Origin': None}, expected=403)
        cases = []
        for changes in ({'roadGrade': .1, 'steerAngleRad': .01}, {'roadGrade': .1, 'crossWindMps': 1}):
            request = draft(self.template_id)
            change(request, **changes)
            cases.append((request, 422))
        for field in ('argv', 'executable', 'configPath', 'runId', 'expectedGeneration', 'resources'):
            request = draft(self.template_id)
            request[field] = 'C:/Windows/win.ini'
            cases.append((request, 400))
        request = draft(self.template_id)
        request['mappedAero'] = True
        cases.append((request, 400))
        request = draft(self.template_id)
        del request['parameters']['massKg']['unit']
        cases.append((request, 400))
        request = draft(self.template_id)
        request['parameters']['massKg']['sourceId'] = 'missing'
        cases.append((request, 404))
        request = draft(self.template_id)
        request['sources'][0]['provenance'] = 'invented'
        cases.append((request, 400))
        request = draft(self.template_id)
        request['parameters']['massKg']['value'] = 1800
        cases.append((request, 400))
        request = draft(self.template_id)
        request.update(model='dynamic')
        change(request, roadGrade=.1)
        cases.append((request, 422))
        # When malformed, unsupported and untrusted inputs cross the actual HTTP boundary.
        for request, status in cases:
            self.http.request('POST', '/api/v1/configurations', request, expected=status)
        request = draft(self.template_id)
        raw = encoded(request).replace(b'"value":1600', b'"value":NaN')
        self.http.request('POST', '/api/v1/configurations', raw, expected=400)
        # Then all durable simulation counts remain exactly zero.
        self.http.check(self.counts(), (0, 0, 0), 'invalid drafts create zero jobs records batches')

    def test_failure_dynamic_bytes_changed_when_frozen_identity_cannot_be_rebound(self) -> None:
        # Given one admitted typed import; its raw bytes are immutable, not a mutable source alias.
        raw = (h.ROOT / 'tests/data/dynamic-d1.json').read_bytes()
        request = draft(self.template_id)
        request.update(model='dynamic', parameters=None)
        text = base64.b64encode(raw).decode('ascii')
        request['dynamicConfigBase64'] = [text[i:i + 4096] for i in range(0, len(text), 4096)]
        request['sources'][0]['sha256'] = digest(raw)
        admitted = self.configure(request)
        path = self.http.service.store / 'configurations' / ('dynamic_' + digest(raw) + '.json')
        # When trusted server bytes are altered after admission, no native job may be created.
        path.write_bytes(raw + b' ')
        rejected = self.http.request('POST', '/api/v1/runs', admitted['run'], expected=422)
        self.http.check(rejected['error']['code'], 'HashMismatch', 'changed frozen dynamic bytes rejected')
        self.http.request('GET', '/api/v1/configurations/' + admitted['configId'], expected=422)
        self.http.check(path.read_bytes(), raw + b' ', 'no silent overwrite/rebind to old bytes')
        self.http.check(self.counts(), (0, 0, 0), 'changed dynamic bytes create zero jobs records batches')

    def test_failure_native_dynamic_parser_when_bad_source_unit_unknown_or_grade(self) -> None:
        original = json.loads((h.ROOT / 'tests/data/dynamic-d1.json').read_bytes())
        for kind in ('source', 'unit', 'unknown', 'grade'):
            config = copy.deepcopy(original)
            if kind == 'source':
                config['chassis']['source']['provenance'] = 'invented'
            elif kind == 'unit':
                config['chassis']['source']['siUnits'] = 'wrong'
            elif kind == 'unknown':
                config['executable'] = 'cmd.exe'
            else:
                config['chassis']['base']['roadGrade'] = .1
            raw = encoded(config)
            request = draft(self.template_id)
            request.update(model='dynamic', parameters=None)
            text = base64.b64encode(raw).decode('ascii')
            request['dynamicConfigBase64'] = [text[i:i + 4096] for i in range(0, len(text), 4096)]
            request['sources'][0]['sha256'] = digest(raw)
            rejected = self.http.request('POST', '/api/v1/configurations', request, expected=422)
            self.http.check(rejected['error']['pointer'], '/dynamicConfigBase64', 'native rejection identifies uploaded input')
            if kind == 'unit':
                self.http.check(rejected['error']['reason'],
                    'InvalidInput: prepareDynamic: dynamic config: source SI units mismatch', 'native invalid unit diagnosis')
            if kind == 'source':
                self.assertNotIn('invented', rejected['error']['reason'])
        self.http.check(self.counts(), (0, 0, 0), 'native parser rejects before any job or journal')
        receipts = list((self.http.service.store / 'configurations').glob('validation_*/cleanup.json'))
        self.http.check(len(receipts), 4, 'each native rejection retains cleanup evidence')
        for receipt in receipts:
            self.http.check(json.loads(receipt.read_bytes())['activeAfterCleanup'], 0, 'rejected native Job empty')
            messages = [json.loads(line) for line in (receipt.parent / 'native/stdout.ndjson').read_bytes().splitlines()]
            self.http.check(messages[-1]['code'], 'InvalidInput', 'actual dynamic typed parser rejected')
            self.assertNotIn('Cannot open', messages[-1]['reason'])

    def test_failure_missing_native_unit_when_diagnostic_crosses_http(self) -> None:
        # Given a real dynamic import with one missing source unit declaration.
        config = json.loads((h.ROOT / 'tests/data/dynamic-d1.json').read_bytes())
        del config['chassis']['source']['siUnits']
        raw = encoded(config)
        request = draft(self.template_id)
        text = base64.b64encode(raw).decode('ascii')
        request.update(model='dynamic', parameters=None,
            dynamicConfigBase64=[text[i:i + 4096] for i in range(0, len(text), 4096)])
        request['sources'][0]['sha256'] = digest(raw)
        tables = ('application_jobs', 'application_requests', 'runs', 'batches', 'configuration_admissions')
        with closing(sqlite3.connect(self.http.service.store / 'workbench-records-v1.sqlite3')) as db:
            before = [db.execute('SELECT count(*) FROM ' + table).fetchone()[0] for table in tables]
        # When the actual authenticated endpoint asks the pinned native worker to prepare.
        rejected = self.http.request('POST', '/api/v1/configurations', request, expected=422)
        # Then the closed public error preserves the native diagnosis at the known input.
        self.http.check(rejected['error']['code'], 'UnsupportedCombination', 'closed public rejection code')
        self.http.check(rejected['error']['pointer'], '/dynamicConfigBase64', 'known uploaded input pointer')
        receipts = list((self.http.service.store / 'configurations').glob('validation_*/cleanup.json'))
        self.http.check(len(receipts), 1, 'one validation attempt')
        native = receipts[0].parent / 'native/stdout.ndjson'
        messages = [json.loads(line) for line in native.read_bytes().splitlines()]
        failure = messages[-1]
        self.http.check(failure['code'], 'InvalidInput', 'actual native error code')
        self.http.check(failure['reason'], 'prepareDynamic: dynamic JSON: missing field: siUnits', 'actual native reason')
        self.http.check(rejected['error']['reason'], failure['code'] + ': ' + failure['reason'], 'native code and reason reach HTTP')
        with closing(sqlite3.connect(self.http.service.store / 'workbench-records-v1.sqlite3')) as db:
            after = [db.execute('SELECT count(*) FROM ' + table).fetchone()[0] for table in tables]
        self.http.check(before, [0] * len(tables), 'initial durable table counts')
        self.http.check(after, before, 'rejected request creates no job request run batch or admission')
        self.http.check(self.counts(), (0, 0, 0), 'missing units create zero jobs records batches')
        self.http.check(json.loads(receipts[0].read_bytes())['activeAfterCleanup'], 0, 'rejected validation worker cleaned')
        (self.http.directory / 'native-diagnostic-proof.json').write_bytes(encoded({
            'requestId': request['requestId'], 'httpStatus': 422, 'public': rejected,
            'nativeCode': failure['code'], 'nativeReason': failure['reason'],
            'wire': str(native), 'counts': list(self.counts()),
            'tableCounts': {'tables': list(tables), 'before': before, 'after': after}}))

    def test_failure_malformed_dynamic_json_when_no_native_or_job_is_created(self) -> None:
        # Given invalid uploaded JSON rather than a native configuration document.
        request = draft(self.template_id)
        raw = b'{"chassis":'
        request.update(model='dynamic', parameters=None,
            dynamicConfigBase64=[base64.b64encode(raw).decode('ascii')])
        request['sources'][0]['sha256'] = digest(raw)
        # When actual HTTP attempts configuration validation.
        rejected = self.http.request('POST', '/api/v1/configurations', request, expected=400)
        # Then no worker or simulation record is created.
        self.http.check(rejected['error']['code'], 'InvalidJson', 'malformed import is explicit failure')
        self.http.check(self.counts(), (0, 0, 0), 'malformed JSON creates zero jobs records batches')
        self.http.check(list((self.http.service.store / 'configurations').glob('validation_*')), [], 'malformed JSON never launches native')

    def test_failure_profile_changed_when_configuration_is_frozen(self) -> None:
        # Given a published configuration and no simulation jobs or records.
        admitted = self.configure(draft(self.template_id))
        before = self.counts()
        native_before = sorted(str(path) for path in self.http.service.store.rglob('native'))
        frozen = copy.deepcopy(admitted['run'])
        self.http.check(frozen['profile'], 'interactive-1', 'published interactive profile')
        frozen['profile'] = 'verification-1'
        # When only the workload profile changes, both admission routes reject it.
        for route in ('/api/v1/runs', '/api/v1/prepare'):
            rejected = self.http.request('POST', route, frozen, expected=422)
            self.http.check(rejected['error']['code'], 'HashMismatch', 'changed frozen profile rejected')
            self.http.check(rejected['error']['pointer'], '/profile', 'profile is the mismatched frozen field')
        # Then rejection creates no jobs, records, batches or native invocations.
        self.http.check(self.counts(), before, 'profile rejection leaves durable counts unchanged')
        self.http.check(before, (0, 0, 0), 'no simulation existed before profile rejection')
        native_after = sorted(str(path) for path in self.http.service.store.rglob('native'))
        self.http.check(native_after, native_before, 'profile rejection launches no native worker')
        reread = self.http.request('GET', '/api/v1/configurations/' + admitted['configId'])
        self.http.check(reread, admitted, 'profile rejection preserves immutable configured receipt')
        (self.http.directory / 'profile-freeze.json').write_bytes(encoded({'beforeCounts': list(before),
            'afterCounts': list(self.counts()), 'nativeBefore': native_before, 'nativeAfter': native_after}))

    def test_happy_frozen_run_when_only_intent_keys_change(self) -> None:
        # Given an exact published run, including its original intent keys.
        admitted = self.configure(draft(self.template_id))
        job = self.http.request('POST', '/api/v1/runs', admitted['run'])
        self.http.check(self.http.request('POST', '/api/v1/runs', admitted['run']), job, 'same intent reuses one job')
        conflict = dict(admitted['run'], requestId=uuid4().hex)
        rejected = self.http.request('POST', '/api/v1/runs', conflict, expected=409)
        self.http.check(rejected['error']['code'], 'IdempotencyConflict', 'same key cannot change request identity')
        ready = self.http.wait(job['runId'], {'ready', 'unknown', 'failed'})
        self.http.check(ready['configuration'], admitted['nativeReadback'], 'exact frozen run consumed')
        self.http.command(ready, 'cancel', 1)
        # When a new intent changes only the two permitted keys.
        run = dict(admitted['run'], requestId=uuid4().hex, idempotencyKey=uuid4().hex)
        second = self.http.request('POST', '/api/v1/runs', run)
        # Then another native run consumes the same immutable configuration.
        ready = self.http.wait(second['runId'], {'ready', 'unknown', 'failed'})
        self.http.check(ready['state'], 'ready', 'new intent accepts same frozen profile')
        self.http.check(ready['configuration'], admitted['nativeReadback'], 'new intent consumes same native configuration')
        self.http.command(ready, 'cancel', 1)
        self.http.check(self.counts()[0], 2, 'exact retry plus new intent creates exactly two jobs')

    def test_happy_verification_profile_when_explicitly_registered(self) -> None:
        # Given a separate trusted template explicitly registered for verification.
        self.http.service.close()
        registry = json.loads(self.http.registry.read_bytes())
        entry = copy.deepcopy(registry['entries'][0])
        entry['run']['identity']['configId'] = 'assumed-registered-verification'
        entry['run']['profile'] = 'verification-1'
        registry['entries'].append(entry)
        self.http.registry.write_bytes(encoded(registry))
        self.http.service = self.http.start()
        run = self.http.request('GET', '/api/v1/templates/assumed-registered-verification')
        # When its unchanged frozen run crosses real HTTP admission.
        job = self.http.request('POST', '/api/v1/runs', run)
        ready = self.http.wait(job['runId'], {'ready', 'unknown', 'failed'})
        # Then verification is admissible without a global interactive-only policy.
        self.http.check(run['profile'], 'verification-1', 'registered verification profile preserved')
        self.http.check(ready['state'], 'ready', 'explicit registered verification native run accepted')
        self.http.command(ready, 'cancel', 1)

    def test_failure_frozen_busy_stale_and_resources_when_existing_run_owns_slot(self) -> None:
        admitted = self.configure(draft(self.template_id))
        self.http.check(self.configure(admitted['inputs'])['configId'], admitted['configId'], 'same intent has no extra worker')
        changed = copy.deepcopy(admitted['inputs'])
        change(changed, massKg=1800)
        self.http.request('POST', '/api/v1/configurations', changed, expected=409)
        job = self.http.request('POST', '/api/v1/runs', admitted['run'])
        ready = self.http.wait(job['runId'], {'ready', 'unknown'})
        before = self.counts()
        self.http.request('POST', '/api/v1/configurations', draft(self.template_id), expected=409)
        frozen = copy.deepcopy(admitted['run'])
        frozen['resources']['solverWallS'] += 1
        self.http.request('POST', '/api/v1/runs', frozen, expected=422)
        stale = {'apiVersion': 'workbench-api-v1', 'kind': 'command', 'runId': job['runId'],
            'idempotencyKey': 'stale', 'command': 'singleStep', 'commandSequence': 1,
            'expectedGeneration': ready['status']['generation'] + 1, 'expectedAcceptedStep': 0}
        self.http.request('POST', '/api/v1/runs/' + job['runId'] + '/command', stale, expected=409)
        self.http.check(self.counts(), before, 'busy frozen stale rejections leave jobs/records/batches unchanged')
        unchanged = self.http.request('GET', '/api/v1/runs/' + job['runId'])
        self.http.check(unchanged['configuration'], admitted['nativeReadback'], 'active frozen config unchanged')
        self.http.check(unchanged['status']['acceptedStep'], 0, 'stale request cannot advance physics')
        self.http.command(unchanged, 'cancel', 1)


class NativeDiagnosticTests(unittest.TestCase):
    def test_failure_native_error_when_sequence_differs_from_last_accepted_response(self) -> None:
        from tools.workbench_service.application import NativeRejection, Worker, error_document
        from tools.workbench_service.contracts import ContractError
        observations = []
        for accepted in (0, 5):
            cases = [('valid', {'seq': accepted}), ('missing', {}), ('null', {'seq': None}),
                ('negative', {'seq': -1}), ('stale', {'seq': accepted - 1}),
                ('outbound', {'seq': accepted + 1}), ('future', {'seq': 999}),
                ('bool-false', {'seq': False}), ('bool-true', {'seq': True}),
                ('float', {'seq': float(accepted)}), ('string', {'seq': str(accepted)})]
            for scenario, fields in cases:
                with self.subTest(accepted=accepted, scenario=scenario):
                    # Given actual receive progression from hello to an accepted response.
                    worker = Worker.__new__(Worker)
                    worker.run_deadline, worker.sequence, worker.session_id = math.inf, 0, 'native-sequence-unit'
                    worker.accepted_sequence = None
                    hello = {'protocol': 'workbench-worker-v1', 'sessionId': worker.session_id,
                        'kind': 'hello', 'seq': 0, 'generation': 0, 'acceptedStep': 0}
                    with patch.object(Worker, 'message', return_value=hello):
                        worker.receive()
                    if accepted:
                        worker.sequence = accepted
                        with patch.object(Worker, 'message', return_value=dict(hello,
                                kind='ack', seq=accepted, generation=2, acceptedStep=3)):
                            worker.receive()
                    worker.sequence = accepted + 1
                    prior = (worker.generation, worker.step)
                    frame = {'protocol': 'workbench-worker-v1', 'sessionId': worker.session_id,
                        'kind': 'error', 'code': 'InvalidInput',
                        'reason': 'prepareDynamic: dynamic JSON: missing field: siUnits', **fields}
                    # When a rejected outbound call returns the native last-accepted sequence.
                    with patch.object(Worker, 'message', return_value=frame):
                        with self.assertRaises(ContractError) as caught:
                            worker.receive()
                    document = error_document(caught.exception)
                    observations.append({'scenario': scenario, 'lastAccepted': accepted,
                        'outboundSequence': worker.sequence, 'frame': frame, 'public': document,
                        'nativeRejection': isinstance(caught.exception, NativeRejection)})
                    # Then only the matching integer is a typed native rejection; state stays accepted.
                    self.assertEqual(isinstance(caught.exception, NativeRejection), scenario == 'valid')
                    self.assertEqual(caught.exception.code, 'ExecutionFailed' if scenario == 'valid' else 'StaleSequence')
                    self.assertEqual((worker.generation, worker.step), prior)
                    if scenario != 'valid':
                        self.assertNotIn('siUnits', document['error']['reason'])
        target = Path(os.environ['WB_CONFIG_EVIDENCE']) / ('native-sequence-' + uuid4().hex + '.json')
        target.write_bytes(encoded({'scope': 'synthetic frames through real Worker.receive state progression',
            'observations': observations}))

    def test_failure_malformed_native_error_when_diagnostic_fields_are_invalid(self) -> None:
        from tools.workbench_service.application import Worker, error_document
        from tools.workbench_service.contracts import ContractError
        # Given malformed worker error fields at the bounded transport seam.
        cases = [({}, 'missing'), ({'code': []}, 'code-type'),
            ({'reason': {}}, 'reason-type'), ({'reason': ''}, 'empty'),
            ({'reason': 'x' * 1025}, 'over-bound'), ({'reason': 'private\ntext'}, 'control'),
            ({'code': 'bad code'}, 'code-shape')]
        observations = []
        for fields, scenario in cases:
            with self.subTest(scenario=scenario):
                worker = Worker.__new__(Worker)
                worker.run_deadline, worker.sequence, worker.session_id = math.inf, 1, 'native-diagnostic-unit'
                worker.accepted_sequence = 0
                frame = {'protocol': 'workbench-worker-v1', 'sessionId': worker.session_id,
                    'kind': 'error', 'seq': 0, 'code': 'InvalidInput', 'reason': 'private diagnostic', **fields}
                if scenario == 'missing':
                    del frame['reason']
                # When the actual receive boundary consumes that frame.
                with patch.object(Worker, 'message', return_value=frame):
                    with self.assertRaises(ContractError) as caught:
                        worker.receive()
                # Then it is an explicit bounded failure, never an admitted configuration.
                document = error_document(caught.exception)
                self.assertEqual(caught.exception.code, 'ExecutionFailed')
                self.assertEqual(document['kind'], 'error')
                self.assertEqual(document['error']['reason'], 'Malformed native error diagnostic')
                observations.append({'scenario': scenario, 'public': document, 'passed': True})
        target = Path(os.environ['WB_CONFIG_EVIDENCE']) / ('malformed-native-' + uuid4().hex + '.json')
        target.write_bytes(encoded({'scope': 'synthetic malformed frame through real Worker.receive, no native success claimed',
            'observations': observations}))

    def test_failure_native_reason_when_untrusted_fields_stay_private(self) -> None:
        from tools.workbench_service.application import NativeRejection, Worker, error_document
        # Given a bounded native reason containing an untrusted configuration fragment.
        worker = Worker.__new__(Worker)
        worker.run_deadline, worker.sequence, worker.session_id = math.inf, 1, 'native-diagnostic-unit'
        worker.accepted_sequence = 0
        secret = 'caller-private-config-token'
        frame = {'protocol': 'workbench-worker-v1', 'sessionId': worker.session_id,
            'kind': 'error', 'seq': 0, 'code': 'InvalidInput', 'reason': secret, 'extra': secret}
        # When the worker transports a typed failure to its consumer.
        with patch.object(Worker, 'message', return_value=frame):
            with self.assertRaises(NativeRejection) as caught:
                worker.receive()
        # Then structured fields survive internally while the public base error is safe.
        self.assertEqual(caught.exception.native_code, frame['code'])
        self.assertEqual(caught.exception.native_reason, secret)
        public = error_document(caught.exception)
        self.assertNotIn(secret, json.dumps(public))
        target = Path(os.environ['WB_CONFIG_EVIDENCE']) / ('private-native-' + uuid4().hex + '.json')
        target.write_bytes(encoded({'scope': 'typed boundary privacy', 'public': public,
            'nativeFieldsPreserved': True, 'privateFieldsPublished': False, 'passed': True}))


if __name__ == '__main__':
    unittest.main()
