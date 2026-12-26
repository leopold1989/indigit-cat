/** Validity and statistics for GT405-S08 foreground samples. Synthetic inputs are regression only. */

export const SAMPLE_CANVAS = Object.freeze({width: 1920, height: 1080, devicePixelRatio: 1});
export const SAMPLE_WARMUP_MS = 5000;
export const SAMPLE_WINDOW_MS = 30000;
export const SAMPLE_SCENES = Object.freeze(['single-car-orbit', 'ab-dual-replay', 'studio-hood']);
export const SAMPLE_RUNS = 3;
export const INTERVAL_MATCH_EPS_MS = 1e-6;
export const MIN_USABLE_INTERVALS = 2;
export const DUAL_DISPLAY_TRANSFORM_EVIDENCE = 'display-transforms-v1';
const DRAW_MATRIX_EPS = 1e-9; // Numerical cancellation guard, not a physical or timing threshold.

export function percentileNearestRank(sorted, p) {
  if (!sorted.length) return null;
  const index = Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1));
  return sorted[index];
}

export function summarizeIntervals(intervals) {
  const values = intervals.filter(value => Number.isFinite(value) && value > 0).slice().sort((a, b) => a - b);
  if (!values.length) return {sampleCount: 0, medianMs: null, p95Ms: null, worstMs: null, slowFrames: []};
  const mid = Math.floor(values.length / 2);
  const medianMs = values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2;
  const slowFrames = [];
  for (let i = 0; i < intervals.length; i++) {
    const value = intervals[i];
    if (Number.isFinite(value) && value > 20) slowFrames.push({index: i, intervalMs: value});
  }
  return {
    sampleCount: values.length,
    medianMs,
    p95Ms: percentileNearestRank(values, 0.95),
    worstMs: values[values.length - 1],
    slowFrames,
  };
}

export function softwareRenderer(name) {
  return /swiftshader|llvmpipe|softpipe|software|microsoft basic render/i.test(String(name || ''));
}

export function intervalsFromTimestamps(timestamps) {
  const intervals = [];
  for (let i = 1; i < timestamps.length; i++) intervals.push(timestamps[i] - timestamps[i - 1]);
  return intervals;
}

function finiteNumber(value) {
  return typeof value === 'number' && Number.isFinite(value);
}

function finiteList(value, length) {
  return Array.isArray(value) && value.length === length && value.every(finiteNumber);
}

function durationMs(timestamps) {
  if (!Array.isArray(timestamps) || timestamps.length < 2) return 0;
  return timestamps[timestamps.length - 1] - timestamps[0];
}

function cameraSix(pose) {
  if (!pose || typeof pose !== 'object') return null;
  const camera = pose.camera && typeof pose.camera === 'object' ? pose.camera : pose;
  if (finiteList(camera, 6)) return camera;
  const six = [camera.x, camera.y, camera.z, camera.targetX, camera.targetY, camera.targetZ];
  if (six.every(finiteNumber)) return six;
  const position = camera.positionM ?? camera.position;
  const target = camera.targetM ?? camera.target;
  if (finiteList(position, 3) && finiteList(target, 3)) return [...position, ...target];
  return null;
}

function cameraMoved(trajectory) {
  if (!Array.isArray(trajectory) || trajectory.length < 2) return false;
  const first = cameraSix(trajectory[0]);
  if (!first) return false;
  return trajectory.every(item => cameraSix(item)) && trajectory.some(item => {
    const next = cameraSix(item);
    return next.some((value, index) => value !== first[index]);
  });
}

/** Preserve native wheel availability separately from the static display placeholder. */
export function wheelPicture(wheel) {
  if (!wheel || wheel.kind !== 'available') return {kind: 'unavailable', reason: wheel?.reason || 'native wheel sample missing', frontAngleRad: 0, rearAngleRad: 0, steerAngleRad: 0};
  return {kind: 'available', frontAngleRad: wheel.frontAngleRad, rearAngleRad: wheel.rearAngleRad, steerAngleRad: wheel.steerAngleRad};
}

/** Sampling-only read-back. Call after renderSampleFrame; the native input is not a displayed transform. */
export function sampleDisplayedCarPose(scene, id, wheel) {
  return {...scene.sampleCarPose(id), display: scene.inspection(id).sampleNativeDrawTransforms(), wheel: wheelPicture(wheel)};
}

function wheelAngles(side) {
  const wheel = side?.wheel && typeof side.wheel === 'object' ? side.wheel : side;
  if (!wheel || typeof wheel !== 'object') return null;
  const front = wheel.frontAngleRad ?? wheel.wheelAngleRad;
  const rear = wheel.rearAngleRad ?? front;
  const steer = wheel.steerAngleRad ?? 0;
  if (![front, rear, steer].every(finiteNumber)) return null;
  if (wheel.kind !== undefined && wheel.kind !== 'available' && wheel.kind !== 'unavailable') return null;
  if (wheel.kind === 'unavailable' && (typeof wheel.reason !== 'string' || !wheel.reason.trim())) return null;
  // Older recorded samples have no kind; retain their original format.
  return {angles: [front, rear, steer], available: wheel.kind !== 'unavailable'};
}

function carPicture(side) {
  if (!side || typeof side !== 'object') return null;
  if (!finiteList(side.positionM, 3) || !finiteList(side.quaternionWxyz, 4)) return null;
  if (Math.abs(Math.hypot(...side.quaternionWxyz) - 1) > 1e-6) return null;
  const wheels = wheelAngles(side);
  if (!wheels) return null;
  return {positionM: side.positionM, quaternionWxyz: side.quaternionWxyz, wheels};
}

/** Unit quaternions q and -q represent the same physical orientation. */
export function quaternionOrientationChanged(left, right) {
  return left.some((value, index) => value !== right[index])
    && left.some((value, index) => value !== -right[index]);
}

function pictureMoved(left, right) {
  return left.positionM.some((value, index) => value !== right.positionM[index])
    || quaternionOrientationChanged(left.quaternionWxyz, right.quaternionWxyz);
}

function carTrajectoryMoved(pictures, id) {
  const first = pictures[0][id];
  if (pictures.some(item => pictureMoved(item[id], first))) return true;
  const availableWheels = pictures.map(item => item[id].wheels).filter(wheels => wheels.available);
  const initialWheel = availableWheels[0];
  return availableWheels.some(wheels => wheels.angles.some((value, index) => {
    const turn = 2 * Math.PI;
    const delta = Math.abs((value - initialWheel.angles[index]) % turn);
    return Math.min(delta, turn - delta) > 1e-12;
  }));
}

function drawTransform(value, allowNull = false) {
  if (!value || typeof value !== 'object') return false;
  if (allowNull && value.matrix === null) return value.drawId === null || (typeof value.drawId === 'string' && value.drawId.length > 0);
  return typeof value.drawId === 'string' && value.drawId.length > 0 && finiteList(value.matrix, 16);
}

function displayPicture(side) {
  const display = side.display;
  if (!display || !drawTransform(display.body) || !Array.isArray(display.rotors) || display.rotors.length !== 4) return null;
  const instances = display.rotors.map(rotor => rotor?.instance);
  if (instances.join(',') !== 'FL,FR,RL,RR' || !display.rotors.every(rotor => drawTransform(rotor, true))) return null;
  return display;
}

function matrixChanged(left, right) {
  return left.drawId === right.drawId && left.matrix.some((value, index) => Math.abs(value - right.matrix[index]) > DRAW_MATRIX_EPS);
}

function displayTrajectoryMoved(pictures, id) {
  const first = pictures[0][id].display;
  if (!pictures.every(item => item[id].display.body.drawId === first.body.drawId)) return false;
  if (pictures.some(item => matrixChanged(item[id].display.body, first.body))) return true;
  for (let i = 0; i < first.rotors.length; i++) {
    // Missing source motion, hidden/absent geometry and identity replacements cannot manufacture motion.
    const available = pictures.filter(item => item[id].wheels.available).map(item => item[id].display.rotors[i]).filter(rotor => rotor.matrix !== null);
    const firstAvailable = available[0];
    if (available.some(rotor => matrixChanged(rotor, firstAvailable))) return true;
  }
  return false;
}

function dualCarMoved(trajectory, requireDisplay = false) {
  if (!Array.isArray(trajectory) || trajectory.length < 2) return false;
  const pictures = [];
  for (const item of trajectory) {
    if (!item || typeof item !== 'object') return false;
    const A = carPicture(item.A);
    const B = carPicture(item.B);
    if (!A || !B) return false;
    const separated = Math.hypot(
      A.positionM[0] - B.positionM[0],
      A.positionM[1] - B.positionM[1],
      A.positionM[2] - B.positionM[2],
    ) > 0.5;
    if (!separated) return false;
    if (requireDisplay) {
      A.display = displayPicture(item.A);
      B.display = displayPicture(item.B);
      if (!A.display || !B.display) return false;
    }
    pictures.push({A, B});
  }
  const moved = requireDisplay ? displayTrajectoryMoved : carTrajectoryMoved;
  return moved(pictures, 'A') && moved(pictures, 'B');
}

function displayedHood(item) {
  if (!item || typeof item !== 'object') return null;
  const hood = finiteNumber(item.hoodDeg) ? item.hoodDeg : item.hood;
  return finiteNumber(hood) ? hood : null;
}

function hoodMoved(trajectory) {
  if (!Array.isArray(trajectory) || trajectory.length < 3) return false;
  const angles = trajectory.map(displayedHood);
  if (angles.some(value => value === null)) return false;
  let peak = 0;
  let opened = false;
  let returned = false;
  for (let i = 0; i < angles.length; i++) {
    const hood = angles[i];
    const item = trajectory[i];
    if (hood > 1) {
      opened = true;
      if (!(item.visibleSupports > 0)) return false;
      if (peak && hood + 1e-9 < peak && i > 0 && angles[i - 1] > 1) {
        // descending after an open peak is recorded below
      }
      peak = Math.max(peak, hood);
    }
    if (opened && hood <= 0.1) returned = true;
  }
  if (!opened || !returned || !(peak > 1)) return false;
  const peakIndex = angles.findIndex(value => value === peak);
  if (peakIndex <= 0 || peakIndex >= angles.length - 1) return false;
  const rose = angles.slice(0, peakIndex + 1).some((value, index, list) => index > 0 && value > list[index - 1]);
  const fell = angles.slice(peakIndex).some((value, index, list) => index > 0 && value < list[index - 1]);
  return rose && fell;
}

function frameRecordsOk(frames, timestamps) {
  if (!Array.isArray(frames) || frames.length !== timestamps.length) return 'per-frame draw and drawingBuffer records are missing';
  for (let i = 0; i < frames.length; i++) {
    const frame = frames[i];
    if (!frame || typeof frame !== 'object') return 'per-frame record is missing';
    if (!(frame.calls > 0) || !(frame.triangles > 0)) return 'a frame recorded zero draws after the current render';
    if (!(frame.geometries > 0) || !(frame.textures > 0) || !(frame.programs > 0))
      return 'a frame is missing ordinary geometry, texture or program counts';
    if (frame.drawingBufferWidth !== SAMPLE_CANVAS.width || frame.drawingBufferHeight !== SAMPLE_CANVAS.height)
      return 'a frame drawingBuffer is not 1920x1080';
    if (frame.rendered !== true) return 'a frame was recorded before the current render completed';
    if (!cameraSix(frame) && !cameraSix({camera: frame.camera})) return 'a frame is missing the live camera';
  }
  return '';
}

function usableIntervals(timestamps, intervals, label) {
  if (!Array.isArray(timestamps) || timestamps.length < MIN_USABLE_INTERVALS + 1)
    return label + ' needs multiple statistically usable intervals';
  if (!Array.isArray(intervals) || intervals.length !== timestamps.length - 1)
    return label + ' frame intervals do not match timestamps';
  if (intervals.length < MIN_USABLE_INTERVALS) return label + ' needs multiple statistically usable intervals';
  return '';
}

export function expectedRequestId(baseRequestId, scene, runIndex) {
  return String(baseRequestId) + '/' + scene + '/' + runIndex;
}

export function expectedSceneRuns(dualAvailable) {
  const scenes = dualAvailable ? SAMPLE_SCENES : SAMPLE_SCENES.filter(scene => scene !== 'ab-dual-replay');
  const keys = [];
  for (const scene of scenes) for (let run = 1; run <= SAMPLE_RUNS; run++) keys.push(scene + '/' + run);
  return keys;
}

export function rejectReason(sample) {
  if (!sample || typeof sample !== 'object') return 'sample is missing';
  if (sample.abortReason) return 'sample aborted: ' + sample.abortReason;
  if (sample.visibilityState !== 'visible') return 'document.visibilityState is not visible';
  if (sample.focused !== true) return 'the Vessel page does not have focus';
  if (sample.drawingBufferWidth !== SAMPLE_CANVAS.width || sample.drawingBufferHeight !== SAMPLE_CANVAS.height)
    return 'drawingBuffer is not 1920x1080';
  if (sample.devicePixelRatio !== SAMPLE_CANVAS.devicePixelRatio) return 'devicePixelRatio is not 1';
  if (softwareRenderer(sample.gpu)) return 'software WebGL renderer: ' + sample.gpu;
  if (!sample.gpu || sample.gpu === 'unavailable') return 'GPU name is missing';
  if (!sample.scene || !SAMPLE_SCENES.includes(sample.scene)) return 'scene is missing or unknown';
  if (![1, 2, 3].includes(sample.runIndex)) return 'runIndex is not 1, 2 or 3';
  if (!Array.isArray(sample.warmupTimestamps) || sample.warmupTimestamps.length < 2) return 'warmup timestamps are missing';
  if (!Array.isArray(sample.timestamps) || sample.timestamps.length < 2) return 'raw timestamps are missing';
  for (const stamp of [...sample.warmupTimestamps, ...sample.timestamps]) {
    if (!finiteNumber(stamp)) return 'timestamp is not finite';
  }
  for (let i = 1; i < sample.warmupTimestamps.length; i++) {
    if (!(sample.warmupTimestamps[i] > sample.warmupTimestamps[i - 1])) return 'warmup timestamps are not strictly increasing';
  }
  for (let i = 1; i < sample.timestamps.length; i++) {
    if (!(sample.timestamps[i] > sample.timestamps[i - 1])) return 'timestamps are not strictly increasing';
  }
  if (!(sample.timestamps[0] >= sample.warmupTimestamps[sample.warmupTimestamps.length - 1]))
    return 'sample window does not start after warmup';
  if (durationMs(sample.warmupTimestamps) + 1e-6 < SAMPLE_WARMUP_MS) return 'warmup after the first real frame is shorter than 5 s';
  if (durationMs(sample.timestamps) + 1e-6 < SAMPLE_WINDOW_MS) return 'continuous sample is shorter than 30 s';
  const warmupUsable = usableIntervals(sample.warmupTimestamps, intervalsFromTimestamps(sample.warmupTimestamps), 'warmup');
  if (warmupUsable) return warmupUsable;
  const sampleUsable = usableIntervals(sample.timestamps, sample.intervals, 'sample');
  if (sampleUsable) return sampleUsable;
  const recomputed = intervalsFromTimestamps(sample.timestamps);
  for (let i = 0; i < recomputed.length; i++) {
    const posted = sample.intervals[i];
    if (!finiteNumber(posted) || posted <= 0) return 'frame interval is missing or non-finite';
    if (Math.abs(posted - recomputed[i]) > INTERVAL_MATCH_EPS_MS) return 'frame intervals do not match successive timestamp deltas';
  }
  const warmupFrames = frameRecordsOk(sample.warmupFrames, sample.warmupTimestamps);
  if (warmupFrames) return warmupFrames;
  const sampleFrames = frameRecordsOk(sample.frames, sample.timestamps);
  if (sampleFrames) return sampleFrames;
  if (!(sample.warmupFrames[0].calls > 0) || !(sample.warmupFrames[0].triangles > 0))
    return 'the first frame is not a real rendered frame';
  if (!Array.isArray(sample.trajectory) || sample.trajectory.length !== sample.timestamps.length)
    return 'motion trajectory does not match sample frames';
  if (sample.scene === 'ab-dual-replay') {
    if (sample.replayLoaded !== true) return 'A/B replay poses are missing';
    if (!sample.replaySha256) return 'replay digest is missing';
    if (sample.motionEvidence !== undefined && sample.motionEvidence !== DUAL_DISPLAY_TRANSFORM_EVIDENCE) return 'dual-car motion evidence version is not supported';
    if (!dualCarMoved(sample.trajectory, sample.motionEvidence === DUAL_DISPLAY_TRANSFORM_EVIDENCE)) return 'dual-car transforms did not record both cars moving on separate lanes';
  } else if (sample.scene === 'studio-hood') {
    if (!hoodMoved(sample.trajectory)) return 'hood trajectory did not open and close with visible matching supports';
  } else if (!cameraMoved(sample.trajectory)) {
    return 'scene motion did not change the live camera';
  }
  if (!(sample.drawCalls > 0) || !(sample.triangles > 0)) return 'the production renderer submitted no draws';
  if (!sample.browser || typeof sample.browser !== 'string') return 'browser version is missing';
  if (!sample.refresh || typeof sample.refresh !== 'object' || !sample.refresh.source)
    return 'refresh conditions and source are missing';
  return '';
}

export function acceptPostedSample(posted, expected) {
  if (!posted || typeof posted !== 'object') return {ok: false, reason: 'posted sample is missing'};
  if (!expected || typeof expected !== 'object') return {ok: false, reason: 'expected identity is missing'};
  if (posted.session !== expected.session) return {ok: false, reason: 'session identity does not match this run'};
  if (posted.gitSha !== expected.gitSha) return {ok: false, reason: 'git SHA does not match this checkout'};
  if (posted.kind === 'complete') {
    if (posted.requestId !== expected.completeRequestId) return {ok: false, reason: 'complete request identity does not match this session'};
    return {ok: true, reason: ''};
  }
  if (posted.kind === 'not-run') {
    if (posted.scene !== 'ab-dual-replay') return {ok: false, reason: 'only dual-car may be posted as NOT_RUN'};
    if (expected.dualAvailable) return {ok: false, reason: 'dual-car replay is attached; NOT_RUN is not accepted'};
    if (!posted.reason) return {ok: false, reason: 'NOT_RUN reason is missing'};
    return {ok: true, reason: ''};
  }
  if (posted.kind !== 'run') return {ok: false, reason: 'posted kind is not a run'};
  const constructed = expectedRequestId(expected.baseRequestId, posted.scene, posted.runIndex);
  if (posted.requestId !== constructed) return {ok: false, reason: 'request identity does not match this run'};
  if (expected.seenKeys?.has(posted.scene + '/' + posted.runIndex))
    return {ok: false, reason: 'reused scene and run combination'};
  if (expected.assets) {
    if (posted.designAssetHash !== expected.assets.designAssetHash) return {ok: false, reason: 'design-A asset hash does not match this session'};
    if (posted.scene === 'ab-dual-replay') {
      if (posted.sculptedAHash !== expected.assets.sculptedAHash || posted.sculptedBHash !== expected.assets.sculptedBHash)
        return {ok: false, reason: 'sculpted A/B asset hash does not match this session'};
      if (posted.canonicalPackageHash !== expected.assets.canonicalPackageHash)
        return {ok: false, reason: 'canonical package hash does not match this session'};
    }
  }
  if (posted.scene === 'ab-dual-replay') {
    if (!expected.dualAvailable) return {ok: false, reason: 'dual-car replay is not attached'};
    if (expected.dualMotionEvidence && posted.motionEvidence !== expected.dualMotionEvidence) return {ok: false, reason: 'dual-car display transform evidence is required for this session'};
    if (posted.replaySha256 !== expected.replaySha256) return {ok: false, reason: 'replay digest does not match this session'};
  }
  const reason = rejectReason(posted);
  if (reason) return {ok: false, reason};
  return {ok: true, reason: ''};
}

export function completeSceneRuns(runs, dualAvailable) {
  const expected = new Set(expectedSceneRuns(dualAvailable));
  const seen = new Set();
  for (const run of runs) {
    const key = run.scene + '/' + run.runIndex;
    if (!expected.has(key) || seen.has(key)) return {ok: false, reason: 'scene and run combinations are not the unique expected set'};
    seen.add(key);
  }
  if (seen.size !== expected.size) return {ok: false, reason: 'scene and run combinations are incomplete'};
  return {ok: true, reason: ''};
}

export function collectedRunsReady(runs, dualAvailable) {
  if (!Array.isArray(runs) || !runs.length) return {ok: false, reason: '还没有本次采样结果'};
  for (const run of runs) {
    const reason = rejectReason(run);
    if (reason) return {ok: false, reason: String(run?.scene) + '/' + String(run?.runIndex) + ': ' + reason};
  }
  return completeSceneRuns(runs, dualAvailable);
}
