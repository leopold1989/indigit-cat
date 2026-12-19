/** Validity and statistics for GT405-S08 foreground samples. Synthetic inputs are regression only. */

export const SAMPLE_CANVAS = Object.freeze({width: 1920, height: 1080, devicePixelRatio: 1});
export const SAMPLE_WARMUP_MS = 5000;
export const SAMPLE_WINDOW_MS = 30000;
export const SAMPLE_SCENES = Object.freeze(['single-car-orbit', 'ab-dual-replay', 'studio-hood']);
export const SAMPLE_RUNS = 3;
export const INTERVAL_MATCH_EPS_MS = 1e-6;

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

function durationMs(timestamps) {
  if (!Array.isArray(timestamps) || timestamps.length < 2) return 0;
  return timestamps[timestamps.length - 1] - timestamps[0];
}

function poseMoved(left, right) {
  return JSON.stringify(left) !== JSON.stringify(right);
}

function trajectoryMoved(trajectory) {
  if (!Array.isArray(trajectory) || trajectory.length < 2) return false;
  return trajectory.some(item => poseMoved(item, trajectory[0]));
}

function dualCarMoved(trajectory) {
  if (!Array.isArray(trajectory) || trajectory.length < 2) return false;
  const first = trajectory[0];
  if (!first || typeof first !== 'object') return false;
  if (!first.A || !first.B || !Array.isArray(first.A.positionM) || !Array.isArray(first.B.positionM)) return false;
  const separated = Math.hypot(
    (first.A.positionM[0] ?? 0) - (first.B.positionM[0] ?? 0),
    (first.A.positionM[1] ?? 0) - (first.B.positionM[1] ?? 0),
    (first.A.positionM[2] ?? 0) - (first.B.positionM[2] ?? 0),
  ) > 0.5;
  if (!separated) return false;
  return trajectory.some(item => item && item.A && item.B && (poseMoved(item.A, first.A) || poseMoved(item.B, first.B)));
}

function hoodMoved(trajectory) {
  if (!Array.isArray(trajectory) || trajectory.length < 2) return false;
  const angles = trajectory.map(item => item && typeof item === 'object' ? item.hood : null).filter(finiteNumber);
  if (angles.length < 2) return false;
  const opened = angles.some(value => value > 1);
  const closed = angles.some(value => value <= 0.1);
  const supportsWhenOpen = trajectory.some(item => item && item.hood > 1 && item.visibleSupports > 0);
  return opened && closed && supportsWhenOpen && trajectoryMoved(trajectory);
}

function frameRecordsOk(frames, timestamps) {
  if (!Array.isArray(frames) || frames.length !== timestamps.length) return 'per-frame draw and drawingBuffer records are missing';
  for (let i = 0; i < frames.length; i++) {
    const frame = frames[i];
    if (!frame || typeof frame !== 'object') return 'per-frame record is missing';
    if (!(frame.calls > 0) || !(frame.triangles > 0)) return 'a frame recorded zero draws after the current render';
    if (frame.drawingBufferWidth !== SAMPLE_CANVAS.width || frame.drawingBufferHeight !== SAMPLE_CANVAS.height)
      return 'a frame drawingBuffer is not 1920x1080';
    if (frame.rendered !== true) return 'a frame was recorded before the current render completed';
  }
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
  if (!Array.isArray(sample.intervals) || sample.intervals.length !== sample.timestamps.length - 1)
    return 'frame intervals do not match timestamps';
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
    if (!dualCarMoved(sample.trajectory)) return 'dual-car transforms did not record both cars moving on separate lanes';
  } else if (sample.scene === 'studio-hood') {
    if (!hoodMoved(sample.trajectory)) return 'hood trajectory did not open and close with visible matching supports';
  } else if (!trajectoryMoved(sample.trajectory)) {
    return 'scene motion did not change';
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
