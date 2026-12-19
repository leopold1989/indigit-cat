import test from 'node:test';
import assert from 'node:assert/strict';
import {admitNativeReplay, replayFrameAtTime} from './s08-replay.mjs';

const HASH = 'a'.repeat(64);
const identity = {
  model: 'legacy', modelVersion: 'fixture', integrator: 'fixture',
  configId: 'cfg_fixture', configSha256: HASH, geometrySha256: HASH,
  backendVersion: 'fixture', binarySha256: HASH,
};

function job(over = {}) {
  return {
    runId: 'run_fixture', state: 'paused', error: null, process: null, artifacts: [],
    status: {
      apiVersion: 'workbench-api-v1', kind: 'status', units: 'SI', coordinates: 'RH_X_FORWARD_Y_LEFT_Z_UP',
      durable: true, generation: 1, acceptedStep: 2, committedStep: 2, lastCommandSequence: 1,
      identity, recordingStatus: 'recording', engineeringValidation: 'pending', scientificStatus: 'unvalidated',
      ...over.status,
    },
    ...over,
    status: {
      apiVersion: 'workbench-api-v1', kind: 'status', units: 'SI', coordinates: 'RH_X_FORWARD_Y_LEFT_Z_UP',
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
    units: 'SI', coordinates: 'RH_X_FORWARD_Y_LEFT_Z_UP', scientificStatus: 'unvalidated', durable: false,
    sides: [side('A', timeS, xA, angleA), side('B', timeS, xB, angleB)],
    ...over,
  };
}

function batch() {
  return [sample(0, 0, 0, 0, 0, 0), sample(1, 0.1, 0.4, 0.2, 0.3, 0.1), sample(2, 0.2, 0.9, 0.5, 0.6, 0.2)];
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

test('synthetic replay rejects a missing side, a digest-less pin is handled by the loader', () => {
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
