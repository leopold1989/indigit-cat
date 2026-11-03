"""Software-only full-column wire specimens. No fixture claims native execution."""
from __future__ import annotations
import copy
import csv
import io
import json
from pathlib import Path
import runpy
import os
from typing import Final
from tools.workbench_service.recording_v2.ledger import Capture, Ledger
from tools.workbench_service.recording_v2.manifest import CONTRACTS, DETAILS, SHAPES
from tools.workbench_service.recording_v2.wire import Json, PAGE, Scope, digest, encode
from dataclasses import replace

ROOT: Final = Path(os.environ.get('RECORDING_SOURCE_ROOT', str(Path(__file__).resolve().parents[3])))
BASE: Final = Path(os.environ['RECORDING_EVIDENCE_DIR']).resolve()
from tools.workbench_service.recording_v2 import wire as recording_wire
DATA: Final = Path(recording_wire.__file__).parent / 'data'
COLUMNS: Final = json.loads((DATA / 'columns-by-format.json').read_bytes())
TYPES: Final = json.loads((DATA / 'dynamic-column-types.json').read_bytes())
RUN: Final = runpy.run_path(str(ROOT / 'tests/workbench_service/test_contracts.py'))['RUN']


def fixture(contract_index: int = 0, powertrain: str = 'electric') -> tuple[Capture, bytes, bytes]:
    contract = CONTRACTS[contract_index]
    dynamic = contract['model'] == 'dynamic'
    if dynamic:
        powertrain = 'combustion'
    key = 'dynamic' if dynamic else 'mapped' if contract['mapped'] else contract['model'] + ('Grade' if contract['grade'] else '')
    names = COLUMNS[key]
    columns = []
    empty = {'gear', 'shift_phase', 'boost_fraction', 'engine_K', 'engine_heat_W', 'engine_cooling_W', 'engine_torque_factor'} if not dynamic and powertrain == 'electric' else set()
    optional = {'input_efficiency', 'reported_efficiency', 'minimum_internal_step_s', 'chemical_energy_J', 'exhaust_energy_J', 'engine_thermal_energy_J'}
    for name in names:
        kind = {'Continuous': 'number', 'Exact': 'text', 'UInt': 'uint', 'Bool': 'bool', 'Time': 'time'}[TYPES[name]] if dynamic else 'uint' if name in {'gear', 'shift_phase', 'internal_substeps', 'aero_lookup_warnings', 'aero_step_warnings', 'aero_lateral_unapplied_reason', 'aero_hold_endpoint_warnings'} else 'bool' if name in {'aero_beta_defined', 'aero_interval_defined', 'aero_lateral_unapplied', 'aero_hold_endpoint_beta_defined'} else 'time' if name == 'time_s' else 'number'
        columns.append({'name': name, 'type': kind, 'optional': name in empty or (dynamic and name in optional)})
    samples, rows = [], []
    quantities = [{'name': 'kineticEnergyJ', 'value': 0, 'unit': 'J', 'frame': 'scalar', 'point': 'not applicable',
                   'pointUnavailableReason': '', 'meaning': 'software-only numeric fixture', 'unavailableReason': ''}]
    for step in range(2):
        motion = {k: 0 for k in SHAPES['motion']}
        motion['timeS'] = step * .001
        motion['roadGrade'] = .1 if contract['grade'] else 0
        extended = None
        if contract['model'] != 'legacy':
            extended = {k: 0 for k in SHAPES['extended']}
            thermal = not dynamic and powertrain == 'combustion'
            extended.update({k: 0 if thermal else None for k in SHAPES['thermal']})
            extended.update(internalSubsteps=0, gearIndexApplicable=not dynamic, gear=None if dynamic else 1,
                            shiftPhase=None if dynamic else 0, engineThermalAndBoostSupported=thermal,
                            axles=[{k: 0 for k in SHAPES['axle']} for _ in range(2)], slipPowerW=0, fuel=None)
            if dynamic:
                fuel = {k: 0 for k in SHAPES['fuel']}
                fuel.update(shaftPowerW=0, rearPowerW=0, generation=step, rejectedTrials=0, stageEvaluations=0, fuelRateKgS=0)
                extended['fuel'] = fuel
        side = {'id': 'A', 'powertrain': powertrain, 'motion': motion, 'extended': extended, 'quantities': copy.deepcopy(quantities),
                'display': {'speedKmh': 0, 'shaftSpeedRpm': 0}, 'spatial': {'positionM': [0, 0, 0], 'quaternionWxyz': [1, 0, 0, 0], 'forces': []}}
        samples.append({'generation': 1, 'acceptedStep': step, 'status': 'ready' if step == 0 else 'completed',
                        'model': contract['model'], 'modelVersion': contract['modelVersion'], 'integrator': contract['integrator'],
                        'units': 'SI', 'coordinates': SHAPES['coordinates'], 'scientificStatus': 'unvalidated', 'durable': False, 'sides': [side]})
        values = ['' if c['optional'] else 'software' if c['type'] == 'text' else '0' for c in columns]
        values[names.index('time_s')] = str(step * .001)
        if contract['model'] == 'legacy' and contract['grade']:
            values[names.index('grade')] = '0.1'
        if dynamic:
            values[names.index('run_status')] = 'ready' if step == 0 else 'completed'
            values[names.index('generation')] = str(step)
        stream = io.StringIO(newline='')
        csv.writer(stream, lineterminator='\n').writerow(values)
        rows.append(stream.getvalue())
    manifest_keys = SHAPES['dynamicManifest'] if dynamic else SHAPES['demoManifest'] + (SHAPES['mappedManifest'] if contract['mapped'] else [])
    manifest = {k: 'software-only' for k in manifest_keys}
    manifest.update(model=contract['model'], model_version=contract['modelVersion'], csv_schema=contract['csvSchema'],
                    manifest_schema=contract['manifestSchema'], integrator=contract['integrator'], scientific_validation='unvalidated',
                    entry_point='desktop', replayable=True, solver_threads=1, step_s=.001, csv_bytes=0, csv_file='', csv_sha256='',
                    execution_status='completed', options=[['--model', contract['model']]])
    if not dynamic:
        manifest['events'] = []
    if contract['mapped']:
        manifest['ride_height_m'] = 0
    if dynamic:
        cfg = json.loads((ROOT / 'tests/data/dynamic-d1.json').read_bytes())
        if contract_index == 6:
            # Exact source-backed fixture transform: tests/direct_rate_tests.cpp:71-92.
            def identities(value: Json) -> None:
                if isinstance(value, dict):
                    for k, child in value.items():
                        if k == 'applicableIdentity':
                            value[k] = DETAILS['genericRateIdentity']
                        else:
                            identities(child)
            identities(cfg)
            cfg['schema'] = DETAILS['rateConfigSchema']
            rate = cfg['fuelModel'].pop('bsfc')
            del rate['bsfcKgJ']
            rate['fuelRateKgS'] = [.001, .002, .003, .005]
            rate['source']['originalUnits'] = 'rad/s;N*m;K;kg/s'
            rate['source']['siUnits'] = 'rad/s;N*m;K;kg/s'
            cfg['fuelModel']['directRate'] = rate
        canonical = encode(cfg)
        manifest.update(csv_rows=2, dynamic_config_raw_bytes=len(canonical), dynamic_config_canonical_bytes=len(canonical),
                        dynamic_config_raw_sha256=digest(canonical), dynamic_config_canonical_sha256=digest(canonical),
                        dynamic_config_canonical=canonical.decode(), source_policy='Exploratory', fixed_vehicle_mass=True,
                        chemical_energy_closure_supported=False, engine_thermal_boost_supported=False, gear_index_applicable=False)
        manifest.update(dynamic_config_schema=cfg['schema'], configuration_id=cfg['configurationId'], applicable_identity=cfg['applicableIdentity'],
                        backend=DETAILS['dynamicBackend'], backend_version=contract['modelVersion'],
                        integration_identity=DETAILS['dynamicRateIntegration' if contract_index == 6 else 'dynamicIntegration'],
                        dynamic_config_canonical_format=DETAILS['canonicalFormat'])
    metadata = [{k: v for k, v in q.items() if k != 'value'} for q in quantities]
    payload = encode(samples)
    scope = Scope('software-session', 1, 1, 1, digest(payload))
    header = '# software-only consumer fixture; no native/scientific claim\n' + ','.join(names) + '\n'
    supplement = encode({'format': 'qt-csv-supplement-2', 'sessionId': scope.session, 'generation': 1, 'batchSequence': 1,
                         'firstAcceptedStep': 0, 'lastAcceptedStep': 1, 'sampleCount': 2, 'payloadSha256': scope.payload_hash,
                         'sides': [{'id': 'A', 'powertrain': powertrain, 'header': header, 'rows': rows, 'columns': columns,
                                    'manifest': manifest, 'statusMapping': 'identity', 'quantities': metadata, 'acceptedStatuses': [p['status'] for p in samples]}]})
    request = copy.deepcopy(RUN)
    request['identity'].update(model=contract['model'], modelVersion=contract['modelVersion'], integrator=contract['integrator'])
    request['timing']['durationS']['value'] = .001
    request['domain'].update(powertrain=powertrain, mappedAero=contract['mapped'], applicableIdentity='generic-rwd-epa-honda-l15b7-tier2-rate-v1' if contract_index == 6 else 'des004-synthetic-only' if dynamic else 'assumed-demo-only')
    request['domain']['roadGrade']['value'] = .1 if contract['grade'] else 0
    raw_input = encode(request)
    public_batch = encode({'apiVersion': 'workbench-api-v1', 'kind': 'batch', 'runId': 'software-run', 'generation': 1,
                           'batchId': 'batch_1', 'firstAcceptedStep': 0, 'acceptedStep': 1, 'sampleCount': 2, 'elapsedMs': 0,
                           'flushReason': 'completion', 'payload': {'artifactId': 'batch_1', 'sha256': scope.payload_hash}, 'durable': False})
    journal = digest(encode({'previous': digest(raw_input), 'batchSha256': digest(public_batch), 'payloadSha256': scope.payload_hash}))
    ack = encode({'apiVersion': 'workbench-api-v1', 'kind': 'ack', 'runId': 'software-run', 'generation': 1, 'batchId': 'batch_1',
                  'committedStep': 1, 'batchSha256': digest(public_batch), 'journalSha256': journal, 'durable': True})
    native_ack = encode({'protocol': 'workbench-worker-v2', 'sessionId': scope.session, 'seq': 3, 'kind': 'ack', 'status': 'completed',
                         'generation': 1, 'acceptedStep': 1, 'pendingSamples': 0, 'durable': False, 'scientificStatus': 'unvalidated',
                         'acknowledgedBatch': 1, 'recordingSha256': digest(supplement)})
    native_batch = encode({'protocol': 'workbench-worker-v2', 'sessionId': scope.session, 'seq': 1, 'kind': 'batch', 'status': 'completed',
                           'generation': 1, 'acceptedStep': 1, 'pendingSamples': 2, 'durable': False, 'scientificStatus': 'unvalidated',
                           'batchSequence': 1, 'firstAcceptedStep': 0, 'lastAcceptedStep': 1, 'sampleCount': 2, 'elapsedMs': 0,
                           'payloadSha256': scope.payload_hash, 'samplesJson': payload.decode()})
    return Capture('software-run', scope, public_batch, payload, supplement, ack, native_batch), raw_input, native_ack


def rehash(capture: Capture, raw_input: bytes, payload: bytes, supplement: bytes) -> Capture:
    batch, ack, native = json.loads(capture.public_batch), json.loads(capture.public_ack), json.loads(capture.native_batch)
    scope = replace(capture.scope, payload_hash=digest(payload))
    batch['payload']['sha256'] = scope.payload_hash
    batch_raw = encode(batch)
    ack['batchSha256'] = digest(batch_raw)
    ack['journalSha256'] = digest(encode({'previous': digest(raw_input), 'batchSha256': digest(batch_raw), 'payloadSha256': scope.payload_hash}))
    native.update(payloadSha256=scope.payload_hash, samplesJson=payload.decode())
    return replace(capture, scope=scope, public_batch=batch_raw, payload=payload, supplement=supplement, public_ack=encode(ack), native_batch=encode(native))


def prefix_fixture(index: int) -> tuple[Capture, bytes, bytes]:
    capture, raw_input, _ = fixture(index)
    request, p, s = json.loads(raw_input), json.loads(capture.payload), json.loads(capture.supplement)
    request['timing']['durationS']['value'] = .002
    p[-1]['status'] = 'paused'
    s['sides'][0]['acceptedStatuses'][-1] = 'paused'
    payload = encode(p)
    s['payloadSha256'] = digest(payload)
    if index < 5:
        s['sides'][0]['manifest']['execution_status'] = 'partial (exported before completion)'
    else:
        s['sides'][0]['rows'][-1] = s['sides'][0]['rows'][-1].replace('completed', 'paused')
    capture = rehash(capture, encode(request), payload, encode(s))
    native = json.loads(capture.native_batch)
    native['status'] = 'paused'
    capture = replace(capture, native_batch=encode(native))
    nack = encode({'protocol': 'workbench-worker-v2', 'sessionId': capture.scope.session, 'seq': 3, 'kind': 'ack', 'status': 'paused',
                   'generation': 1, 'acceptedStep': 1, 'pendingSamples': 0, 'durable': False, 'scientificStatus': 'unvalidated',
                   'acknowledgedBatch': 1, 'recordingSha256': digest(capture.supplement)})
    return capture, encode(request), nack


def initialize(directory: Path, index: int = 0, powertrain: str = 'electric') -> tuple[Ledger, Capture]:
    ledger = Ledger(directory)
    capture, raw_input, native_ack = fixture(index, powertrain)
    ledger.initialize(capture.run, 1, raw_input)
    ledger.capture(capture)
    ledger.confirm(capture, native_ack)
    ledger.observe_from_actor(capture.run, 1, {'generation': 1, 'acceptedStep': 1, 'committedStep': 1, 'confirmedStep': 1,
        'lastCommandSequence': 1, 'journalSha256': json.loads(capture.public_ack)['journalSha256'], 'status': 'completed',
        'error': None, 'pending': None, 'resetPending': False})
    return ledger, capture


def pages(raw: bytes, scope: Scope) -> list[bytes]:
    return [encode({'protocol': 'workbench-worker-v2', 'sessionId': scope.session, 'seq': index + 1, 'kind': 'recording',
                    'status': 'completed', 'generation': scope.generation, 'acceptedStep': scope.accepted, 'pendingSamples': 2,
                    'durable': False, 'scientificStatus': 'unvalidated', 'format': 'qt-csv-supplement-2', 'batchSequence': scope.batch,
                    'payloadSha256': scope.payload_hash, 'supplementSha256': digest(raw), 'offset': offset,
                    'nextOffset': offset + PAGE if offset + PAGE < len(raw) else None, 'totalBytes': len(raw),
                    'dataHex': raw[offset:offset + PAGE].hex()}) for index, offset in enumerate(range(0, len(raw), PAGE))]


def actor_fixture(directory: Path, index: int = 0, *, padding: int = 0, confirm: bool = True):
    """Real actor methods/stores with a software-only owned pipe; no launch."""
    from concurrent.futures import Future
    from queue import Queue
    from types import MethodType
    from tools.workbench_service.application import Application, Call, DDL
    from tools.workbench_service.records import Records
    from tools.workbench_service.store import Store
    from tools.workbench_service.recording_v2.bridge import PublicExports
    from tests.workbench_service.recording_v2.test_bridge import PipeFixture
    from tests.workbench_service.test_contracts import STATUS
    capture, raw_input, nack = fixture(index)
    if padding:
        s = json.loads(capture.supplement)
        s['sides'][0]['header'] = '# software-only padding ' + 'x' * padding + '\n' + s['sides'][0]['header']
        capture = replace(capture, supplement=encode(s))
        ack = json.loads(nack)
        ack['recordingSha256'] = digest(capture.supplement)
        nack = encode(ack)
    app = Application.__new__(Application)
    app.directory, app.store = directory, Store(directory)
    with app.store.connect() as db:
        db.executescript(DDL)
    app.store.create(capture.run, 1, raw_input)
    records = Records(app.store, capture.run, 1)
    capture = replace(capture, public_ack=records.persist(capture.public_batch, capture.payload).canonical)
    ledger = Ledger(directory / capture.run / 'recording-v2', budget_root=directory / capture.run)
    ledger.initialize(capture.run, 1, raw_input)
    ledger.capture(capture)
    if confirm:
        ledger.confirm(capture, nack)
        records.confirm_ack(capture.public_ack)
    status = copy.deepcopy(STATUS)
    status.update(runId=capture.run, generation=1, acceptedStep=1, committedStep=1, lastCommandSequence=1,
                  status='completed', identity=json.loads(raw_input)['identity'], durable=True)
    job = {'runId':capture.run,'state':'completed','status':status,'process':None,'cleanup':None,'error':None,
           'artifacts':[],'replayOf':None,'replay':None}
    with app.store.connect(transaction=True) as db:
        db.execute('INSERT INTO application_jobs VALUES(?,?,?,?)', (capture.run, raw_input, 'completed', encode(job)))
    app.calls, app.active, app.worker = Queue(maxsize=128), capture.run, PipeFixture(capture)
    app.automatic = app.stopping = False
    app.exports = PublicExports(app)
    app.invoke = MethodType(lambda owner, operation, run_id='', raw=b'': owner._dispatch(Call(operation, run_id, raw, Future())), app)
    return app, capture
