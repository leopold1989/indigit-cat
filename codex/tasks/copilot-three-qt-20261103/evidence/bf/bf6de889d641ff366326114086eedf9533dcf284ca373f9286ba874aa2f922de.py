# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
"""Fixed Python -X utf8 -B -m unittest tests.workbench_worker_test -v.

Set VEHICLE_WORKER_BINARY, VEHICLE_CLI_BINARY and VEHICLE_WORKER_EVIDENCE.
Only standard-library real subprocess tests; no fixtures stand in for native runs.
"""
# noqa: SIZE_OK — one assigned subprocess suite; no shared harness modifications.
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import threading
import unittest
from typing import Final
import uuid

ROOT: Final = Path(__file__).resolve().parents[1]
PROTOCOL: Final = "workbench-worker-v1"
Json = None | bool | int | float | str | list["Json"] | dict[str, "Json"]


class Peer:
    """Own one native subprocess and retain raw wire bytes until teardown."""

    def __init__(self, directory: Path, configs: tuple[Path, ...] = (), *, recording: bool = False) -> None:
        self.directory = directory
        directory.mkdir(parents=True)
        self.session_id = uuid.uuid4().hex
        self.argv = [os.environ["VEHICLE_WORKER_BINARY"], "--session-id", self.session_id]
        self.protocol = 'workbench-worker-v2' if recording else PROTOCOL
        self.recordings = {}
        if recording:
            self.argv.append('--recording-v2')
        for index, config in enumerate(configs):
            self.argv.extend(["--config", f"config-{index}", str(config),
                             hashlib.sha256(config.read_bytes()).hexdigest()])
        self.seq = 0
        self.generation = 0
        self.step = 0
        self.queue: Queue[bytes] = Queue()
        self.transcript = (directory / "stdin.ndjson").open("wb")
        self.stdout = (directory / "stdout.ndjson").open("wb")
        self.stderr = (directory / "stderr.txt").open("wb")
        self.child = subprocess.Popen(self.argv, cwd=ROOT, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=self.stderr,
                                      env=dict(os.environ, PYTHONNOUSERSITE="1"))
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        try:
            self.hello = self.response()
        except (Empty, json.JSONDecodeError, AssertionError):
            self.__exit__()
            raise

    def _read(self) -> None:
        assert self.child.stdout is not None
        with self.child.stdout:
            for line in iter(lambda: self.child.stdout.readline(4194306), b""):
                self.stdout.write(line)
                self.stdout.flush()
                self.queue.put(line)
                if len(line) > 4194305:
                    return

    def response(self) -> dict[str, Json]:
        raw = self.queue.get(timeout=10)
        self.last_raw = raw
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise AssertionError("native output must be a JSON object")
        return result

    def message(self, op: str, **fields: Json) -> dict[str, Json]:
        self.seq += 1
        return dict(protocol=self.protocol, sessionId=self.session_id, seq=self.seq, op=op,
                    expectedGeneration=self.generation, expectedAcceptedStep=self.step, **fields)

    def send(self, message: dict[str, Json]) -> dict[str, Json]:
        self.raw(json.dumps(message, separators=(",", ":"), allow_nan=False).encode() + b"\n")
        reply = self.response()
        self.generation = int(reply["generation"])
        self.step = int(reply["acceptedStep"])
        return reply

    def call(self, op: str, **fields: Json) -> dict[str, Json]:
        return self.send(self.message(op, **fields))

    def raw(self, data: bytes) -> None:
        self.transcript.write(data)
        self.transcript.flush()
        assert self.child.stdin is not None
        self.child.stdin.write(data)
        self.child.stdin.flush()

    def prepare(self, model: str = "legacy", **parameters: Json) -> dict[str, Json]:
        return self.call("prepare", model=model, units="SI",
                         parameters=dict(durationS=.0135, stepS=.001, powertrain="combustion", **parameters))

    def ack(self, batch: dict[str, Json]) -> dict[str, Json]:
        payload = str(batch["samplesJson"]).encode("utf-8")
        extra = {}
        if self.protocol == 'workbench-worker-v2':
            (self.directory / f"batch-{batch['batchSequence']}.NB").write_bytes(self.last_raw)
            chunks, offset = [], 0
            while True:
                page = self.call('recording', batchSequence=batch['batchSequence'], payloadSha256=batch['payloadSha256'], offset=offset, limit=65536)
                chunk = bytes.fromhex(page['dataHex'])
                if page['offset'] != offset or not 0 < len(chunk) <= 65536:
                    raise AssertionError('invalid native recording page')
                chunks.append(chunk)
                offset += len(chunk)
                if page['nextOffset'] is None:
                    break
                if page['nextOffset'] != offset or offset > 16777216:
                    raise AssertionError('native recording page bound/progress')
            raw = b''.join(chunks)
            if len(raw) != page['totalBytes'] or hashlib.sha256(raw).hexdigest() != page['supplementSha256']:
                raise AssertionError('native supplement original hash/length')
            (self.directory / f"batch-{batch['batchSequence']}.S").write_bytes(raw)
            self.recordings[batch['batchSequence']] = json.loads(raw)
            extra['recordingSha256'] = page['supplementSha256']
        with (self.directory / f"batch-{batch['batchSequence']}.samples.json").open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        return self.call("ack", batchSequence=batch["batchSequence"],
                         payloadSha256=batch["payloadSha256"], durable=True, **extra)

    def __enter__(self) -> Peer:
        return self

    def __exit__(self, *_exc: Json) -> None:
        if self.child.poll() is None:
            self.child.kill()
        exit_code = self.child.wait(timeout=5)
        if self.child.stdin is not None:
            self.child.stdin.close()
        self.reader.join(timeout=5)
        for stream in (self.transcript, self.stdout, self.stderr):
            stream.close()
        receipt = dict(argv=self.argv, cwd=str(ROOT), pid=self.child.pid,
                       exitCode=exit_code, rootExitConfirmed=self.child.poll() is not None,
                       readerStopped=not self.reader.is_alive(), spawnedChildren=0,
                       binarySha256=hashlib.sha256(Path(self.argv[0]).read_bytes()).hexdigest())
        (self.directory / "process.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")


class WorkerTest(unittest.TestCase):
    def test_recording_v2_when_snapshot_zero_sign_matches_native_csv(self) -> None:
        config = json.loads((ROOT / 'tests/data/dynamic-d1.json').read_bytes())
        for field in ('positionM', 'frontAngleRad', 'rearAngleRad', 'headingRad', 'worldXM', 'worldYM'):
            self.assertEqual(config['initial'][field], 0)
            config['initial'][field] = -0.0
        dynamic = self.directory / 'signed-zero-dynamic.json'
        dynamic.write_text(json.dumps(config, allow_nan=False), encoding='utf-8')
        motion_fields = dict(time_s='timeS', position_x_m='positionM', position_m='positionM',
            speed_x_m_s='speedMps', speed_m_s='speedMps', acceleration_x_m_s2='accelerationMps2',
            acceleration_m_s2='accelerationMps2', drive_x_N='driveForceN', brake_x_N='brakeForceN',
            aero_x_N='aeroForceN', rolling_x_N='rollingForceN', normal_z_N='normalForceN',
            gravity_z_N='gravityForceN', shaft_rad_s='shaftSpeedRadS', shaft_Nm='shaftTorqueNm',
            wheel_angle_rad='wheelAngleRad', mechanical_W='mechanicalPowerW', kinetic_J='kineticEnergyJ',
            body_kinetic_J='kineticEnergyJ', work_J='workJ', dissipated_J='dissipatedEnergyJ',
            energy_residual_J='energyResidualJ')
        extended_fields = dict(relative_air_m_s='relativeAirSpeedMps', density_kg_m3='airDensityKgM3',
            wheel_source_W='sourcePowerW', source_work_J='sourceWorkJ', aero_work_J='aeroWorkJ',
            heading_rad='headingRad', world_x_m='worldXPositionM', world_y_m='lateralPositionM',
            mechanical_residual_J='mechanicalEnergyResidualJ', engine_heat_J='engineHeatInputJ')
        axle_fields = dict(wheel_rad_s='wheelSpeedRadS', wheel_angle_rad='wheelAngleRad',
            force_x_N='longitudinalForceN', normal_z_N='normalForceN', slip_ratio='slipRatio',
            slip_velocity_m_s='slipVelocityMps', slip_W='slipPowerW', tire_K='tireTemperatureK',
            drive_Nm='driveTorqueNm', brake_Nm='brakeTorqueNm')
        fuel_fields = dict(initial_fuel_kg='initialFuelKg', remaining_fuel_kg='remainingFuelKg',
            consumed_fuel_kg='consumedFuelKg', shaft_W='shaftPowerW', rear_port_W='rearPowerW',
            shaft_work_J='shaftWorkJ', engine_work_J='engineWorkJ', accessory_J='accessoryEnergyJ',
            transmission_loss_J='transmissionLossJ', fuel_rate_kg_s='fuelRateKgS')
        processes, comparisons = [], []
        for family in ('legacy', 'extended', 'dynamic'):
            directory = self.directory / family
            with Peer(directory, (dynamic,) if family == 'dynamic' else (), recording=True) as peer:
                self.assertEqual(peer.hello['recordingFormat'], 'qt-csv-supplement-2')
                if family == 'dynamic':
                    batch = peer.call('prepare', model=family, units='SI', configId='config-0')
                else:
                    parameters = dict(durationS=.002, stepS=.001, powertrain='combustion')
                    pair = dict(paired=dict(dragAreaAM2=.4, dragAreaBM2=.9)) if family == 'legacy' else {}
                    batch = peer.call('prepare', model=family, units='SI', parameters=parameters, **pair)
                for boundary in range(2):
                    if boundary:
                        batch = peer.call('step')
                    samples = self.check_batch(batch)
                    ack = peer.ack(batch)
                    self.assertEqual(ack['kind'], 'ack')
                    self.assertEqual(ack['pendingSamples'], 0)
                    supplement = peer.recordings[batch['batchSequence']]
                    self.assertEqual(supplement['payloadSha256'], hashlib.sha256(batch['samplesJson'].encode()).hexdigest())
                    self.assertEqual(len(supplement['sides']), 2 if family == 'legacy' else 1)
                    for side_index, recorded in enumerate(supplement['sides']):
                        rows = list(csv.DictReader([recorded['header'].splitlines()[-1], *recorded['rows']]))
                        self.assertEqual(len(rows), len(samples))
                        for row, frame in zip(rows, samples, strict=True):
                            side = frame['sides'][side_index]
                            self.assertEqual(frame['model'], family)
                            self.assertEqual(recorded['id'], side['id'])
                            fields = [(column, side['motion'][field]) for column, field in motion_fields.items() if column in row]
                            if side['extended'] is not None:
                                extra = side['extended']
                                fields.extend((column, extra[field]) for column, field in extended_fields.items() if column in row)
                                for axle, prefix in zip(extra['axles'], ('front', 'rear'), strict=True):
                                    fields.extend((prefix + '_' + column, axle[field]) for column, field in axle_fields.items())
                                if family == 'dynamic':
                                    fields.extend((column, extra['fuel'][field]) for column, field in fuel_fields.items())
                                    self.assertEqual(extra['gearIndexApplicable'], False)
                                    self.assertIsNone(extra['engineTemperatureK'])
                            for column, value in fields:
                                expected = float(row[column])
                                self.assertTrue(math.isfinite(value))
                                self.assertEqual(value, expected, family + ':' + column)
                                if expected == 0:
                                    self.assertEqual(math.copysign(1, value), math.copysign(1, expected), family + ':' + column)
                                comparisons.append(dict(family=family, step=frame['acceptedStep'], side=side['id'],
                                    column=column, csvToken=row[column], native=value,
                                    csvSign=math.copysign(1, expected), nativeSign=math.copysign(1, value)))
                            motion, spatial = side['motion'], side['spatial']
                            quantities = {q['name']: q['value'] for q in side['quantities']}
                            aero = motion['aeroForceN']
                            self.assertEqual(quantities['aeroLongitudinalForceN'], aero)
                            self.assertEqual(math.copysign(1, quantities['aeroLongitudinalForceN']), math.copysign(1, aero))
                            self.assertEqual(side['display']['speedKmh'], motion['speedMps'] * 3.6)
                            self.assertEqual(side['display']['shaftSpeedRpm'], motion['shaftSpeedRadS'] * 60 / (2 * math.pi))
                            self.assertEqual(spatial['quaternionWxyz'][2], 0)
                            self.assertEqual(math.copysign(1, spatial['quaternionWxyz'][2]), 1 if family == 'dynamic' else -1)
                            if boundary == 0:
                                self.assertEqual(motion['timeS'], 0)
                                self.assertEqual(math.copysign(1, motion['timeS']), 1)
                                if family == 'dynamic':
                                    self.assertEqual(row['position_m'], '0')
                                    self.assertEqual(row['front_wheel_angle_rad'], '0')
                                    for value in (motion['positionM'], side['extended']['headingRad'], *spatial['positionM']):
                                        self.assertEqual(value, 0)
                                        self.assertEqual(math.copysign(1, value), 1)
                                else:
                                    self.assertEqual(row['aero_x_N'], '-0')
                                    self.assertEqual(aero, 0)
                                    self.assertEqual(type(aero).__name__, 'float')
                                    self.assertEqual(math.copysign(1, aero), -1)
                                    self.assertEqual(side['display']['speedKmh'], 0)
                                    self.assertEqual(math.copysign(1, side['display']['speedKmh']), 1)
                peer.call('close')
                self.assertEqual(peer.child.wait(timeout=5), 0)
            process = json.loads((directory / 'process.json').read_bytes())
            self.assertEqual(process['rootExitConfirmed'], True)
            self.assertEqual(process['readerStopped'], True)
            self.assertEqual(process['exitCode'], 0)
            processes.append(process)
        self.assertEqual(len(processes), 3)
        (self.directory / 'snapshot-zero-sign.json').write_text(json.dumps(dict(
            nativeWorkers=3, services=0, cliSolvers=0, batchesAcknowledged=6,
            families=['legacy-paired', 'extended', 'dynamic'], processes=processes, comparisons=comparisons), indent=2), encoding='utf-8')

    def test_recording_v2_when_true_dynamic_accepted_status_precedes_control_pause(self) -> None:
        config = ROOT / 'tests/data/dynamic-d1.json'
        with Peer(self.directory / 'recording-v2', (config,), recording=True) as peer:
            self.assertEqual(peer.hello['recordingFormat'], 'qt-csv-supplement-2')
            initial = peer.call('prepare', model='dynamic', units='SI', configId='config-0')
            peer.ack(initial)
            batch = peer.call('step')
            p = json.loads(batch['samplesJson'])[-1]
            self.assertEqual(p['status'], 'paused')
            ack = peer.ack(batch)
            supplement = peer.recordings[batch['batchSequence']]
            side = supplement['sides'][0]
            self.assertEqual(side['acceptedStatuses'], ['running'])
            self.assertIn(',running,', side['rows'][0])
            self.assertEqual(supplement['payloadSha256'], hashlib.sha256(batch['samplesJson'].encode()).hexdigest())
            self.assertEqual(ack['status'], 'paused')
            while batch['status'] != 'completed':
                batch = peer.call('step')
                peer.ack(batch)
            peer.call('close')
            self.assertEqual(peer.child.wait(timeout=5), 0)

    def test_configuration_readback_when_native_road_and_defaults_are_consumed(self) -> None:
        # Given an explicit road and a partial trusted SI request.
        with Peer(self.directory / 'readback') as peer:
            # When native parsing and session construction accept the request.
            batch = peer.call('prepare', model='extended', units='SI',
                parameters=dict(durationS=.002, powertrain='combustion', road='wet', massKg=1750))
            self.check_batch(batch)
            # Then readback contains native defaults absent from the input,
            # actual typed values and the same identity as the native snapshot.
            consumed = batch['configuration']
            options = consumed['sides'][0]['options']
            self.assertEqual(options['--road'], 'wet')
            self.assertEqual(float(options['--mass-kg']), 1750)
            self.assertEqual(float(options['--shift-duration-s']), .18)
            self.assertEqual(len([key for key in options if key.startswith('--gear-ratio-')]), 8)
            self.assertEqual(consumed['modelVersion'], json.loads(batch['samplesJson'])[0]['modelVersion'])
            peer.ack(batch)
            self.assertEqual(peer.call('configuration')['configuration'], consumed)
            peer.call('close')
            self.assertEqual(peer.child.wait(timeout=5), 0)

    def test_native_spatial_and_numeric_ports_when_samples_are_committed(self) -> None:
        # Given actual native models, not a browser/geometry-derived substitute.
        for model in ('legacy', 'extended', 'dynamic'):
            with self.subTest(model=model), Peer(self.directory / ('spatial-' + model),
                    (ROOT / 'tests/data/dynamic-d1.json',) if model == 'dynamic' else ()) as peer:
                batch = (peer.call('prepare', model='dynamic', units='SI', configId='config-0')
                         if model == 'dynamic' else peer.prepare(model, initialSpeedMps=7, roadGrade=.1))
                configuration = batch['configuration']
                peer.ack(batch)
                batch = peer.call('step')
                frames = self.check_batch(batch)
                self.assertEqual(batch['acceptedStep'], 1)
                self.assertEqual(batch['status'], 'paused')
                side = frames[-1]['sides'][0]
                motion, spatial = side['motion'], side['spatial']
                # Then the published point/load are actual reduction references.
                self.assertEqual(spatial['forces'][0]['pointM'], spatial['positionM'])
                self.assertEqual(spatial['forces'][0]['vectorN'], [0, 0, motion['gravityForceN']])
                self.assertEqual({f['name'] for f in spatial['forces']},
                    {'gravityWorldZForceN', 'gravityAlongRoadForceN', 'aeroLongitudinalForceN'})
                self.assertAlmostEqual(sum(v * v for v in spatial['quaternionWxyz']), 1, places=12)
                self.assertEqual(configuration['explanation']['displayUnits'], {'speedKmh': 'km/h', 'shaftSpeedRpm': 'rpm'})
                self.assertNotIn('speedKmh', motion)
                self.assertNotIn('shaftSpeedRpm', motion)
                self.assertAlmostEqual(side['display']['speedKmh'], motion['speedMps'] * 3.6)
                self.assertAlmostEqual(side['display']['shaftSpeedRpm'], motion['shaftSpeedRadS'] * 60 / (2 * 3.141592653589793))
                self.assertEqual(spatial['positionM'][2], motion['worldZPositionM'])
                if model != 'legacy':
                    extended = side['extended']
                    self.assertEqual(extended['slipPowerW'], sum(a['slipPowerW'] for a in extended['axles']))
                    if model == 'dynamic':
                        self.assertNotEqual(extended['fuel']['shaftPowerW'], extended['fuel']['rearPowerW'])
                        self.assertGreater(extended['fuel']['shaftPowerW'], 0)
                peer.ack(batch)
                peer.call('close')
                self.assertEqual(peer.child.wait(timeout=5), 0)

    def test_configuration_replacement_when_generation_is_stale(self) -> None:
        # Given one accepted native configuration with a released initial journal.
        with Peer(self.directory / 'stale-configuration') as peer:
            initial = peer.prepare()
            peer.ack(initial)
            message = peer.message('prepare', units='SI', model='legacy', parameters=dict(massKg=2000))
            message['expectedGeneration'] = peer.generation + 1
            # When a stale-generation replacement attempts to change mass.
            error = peer.send(message)
            # Then the accepted generation/step is unchanged and replacement fails.
            self.assertEqual(error['code'], 'StaleGeneration')
            self.assertEqual(error['generation'], initial['generation'])
            self.assertEqual(error['acceptedStep'], 0)
            self.assertEqual(peer.child.wait(timeout=5), 2)

    def setUp(self) -> None:
        case = "failure" if self._testMethodName.startswith("test_failure") else "happy"
        # Keep ordinary recording outputs below MAX_PATH in deep evidence roots;
        # the path regressions explicitly construct their own long input paths.
        self.directory = Path(os.environ["VEHICLE_WORKER_EVIDENCE"]) / case / uuid.uuid4().hex[:8]
        self.directory.mkdir(parents=True)
        (self.directory / "test-id.txt").write_text(self.id(), encoding="utf-8")
        self.observations: list[dict[str, Json]] = []

    def tearDown(self) -> None:
        (self.directory / "assertions.json").write_text(
            json.dumps(self.observations, indent=2, default=str), encoding="utf-8")

    def assertEqual(self, first: Json, second: Json, msg: str | None = None) -> None:
        self.observations.append(dict(assertion="equal", actual=first, expected=second, passed=first == second))
        super().assertEqual(first, second, msg)

    def assertLessEqual(self, first: float, second: float, msg: str | None = None) -> None:
        self.observations.append(dict(assertion="lessEqual", actual=first, expected=second, passed=first <= second))
        super().assertLessEqual(first, second, msg)

    def check_batch(self, batch: dict[str, Json]) -> list[dict[str, Json]]:
        self.assertEqual(batch["kind"], "batch")
        self.assertEqual(batch["durable"], False)
        self.assertEqual(batch["scientificStatus"], "unvalidated")
        self.assertLessEqual(batch["sampleCount"], 128)
        self.assertLessEqual(batch["elapsedMs"], 20)
        payload = str(batch["samplesJson"]).encode("utf-8")
        self.assertEqual(hashlib.sha256(payload).hexdigest(), batch["payloadSha256"])
        samples = json.loads(payload)
        self.assertEqual(len(samples), batch["sampleCount"])
        self.assertEqual([s["acceptedStep"] for s in samples],
                         list(range(int(batch["firstAcceptedStep"]), int(batch["lastAcceptedStep"]) + 1)))
        return samples

    def test_protocol_lifecycle_when_real_peer_persists_each_batch(self) -> None:
        # Given a real native process, including persisted initial acceptedStep=0.
        with Peer(self.directory / "peer") as peer:
            self.assertEqual(peer.hello["maxPendingSamples"], 128)
            initial = peer.prepare()
            self.assertEqual(self.check_batch(initial)[0]["acceptedStep"], 0)
            self.assertEqual(peer.ack(initial)["pendingSamples"], 0)
            # When advance/ACK/pause/step/ACK/reset/ACK/close cross public boundaries.
            batch = peer.call("advance", maxSamples=3)
            self.assertEqual(len(self.check_batch(batch)), 3)
            self.assertEqual(peer.ack(batch)["kind"], "ack")
            self.assertEqual(peer.call("pause")["status"], "paused")
            step = peer.call("step")
            self.assertEqual(self.check_batch(step)[0]["acceptedStep"], 4)
            peer.ack(step)
            reset = peer.call("reset")
            self.assertEqual(self.check_batch(reset)[0]["acceptedStep"], 0)
            self.assertEqual(reset["generation"], 2)
            peer.ack(reset)
            self.assertEqual(peer.call("close")["kind"], "closed")
            # Then orderly close succeeds only after every sample was ACKed.
            self.assertEqual(peer.child.wait(timeout=5), 0)

    def test_idempotency_when_commands_and_acks_are_retried(self) -> None:
        with Peer(self.directory / "peer") as peer:
            initial = peer.prepare()
            peer.ack(initial)
            message = peer.message("step")
            batch = peer.send(message)
            self.check_batch(batch)
            peer.ack(batch)
            ack_message = dict(protocol=PROTOCOL, sessionId=peer.session_id, seq=peer.seq, op="ack",
                               expectedGeneration=peer.generation, expectedAcceptedStep=peer.step,
                               batchSequence=batch["batchSequence"], payloadSha256=batch["payloadSha256"], durable=True)
            self.assertEqual(peer.send(ack_message)["kind"], "ack")
            self.assertEqual(peer.send(message), batch)
            self.assertEqual(peer.call("ack", batchSequence=batch["batchSequence"],
                                      payloadSha256=batch["payloadSha256"], durable=True)["acceptedStep"], 1)
            next_batch = peer.call("step")
            self.assertEqual(self.check_batch(next_batch)[0]["acceptedStep"], 2)
            peer.ack(next_batch)
            peer.call("close")
            self.assertEqual(peer.child.wait(timeout=5), 0)

    def test_cli_equivalence_when_models_powertrains_grades_match(self) -> None:
        mapping = dict(time_s="timeS", position_x_m="positionM", road_distance_m="positionM",
                       speed_x_m_s="speedMps", speed_t_m_s="speedMps",
                       acceleration_x_m_s2="accelerationMps2", acceleration_t_m_s2="accelerationMps2",
                       aero_x_N="aeroForceN", aero_t_N="aeroForceN",
                       normal_z_N="normalForceN", normal_n_N="normalForceN",
                       gravity_z_N="gravityForceN", gravity_world_z_N="gravityForceN",
                       shaft_rad_s="shaftSpeedRadS", shaft_Nm="shaftTorqueNm",
                       kinetic_J="kineticEnergyJ", body_kinetic_J="kineticEnergyJ",
                       drive_x_N="driveForceN", drive_t_N="driveForceN", brake_x_N="brakeForceN", brake_t_N="brakeForceN",
                       rolling_x_N="rollingForceN", rolling_t_N="rollingForceN", wheel_angle_rad="wheelAngleRad",
                       mechanical_W="mechanicalPowerW", work_J="workJ", dissipated_J="dissipatedEnergyJ",
                       energy_residual_J="energyResidualJ", domain_reaction_N="domainReactionN",
                       world_z_m="worldZPositionM", potential_J="potentialEnergyJ",
                       gravity_t_N="gravityAlongRoadForceN", road_angle_rad="roadAngleRad", grade="roadGrade")
        extended_fields = dict(wheel_source_W="sourcePowerW", source_work_J="sourceWorkJ",
                               slip_J="slipEnergyJ", brake_J="brakeEnergyJ", rolling_J="rollingEnergyJ",
                               wheel_kinetic_J="wheelKineticEnergyJ", mechanical_residual_J="mechanicalEnergyResidualJ",
                               yaw_rate_rad_s="yawRateRadS", lateral_velocity_m_s="lateralVelocityMps",
                               heading_rad="headingRad", tire_heat_J="tireHeatInputJ")
        extended_fields.update(dict(relative_air_m_s="relativeAirSpeedMps", relative_air_t_m_s="relativeAirSpeedMps",
            density_kg_m3="airDensityKgM3", gear="gear", shift_phase="shiftPhase", boost_fraction="boostFraction",
            engine_K="engineTemperatureK", engine_heat_W="engineHeatInputW", engine_cooling_W="engineCoolingW",
            engine_torque_factor="engineTorqueFactor", drive_torque_Nm="driveTorqueNm", engine_brake_Nm="engineBrakeTorqueNm",
            front_drive_torque_fraction="frontDriveTorqueFraction", aero_work_J="aeroWorkJ", engine_brake_J="engineBrakeEnergyJ",
            tire_cooling_J="tireCoolingJ", engine_heat_J="engineHeatInputJ", engine_cooling_J="engineCoolingJ",
            thermal_residual_J="thermalEnergyResidualJ", domain_reaction_N="domainReactionN", internal_substeps="internalSubsteps",
            lateral_accel_m_s2="lateralAccelerationMps2", path_radius_m="pathRadiusM", lateral_pos_m="lateralPositionM",
            steer_rad="steerAngleRad", world_x_m="worldXPositionM"))
        axle_fields = dict(wheel_rad_s="wheelSpeedRadS", wheel_angle_rad="wheelAngleRad", force_x_N="longitudinalForceN",
            normal_z_N="normalForceN", slip_ratio="slipRatio", slip_velocity_m_s="slipVelocityMps", slip_W="slipPowerW",
            tire_K="tireTemperatureK", mu="effectiveFriction", drive_Nm="driveTorqueNm", engine_brake_Nm="engineBrakeTorqueNm",
            brake_Nm="brakeTorqueNm", rolling_Nm="rollingTorqueNm", heat_W="tireHeatInputW", cooling_W="tireCoolingW")
        for model in ("legacy", "extended"):
            for power in ("electric", "combustion"):
                for grade in (0, .1, -.1):
                    with self.subTest(model=model, power=power, grade=grade):
                        label = f"{model}-{power}-{grade}"
                        case = self.directory / label
                        with Peer(case) as peer:
                            batch = peer.call("prepare", model=model, units="SI", parameters=dict(
                                durationS=.0135, stepS=.001, powertrain=power, roadGrade=grade))
                            samples = self.check_batch(batch)
                            peer.ack(batch)
                            while batch["status"] != "completed":
                                batch = peer.call("advance", maxSamples=8)
                                samples.extend(self.check_batch(batch))
                                peer.ack(batch)
                            peer.call("close")
                            self.assertEqual(peer.child.wait(timeout=5), 0)
                        csv_path = case / "cli.csv"
                        argv = [os.environ["VEHICLE_CLI_BINARY"], "--model", model, "--powertrain", power,
                                "--duration", ".0135", "--step-s", ".001", "--road-grade", str(grade),
                                "--output", str(csv_path)]
                        result = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=20)
                        (case / "cli.stdout").write_bytes(result.stdout)
                        (case / "cli.stderr").write_bytes(result.stderr)
                        (case / "cli.command.json").write_text(json.dumps(dict(argv=argv, exitCode=result.returncode)))
                        self.assertEqual(result.returncode, 0)
                        rows = list(csv.DictReader(line for line in csv_path.read_text().splitlines() if not line.startswith("#")))
                        self.assertEqual(len(rows), len(samples))
                        comparisons = []
                        for row, snapshot in zip(rows, samples, strict=True):
                            side = snapshot["sides"][0]
                            fields = [(column, side["motion"][field]) for column, field in mapping.items() if column in row]
                            if model == "extended":
                                fields.extend((column, side["extended"][field]) for column, field in extended_fields.items()
                                              if column in row and row[column] != "")
                                fields.append(("contact_t_N" if grade else "contact_x_N",
                                               sum(a["longitudinalForceN"] for a in side["extended"]["axles"])))
                                for index, prefix in enumerate(("front", "rear")):
                                    axle = side["extended"]["axles"][index]
                                    for suffix, field in axle_fields.items():
                                        column = prefix + "_" + suffix
                                        if grade:
                                            column = column.replace("force_x_N", "force_t_N").replace("normal_z_N", "normal_n_N")
                                        fields.append((column, axle[field]))
                                    for name, field in (("left", "leftNormalForceN"), ("right", "rightNormalForceN")):
                                        fields.append((f"{prefix}_{name}_normal_{'n' if grade else 'z'}_N", axle[field]))
                            else:
                                if "world_x_m" in row:
                                    fields.append(("world_x_m", side["motion"]["worldXPositionM"]))
                            self.assertEqual(set(row), {column for column, _value in fields} | {
                                column for column, value in row.items() if value == ""})
                            for column, actual in fields:
                                expected = float(row[column])
                                if actual is None:
                                    # Old CSV writes zero in unsupported EV thermal budgets;
                                    # the native transport must retain unavailable, not invent heat.
                                    self.assertEqual(column in ("engine_heat_J", "engine_cooling_J"), True)
                                    self.assertEqual(expected, 0)
                                    self.assertEqual(side["extended"]["engineThermalAndBoostSupported"], False)
                                    continue
                                difference = abs(actual - expected) / max(1., abs(actual), abs(expected))
                                comparisons.append(dict(step=snapshot["acceptedStep"], column=column, actual=actual,
                                                        expected=expected, normalizedDifference=difference))
                                self.assertLessEqual(difference, 1e-6)
                        (case / "comparisons.json").write_text(json.dumps(comparisons, indent=2))

    def test_dynamic_and_pair_when_approved_inputs_are_used(self) -> None:
        for name in ("dynamic-d1.json", "dynamic-d2.json"):
            path = ROOT / "tests/data" / name
            with Peer(self.directory / name, (path,)) as peer:
                batch = peer.call("prepare", model="dynamic", units="SI", configId="config-0")
                samples = self.check_batch(batch)
                peer.ack(batch)
                while batch["status"] != "completed":
                    batch = peer.call("advance", maxSamples=4)
                    samples.extend(self.check_batch(batch))
                    peer.ack(batch)
                side = samples[-1]["sides"][0]
                self.assertEqual(side["extended"]["engineTemperatureK"], None)
                peer.call("close")
                self.assertEqual(peer.child.wait(timeout=5), 0)
            case = self.directory / name
            argv = [os.environ["VEHICLE_CLI_BINARY"], "--model", "dynamic", "--dynamic-config", str(path),
                    "--output", str(case / "cli.csv")]
            result = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=20)
            (case / "cli.stdout").write_bytes(result.stdout)
            (case / "cli.stderr").write_bytes(result.stderr)
            (case / "cli.command.json").write_text(json.dumps(dict(argv=argv, exitCode=result.returncode)))
            self.assertEqual(result.returncode, 0)
            rows = list(csv.DictReader(line for line in (case / "cli.csv").read_text().splitlines() if not line.startswith("#")))
            self.assertEqual(len(rows), len(samples))
            comparisons = []
            for row, snapshot in zip(rows, samples, strict=True):
                side = snapshot["sides"][0]
                groups = ((side["motion"], dict(time_s="timeS", position_m="positionM", speed_m_s="speedMps",
                           acceleration_m_s2="accelerationMps2", aero_x_N="aeroForceN", normal_z_N="normalForceN")),
                          (side["extended"], dict(source_work_J="sourceWorkJ", mechanical_residual_J="mechanicalEnergyResidualJ")),
                          (side["extended"]["fuel"], dict(consumed_fuel_kg="consumedFuelKg", remaining_fuel_kg="remainingFuelKg",
                           fuel_rate_kg_s="fuelRateKgS", shaft_W="shaftPowerW", rear_port_W="rearPowerW",
                           shaft_work_J="shaftWorkJ", engine_work_J="engineWorkJ",
                           transmission_loss_J="transmissionLossJ", accessory_J="accessoryEnergyJ")))
                for values, fields in groups:
                    for column, field in fields.items():
                        actual, expected = values[field], float(row[column])
                        difference = abs(actual - expected) / max(1., abs(actual), abs(expected))
                        comparisons.append(dict(step=snapshot["acceptedStep"], column=column, actual=actual,
                                                expected=expected, normalizedDifference=difference))
                        self.assertLessEqual(difference, 1e-6)
            (case / "comparisons.json").write_text(json.dumps(comparisons, indent=2))
        with Peer(self.directory / "paired") as peer:
            batch = peer.call("prepare", model="legacy", units="SI", parameters=dict(durationS=.002),
                              paired=dict(dragAreaAM2=.4, dragAreaBM2=.9))
            self.assertEqual(len(self.check_batch(batch)[0]["sides"]), 2)
            peer.ack(batch)
            batch = peer.call("advance", maxSamples=8)
            self.assertEqual(batch["status"], "completed")
            peer.ack(batch)
            peer.call("close")
            self.assertEqual(peer.child.wait(timeout=5), 0)

    def test_failure_when_ndjson_is_malformed_or_eof(self) -> None:
        probes = {
            "truncated": (b'{"protocol":', "TruncatedInput"),
            "syntax": (b'{"protocol":}\n', "InvalidInput"),
            "duplicate": (b'{"seq":1,"seq":2}\n', "InvalidInput"),
            "oversize": (b" " * 65537 + b"\n", "ResourceExceeded"),
            "utf8": (b'{"bad":"\xff"}\n', "InvalidInput"),
            "deep": (b"[" * 130 + b"0" + b"]" * 130 + b"\n", "InvalidInput"),
            "empty-eof": (b"", "UnexpectedEof"),
        }
        for name, (data, expected) in probes.items():
            with self.subTest(probe=name), Peer(self.directory / name) as peer:
                if data:
                    peer.raw(data)
                peer.child.stdin.close()
                error = peer.response()
                self.assertEqual(error["kind"], "error")
                self.assertEqual(error["code"], expected)
                self.assertEqual(error["durable"], False)
                self.assertEqual(error["acceptedStep"], 0)
                self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_pending_prefix_is_advanced_replaced_or_closed(self) -> None:
        for operation in ("advance", "step", "prepare", "reset", "close"):
            with self.subTest(operation=operation), Peer(self.directory / operation) as peer:
                initial = peer.call("prepare", model="legacy", units="SI", parameters=dict(durationS=1))
                peer.ack(initial)
                batch = peer.call("advance", maxSamples=128)
                self.check_batch(batch)
                self.assertLessEqual(batch["pendingSamples"], 128)
                # Slow consumer: no ACK; pause is a barrier proving no implicit stepping.
                paused = peer.call("pause")
                self.assertEqual(paused["acceptedStep"], batch["lastAcceptedStep"])
                fields = {"maxSamples": 128} if operation == "advance" else {}
                error = peer.call(operation, **fields)
                self.assertEqual(error["code"], "AckRequired")
                self.assertEqual(error["acceptedStep"], batch["lastAcceptedStep"])
                self.assertEqual(error["pendingSamples"], batch["sampleCount"])
                self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_initial_sample_is_replaced_before_ack(self) -> None:
        for operation in ("prepare", "reset", "close", "advance"):
            with self.subTest(operation=operation), Peer(self.directory / operation) as peer:
                peer.prepare()
                error = peer.call(operation)
                self.assertEqual(error["code"], "AckRequired")
                self.assertEqual(error["pendingSamples"], 1)
                self.assertEqual(error["acceptedStep"], 0)
                self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_ack_is_forged_or_out_of_order(self) -> None:
        for name, changes in (
            ("false-durable", dict(durable=False)),
            ("wrong-hash", dict(payloadSha256="0" * 64)),
            ("future-batch", dict(batchSequence=2)),
            ("wrong-generation", dict(expectedGeneration=2)),
            ("wrong-step", dict(expectedAcceptedStep=1)),
        ):
            with self.subTest(probe=name), Peer(self.directory / name) as peer:
                batch = peer.prepare()
                message = peer.message("ack", batchSequence=batch["batchSequence"],
                                       payloadSha256=batch["payloadSha256"], durable=True)
                message.update(changes)
                error = peer.send(message)
                self.assertEqual(error["kind"], "error")
                self.assertEqual(error["pendingSamples"], 1)
                self.assertEqual(error["durable"], False)
                self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_untrusted_fields_or_sequence_conflicts_arrive(self) -> None:
        probes = (
            ("path", dict(configPath="../../other.json")),
            ("exec", dict(exec="cmd.exe")),
            ("unknown-config", dict(model="dynamic", configId="../../other", parameters=None)),
            ("nan", dict(parameters=dict(massKg="NaN"))),
            ("overflow", dict(seq=18446744073709551616)),
            ("units", dict(units="km/h")),
            ("version", dict(protocol="invalid")),
            ("identity", dict(sessionId="other")),
            ("unknown-parameter", dict(parameters=dict(command="shutdown"))),
            ("negative-mass", dict(parameters=dict(massKg=-1))),
            ("grade-steer", dict(model="extended", parameters=dict(roadGrade=.1, steerAngleRad=.01))),
        )
        for name, changes in probes:
            with self.subTest(probe=name), Peer(self.directory / name) as peer:
                message = peer.message("prepare", units="SI", model="legacy", parameters=dict(durationS=.01))
                message.update(changes)
                error = peer.send(message)
                self.assertEqual(error["kind"], "error")
                self.assertEqual(error["pendingSamples"], 0)
                self.assertEqual(peer.child.wait(timeout=5), 2)
        with Peer(self.directory / "nonfinite-number") as peer:
            message = peer.message("prepare", units="SI", model="legacy", parameters=dict(massKg=0))
            peer.raw(json.dumps(message).replace('"massKg": 0', '"massKg": 1e309').encode() + b"\n")
            self.assertEqual(peer.response()["kind"], "error")
            self.assertEqual(peer.child.wait(timeout=5), 2)
        with Peer(self.directory / "conflict") as peer:
            message = peer.message("prepare", units="SI", model="legacy", parameters=dict(durationS=.01))
            peer.send(message)
            message["units"] = "invalid"
            self.assertEqual(peer.send(message)["code"], "IdempotencyConflict")
            self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_process_is_killed_or_stdin_lost_with_pending_samples(self) -> None:
        for action in ("kill", "eof"):
            with self.subTest(action=action), Peer(self.directory / action) as peer:
                initial = peer.prepare()
                self.assertEqual(initial["durable"], False)
                if action == "kill":
                    peer.child.kill()
                    self.assertEqual(peer.child.wait(timeout=5) != 0, True)
                else:
                    peer.child.stdin.close()
                    error = peer.response()
                    self.assertEqual(error["code"], "UnexpectedEof")
                    self.assertEqual(error["pendingSamples"], 1)
                    self.assertEqual(peer.child.wait(timeout=5), 2)
                self.assertEqual(list(peer.directory.glob("batch-*.samples.json")), [])

    def test_failure_when_native_step_exceeds_actual_batch_deadline(self) -> None:
        # Given a valid frozen native configuration requiring 10000 internal steps.
        config = json.loads((ROOT / "tests/data/dynamic-d1.json").read_bytes())
        config["chassis"]["base"].update(durationS=.01, stepS=.01)
        config["numerics"]["maxInternalStepS"] = .000001
        path = self.directory / "costly-native-step.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        with Peer(self.directory / "peer", (path,)) as peer:
            initial = peer.call("prepare", model="dynamic", units="SI", configId="config-0")
            self.check_batch(initial)
            peer.ack(initial)
            # When a single real native public step exceeds the transport budget.
            error = peer.call("step")
            # Then actual overrun is a non-success, never a capped elapsedMs batch.
            self.assertEqual(error["code"], "BatchDeadlineExceeded")
            self.assertEqual(error["acceptedStep"], 1)
            self.assertEqual(error["pendingSamples"], 1)
            self.assertEqual(error["durable"], False)
            measured = float(str(error["reason"]).split("elapsedMs=")[1].split(" ")[0])
            self.assertEqual(measured > 20, True)
            self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_native_rejects_fuel_inventory(self) -> None:
        config = json.loads((ROOT / "tests/data/dynamic-d1.json").read_bytes())
        config["inventory"]["fuelKg"] = 1e-15
        path = self.directory / "insufficient-fuel.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        with Peer(self.directory / "peer", (path,)) as peer:
            initial = peer.call("prepare", model="dynamic", units="SI", configId="config-0")
            peer.ack(initial)
            error = peer.call("step")
            self.assertEqual(error["code"], "ExecutionFailed")
            self.assertEqual(error["acceptedStep"], 0)
            self.assertEqual(error["pendingSamples"], 0)
            self.assertEqual(error["durable"], False)
            self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_registered_config_bytes_change(self) -> None:
        path = self.directory / "approved.json"
        path.write_bytes((ROOT / "tests/data/dynamic-d1.json").read_bytes())
        with Peer(self.directory / "peer", (path,)) as peer:
            path.write_bytes(path.read_bytes() + b" ")
            error = peer.call("prepare", model="dynamic", units="SI", configId="config-0")
            self.assertEqual(error["code"], "HashMismatch")
            self.assertEqual(error["generation"], 0)
            self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_configuration_identity_when_trusted_windows_paths_are_long_or_unicode(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows native path boundary")
        # Given identical approved bytes at short, long and Unicode paths.
        original = ROOT / "tests/data/dynamic-d1.json"
        raw = original.read_bytes()
        expected_hash = hashlib.sha256(raw).hexdigest()
        equivalent: list[dict[str, Json]] = []
        for name in ("short", "short-unicode", "ascii", "unicode", "relative", "dot", "extended", "extended-unicode"):
            with self.subTest(path=name):
                path = original
                if name != "short":
                    directory = self.directory / name
                    if name == "short-unicode":
                        directory /= "配置 路径-🚗"
                    else:
                        while len(str(directory / "approved.json")) < 320:
                            directory /= "配置 路径-🚗" if "unicode" in name else "approved configuration segment"
                    directory.mkdir(parents=True)
                    path = directory / "approved.json"
                    path.write_bytes(raw)
                    if name != "short-unicode":
                        self.assertEqual(len(str(path)) >= 320, True)
                supplied = path
                if name == "relative":
                    supplied = path.relative_to(ROOT, walk_up=True)
                if name == "dot":
                    supplied = Path(str(path.parent) + "/../" + path.parent.name + "/approved.json")
                if name.startswith("extended"):
                    supplied = Path("\\\\?\\" + str(path))
                # When the real worker prepares, persists/ACKs and reads back.
                with Peer(self.directory / (name + "-peer"), (supplied,)) as peer:
                    self.assertEqual(peer.hello["kind"], "hello")
                    batch = peer.call("prepare", model="dynamic", units="SI", configId="config-0")
                    samples = self.check_batch(batch)
                    consumed = batch["configuration"]
                    dynamic = consumed["dynamic"]
                    self.assertEqual(dynamic["rawSha256"], expected_hash)
                    self.assertEqual(hashlib.sha256(dynamic["canonicalJson"].encode()).hexdigest(),
                                     dynamic["canonicalSha256"])
                    self.assertEqual(json.loads(dynamic["canonicalJson"]), dynamic["configuration"])
                    self.assertEqual(dynamic["configuration"], json.loads(raw))
                    self.assertEqual(samples[0]["sides"][0]["motion"]["speedMps"], 8)
                    self.assertEqual(samples[0]["sides"][0]["extended"]["axles"][0]["wheelSpeedRadS"], 24)
                    self.assertEqual(samples[0]["sides"][0]["extended"]["axles"][1]["wheelSpeedRadS"], 29)
                    self.assertEqual(samples[0]["sides"][0]["extended"]["fuel"]["remainingFuelKg"], .017)
                    self.assertEqual(peer.ack(batch)["pendingSamples"], 0)
                    self.assertEqual(peer.call("configuration")["configuration"], consumed)
                    self.assertEqual(peer.call("close")["kind"], "closed")
                    self.assertEqual(peer.child.wait(timeout=5), 0)
                    # Then path spelling changes neither identity nor initial physics.
                    observed = dict(configuration=consumed, samples=samples)
                    if equivalent:
                        self.assertEqual(observed, equivalent[0])
                    equivalent.append(observed)
        self.assertEqual(len(equivalent), 8)

    def test_failure_when_long_registered_config_is_changed_or_removed(self) -> None:
        # Given a long trusted registration, including non-ASCII filenames.
        for name in ("changed", "removed"):
            with self.subTest(probe=name):
                directory = self.directory / name
                while len(str(directory / "配置-🚗.json")) < 320:
                    directory /= "approved configuration segment"
                directory.mkdir(parents=True)
                path = directory / "配置-🚗.json"
                path.write_bytes((ROOT / "tests/data/dynamic-d1.json").read_bytes())
                with Peer(self.directory / (name + "-peer"), (path,)) as peer:
                    self.assertEqual(peer.hello["kind"], "hello")
                    # When approved bytes change or disappear after registration.
                    if name == "changed":
                        path.write_bytes(path.read_bytes() + b" ")
                    else:
                        path.unlink()
                    error = peer.call("prepare", model="dynamic", units="SI", configId="config-0")
                    # Then no configuration or initial journal is accepted.
                    self.assertEqual(error["code"], "HashMismatch" if name == "changed" else "InvalidInput")
                    self.assertEqual(error["generation"], 0)
                    self.assertEqual(error["pendingSamples"], 0)
                    self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_sequences_or_limits_are_invalid(self) -> None:
        for name, operation, fields in (
            ("before-prepare", "advance", dict(maxSamples=1)),
            ("zero-samples", "advance", dict(maxSamples=0)),
            ("excess-samples", "advance", dict(maxSamples=129)),
            ("unknown-operation", "exec", {}),
            ("extra-parameter", "step", dict(maxSamples=1)),
        ):
            with self.subTest(probe=name), Peer(self.directory / name) as peer:
                if name != "before-prepare":
                    peer.ack(peer.prepare())
                error = peer.call(operation, **fields)
                self.assertEqual(error["kind"], "error")
                self.assertEqual(error["acceptedStep"], 0)
                self.assertEqual(peer.child.wait(timeout=5), 2)
        for name, changes in (("zero-seq", dict(seq=0)), ("bool-number", dict(parameters=dict(massKg=True))),
                              ("parameter-type", dict(parameters=[])), ("unapproved-id", dict(configId="unapproved", model="dynamic"))):
            with self.subTest(probe=name), Peer(self.directory / name) as peer:
                message = peer.message("prepare", units="SI", model="legacy", parameters={})
                if name == "unapproved-id":
                    del message["parameters"]
                message.update(changes)
                self.assertEqual(peer.send(message)["kind"], "error")
                self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_replay_cache_is_exhausted(self) -> None:
        with Peer(self.directory / "peer") as peer:
            original = peer.message("prepare", units="SI", model="legacy", parameters=dict(durationS=.01))
            initial = peer.send(original)
            peer.ack(initial)
            for _index in range(129):
                response = peer.call("ack", batchSequence=initial["batchSequence"],
                                     payloadSha256=initial["payloadSha256"], durable=True)
                self.assertEqual(response["acceptedStep"], 0)
            error = peer.send(original)
            self.assertEqual(error["code"], "StaleSequence")
            self.assertEqual(error["acceptedStep"], 0)
            self.assertEqual(peer.child.wait(timeout=5), 2)

    def test_failure_when_launch_registration_is_invalid(self) -> None:
        for name, arguments in (("missing-id", []), ("unsafe-id", ["--session-id", "../bad"]),
                                ("unknown-launch-flag", ["--session-id", "safe", "--exec", "cmd.exe"]),
                                ("bad-hash", ["--session-id", "safe", "--config", "id", "unused.json", "invalid"])):
            with self.subTest(probe=name):
                case = self.directory / name
                case.mkdir()
                argv = [os.environ["VEHICLE_WORKER_BINARY"], *arguments]
                result = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=5)
                (case / "stdout.ndjson").write_bytes(result.stdout)
                (case / "stderr.txt").write_bytes(result.stderr)
                (case / "process.json").write_text(json.dumps(dict(argv=argv, exitCode=result.returncode, rootExitConfirmed=True)))
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stdout)["code"], "InvalidLaunch")
                self.assertEqual(result.stderr != b"", True)

