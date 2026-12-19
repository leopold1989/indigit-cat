import test from 'node:test';
import assert from 'node:assert/strict';
import {acceptPostedSample, completeSceneRuns, expectedRequestId, rejectReason, summarizeIntervals} from './s08-sample-stats.mjs';

function stamps(start, durationMs, stepMs) {
  const timestamps = [start];
  let now = start;
  while (now - start < durationMs) {
    now += stepMs;
    timestamps.push(now);
  }
  if (timestamps[timestamps.length - 1] - start < durationMs) timestamps.push(start + durationMs);
  return timestamps;
}

function framesFor(timestamps, poseAt) {
  return timestamps.map((stamp, index) => ({
    rendered: true, calls: 123, triangles: 117808, drawingBufferWidth: 1920, drawingBufferHeight: 1080, pose: poseAt(index, stamp),
  }));
}

function good(over = {}) {
  const warmupTimestamps = stamps(1000, 5000, 16.7);
  const timestamps = stamps(warmupTimestamps[warmupTimestamps.length - 1], 30000, 16.7);
  const trajectory = timestamps.map((stamp, index) => ({angle: index * 0.01, camera: [index, 0, 1]}));
  const warmupFrames = framesFor(warmupTimestamps, index => ({angle: index * 0.01}));
  const frames = framesFor(timestamps, index => trajectory[index]);
  const intervals = [];
  for (let i = 1; i < timestamps.length; i++) intervals.push(timestamps[i] - timestamps[i - 1]);
  return {
    kind: 'run', session: 'abc', gitSha: 'a'.repeat(40), requestId: expectedRequestId('base', 'single-car-orbit', 1),
    visibilityState: 'visible', focused: true, drawingBufferWidth: 1920, drawingBufferHeight: 1080, devicePixelRatio: 1,
    gpu: 'ANGLE (NVIDIA)', browser: 'Vessel/1', refresh: {hz: null, source: 'not exposed by the page'},
    timestamps, intervals, warmupTimestamps, warmupFrames, frames, trajectory, scene: 'single-car-orbit', runIndex: 1,
    replayLoaded: true, drawCalls: 123, triangles: 117808, designAssetHash: 'd'.repeat(64), ...over,
  };
}

const expected = {
  session: 'abc', gitSha: 'a'.repeat(40), baseRequestId: 'base', completeRequestId: 'base/complete',
  dualAvailable: false, replaySha256: null, assets: {designAssetHash: 'd'.repeat(64), sculptedAHash: 'e'.repeat(64), sculptedBHash: 'f'.repeat(64), canonicalPackageHash: 'c'.repeat(64)},
};

test('synthetic intervals recompute median, P95, worst, sample count and slow frames', () => {
  const summary = summarizeIntervals([10, 20, 30, 40, 50]);
  assert.equal(summary.sampleCount, 5);
  assert.equal(summary.medianMs, 30);
  assert.equal(summary.p95Ms, 50);
  assert.equal(summary.worstMs, 50);
  assert.equal(summary.slowFrames.length, 3);
  const even = summarizeIntervals([10, 20, 30, 40]);
  assert.equal(even.medianMs, 25);
});

test('a normal sample with one slow frame remains valid and reports the slow interval', () => {
  const sample = good();
  sample.timestamps[10] = sample.timestamps[9] + 48;
  for (let i = 11; i < sample.timestamps.length; i++) sample.timestamps[i] = sample.timestamps[i - 1] + 16.7;
  sample.intervals = sample.timestamps.slice(1).map((stamp, index) => stamp - sample.timestamps[index]);
  sample.frames = framesFor(sample.timestamps, index => sample.trajectory[index] ?? {angle: index});
  sample.trajectory = sample.timestamps.map((stamp, index) => ({angle: index * 0.01}));
  assert.equal(rejectReason(sample), '');
  const summary = summarizeIntervals(sample.intervals);
  assert.ok(summary.slowFrames.some(item => item.intervalMs === 48));
  assert.equal(summary.worstMs, 48);
});

test('isolated negatives reject short samples, mismatched intervals, missing scene, bad runIndex, empty warmup, zero draws, fake dual-car and still motion', () => {
  assert.equal(rejectReason(good()), '');
  assert.match(rejectReason(good({timestamps: [15, 32], intervals: [17], frames: [], trajectory: []})), /30 s|timestamp|frame|warmup|sample/);
  const mismatch = good();
  mismatch.timestamps = [mismatch.warmupTimestamps.at(-1), mismatch.warmupTimestamps.at(-1) + 30000];
  mismatch.intervals = [1];
  mismatch.frames = framesFor(mismatch.timestamps, index => ({angle: index}));
  mismatch.trajectory = [{angle: 0}, {angle: 1}];
  assert.match(rejectReason(mismatch), /interval/);
  assert.match(rejectReason(good({scene: undefined})), /scene/);
  assert.match(rejectReason(good({runIndex: 6})), /runIndex/);
  assert.match(rejectReason(good({warmupTimestamps: [1000, 1001], warmupFrames: framesFor([1000, 1001], () => ({})), trajectory: []})), /warmup|trajectory|5 s/);
  const zero = good();
  zero.frames = zero.frames.map(frame => ({...frame, calls: 0, triangles: 0}));
  assert.match(rejectReason(zero), /zero draws/);
  const fakeDual = good({
    scene: 'ab-dual-replay', replayLoaded: true, replaySha256: 'r'.repeat(64),
    trajectory: good().timestamps.map((stamp, index) => ({frame: index})),
  });
  fakeDual.frames = framesFor(fakeDual.timestamps, index => fakeDual.trajectory[index]);
  assert.match(rejectReason(fakeDual), /dual-car/);
  const still = good();
  still.trajectory = still.timestamps.map(() => ({angle: 0}));
  still.frames = framesFor(still.timestamps, () => ({angle: 0}));
  assert.match(rejectReason(still), /motion/);
});

test('posted samples must match session, SHA, constructed request identity, assets and unique scene runs', () => {
  assert.equal(acceptPostedSample(good(), expected).ok, true);
  assert.match(acceptPostedSample(good({session: 'old'}), expected).reason, /session/);
  assert.match(acceptPostedSample(good({gitSha: 'b'.repeat(40)}), expected).reason, /SHA/);
  assert.match(acceptPostedSample(good({requestId: 'base'}), expected).reason, /request/);
  assert.match(acceptPostedSample(good({requestId: 'base/single-car-orbit/1/extra'}), expected).reason, /request/);
  assert.match(acceptPostedSample(good({designAssetHash: '0'.repeat(64)}), expected).reason, /asset/);
  const nine = [];
  for (const scene of ['single-car-orbit', 'studio-hood']) for (const run of [1, 2, 3]) nine.push({scene, runIndex: run});
  nine.push({scene: 'single-car-orbit', runIndex: 1}, {scene: 'studio-hood', runIndex: 1}, {scene: 'ab-dual-replay', runIndex: 1});
  assert.equal(completeSceneRuns(nine.slice(0, 6), false).ok, true);
  assert.equal(completeSceneRuns(nine, false).ok, false);
  assert.equal(completeSceneRuns([{scene: 'single-car-orbit', runIndex: 1}], false).ok, false);
});
