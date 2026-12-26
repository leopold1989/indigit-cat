import test from 'node:test';
import assert from 'node:assert/strict';
import {acceptPostedSample, completeSceneRuns, expectedRequestId, rejectReason, summarizeIntervals, wheelPicture, sampleDisplayedCarPose} from './s08-sample-stats.mjs';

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

const cameraAt = index => ({x: index * 0.01, y: -3.4, z: 2.2, targetX: 0.4, targetY: 0, targetZ: 0.7});

function framesFor(timestamps, poseAt) {
  return timestamps.map((stamp, index) => ({
    rendered: true, calls: 123, triangles: 117808, geometries: 157, textures: 12, programs: 8,
    drawingBufferWidth: 1920, drawingBufferHeight: 1080, camera: poseAt(index, stamp).camera ?? cameraAt(index), pose: poseAt(index, stamp),
  }));
}

function good(over = {}) {
  const warmupTimestamps = stamps(1000, 5000, 16.7);
  const timestamps = stamps(warmupTimestamps[warmupTimestamps.length - 1], 30000, 16.7);
  const trajectory = timestamps.map((stamp, index) => ({camera: cameraAt(index)}));
  const warmupFrames = framesFor(warmupTimestamps, index => ({camera: cameraAt(index)}));
  const frames = framesFor(timestamps, index => trajectory[index]);
  const intervals = [];
  for (let i = 1; i < timestamps.length; i++) intervals.push(timestamps[i] - timestamps[i - 1]);
  return {
    kind: 'run', session: 'abc', gitSha: 'a'.repeat(40), requestId: expectedRequestId('base', 'single-car-orbit', 1),
    visibilityState: 'visible', focused: true, drawingBufferWidth: 1920, drawingBufferHeight: 1080, devicePixelRatio: 1,
    gpu: 'ANGLE (NVIDIA)', browser: 'Vessel/1', refresh: {hz: null, source: 'not exposed by the page'},
    timestamps, intervals, warmupTimestamps, warmupFrames, frames, trajectory, scene: 'single-car-orbit', runIndex: 1,
    replayLoaded: true, drawCalls: 123, triangles: 117808, designAssetHash: 'd'.repeat(64),
    sculptedAHash: 'e'.repeat(64), sculptedBHash: 'f'.repeat(64), canonicalPackageHash: 'c'.repeat(64), ...over,
  };
}

function hoodPose(index, total) {
  const t = total <= 1 ? 0 : index / (total - 1);
  const hoodDeg = t < 0.5 ? t * 2 * 65 : (1 - t) * 2 * 65;
  return {hoodDeg, visibleSupports: hoodDeg > 1 ? 2 : 0, supportDeg: hoodDeg > 1 ? 5 : 0, camera: cameraAt(0)};
}

function dualPose(index) {
  return {
    camera: {positionM: [8, -12, 8], targetM: [index * 0.01, 0, 0.5]},
    A: {positionM: [index * 0.02, 2.2, 0.5], quaternionWxyz: [1, 0, 0, 0], wheel: {frontAngleRad: index * 0.01, rearAngleRad: index * 0.01, steerAngleRad: 0, sourceIdentity: 'run/g1/step' + index + '/A/wheel-motion'}},
    B: {positionM: [index * 0.01, -2.2, 0.5], quaternionWxyz: [1, 0, 0, 0], wheel: {frontAngleRad: index * 0.02, rearAngleRad: index * 0.02, steerAngleRad: 0, sourceIdentity: 'run/g1/step' + index + '/B/wheel-motion'}},
  };
}

function withScene(scene, poseAt, extra = {}) {
  const sample = good({scene, requestId: expectedRequestId('base', scene, 1), ...extra});
  sample.trajectory = sample.timestamps.map((stamp, index) => poseAt(index, sample.timestamps.length));
  sample.frames = framesFor(sample.timestamps, index => sample.trajectory[index]);
  sample.warmupFrames = framesFor(sample.warmupTimestamps, index => poseAt(index, sample.warmupTimestamps.length));
  return sample;
}

const expected = {
  session: 'abc', gitSha: 'a'.repeat(40), baseRequestId: 'base', completeRequestId: 'base/complete',
  dualAvailable: false, replaySha256: null, assets: {designAssetHash: 'd'.repeat(64), sculptedAHash: 'e'.repeat(64), sculptedBHash: 'f'.repeat(64), canonicalPackageHash: 'c'.repeat(64)},
};

const dualExpected = {...expected, dualAvailable: true, replaySha256: 'r'.repeat(64)};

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

test('a normal sample with one 25 ms slow frame remains valid and reports the slow interval', () => {
  const sample = good();
  sample.timestamps[10] = sample.timestamps[9] + 25;
  for (let i = 11; i < sample.timestamps.length; i++) sample.timestamps[i] = sample.timestamps[i - 1] + 16.7;
  sample.intervals = sample.timestamps.slice(1).map((stamp, index) => stamp - sample.timestamps[index]);
  sample.frames = framesFor(sample.timestamps, index => sample.trajectory[index] ?? {camera: cameraAt(index)});
  sample.trajectory = sample.timestamps.map((stamp, index) => ({camera: cameraAt(index)}));
  assert.equal(acceptPostedSample(sample, expected).ok, true);
  const summary = summarizeIntervals(sample.intervals);
  assert.ok(summary.slowFrames.some(item => item.intervalMs === 25));
  assert.equal(summary.worstMs, 25);
});

test('isolated negatives reject short samples, mismatched intervals, missing scene, bad runIndex, empty warmup, zero draws, fake dual-car and still motion', () => {
  assert.equal(rejectReason(good()), '');
  assert.match(rejectReason(good({timestamps: [15, 32], intervals: [17], frames: [], trajectory: []})), /30 s|timestamp|frame|warmup|sample|interval/);
  const mismatch = good();
  mismatch.timestamps = [mismatch.warmupTimestamps.at(-1), mismatch.warmupTimestamps.at(-1) + 15000, mismatch.warmupTimestamps.at(-1) + 30000];
  mismatch.intervals = [1, 1];
  mismatch.frames = framesFor(mismatch.timestamps, index => ({camera: cameraAt(index)}));
  mismatch.trajectory = mismatch.timestamps.map((stamp, index) => ({camera: cameraAt(index)}));
  assert.match(rejectReason(mismatch), /interval/);
  assert.match(rejectReason(good({scene: undefined})), /scene/);
  assert.match(rejectReason(good({runIndex: 6})), /runIndex/);
  assert.match(rejectReason(good({warmupTimestamps: [1000, 1001], warmupFrames: framesFor([1000, 1001], () => ({camera: cameraAt(0)})), trajectory: []})), /warmup|trajectory|5 s|interval/);
  const zero = good();
  zero.frames = zero.frames.map(frame => ({...frame, calls: 0, triangles: 0}));
  assert.match(rejectReason(zero), /zero draws/);
  const fakeDual = withScene('ab-dual-replay', index => ({frame: index, camera: cameraAt(index)}), {replayLoaded: true, replaySha256: 'r'.repeat(64)});
  assert.match(rejectReason(fakeDual), /dual-car/);
  const still = good();
  still.trajectory = still.timestamps.map(() => ({camera: cameraAt(0)}));
  still.frames = framesFor(still.timestamps, () => ({camera: cameraAt(0)}));
  assert.match(rejectReason(still), /motion|camera/);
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

test('acceptPostedSample rejects Review 3 counterexamples under the same session, assets and 5s/30s duration', () => {
  const twoStamp = good();
  twoStamp.timestamps = [6100, 36100];
  twoStamp.intervals = [30000];
  twoStamp.trajectory = [{camera: cameraAt(0)}, {camera: cameraAt(1)}];
  twoStamp.frames = framesFor(twoStamp.timestamps, index => twoStamp.trajectory[index]);
  twoStamp.warmupTimestamps = [1000, 3500, 6100];
  twoStamp.warmupFrames = framesFor(twoStamp.warmupTimestamps, index => ({camera: cameraAt(index)}));
  assert.equal(acceptPostedSample(twoStamp, expected).ok, false);
  assert.match(acceptPostedSample(twoStamp, expected).reason, /interval/);

  const stepsOnly = good();
  stepsOnly.trajectory = stepsOnly.timestamps.map((stamp, index) => ({step: index}));
  stepsOnly.frames = framesFor(stepsOnly.timestamps, index => ({camera: cameraAt(index)}));
  assert.equal(acceptPostedSample(stepsOnly, expected).ok, false);

  const frozenCamera = good();
  frozenCamera.trajectory = frozenCamera.timestamps.map((stamp, index) => ({angle: index * 0.01, camera: cameraAt(0)}));
  frozenCamera.frames = framesFor(frozenCamera.timestamps, () => ({camera: cameraAt(0)}));
  assert.equal(acceptPostedSample(frozenCamera, expected).ok, false);
  assert.match(acceptPostedSample(frozenCamera, expected).reason, /camera|motion/);

  const stillDual = withScene('ab-dual-replay', index => ({
    camera: {positionM: [8, -12, 8], targetM: [0, 0, 0.5]},
    A: {positionM: [0, 2.2, 0.5], quaternionWxyz: [1, 0, 0, 0], wheel: {frontAngleRad: 0.2, rearAngleRad: 0.2, steerAngleRad: 0, sourceIdentity: 'run/g1/step' + index + '/A/wheel-motion'}},
    B: {positionM: [0, -2.2, 0.5], quaternionWxyz: [1, 0, 0, 0], wheel: {frontAngleRad: 0.1, rearAngleRad: 0.1, steerAngleRad: 0, sourceIdentity: 'run/g1/step' + index + '/B/wheel-motion'}},
  }), {replayLoaded: true, replaySha256: 'r'.repeat(64)});
  assert.equal(acceptPostedSample(stillDual, dualExpected).ok, false);
  assert.match(acceptPostedSample(stillDual, dualExpected).reason, /dual-car/);

  const movingDual = withScene('ab-dual-replay', index => dualPose(index), {replayLoaded: true, replaySha256: 'r'.repeat(64)});
  assert.equal(acceptPostedSample(movingDual, dualExpected).ok, true);

  const hoodOpenOnly = withScene('studio-hood', (index, total) => {
    const hoodDeg = total <= 1 ? 0 : (index / (total - 1)) * 65;
    return {hoodDeg, visibleSupports: hoodDeg > 1 ? 2 : 0, camera: cameraAt(0)};
  });
  assert.equal(acceptPostedSample(hoodOpenOnly, expected).ok, false);
  assert.match(acceptPostedSample(hoodOpenOnly, expected).reason, /hood/);

  const hoodOneSupport = withScene('studio-hood', (index, total) => {
    const pose = hoodPose(index, total);
    return {...pose, visibleSupports: index === Math.floor(total / 2) ? 2 : 0};
  });
  assert.equal(acceptPostedSample(hoodOneSupport, expected).ok, false);
  assert.match(acceptPostedSample(hoodOneSupport, expected).reason, /hood/);

  const hoodGood = withScene('studio-hood', hoodPose);
  assert.equal(acceptPostedSample(hoodGood, expected).ok, true);
});

for (const stationary of ['A', 'B']) {
  test(`dual replay rejects stationary car ${stationary} while the other moves`, () => {
    const sample = withScene('ab-dual-replay', index => {
      const pose = dualPose(index);
      pose[stationary] = dualPose(0)[stationary];
      return pose;
    }, {replayLoaded: true, replaySha256: 'r'.repeat(64)});
    const result = acceptPostedSample(sample, dualExpected);
    assert.equal(result.ok, false, `${stationary} remained stationary`);
    assert.match(result.reason, /dual-car/);
  });
}

for (const stationary of ['A', 'B']) {
  test(`dual replay rejects sign-only quaternion changes for stationary car ${stationary}`, () => {
    const q = [0.5, 0.5, -0.5, 0.5];
    const sample = withScene('ab-dual-replay', index => {
      const pose = dualPose(index);
      pose[stationary] = {...dualPose(0)[stationary], quaternionWxyz: q.map(value => index % 2 ? -value : value)};
      return pose;
    }, {replayLoaded: true, replaySha256: 'r'.repeat(64)});
    const result = acceptPostedSample(sample, dualExpected);
    assert.equal(result.ok, false, `${stationary} orientation is unchanged under q/-q`);
    assert.match(result.reason, /dual-car/);
  });
}

test('dual replay still accepts a genuine rotation when quaternion representation also changes sign', () => {
  const sample = withScene('ab-dual-replay', index => {
    const pose = dualPose(0);
    for (const id of ['A', 'B']) {
      const halfAngle = index * (id === 'A' ? 0.0001 : 0.0002);
      const sign = index % 2 ? -1 : 1;
      pose[id].quaternionWxyz = [sign * Math.cos(halfAngle), 0, 0, sign * Math.sin(halfAngle)];
    }
    return pose;
  }, {replayLoaded: true, replaySha256: 'r'.repeat(64)});
  assert.equal(acceptPostedSample(sample, dualExpected).ok, true);
});

test('unavailable wheel placeholders cannot manufacture dual motion for a stationary car', () => {
  const sample = withScene('ab-dual-replay', index => {
    const pose = dualPose(index);
    pose.B = dualPose(0).B;
    pose.B.wheel = index % 2
      ? {kind: 'unavailable', reason: 'native wheel sample missing', frontAngleRad: 0, rearAngleRad: 0, steerAngleRad: 0}
      : {kind: 'available', frontAngleRad: 0.25, rearAngleRad: 0.25, steerAngleRad: 0};
    return pose;
  }, {replayLoaded: true, replaySha256: 'r'.repeat(64)});
  assert.equal(acceptPostedSample(sample, dualExpected).ok, false);
});

test('real available wheel-angle changes survive unavailable intervals and qualify both cars', () => {
  const sample = withScene('ab-dual-replay', index => {
    const pose = dualPose(0);
    for (const id of ['A', 'B']) {
      pose[id].wheel = index === 0 || index % 2
        ? {kind: 'unavailable', reason: 'native wheel sample missing', frontAngleRad: 0, rearAngleRad: 0, steerAngleRad: 0}
        : {kind: 'available', frontAngleRad: 0.1 * index, rearAngleRad: 0.1 * index, steerAngleRad: 0};
    }
    return pose;
  }, {replayLoaded: true, replaySha256: 'r'.repeat(64)});
  assert.equal(acceptPostedSample(sample, dualExpected).ok, true);
});

test('foreground sampler keeps availability with static wheel placeholder', () => {
  assert.deepEqual(wheelPicture({kind: 'unavailable', reason: 'native source absent'}),
    {kind: 'unavailable', reason: 'native source absent', frontAngleRad: 0, rearAngleRad: 0, steerAngleRad: 0});
  assert.equal(wheelPicture(undefined).kind, 'unavailable');
  assert.deepEqual(wheelPicture({kind: 'available', frontAngleRad: 0.1, rearAngleRad: 0.2, steerAngleRad: 0.3}),
    {kind: 'available', frontAngleRad: 0.1, rearAngleRad: 0.2, steerAngleRad: 0.3});
});

test('sampling-only helper reads each actual draw from the matching scene inspection, not the native wheel input', () => {
  const calls = [];
  const display = {A: {body: null, rotors: []}, B: {body: {drawId: 'body-B', matrix: Array(16).fill(1)}, rotors: []}};
  const scene = {
    sampleCarPose(id) {calls.push(['pose', id]); return {positionM: [0, id === 'A' ? 2 : -2, 0], quaternionWxyz: [1, 0, 0, 0]};},
    inspection(id) {calls.push(['inspect', id]); return {sampleNativeDrawTransforms() {calls.push(['draw', id]); return display[id];}};},
  };
  const wheel = {kind: 'available', frontAngleRad: 1.2, rearAngleRad: 1.2, steerAngleRad: 0};
  for (const id of ['A', 'B']) {
    const sampled = sampleDisplayedCarPose(scene, id, wheel);
    assert.deepEqual(sampled.display, display[id]);
    assert.deepEqual(sampled.wheel, wheel);
  }
  assert.deepEqual(calls, ['A', 'B'].flatMap(id => [['pose', id], ['inspect', id], ['draw', id]]));
});

test('legacy angular evidence rejects full-turn aliases with no visible rotation', () => {
  const sample = withScene('ab-dual-replay', index => {
    const pose = dualPose(index);
    pose.B = dualPose(0).B;
    pose.B.wheel = {kind: 'available', frontAngleRad: index % 2 ? 2 * Math.PI : 0, rearAngleRad: index % 2 ? 2 * Math.PI : 0, steerAngleRad: 0};
    return pose;
  }, {replayLoaded: true, replaySha256: 'r'.repeat(64)});
  assert.equal(acceptPostedSample(sample, dualExpected).ok, false);
});

const displayEvidence = 'display-transforms-v1';
const drawMatrix = (x=0, angle=0) => [Math.cos(angle),0,-Math.sin(angle),0, 0,1,0,0, Math.sin(angle),0,Math.cos(angle),0, x,0,0,1];
function observedDisplay(x, angle, visible=true) {
  return {body:{drawId:'body-draw',matrix:drawMatrix(x)}, rotors:['FL','FR','RL','RR'].map(instance=>({instance,drawId:'disc-'+instance,matrix:visible ? drawMatrix(0,angle) : null}))};
}
function displaySample(change) {
  return withScene('ab-dual-replay', index=>{
    const pose=dualPose(index);
    pose.A.display=observedDisplay(index*.02,0);
    pose.B={...dualPose(0).B,wheel:{kind:'available',frontAngleRad:index*.1,rearAngleRad:index*.1,steerAngleRad:0},display:observedDisplay(0,0)};
    change(pose,index);
    return pose;
  },{replayLoaded:true,replaySha256:'r'.repeat(64),motionEvidence:displayEvidence});
}
const displayExpected={...dualExpected,dualMotionEvidence:displayEvidence};

test('new replay sessions require display-transform evidence and reject legacy source-only samples',()=>{
  const legacy=withScene('ab-dual-replay',dualPose,{replayLoaded:true,replaySha256:'r'.repeat(64)});
  assert.equal(acceptPostedSample(legacy,dualExpected).ok,true);
  assert.equal(acceptPostedSample(legacy,displayExpected).ok,false);
});
test('rendered evidence rejects changing wheel inputs when actual rotor draw is frozen or absent',()=>{
  for(const mode of ['frozen','absent','hidden']) {
    const sample=displaySample((pose,index)=>{
      if(mode==='absent')pose.B.display.rotors=pose.B.display.rotors.map(r=>({...r,drawId:null,matrix:null}));
      if(mode==='hidden')pose.B.display=observedDisplay(0,index*.1,false);
    });
    assert.equal(acceptPostedSample(sample,displayExpected).ok,false,mode);
  }
});
test('rendered evidence accepts actual body-relative rotor motion but not an equivalent full turn',()=>{
  const actual=displaySample((pose,index)=>{pose.B.display=observedDisplay(0,index*.001)});
  assert.equal(acceptPostedSample(actual,displayExpected).ok,true);
  const alias=displaySample((pose,index)=>{pose.B.display=observedDisplay(0,index%2?2*Math.PI:0)});
  assert.equal(acceptPostedSample(alias,displayExpected).ok,false);
});
test('body transform read-back must be visible and genuinely move; wheel placeholders do not count',()=>{
  const sample=displaySample((pose,index)=>{
    pose.B.positionM=[index*.02,-2.2,.5]; // root changes, actual body draw frozen
  });
  assert.equal(acceptPostedSample(sample,displayExpected).ok,false);
  const actual=displaySample((pose,index)=>{pose.B.display=observedDisplay(index*.02,0)});
  assert.equal(acceptPostedSample(actual,displayExpected).ok,true);
  const hidden=displaySample((pose,index)=>{pose.B.display=observedDisplay(index*.02,0);pose.B.display.body=null;});
  assert.equal(acceptPostedSample(hidden,displayExpected).ok,false);
});
