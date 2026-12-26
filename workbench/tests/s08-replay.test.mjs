import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {mkdtemp, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {admitNativeReplay, loadPinnedReplay, replayFrameAtTime} from './s08-replay.mjs';

const COMPACT_COORDINATES = 'RH_X_FORWARD_Y_LEFT_Z_UP';
const recordingData = new URL('../../tools/workbench_service/recording_v2/data/', import.meta.url);
const nativeShapes = JSON.parse(readFileSync(new URL('native-shapes.json', recordingData), 'utf8'));
const supplementSchema = JSON.parse(readFileSync(new URL('supplement.schema.json', recordingData), 'utf8'));
const NATIVE_COORDINATES = nativeShapes.coordinates;

const HASH = 'a'.repeat(64);
const identity = {
  model: 'legacy', modelVersion: 'fixture', integrator: 'fixture',
  configId: 'cfg_fixture', configSha256: HASH, geometrySha256: HASH,
  backendVersion: 'fixture', binarySha256: HASH,
};

function job(over = {}) {
  return {
    runId: 'run_fixture', state: 'paused', error: null, process: null, artifacts: [],
    ...over,
    status: {
      apiVersion: 'workbench-api-v1', kind: 'status', units: 'SI', coordinates: COMPACT_COORDINATES,
      durable: true, generation: 1, acceptedStep: 2, committedStep: 2, lastCommandSequence: 1,
      identity, recordingStatus: 'recording', engineeringValidation: 'pending', scientificStatus: 'unvalidated',
      ...over.status,
    },
  };
}

function side(id, timeS, x, angle, quaternion = [1, 0, 0, 0]) {
  return {
    id, powertrain: 'combustion', quantities: [],
    motion: {timeS, wheelAngleRad: angle, positionM: x, speedMps: 1, accelerationMps2: 0, aeroForceN: 0, roadAngleRad: 0, roadGrade: 0},
    extended: null,
    spatial: {positionM: [x, 0, 0.5], quaternionWxyz: quaternion, forces: []},
  };
}

function sample(step, timeS, xA, xB, angleA, angleB, over = {}) {
  return {
    generation: 1, acceptedStep: step, status: 'paused', model: 'legacy', modelVersion: 'fixture', integrator: 'fixture',
    units: 'SI', coordinates: COMPACT_COORDINATES, scientificStatus: 'unvalidated', durable: false,
    sides: [side('A', timeS, xA, angleA), side('B', timeS, xB, angleB)],
    ...over,
  };
}

function batch(coordinates = COMPACT_COORDINATES) {
  return [
    sample(0, 0, 0, 0, 0, 0, {coordinates}),
    sample(1, 0.1, 0.4, 0.2, 0.3, 0.1, {coordinates}),
    sample(2, 0.2, 0.9, 0.5, 0.6, 0.2, {coordinates}),
  ];
}

const digests = {runSha256: 'a'.repeat(64), batchSha256: 'b'.repeat(64)};

test('synthetic dual-side replay keeps digest, time, both poses and wheel availability', () => {
  const replay = admitNativeReplay({job: job()}, batch(), digests);
  assert.equal(replay.frameCount, 3);
  assert.equal(replay.generation, 1);
  assert.equal(replay.committedStep, 2);
  assert.equal(replay.frames[1].A.positionM[0], 0.4);
  assert.equal(replay.frames[1].B.wheel.frontAngleRad, 0.1);
  assert.equal(replay.frames[1].A.wheel.kind, 'available');
  assert.equal(replayFrameAtTime(replay, 0.15).step, 1);
});

test('synthetic replay rejects a missing side', () => {
  const frames = batch();
  frames[1] = sample(1, 0.1, 0.4, 0.2, 0.3, 0.1, {sides: [side('A', 0.1, 0.4, 0.3)]});
  assert.throws(() => admitNativeReplay({job: job()}, frames, digests), /side A|unique sides|Native sides/);
});

test('admitNativeReplay rejects cross-generation, uncommitted, identity, unit, side and pose mutations', () => {
  const run = {job: job()};
  const changedGeneration = batch();
  changedGeneration[1] = sample(1, 0.1, 0.4, 0.2, 0.3, 0.1, {generation: 2});
  assert.throws(() => admitNativeReplay(run, changedGeneration, digests), /generation/);

  assert.throws(() => admitNativeReplay({job: job({status: {committedStep: 1, acceptedStep: 2}})}, batch(), digests), /committed|prefix|length/);

  const switchedIntegrator = batch();
  switchedIntegrator[2] = sample(2, 0.2, 0.9, 0.5, 0.6, 0.2, {integrator: 'other-integrator'});
  assert.throws(() => admitNativeReplay(run, switchedIntegrator, digests), /integrator|identity/);

  const switchedCoordinates = batch();
  switchedCoordinates[0] = sample(0, 0, 0, 0, 0, 0, {coordinates: 'RH'});
  assert.throws(() => admitNativeReplay(run, switchedCoordinates, digests), /coordinate/);

  const millimetre = batch();
  millimetre[0] = sample(0, 0, 0, 0, 0, 0, {units: 'mm'});
  assert.throws(() => admitNativeReplay(run, millimetre, digests), /SI|authority|units/);

  const duplicateA = batch();
  duplicateA[1] = sample(1, 0.1, 0.4, 0.2, 0.3, 0.1, {sides: [side('A', 0.1, 0.4, 0.3), side('A', 0.1, 0.2, 0.1)]});
  assert.throws(() => admitNativeReplay(run, duplicateA, digests), /side|A then|unique/);

  const zeroQuat = batch();
  zeroQuat[2] = sample(2, 0.2, 0.9, 0.5, 0.6, 0.2, {sides: [side('A', 0.2, 0.9, 0.6, [0, 0, 0, 0]), side('B', 0.2, 0.5, 0.2)]});
  assert.throws(() => admitNativeReplay(run, zeroQuat, digests), /quaternion|unit/);
});

test('a short-code job admits the exact published native coordinates throughout a committed prefix', () => {
  assert.equal(NATIVE_COORDINATES, supplementSchema.$defs.P.items.properties.coordinates.const);
  assert.notEqual(NATIVE_COORDINATES, COMPACT_COORDINATES);
  const samples = batch(NATIVE_COORDINATES);
  samples[1].sides[1].spatial.quaternionWxyz = [0, 0, 0, 1];
  const original = structuredClone(samples);
  const replay = admitNativeReplay({job: job()}, samples, digests);
  assert.equal(replay.frameCount, 3);
  assert.equal(replay.generation, 1);
  assert.equal(replay.committedStep, 2);
  assert.equal(replay.runSha256, digests.runSha256);
  assert.equal(replay.batchSha256, digests.batchSha256);
  assert.deepEqual(samples, original);
  assert.deepEqual(replay.frames.map(frame => [frame.step, frame.timeS]), [[0, 0], [1, 0.1], [2, 0.2]]);
  const frame = replayFrameAtTime(replay, 0.15);
  assert.equal(frame.step, 1);
  assert.deepEqual(frame.A.positionM, [0.4, 0, 0.5]);
  assert.deepEqual(frame.B.positionM, [0.2, 0, 0.5]);
  assert.deepEqual(frame.A.quaternionWxyz, [1, 0, 0, 0]);
  assert.deepEqual(frame.B.quaternionWxyz, [0, 0, 0, 1]);
  assert.equal(frame.A.wheel.kind, 'available');
  assert.equal(frame.B.wheel.kind, 'available');
  assert.equal(frame.A.wheel.frontAngleRad, 0.3);
  assert.equal(frame.B.wheel.frontAngleRad, 0.1);
  assert.equal(frame.A.wheel.sourceIdentity, 'run_fixture/g1/step1/A/wheel-motion');
  assert.equal(frame.B.wheel.sourceIdentity, 'run_fixture/g1/step1/B/wheel-motion');
});

test('a job status rejects the published native sample description', () => {
  const run = {job: job({status: {coordinates: NATIVE_COORDINATES}})};
  assert.throws(() => admitNativeReplay(run, batch(NATIVE_COORDINATES), digests), /job.*(?:coordinates?|frame)/i);
});

for (const [label, first, last] of [
  ['short code to native description', COMPACT_COORDINATES, NATIVE_COORDINATES],
  ['native description to short code', NATIVE_COORDINATES, COMPACT_COORDINATES],
]) {
  test('a committed prefix rejects a switch from ' + label, () => {
    const samples = batch(first);
    samples[2].coordinates = last;
    assert.throws(() => admitNativeReplay({job: job()}, samples, digests), /coordinate/i);
  });
}

for (const [label, coordinates] of [
  ['unknown convention', 'UNKNOWN_FRAME'],
  ['changed short-code axis direction', 'RH_X_FORWARD_Y_RIGHT_Z_UP'],
  ['changed native axis direction', NATIVE_COORDINATES.replace('Y left', 'Y right')],
  ['prefixed native description', 'metadata: ' + NATIVE_COORDINATES],
  ['suffixed native description', NATIVE_COORDINATES + ' extra'],
  ['native description with surrounding whitespace', ' ' + NATIVE_COORDINATES + ' '],
  ['native description with different case', NATIVE_COORDINATES.toUpperCase()],
]) {
  test('all frames using ' + label + ' are rejected', () => {
    assert.throws(() => admitNativeReplay({job: job()}, batch(coordinates), digests), /coordinate/i);
  });
}

test('replay rejects step gaps and inconsistent timestamps and reports a missing wheel angle', () => {
  const run = {job: job()};
  const stepGap = batch();
  stepGap[1].acceptedStep = 2;
  assert.throws(() => admitNativeReplay(run, stepGap, digests), /contiguous/i);

  const mismatchedTime = batch();
  mismatchedTime[1].sides[1].motion.timeS = 0.15;
  assert.throws(() => admitNativeReplay(run, mismatchedTime, digests), /timeS/i);

  const repeatedTime = batch();
  for (const side of repeatedTime[2].sides) side.motion.timeS = 0.1;
  assert.throws(() => admitNativeReplay(run, repeatedTime, digests), /time/i);

  const missingAngle = batch();
  delete missingAngle[1].sides[1].motion.wheelAngleRad;
  const replay = admitNativeReplay(run, missingAngle, digests);
  assert.equal(replay.frames[1].A.wheel.kind, 'available');
  assert.equal(replay.frames[1].B.wheel.kind, 'unavailable');
  assert.ok(replay.frames[1].B.wheel.reason);
});

test('the pinned loader rejects missing or mismatched digests for a native-coordinate replay', async t => {
  const directory = await mkdtemp(join(tmpdir(), 's08-replay-'));
  t.after(() => rm(directory, {recursive: true, force: true}));
  const runPath = join(directory, 'run.json');
  const batchPath = join(directory, 'batch.json');
  const runJson = JSON.stringify({job: job()});
  const batchJson = JSON.stringify(batch(NATIVE_COORDINATES));
  await Promise.all([writeFile(runPath, runJson), writeFile(batchPath, batchJson)]);
  const runSha256 = createHash('sha256').update(runJson).digest('hex');
  const batchSha256 = createHash('sha256').update(batchJson).digest('hex');

  await assert.rejects(loadPinnedReplay(runPath, '', batchPath, batchSha256), /must be pinned/);
  await assert.rejects(loadPinnedReplay(runPath, HASH, batchPath, batchSha256), /RUN digest mismatch/);
  await assert.rejects(loadPinnedReplay(runPath, runSha256, batchPath, HASH), /BATCH digest mismatch/);
});

for (const stationary of ['A', 'B']) {
  test(`rejects paired replay if car ${stationary} has only equivalent quaternion sign changes`, () => {
    const samples = batch();
    const q = [0.5, 0.5, -0.5, 0.5];
    for (let i = 0; i < samples.length; i++) {
      const stopped = samples[i].sides.find(side => side.id === stationary);
      stopped.motion.positionM = 0;
      stopped.motion.wheelAngleRad = 0;
      stopped.spatial.positionM = [0, 0, 0.5];
      stopped.spatial.quaternionWxyz = q.map(value => i % 2 ? -value : value);
    }
    assert.throws(() => admitNativeReplay({job: job()}, samples, digests), /both cars|stationary/);
  });
}

test('prequalification accepts genuine orientation-only motion of both cars', () => {
  const samples = [0, 1, 2].map(i => sample(i, i * 0.1, 0, 0, 0, 0));
  for (let i = 0; i < samples.length; i++) {
    for (const [j, side] of samples[i].sides.entries()) {
      const halfAngle = i * (j + 1) * 0.01;
      const sign = i % 2 ? -1 : 1;
      side.spatial.quaternionWxyz = [sign * Math.cos(halfAngle), 0, 0, sign * Math.sin(halfAngle)];
    }
  }
  assert.equal(admitNativeReplay({job: job()}, samples, digests).frameCount, 3);
});

test('prequalification accepts genuine wheel-angle change of both cars without translation', () => {
  const samples = [0, 1, 2].map(i => sample(i, i * 0.1, 0, 0, i * 0.1, i * 0.2));
  assert.equal(admitNativeReplay({job: job()}, samples, digests).frameCount, 3);
});

test('missing wheel samples alone cannot manufacture source motion for a stationary side', () => {
  const samples = batch();
  for (const sample of samples) {
    const stopped = sample.sides[1];
    stopped.motion.positionM = 0;
    stopped.motion.wheelAngleRad = 0.25;
    stopped.spatial.positionM = [0, 0, 0.5];
  }
  delete samples[1].sides[1].motion.wheelAngleRad;
  assert.throws(() => admitNativeReplay({job: job()}, samples, digests), /both cars/);
});
