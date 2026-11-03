"""Real disk journals, externally killed writers and OS error boundaries.

Only this assigned test module may own the fixtures, subprocess entrypoint and
negative scenarios; keeping them together avoids modifying shared QA harnesses.
"""
# noqa: SIZE_OK — the assignment permits exactly one persistence test file.
from __future__ import annotations

from contextlib import closing, contextmanager
import copy
import ctypes
import errno
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from typing import Final
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import zipfile

from tools.workbench_service.contracts import ContractError, digest, encoded, parse
from tools.workbench_service.records import Records
from tools.workbench_service.store import Store
from tests.workbench_service.test_contracts import RUN, STATUS

ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path('C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe')

# Unmodified workbench-worker-v1 prepare payload captured from task9's real
# worker (sample-example.payload.json); SHA256 83c249b9...a9964227.
NATIVE_SAMPLE: Final = b"[{\"acceptedStep\":0,\"coordinates\":\"right-handed world Z up; body X forward, Y left; grade uses road tangent/normal; flat extended uses body longitudinal velocity and yaw-only world path; scalar projections are not 3D wrenches\",\"durable\":false,\"generation\":1,\"integrator\":\"implicit-midpoint\",\"model\":\"legacy\",\"modelVersion\":\"assumed-1d-v0.1\",\"scientificStatus\":\"unvalidated\",\"sides\":[{\"extended\":null,\"id\":\"A\",\"motion\":{\"accelerationMps2\":2.8530233249999997,\"aeroForceN\":0,\"brakeForceN\":0,\"dissipatedEnergyJ\":0,\"domainReactionN\":0,\"driveForceN\":4753.125,\"energyResidualJ\":0,\"gravityAlongRoadForceN\":0,\"gravityForceN\":-15690.639999999999,\"kineticEnergyJ\":0,\"mechanicalPowerW\":0,\"normalForceN\":15690.639999999999,\"positionM\":0,\"potentialEnergyJ\":0,\"roadAngleRad\":0,\"roadGrade\":0,\"rollingForceN\":-188.28767999999999,\"shaftSpeedRadS\":0,\"shaftTorqueNm\":169,\"speedMps\":0,\"timeS\":0,\"wheelAngleRad\":0,\"workJ\":0,\"worldXPositionM\":0,\"worldZPositionM\":0},\"powertrain\":\"electric\",\"quantities\":[{\"frame\":\"world Z\",\"meaning\":\"single gravity load; not an additional force to apply\",\"name\":\"gravityWorldZForceN\",\"point\":\"lumped CG\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"N\",\"value\":-15690.639999999999},{\"frame\":\"road tangent +t\",\"meaning\":\"projection of the same gravity load; never apply twice\",\"name\":\"gravityAlongRoadForceN\",\"point\":\"lumped CG\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"N\",\"value\":0},{\"frame\":\"road normal +n\",\"meaning\":\"aggregate support; spatial contacts unresolved\",\"name\":\"normalForceN\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"\",\"unit\":\"N\",\"value\":15690.639999999999},{\"frame\":\"road tangent +t\",\"meaning\":\"longitudinal endpoint aero load; no full 3D wrench\",\"name\":\"aeroLongitudinalForceN\",\"point\":\"lumped CG\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"N\",\"value\":0},{\"frame\":\"road tangent +t\",\"meaning\":\"forward-only domain reaction; zero actual work, not parking brake\",\"name\":\"domainReactionN\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"\",\"unit\":\"N\",\"value\":0},{\"frame\":\"scalar\",\"meaning\":\"translational kinetic energy\",\"name\":\"kineticEnergyJ\",\"point\":\"not applicable\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"J\",\"value\":0},{\"frame\":\"scalar\",\"meaning\":\"gravity potential change from initial CG height\",\"name\":\"potentialEnergyJ\",\"point\":\"not applicable\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"J\",\"value\":0},{\"frame\":\"scalar\",\"meaning\":\"actual kinematic shaft speed; not teaching RPM or idle floor\",\"name\":\"shaftSpeedRadS\",\"point\":\"not applicable\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"rad/s\",\"value\":0},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"aeroForceZ\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"vertical aerodynamic force is not consumed by this model\",\"unit\":\"N\",\"value\":null},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"aeroMomentX\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"roll aerodynamic moment is not consumed by this model\",\"unit\":\"N*m\",\"value\":null},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"aeroMomentY\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"pitch aerodynamic moment is not consumed by this model\",\"unit\":\"N*m\",\"value\":null},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"chemicalEnergyResidualJ\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"fuel chemical energy closure is not modeled\",\"unit\":\"J\",\"value\":null},{\"frame\":\"road tangent +t\",\"meaning\":\"aggregate contact port; spatial contact unresolved\",\"name\":\"driveForceN\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"\",\"unit\":\"N\",\"value\":4753.125},{\"frame\":\"road tangent +t\",\"meaning\":\"aggregate contact port; signed braking force\",\"name\":\"brakeForceN\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"\",\"unit\":\"N\",\"value\":0},{\"frame\":\"road tangent +t\",\"meaning\":\"aggregate rolling resistance; no wheel-slip model\",\"name\":\"rollingForceN\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"\",\"unit\":\"N\",\"value\":-188.28767999999999},{\"frame\":\"scalar\",\"meaning\":\"legacy T*omega = driveForce*speed only\",\"name\":\"sourcePowerW\",\"point\":\"not applicable\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"W\",\"value\":0},{\"frame\":\"scalar\",\"meaning\":\"accepted drive work plus positive aero work\",\"name\":\"workJ\",\"point\":\"not applicable\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"J\",\"value\":0},{\"frame\":\"scalar\",\"meaning\":\"brake, rolling and negative aero work\",\"name\":\"dissipatedEnergyJ\",\"point\":\"not applicable\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"J\",\"value\":0},{\"frame\":\"scalar\",\"meaning\":\"K-K0+potential-work+dissipation; no rotational kinetic energy\",\"name\":\"mechanicalEnergyResidualJ\",\"point\":\"not applicable\",\"pointUnavailableReason\":\"\",\"unavailableReason\":\"\",\"unit\":\"J\",\"value\":0},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"fuelConsumedKg\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"legacy has no fuel inventory model\",\"unit\":\"kg\",\"value\":null},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"fuelRateKgS\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"legacy has no fuel-rate model\",\"unit\":\"kg/s\",\"value\":null},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"engineTemperatureK\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"legacy has no thermal model\",\"unit\":\"K\",\"value\":null},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"frontContactForceN\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"legacy has no resolved axle tire-slip forces\",\"unit\":\"N\",\"value\":null},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"rearContactForceN\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"legacy has no resolved axle tire-slip forces\",\"unit\":\"N\",\"value\":null},{\"frame\":\"unavailable\",\"meaning\":\"unavailable\",\"name\":\"aeroMomentZ\",\"point\":null,\"pointUnavailableReason\":\"spatial application/reference point not resolved by this reduction\",\"unavailableReason\":\"legacy has no yaw dynamics\",\"unit\":\"N*m\",\"value\":null}]}],\"status\":\"ready\",\"units\":\"SI\"}]"


def request() -> bytes:
    value = copy.deepcopy(RUN)
    value['timing']['durationS']['value'] = .003
    return json.dumps(value, indent=2).encode()


class MappedExportAdmissionTests(unittest.TestCase):
    """Actual actor/HTTP methods and durable records; no native/map approval."""
    def test_mapped_context_create_and_finalize_when_map_admission_is_unavailable(self) -> None:
        from tests.workbench_service.recording_v2.fixtures import actor_fixture
        from tests.workbench_service.recording_v2.test_bridge import BridgeTests
        directory = Path(os.environ['RECORDING_EVIDENCE_DIR']) / 'mapped-admission-unavailable'
        directory.mkdir()
        app, capture = actor_fixture(directory, 4)
        route = '/api/v1/runs/' + capture.run + '/exports'
        context = BridgeTests.route(self, app, 'GET', route)
        value = BridgeTests.intent(self, context)
        outcomes = {}
        for operation in ['create', 'finalize']:
            try:
                result = (BridgeTests.route(self, app, 'POST', route, encoded(value)) if operation == 'create' else
                          app.exports.finalize_before_close(app._job(capture.run)))
                outcomes[operation] = {'refused':False, 'result':result}
            except ContractError as error:
                outcomes[operation] = {'refused':True, 'code':error.code, 'pointer':error.pointer, 'reason':error.reason}
        with app.store.connect() as db:
            original = tuple(db.execute('SELECT raw,payload,ack FROM batches WHERE run=?', (capture.run,)).fetchone())
            intents = db.execute('SELECT count(*) FROM recording_export_intents').fetchone()[0]
        observation = {'scope':'real actor/Handler/SQLite; software-only mapped producer specimen, never approved',
            'broadModel':context['identity']['model'], 'recordedVersion':json.loads(capture.supplement)['sides'][0]['manifest']['model_version'],
            'context':context, 'outcomes':outcomes,'nativePipeCalls':app.worker.calls,'intentRows':intents,
            'originalsUnchanged':original == (capture.public_batch,capture.payload,capture.public_ack)}
        (directory / 'mapped-counterexample.json').write_bytes(encoded(observation))
        self.assertEqual(context['identity']['model'], 'extended')
        self.assertFalse(context['eligible'])
        self.assertIn('mapped', context['reason'].lower())
        for operation in outcomes.values():
            self.assertTrue(operation['refused'])
            self.assertEqual(operation['code'], 'UnsupportedCombination')
        self.assertEqual(app.worker.calls, [])
        self.assertEqual(intents, 0)
        self.assertTrue(observation['originalsUnchanged'])

    def test_nonmapped_extended_when_actual_recorded_domain_is_available(self) -> None:
        from tests.workbench_service.recording_v2.fixtures import actor_fixture
        from tests.workbench_service.recording_v2.test_bridge import BridgeTests
        directory = Path(os.environ['RECORDING_EVIDENCE_DIR']) / 'nonmapped-extended-admission'
        directory.mkdir()
        app, capture = actor_fixture(directory, 2)
        route = '/api/v1/runs/' + capture.run + '/exports'
        context = BridgeTests.route(self, app, 'GET', route)
        self.assertEqual(context['identity']['model'], 'extended')
        self.assertTrue(context['eligible'])
        value = BridgeTests.intent(self, context)
        result = BridgeTests.route(self, app, 'POST', route, encoded(value))
        self.assertEqual(result['kind'], 'nativeExportReceipt')
        self.assertEqual(result['completeness'], 'complete')
        (directory / 'nonmapped-positive.json').write_bytes(encoded({'scope':'software-only native pipe; real actor/Handler/files',
            'context':context,'receipt':result,'recordedVersion':json.loads(capture.supplement)['sides'][0]['manifest']['model_version']}))

    def test_mapped_caller_approval_flag_cannot_grant_admission(self) -> None:
        from tests.workbench_service.recording_v2.fixtures import actor_fixture
        from tests.workbench_service.recording_v2.test_bridge import BridgeTests
        directory = Path(os.environ['RECORDING_EVIDENCE_DIR']) / 'mapped-caller-flags'
        directory.mkdir()
        app, capture = actor_fixture(directory, 4)
        route = '/api/v1/runs/' + capture.run + '/exports'
        context = BridgeTests.route(self, app, 'GET', route)
        value = BridgeTests.intent(self, context)
        with self.assertRaises(ContractError) as denied:
            BridgeTests.route(self, app, 'POST', route, encoded(dict(value, mappedApproved=True)))
        self.assertEqual(denied.exception.code, 'InvalidType')
        self.assertEqual(app.worker.calls, [])
        (directory / 'caller-flag-refusal.json').write_bytes(encoded({'code':denied.exception.code,
            'nativeCalls':0,'fixtureApprovalGranted':False}))


class NativeExportByteTests(unittest.TestCase):
    def test_recovery_when_native_ack_is_durable_before_public_confirmation(self) -> None:
        from tests.workbench_service.recording_v2.fixtures import actor_fixture
        directory = Path(os.environ['RECORDING_EVIDENCE_DIR']) / 'native-ack-confirmation-window'
        directory.mkdir()
        app, capture = actor_fixture(directory)
        # Software fault checkpoint: exact originals/positive native ACK exist,
        # while public confirmation metadata represents its pre-commit state.
        with app.store.connect(transaction=True) as db:
            db.execute('UPDATE runs SET confirmed=NULL,pending=? WHERE run=?', (parse(capture.public_batch).canonical, capture.run))
            db.execute('UPDATE batches SET confirmed=0 WHERE run=?', (capture.run,))
        app.active, app.worker = None, None
        recovered = app.invoke('exportRecover', capture.run, b'{}')
        with app.store.connect() as db:
            state = app.store.run(db, (capture.run,1))
            self.assertEqual(state['confirmed'], 1)
            self.assertIsNone(state['pending'])
            original = db.execute('SELECT raw,payload,ack FROM batches WHERE run=?', (capture.run,)).fetchone()
        self.assertEqual(tuple(original), (capture.public_batch,capture.payload,capture.public_ack))
        self.assertEqual(recovered['reconciledBatches'], 1)
        self.assertFalse(recovered['nativeLaunched'])
        (directory / 'conclusive-ack-reconciliation.json').write_bytes(encoded({'recovered':recovered,
            'originalsUnchanged':True,'publicConfirmationReconciled':True,'scope':'software fault checkpoint, real SQLite'}))

    def test_export_when_public_original_differs_despite_unchanged_canonical_hash(self) -> None:
        from tests.workbench_service.recording_v2.fixtures import actor_fixture
        directory = Path(os.environ['RECORDING_EVIDENCE_DIR']) / 'public-original-mismatch'
        directory.mkdir()
        app, capture = actor_fixture(directory)
        ledger = app.exports.ledger(capture.run)
        records = Records(app.store, capture.run, 1)
        records.verify_native_export(ledger)
        with app.store.connect(transaction=True) as db:
            db.execute('UPDATE batches SET raw=? WHERE run=?', (capture.public_batch + b' ', capture.run))
        with self.assertRaisesRegex(ContractError, 'Public/private original'):
            records.verify_native_export(ledger)
        (directory / 'original-byte-refusal.json').write_bytes(encoded({'rehashedCanonicalStillInsufficient':True,
            'originalRawMismatchRefused':True,'softwareProducerSpecimen':True}))


def status(step: int, committed: int | None, *, terminal: str = 'running') -> bytes:
    value = dict(STATUS, acceptedStep=step, committedStep=committed,
        status=terminal, durable=committed == step)
    return encoded(value)


def batch(first: int, last: int) -> tuple[bytes, bytes]:
    # Same sample fields as worker9's sample() serialization; never public status.
    identity = RUN['identity']
    snapshots = [{'generation': 0, 'acceptedStep': step, 'status': 'running',
        'model': identity['model'], 'modelVersion': identity['modelVersion'], 'integrator': identity['integrator'],
        'units': RUN['units'], 'coordinates': RUN['coordinates'], 'scientificStatus': 'unvalidated',
        'durable': False, 'sides': copy.deepcopy(STATUS['sides'])} for step in range(first, last + 1)]
    payload = json.dumps(snapshots, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    value = {'apiVersion': 'workbench-api-v1', 'kind': 'batch', 'runId': 'run-5', 'generation': 0,
        'batchId': f'batch-{first}', 'firstAcceptedStep': first, 'acceptedStep': last,
        'sampleCount': last - first + 1, 'elapsedMs': 20, 'flushReason': 'deadline',
        'payload': {'artifactId': f'payload-{first}', 'sha256': digest(payload)}, 'durable': False}
    return encoded(value), payload


def initialized(directory: Path, *, checkpoint=None) -> tuple[Store, Records]:
    store = Store(directory) if checkpoint is None else Store(directory, checkpoint=checkpoint)
    store.create('run-5', 0, request())
    return store, Records(store, 'run-5', 0)


def accepted(records: Records, first: int, last: int) -> bytes:
    raw, payload = batch(first, last)
    ack = records.persist(raw, payload).canonical
    records.confirm_ack(ack)
    return ack


def crash_child(directory: Path, target: str) -> None:
    armed, transaction = False, False

    def checkpoint(stage: str) -> None:
        nonlocal transaction
        if armed and stage == 'before_transaction':
            transaction = True
        if armed and transaction and stage == target:
            print(json.dumps({'barrier': stage, 'pid': os.getpid()}), flush=True)
            sys.stdin.buffer.read(1)

    _, records = initialized(directory, checkpoint=checkpoint)
    def acknowledge(first: int, last: int) -> None:
        ack = records.persist(*batch(first, last))
        with (directory / f'returned-ack-{first}.json').open('wb') as stream:
            stream.write(ack.canonical)
            stream.flush()
            os.fsync(stream.fileno())
        records.confirm_ack(ack.canonical)

    acknowledge(0, 1)
    armed = True
    acknowledge(2, 3)
    records.seal(status(3, 3, terminal='completed'))


@contextmanager
def deny_rename(path: Path):
    """Hold a real Windows file handle without FILE_SHARE_DELETE."""
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        if not kernel.CloseHandle(handle):
            raise ctypes.WinError(ctypes.get_last_error())


class RecordsTests(unittest.TestCase):
    def setUp(self):
        evidence = os.environ.get('WB_RECORD_EVIDENCE')
        if evidence:
            self.directory = Path(evidence) / self._testMethodName
            self.directory.mkdir(parents=True, exist_ok=False)
        else:
            temporary = tempfile.TemporaryDirectory(prefix='wb-records-')
            self.addCleanup(temporary.cleanup)
            self.directory = Path(temporary.name)

    def test_optional_native_spatial_schema_rejects_before_persistence(self) -> None:
        # Given a complete immutable store and a native artifact with malformed numeric coordinates.
        store, records = initialized(self.directory)
        raw, payload = batch(0, 0)
        samples = json.loads(payload)
        samples[0]['sides'][0]['spatial'] = {'positionM': [1, 2], 'quaternionWxyz': [1, 0, 0, 0], 'forces': []}
        payload = encoded(samples)
        wire = json.loads(raw)
        wire['payload']['sha256'] = digest(payload)
        # When the optional spatial extension contradicts its published finite-tuple contract.
        with self.assertRaises(ContractError):
            records.persist(encoded(wire), payload)
        # Then no batch or ACK may replace the prior durable boundary.
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0], 0)

    def test_captured_native_coordinates_preserve_original_bytes(self) -> None:
        # Given the complete original worker array, including native frame text.
        payload = NATIVE_SAMPLE
        self.assertEqual(digest(payload), '83c249b95aa41aae7b5614d0c416746ad6a2f4ac06a67ab05b949fb9a9964227')
        store = Store(self.directory)
        store.create('run-5', 1, request())
        records = Records(store, 'run-5', 1)
        wire = dict(json.loads(batch(0, 0)[0]), generation=1,
            payload={'artifactId': 'captured-native', 'sha256': digest(payload)})
        # When exact native bytes are committed, ACKed and packaged.
        ack = records.persist(encoded(wire), payload)
        records.confirm_ack(ack.canonical)
        terminal = encoded(dict(json.loads(status(0, 0, terminal='cancelled')), generation=1))
        package = records.export_partial(terminal, 'captured-initial-prefix')
        # Then the disk and reopened package retain original bytes and frame.
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT payload FROM batches').fetchone()[0], payload)
        with zipfile.ZipFile(package) as archive:
            self.assertEqual(archive.read('batch-0.native.json'), payload)
        self.assertEqual(Records.read_package(package)['confirmedStep'], 0)

    def test_wrong_or_unknown_native_coordinates_are_rejected(self) -> None:
        # Given otherwise valid native samples with independently corrupted frames.
        store = Store(self.directory)
        store.create('run-5', 1, request())
        records = Records(store, 'run-5', 1)
        native = json.loads(NATIVE_SAMPLE)[0]['coordinates']
        for coordinates in ('LH_X_FORWARD_Y_LEFT_Z_UP', native.replace('Y left', 'Y right'),
                native + ' unknown-version', '', None, [], {}):
            with self.subTest(coordinates=coordinates):
                value = json.loads(NATIVE_SAMPLE)
                value[0]['coordinates'] = coordinates
                payload = encoded(value)
                wire = dict(json.loads(batch(0, 0)[0]), generation=1,
                    payload={'artifactId': 'wrong-frame', 'sha256': digest(payload)})
                # When admission checks a correctly hashed but wrong frame.
                with self.assertRaises(ContractError):
                    records.persist(encoded(wire), payload)
        # Then no corrupted sample was committed.
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0], 0)

    def test_two_batches_seal_reopen_exact_originals_and_initial_sample(self):
        # Given two distinct public-grid prefixes and the original spaced input.
        store, records = initialized(self.directory)
        first_ack = accepted(records, 0, 1)
        second_ack = accepted(records, 2, 3)
        # When the fully confirmed final boundary is sealed and reopened.
        path = records.seal(status(3, 3, terminal='completed'))
        manifest = Records.read_package(path)
        reopened = Store(self.directory)
        # Then original bytes, SI identity, initial step and hashes survive.
        self.assertTrue(manifest['complete'])
        self.assertEqual((manifest['committedStep'], manifest['confirmedStep']), (3, 3))
        with zipfile.ZipFile(path) as package:
            self.assertEqual(package.read('input.json'), request())
            self.assertEqual(package.read('batch-0.native.json'), batch(0, 1)[1])
            self.assertEqual(package.read('batch-2.native.json'), batch(2, 3)[1])
            self.assertEqual(json.loads(package.read('batch-0.native.json'))[0]['acceptedStep'], 0)
            self.assertEqual(package.read('batch-0.ack.json'), first_ack)
            self.assertEqual(package.read('batch-2.ack.json'), second_ack)
        with reopened.connect() as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA synchronous').fetchone()[0], 2)
            self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
            self.assertEqual(db.execute('SELECT sum(last-first+1) FROM batches').fetchone()[0], 4)
        self.assertEqual(records.seal(status(3, 3, terminal='completed')), path)

    def test_exact_ack_hashes_predecessor_and_idempotent_retry(self):
        # Given a committed batch whose ACK was not yet delivered.
        store, records = initialized(self.directory)
        raw, payload = batch(0, 1)
        first = records.persist(raw, payload)
        # When identical bytes are retransmitted.
        second = records.persist(raw, payload)
        # Then one transaction's ACK, exact batch hash and predecessor return.
        self.assertEqual(first.canonical, second.canonical)
        self.assertEqual(first.data()['batchSha256'], digest(parse(raw).canonical))
        self.assertEqual(first.data()['journalSha256'], digest(encoded({'previous': digest(parse(request()).canonical),
            'batchSha256': digest(parse(raw).canonical), 'payloadSha256': digest(payload)})))
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0], 1)
            self.assertIsNotNone(store.run(db, ('run-5', 0))['pending'])

    def test_unresolved_final_batch_blocks_seal_and_next_batch(self):
        # Given a second batch committed but without positive ACK acceptance.
        store, records = initialized(self.directory)
        accepted(records, 0, 1)
        records.persist(*batch(2, 3))
        # When completion or further advancement is requested.
        with self.assertRaises(ContractError):
            records.seal(status(3, 3, terminal='completed'))
        with self.assertRaises(ContractError):
            records.persist(*batch(4, 4))
        # Then unresolved accounting remains and no complete artifact exists.
        with store.connect() as db:
            row = store.run(db, ('run-5', 0))
            self.assertEqual((row['committed'], row['confirmed']), (3, 1))
            self.assertIsNotNone(row['pending'])
        self.assertEqual(list(self.directory.rglob('*.wbpkg')), [])

    def test_partial_failed_cancelled_unknown_preserve_confirmed_prefix(self):
        # Given a confirmed initial prefix and terminal observations.
        _, records = initialized(self.directory)
        accepted(records, 0, 1)
        for terminal in ('failed', 'cancelled', 'unknown'):
            with self.subTest(terminal=terminal):
                # When a partial package is exported.
                path = records.export_partial(status(2, 1, terminal=terminal), terminal + '-actual-reason')
                value = Records.read_package(path)
                # Then failure metadata cannot become completion.
                self.assertFalse(value['complete'])
                self.assertEqual(value['confirmedStep'], 1)
                self.assertEqual(value['reason'], terminal + '-actual-reason')
                with zipfile.ZipFile(path) as archive:
                    self.assertEqual(parse(archive.read('status.json')).data()['acceptedStep'], 2)

    def test_reject_bad_hash_gap_duplicate_payload_identity_and_oversize(self):
        # Given independently malformed batch and sample bytes.
        _, records = initialized(self.directory)
        raw, payload = batch(0, 1)
        altered = json.loads(raw)
        altered['payload']['sha256'] = '0' * 64
        cases = [(encoded(altered), payload), batch(1, 2), (raw, payload + b'\n')]
        for mutate in ('acceptedStep', 'modelVersion', 'units', 'generation'):
            rows = json.loads(payload)
            rows[1][mutate] = {'acceptedStep': 0, 'modelVersion': 'invented-model',
                'units': 'CGS', 'generation': 1}[mutate]
            changed = json.dumps(rows, separators=(',', ':')).encode()
            wire = json.loads(raw)
            wire['payload']['sha256'] = digest(changed)
            cases.append((encoded(wire), changed))
        wire = json.loads(raw)
        wire.update(sampleCount=129, acceptedStep=128)
        cases.append((encoded(wire), payload))
        for malformed in (b'\xff', b'\xef\xbb\xbf[]', b'{}', b'[]', b'[NaN]', b' ' * 4194305,
                payload.replace(b'"acceptedStep":0', b'"acceptedStep":0,"acceptedStep":0', 1),
                payload.replace(b'"acceptedStep":0', b'"acceptedStep":false', 1),
                payload.replace(b'"durable":false', b'"durable":true', 1)):
            wire = json.loads(raw)
            wire['payload']['sha256'] = digest(malformed)
            cases.append((encoded(wire), malformed))
        # When each external inconsistency enters persistence; then reject it.
        for raw, payload in cases:
            with self.subTest(raw=raw[:80]), self.assertRaises(ContractError):
                records.persist(raw, payload)

    def test_forged_ack_and_mutated_batch_id_are_rejected(self):
        # Given one real committed batch.
        _, records = initialized(self.directory)
        raw, payload = batch(0, 1)
        ack = records.persist(raw, payload)
        # When hashes or an existing batch payload change; then reject.
        forged = dict(ack.data(), journalSha256='f' * 64)
        with self.assertRaises(ContractError):
            records.confirm_ack(encoded(forged))
        changed = dict(json.loads(raw), flushReason='pause')
        with self.assertRaises(ContractError):
            records.persist(encoded(changed), payload)

    def test_real_sqlite_full_rolls_back_and_retains_pending_intent(self):
        # Given a real SQLite file restricted to its current page count.
        class LimitedStore(Store):
            limited = False

            @contextmanager
            def connect(self, *, transaction=False):
                with super().connect(transaction=transaction) as db:
                    if self.limited:
                        count = db.execute('PRAGMA page_count').fetchone()[0]
                        db.execute(f'PRAGMA max_page_count={count}')
                    yield db

        store = LimitedStore(self.directory)
        store.create('run-5', 0, request())
        records = Records(store, 'run-5', 0)
        accepted(records, 0, 1)
        store.checkpoint = lambda stage: setattr(store, 'limited', True) if stage == 'before_transaction' else None
        raw, payload = batch(2, 3)
        snapshots = json.loads(payload)
        for snapshot in snapshots:
            quantity = snapshot['sides'][0]['quantities'][0]
            snapshot['sides'][0]['quantities'] = [dict(quantity, name=f'stress-{index}',
                meaning='capacity stress ' * 128) for index in range(8)]
        payload = json.dumps(snapshots, separators=(',', ':')).encode()
        value = json.loads(raw)
        value['payload']['sha256'] = digest(payload)
        # When the next payload exceeds the actual SQLite disk-page boundary.
        with self.assertRaises(ContractError) as caught:
            records.persist(encoded(value), payload)
        # Then the native sqlite FULL error propagates, with no invented ACK.
        self.assertEqual(caught.exception.__cause__.sqlite_errorcode, sqlite3.SQLITE_FULL)
        store.limited = False
        with store.connect() as db:
            row = store.run(db, ('run-5', 0))
            self.assertEqual((row['committed'], row['confirmed']), (1, 1))
            self.assertIsNotNone(row['pending'])
            self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0], 1)
        path = records.export_partial(status(3, 1, terminal='failed'), 'SQLITE_FULL')
        self.assertFalse(Records.read_package(path)['complete'])

    def test_native_samplesjson_bytes_bound_before_ack_without_projection(self):
        # Given exact native array bytes with a deliberately distinct float spelling.
        store, records = initialized(self.directory)
        raw, original = batch(0, 1)
        payload = original.replace(b'"value":null', b'"value":1.2300e+00')
        self.assertNotEqual(payload, encoded(json.loads(payload)))
        public_batch = dict(json.loads(raw))
        public_batch['payload']['sha256'] = digest(payload)
        raw = encoded(public_batch)
        # When persisting original bytes, the application can translate the ACK.
        ack = records.persist(raw, payload)
        native_payload_sha = digest(payload)
        # Then native payload hash, public batch hash and chained hash remain distinct.
        self.assertEqual(public_batch['payload']['sha256'], native_payload_sha)
        self.assertEqual(ack.data()['batchSha256'], digest(parse(raw).canonical))
        self.assertNotEqual(ack.data()['batchSha256'], native_payload_sha)
        with store.connect() as db:
            saved = db.execute('SELECT payload,ack FROM batches').fetchone()
            self.assertEqual(saved['payload'], payload)
            self.assertEqual(saved['ack'], ack.canonical)
        records.confirm_ack(ack.canonical)
        path = records.export_partial(status(1, 1, terminal='cancelled'), 'explicit-cancel')
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.read('batch-0.native.json'), payload)
        self.assertEqual(Records.read_package(path)['confirmedStep'], 1)

    def test_enospc_fsync_prevents_complete_publication(self):
        # Given a fully ACKed real disk journal.
        _, records = initialized(self.directory)
        accepted(records, 0, 1)
        accepted(records, 2, 3)
        # When the OS fsync boundary reports ENOSPC after actual package writes.
        with patch('tools.workbench_service.records.os.fsync', side_effect=OSError(errno.ENOSPC, 'injected disk full')):
            with self.assertRaises(ContractError) as caught:
                records.seal(status(3, 3, terminal='completed'))
        # Then no published complete file or temporary leak survives.
        self.assertEqual(caught.exception.__cause__.errno, errno.ENOSPC)
        self.assertEqual(list(self.directory.rglob('*.wbpkg')), [])
        self.assertEqual(list(self.directory.rglob('*.partial')), [])

    def test_actual_windows_permission_boundary_prevents_rename(self):
        # Given a real immutable-package write and an OS sharing-denial handle.
        _, records = initialized(self.directory)
        accepted(records, 0, 1)
        accepted(records, 2, 3)

        def checkpoint(stage):
            if stage == 'before_rename':
                temporary = next(self.directory.rglob('*.partial'))
                lock = deny_rename(temporary)
                lock.__enter__()
                self.addCleanup(temporary.unlink, missing_ok=True)
                self.addCleanup(lock.__exit__, None, None, None)

        records.store.checkpoint = checkpoint
        # When rename attempts to delete the name of the locked OS file.
        with self.assertRaises(ContractError) as caught:
            records.seal(status(3, 3, terminal='completed'))
        # Then actual Windows denial (not a mock) leaves no complete package.
        self.assertIsInstance(caught.exception.__cause__, PermissionError)
        self.assertEqual(list(self.directory.rglob('*.wbpkg')), [])

    def test_actual_database_write_permission_failure_retains_prior_ack(self):
        # Given a real database opened by an OS handle denying write sharing.
        store, records = initialized(self.directory)
        accepted(records, 0, 1)
        # When persistence tries to open the protected SQLite file.
        with deny_rename(store.path):
            with self.assertRaises(ContractError) as caught:
                records.persist(*batch(2, 3))
        # Then no ACK was fabricated and the actual previous prefix is intact.
        self.assertEqual(caught.exception.code, 'RecordingFailed')
        with store.connect() as db:
            row = store.run(db, ('run-5', 0))
            self.assertEqual((row['committed'], row['confirmed']), (1, 1))
        path = records.export_partial(status(3, 1, terminal='failed'), 'database-write-denied')
        self.assertFalse(Records.read_package(path)['complete'])

    def test_capacity_and_short_barrier_keep_all_public_samples(self):
        # Given a 129-sample run spanning the exact 128/20ms batch limit.
        raw = json.loads(request())
        raw['timing']['durationS']['value'] = .128
        store = Store(self.directory)
        store.create('run-5', 0, encoded(raw))
        records = Records(store, 'run-5', 0)
        first, payload = batch(0, 127)
        first = encoded(dict(json.loads(first), flushReason='capacity'))
        ack = records.persist(first, payload)
        records.confirm_ack(ack.canonical)
        # When a short completion barrier flushes the final sample.
        final, payload = batch(128, 128)
        final = encoded(dict(json.loads(final), elapsedMs=0, flushReason='completion'))
        ack = records.persist(final, payload)
        records.confirm_ack(ack.canonical)
        package = records.seal(status(128, 128, terminal='completed'))
        # Then all 129 original grid snapshots survive without resampling.
        self.assertTrue(Records.read_package(package)['complete'])
        with zipfile.ZipFile(package) as archive:
            steps = [sample['acceptedStep'] for name in ('batch-0.native.json', 'batch-128.native.json')
                for sample in json.loads(archive.read(name))]
            self.assertEqual(steps, list(range(129)))

    def test_horizon_and_stale_final_status_cannot_be_sealed(self):
        # Given all four samples confirmed for the frozen horizon.
        _, records = initialized(self.directory)
        accepted(records, 0, 1)
        accepted(records, 2, 3)
        # When a caller invents an extra step or supplies an obsolete disk view.
        with self.assertRaises(ContractError):
            records.persist(*batch(4, 4))
        with self.assertRaises(ContractError):
            records.seal(status(3, 1, terminal='completed'))
        self.assertEqual(list(self.directory.rglob('*.wbpkg')), [])

    def test_package_corrupt_bytes_manifest_and_forged_completion_rejected(self):
        # Given an actual readable partial package with a confirmed short prefix.
        _, records = initialized(self.directory)
        accepted(records, 0, 1)
        original = records.export_partial(status(2, 1, terminal='failed'), 'failure')
        with zipfile.ZipFile(original) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        # When bytes or metadata are altered, including a self-consistent fake seal.
        for corruption in ('payload', 'manifest', 'complete'):
            with self.subTest(corruption=corruption):
                changed = dict(entries)
                if corruption == 'payload':
                    changed['batch-0.native.json'] += b'\n'
                else:
                    manifest = json.loads(changed['manifest.json'])
                    manifest['complete'] = True
                    changed['manifest.json'] = encoded(manifest)
                folder = self.directory / corruption
                folder.mkdir()
                name = digest(changed['manifest.json']) if corruption == 'complete' else original.stem
                target = folder / (name + '.wbpkg')
                with zipfile.ZipFile(target, 'w') as archive:
                    for name, value in changed.items():
                        archive.writestr(name, value)
                # Then a hash mismatch or impossible completion is observable.
                with self.assertRaises(ContractError):
                    Records.read_package(target)

    def test_crash_boundaries_external_kill_and_reopen(self):
        # Given owned writer children blocked at exact production checkpoints.
        observations = []
        for barrier in ('before_transaction', 'before_commit', 'after_commit', 'before_ack',
                'after_ack', 'before_rename', 'after_rename'):
            with self.subTest(barrier=barrier):
                directory = self.directory / barrier
                env = dict(os.environ, PYTHONNOUSERSITE='1')
                argv = [str(PYTHON), '-X', 'utf8', '-B', '-m', __name__, '--crash', str(directory), barrier]
                with subprocess.Popen(argv, cwd=ROOT, env=env, stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
                    executor = ThreadPoolExecutor(max_workers=1)
                    try:
                        ready = executor.submit(process.stdout.readline).result(timeout=15)
                        observed = json.loads(ready)
                        self.assertEqual(observed['barrier'], barrier)
                        self.assertEqual(observed['pid'], process.pid)
                    finally:
                        if process.poll() is None:
                            process.kill()
                        stdout, stderr = process.communicate(timeout=10)
                        executor.shutdown(wait=True)
                    self.assertIsNotNone(process.returncode)
                    self.assertNotEqual(process.returncode, 0)
                (directory / 'child.stdout.txt').write_text(ready + stdout, encoding='utf-8')
                (directory / 'child.stderr.txt').write_text(stderr, encoding='utf-8')
                # When a fresh connection reopens the killed process's disk DB.
                store = Store(directory)
                with store.connect() as db:
                    row = store.run(db, ('run-5', 0))
                    committed = 1 if barrier in ('before_transaction', 'before_commit') else 3
                    confirmed = 3 if barrier in ('after_ack', 'before_rename', 'after_rename') else 1
                    # Then every confirmed prefix remains exact, and pending survives.
                    self.assertEqual((row['committed'], row['confirmed']), (committed, confirmed))
                    self.assertEqual(row['pending'] is None, confirmed == 3)
                    self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                    self.assertEqual(db.execute('SELECT payload FROM batches WHERE first=0').fetchone()[0], batch(0, 1)[1])
                    self.assertEqual(db.execute('SELECT sum(last-first+1) FROM batches').fetchone()[0], committed + 1)
                    self.assertEqual((directory / 'returned-ack-2.json').exists(), confirmed == 3)
                    self.assertEqual(parse((directory / 'returned-ack-0.json').read_bytes()).data()['committedStep'], 1)
                    if confirmed == 3:
                        self.assertEqual((directory / 'returned-ack-2.json').read_bytes(),
                            db.execute('SELECT ack FROM batches WHERE first=2').fetchone()[0])
                packages = list(directory.rglob('*.wbpkg'))
                self.assertEqual(len(packages), int(barrier == 'after_rename'))
                for path in packages:
                    self.assertTrue(Records.read_package(path)['complete'])
                if confirmed != 3:
                    with self.assertRaises(ContractError):
                        Records(store, 'run-5', 0).seal(status(3, committed, terminal='completed'))
                observations.append({'barrier': barrier, 'argv': argv, 'pid': observed['pid'], 'exitCode': process.returncode,
                    'exitConfirmed': True, 'committedStep': committed, 'confirmedStep': confirmed, 'completeArtifacts': len(packages)})
        (self.directory / 'crash-receipt.json').write_bytes(encoded(observations))

    def test_mcp_schema_untouched_and_foreign_database_rejected(self):
        # Given the real legacy schema and a legacy database beside this store.
        sql = ROOT / 'tools/mcp_lab/store.sql'
        before = digest(sql.read_bytes())
        legacy = self.directory / 'lab.sqlite3'
        with closing(sqlite3.connect(legacy)) as db, db:
            db.executescript(sql.read_text(encoding='utf-8'))
        legacy_before = digest(legacy.read_bytes())
        # When the separate workbench store is initialized.
        initialized(self.directory)
        # Then neither legacy schema nor database bytes change.
        self.assertEqual(digest(sql.read_bytes()), before)
        self.assertEqual(digest(legacy.read_bytes()), legacy_before)
        foreign = self.directory / 'foreign'
        foreign.mkdir()
        path = foreign / 'workbench-records-v1.sqlite3'
        path.write_bytes(legacy.read_bytes())
        with self.assertRaises(ContractError):
            Store(foreign)
        self.assertEqual(digest(path.read_bytes()), legacy_before)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--crash':
        crash_child(Path(sys.argv[2]), sys.argv[3])
    else:
        unittest.main()
