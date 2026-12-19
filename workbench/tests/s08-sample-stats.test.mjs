import test from 'node:test';
import assert from 'node:assert/strict';
import {acceptPostedSample, rejectReason, summarizeIntervals} from './s08-sample-stats.mjs';

function good(over = {}) {
  const timestamps = [0, 16.7, 33.3, 50.1];
  return {
    visibilityState: 'visible', focused: true, drawingBufferWidth: 1920, drawingBufferHeight: 1080, devicePixelRatio: 1,
    gpu: 'ANGLE (NVIDIA)', timestamps, intervals: [16.7, 16.6, 16.8], scene: 'single-car-orbit',
    replayLoaded: true, motionChanged: true, drawCalls: 123, triangles: 117808, ...over,
  };
}

test('synthetic intervals recompute median, P95, worst and sample count', () => {
  const summary = summarizeIntervals([10, 20, 30, 40, 50]);
  assert.equal(summary.sampleCount, 5);
  assert.equal(summary.medianMs, 30);
  assert.equal(summary.p95Ms, 50);
  assert.equal(summary.worstMs, 50);
  const even = summarizeIntervals([10, 20, 30, 40]);
  assert.equal(even.medianMs, 25);
});

test('validity rejects blur, hidden, size, software GL, timing, missing replay and frozen motion', () => {
  assert.equal(rejectReason(good()), '');
  assert.match(rejectReason(good({focused: false})), /focus/);
  assert.match(rejectReason(good({visibilityState: 'hidden'})), /visibility/);
  assert.match(rejectReason(good({drawingBufferWidth: 1280})), /1920x1080/);
  assert.match(rejectReason(good({gpu: 'SwiftShader'})), /software/);
  assert.match(rejectReason(good({timestamps: [1, 1], intervals: [0]})), /increasing|interval/);
  assert.match(rejectReason(good({scene: 'ab-dual-replay', replayLoaded: false})), /replay/);
  assert.match(rejectReason(good({motionChanged: false})), /motion/);
});

test('posted samples must match session, SHA and request identity', () => {
  const expected = {session: 'abc', gitSha: 'a'.repeat(40), requestId: 'req-1'};
  assert.equal(acceptPostedSample({...good(), kind: 'run', session: 'abc', gitSha: 'a'.repeat(40), requestId: 'req-1'}, expected).ok, true);
  assert.match(acceptPostedSample({...good(), kind: 'run', session: 'old', gitSha: 'a'.repeat(40), requestId: 'req-1'}, expected).reason, /session/);
  assert.match(acceptPostedSample({...good(), kind: 'run', session: 'abc', gitSha: 'b'.repeat(40), requestId: 'req-1'}, expected).reason, /SHA/);
  assert.match(acceptPostedSample({...good(), kind: 'run', session: 'abc', gitSha: 'a'.repeat(40), requestId: 'old'}, expected).reason, /request/);
});
