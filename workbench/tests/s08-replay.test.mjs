import test from 'node:test';
import assert from 'node:assert/strict';
import {admitNativeReplay, replayFrameAtTime} from './s08-replay.mjs';

function side(id, timeS, x, angle) {
  return {
    id,
    motion: {timeS, wheelAngleRad: angle, positionM: x, speedMps: 1, roadAngleRad: 0, roadGrade: 0},
    extended: null,
    spatial: {positionM: [x, 0, 0.5], quaternionWxyz: [1, 0, 0, 0], forces: []},
  };
}

function sample(step, timeS, xA, xB, angleA, angleB) {
  return {
    generation: 1, acceptedStep: step, status: 'paused', model: 'legacy', modelVersion: 'fixture', integrator: 'fixture',
    units: 'SI', coordinates: 'RH', scientificStatus: 'unvalidated', durable: false,
    sides: [side('A', timeS, xA, angleA), side('B', timeS, xB, angleB)],
  };
}

test('synthetic dual-side replay keeps digest, time, both poses and wheel availability', () => {
  const batch = [sample(0, 0, 0, 0, 0, 0), sample(1, 0.1, 0.4, 0.2, 0.3, 0.1), sample(2, 0.2, 0.9, 0.5, 0.6, 0.2)];
  const replay = admitNativeReplay({job: {runId: 'run_fixture'}}, batch, {runSha256: 'a'.repeat(64), batchSha256: 'b'.repeat(64)});
  assert.equal(replay.frameCount, 3);
  assert.equal(replay.frames[1].A.positionM[0], 0.4);
  assert.equal(replay.frames[1].B.wheel.frontAngleRad, 0.1);
  assert.equal(replay.frames[1].A.wheel.kind, 'available');
  assert.equal(replayFrameAtTime(replay, 0.15).step, 1);
});

test('synthetic replay rejects a missing side, a digest-less pin is handled by the loader', () => {
  const batch = [sample(0, 0, 0, 0, 0, 0), sample(1, 0.1, 0.4, 0.2, 0.3, 0.1)];
  batch[1].sides = [side('A', 0.1, 0.4, 0.3)];
  assert.throws(() => admitNativeReplay({job: {runId: 'run_fixture'}}, batch, {runSha256: 'a'.repeat(64), batchSha256: 'b'.repeat(64)}), /side A or B/);
});
