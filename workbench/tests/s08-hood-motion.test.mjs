import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {acceptPostedSample, collectedRunsReady, expectedRequestId, rejectReason} from './s08-sample-stats.mjs';
import {HOOD_CYCLE_MS, HOOD_DWELL_MS, HOOD_MAX_DEG, hoodSampleDeg, hoodSamplePose} from './s08-hood-motion.mjs';

function stampsFrom(start, durationMs, stepAt) {
  const timestamps = [start];
  let now = start;
  let index = 0;
  while (now - start < durationMs) {
    now += stepAt(index, now);
    timestamps.push(now);
    index += 1;
  }
  return timestamps;
}

const cameraAt = index => ({x: index * 0.01, y: -3.4, z: 2.2, targetX: 0.4, targetY: 0, targetZ: 0.7});

function framesFor(timestamps, poseAt) {
  return timestamps.map((stamp, index) => ({
    rendered: true, calls: 123, triangles: 117808, geometries: 157, textures: 12, programs: 8,
    drawingBufferWidth: 1920, drawingBufferHeight: 1080, camera: poseAt(index, stamp).camera ?? cameraAt(index),
  }));
}

function hoodTrajectory(timestamps, poseAt) {
  const origin = timestamps[0];
  let previous = null;
  return timestamps.map((stamp, index) => {
    const elapsed = stamp - origin;
    const commanded = poseAt ? poseAt(elapsed, previous, index) : hoodSamplePose(elapsed, previous);
    previous = elapsed;
    return {
      hoodDeg: commanded,
      visibleSupports: commanded > 1 ? 2 : 0,
      supportDeg: commanded > 1 ? commanded : 0,
      camera: cameraAt(index),
    };
  });
}

function hoodSample({startOffset = 0, stepAt, poseAt} = {}) {
  const warmupTimestamps = stampsFrom(1000, 5000, () => 16.7);
  const timestamps = stampsFrom(warmupTimestamps.at(-1) + startOffset, 30000, stepAt ?? (() => 1000 / 60));
  const trajectory = hoodTrajectory(timestamps, poseAt);
  const intervals = timestamps.slice(1).map((stamp, index) => stamp - timestamps[index]);
  return {
    kind: 'run', session: 'abc', gitSha: 'a'.repeat(40), requestId: expectedRequestId('base', 'studio-hood', 1),
    visibilityState: 'visible', focused: true, drawingBufferWidth: 1920, drawingBufferHeight: 1080, devicePixelRatio: 1,
    gpu: 'ANGLE (NVIDIA)', browser: 'Vessel/1', refresh: {hz: null, source: 'not exposed by the page'},
    timestamps, intervals, warmupTimestamps,
    warmupFrames: framesFor(warmupTimestamps, index => ({camera: cameraAt(index)})),
    frames: framesFor(timestamps, index => trajectory[index]),
    trajectory, scene: 'studio-hood', runIndex: 1, replayLoaded: false, drawCalls: 123, triangles: 117808,
    designAssetHash: 'd'.repeat(64), sculptedAHash: 'e'.repeat(64), sculptedBHash: 'f'.repeat(64), canonicalPackageHash: 'c'.repeat(64),
  };
}

const expected = {
  session: 'abc', gitSha: 'a'.repeat(40), baseRequestId: 'base', completeRequestId: 'base/complete',
  dualAvailable: false, replaySha256: null,
  assets: {designAssetHash: 'd'.repeat(64), sculptedAHash: 'e'.repeat(64), sculptedBHash: 'f'.repeat(64), canonicalPackageHash: 'c'.repeat(64)},
};

function reviewerOffset(k, hz) {
  return (k + 0.5) * 1000 / (20 * hz);
}

test('shared hood driver dwells at closed and fully open, including the Review 4 7.916667 ms first-frame offset', () => {
  assert.equal(hoodSampleDeg(0), 0);
  assert.equal(hoodSampleDeg(HOOD_DWELL_MS), 0);
  assert.equal(hoodSampleDeg(HOOD_DWELL_MS + 2000), HOOD_MAX_DEG);
  assert.equal(hoodSampleDeg(HOOD_DWELL_MS + 2000 + HOOD_DWELL_MS), HOOD_MAX_DEG);
  assert.equal(hoodSampleDeg(HOOD_CYCLE_MS), 0);
  const offset = 7.916666666666667;
  const raw = stampsFrom(offset, 30000, () => 1000 / 60);
  assert.equal(raw.length, 1801);
  const sample = hoodSample({startOffset: offset, stepAt: () => 1000 / 60});
  assert.equal(sample.timestamps.length, 1801);
  const angles = sample.trajectory.map(item => item.hoodDeg);
  assert.equal(Math.min(...angles), 0);
  assert.equal(Math.max(...angles), HOOD_MAX_DEG);
  assert.equal(acceptPostedSample(sample, expected).ok, true);
});

test('Review 4 phase offsets, 30/60/120 Hz, a non-dividing period and a slow frame all open and close', () => {
  for (const hz of [60, 30, 120]) {
    for (let k = 0; k < 20; k++) {
      const decision = acceptPostedSample(hoodSample({startOffset: reviewerOffset(k, hz), stepAt: () => 1000 / hz}), expected);
      assert.equal(decision.ok, true, hz + ' Hz k=' + k + ' ' + decision.reason);
    }
  }
  assert.equal(acceptPostedSample(hoodSample({startOffset: 3.3, stepAt: () => 16.7}), expected).ok, true);
  const slowSample = hoodSample({startOffset: 7.916666666666667, stepAt: index => index === 40 ? 250 : 1000 / 60});
  assert.equal(acceptPostedSample(slowSample, expected).ok, true);
  assert.ok(slowSample.intervals.includes(250));
});

test('a skipped closed or open dwell still submits that endpoint on the crossing frame', () => {
  const beforeClose = HOOD_CYCLE_MS - 40;
  const afterClose = HOOD_CYCLE_MS + HOOD_DWELL_MS + 40;
  assert.ok(hoodSampleDeg(afterClose) > 0.1);
  assert.equal(hoodSamplePose(afterClose, beforeClose), 0);
  const beforeOpen = HOOD_DWELL_MS + 2000 - 40;
  const afterOpen = HOOD_DWELL_MS + 2000 + HOOD_DWELL_MS + 40;
  assert.ok(hoodSamplePose(afterOpen, beforeOpen) === HOOD_MAX_DEG);
});

test('open-only hood motion and missing supports stay rejected', () => {
  const openOnly = hoodSample({poseAt: elapsed => Math.min(HOOD_MAX_DEG, elapsed / 1000 * 32.5)});
  assert.equal(acceptPostedSample(openOnly, expected).ok, false);
  assert.match(acceptPostedSample(openOnly, expected).reason, /hood/);
  const missing = hoodSample();
  missing.trajectory = missing.trajectory.map(item => ({...item, visibleSupports: 0}));
  missing.frames = framesFor(missing.timestamps, index => missing.trajectory[index]);
  assert.equal(acceptPostedSample(missing, expected).ok, false);
  assert.match(rejectReason(missing), /hood/);
});

test('export stays blocked until every collected executable run passes the shared stats check', () => {
  const good = hoodSample();
  const timestamps = good.timestamps;
  const runs = [];
  for (const scene of ['single-car-orbit', 'studio-hood']) {
    for (const runIndex of [1, 2, 3]) {
      if (scene === 'studio-hood') runs.push({...good, scene, runIndex, requestId: expectedRequestId('base', scene, runIndex)});
      else {
        const orbit = {
          ...good, scene, runIndex, requestId: expectedRequestId('base', scene, runIndex),
          trajectory: timestamps.map((stamp, index) => ({camera: cameraAt(index)})),
        };
        orbit.frames = framesFor(timestamps, index => orbit.trajectory[index]);
        runs.push(orbit);
      }
    }
  }
  assert.equal(collectedRunsReady(runs, false).ok, true);
  const broken = runs.map(run => ({...run}));
  broken[5] = {...broken[5], trajectory: broken[5].trajectory.map(item => ({...item, visibleSupports: 0}))};
  const blocked = collectedRunsReady(broken, false);
  assert.equal(blocked.ok, false);
  assert.match(blocked.reason, /studio-hood\/3/);
  assert.equal(collectedRunsReady(runs.slice(0, 5), false).ok, false);
});

test('the sampling page shares the hood driver, validates each run, and does not POST before export', () => {
  const html = readFileSync(fileURLToPath(new URL('./s08-foreground-sample.html', import.meta.url)), 'utf8');
  assert.match(html, /from '\/tests\/s08-hood-motion.mjs'/);
  assert.match(html, /hoodSamplePose/);
  assert.match(html, /rejectReason/);
  assert.match(html, /collectedRunsReady/);
  assert.match(html, /id="export"[^>]*disabled/);
  const runAll = html.slice(html.indexOf('async function runAll'), html.indexOf('async function exportRuns'));
  assert.equal(runAll.includes('await post('), false);
  assert.match(html.slice(html.indexOf('async function exportRuns')), /await post\(/);
});
