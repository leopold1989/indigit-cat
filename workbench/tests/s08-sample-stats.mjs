/** Validity and statistics for GT405-S08 foreground samples. Synthetic inputs are regression only. */

export const SAMPLE_CANVAS = Object.freeze({width: 1920, height: 1080, devicePixelRatio: 1});
export const SAMPLE_WARMUP_MS = 5000;
export const SAMPLE_WINDOW_MS = 30000;
export const SAMPLE_SCENES = Object.freeze(['single-car-orbit', 'ab-dual-replay', 'studio-hood']);
export const SAMPLE_RUNS = 3;

export function percentileNearestRank(sorted, p) {
  if (!sorted.length) return null;
  const index = Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1));
  return sorted[index];
}

export function summarizeIntervals(intervals) {
  const values = intervals.filter(value => Number.isFinite(value) && value > 0).slice().sort((a, b) => a - b);
  if (!values.length) return {sampleCount: 0, medianMs: null, p95Ms: null, worstMs: null};
  const mid = Math.floor(values.length / 2);
  const medianMs = values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2;
  return {
    sampleCount: values.length,
    medianMs,
    p95Ms: percentileNearestRank(values, 0.95),
    worstMs: values[values.length - 1],
  };
}

export function softwareRenderer(name) {
  return /swiftshader|llvmpipe|softpipe|software|microsoft basic render/i.test(String(name || ''));
}

export function rejectReason(sample) {
  if (!sample || typeof sample !== 'object') return 'sample is missing';
  if (sample.visibilityState !== 'visible') return 'document.visibilityState is not visible';
  if (sample.focused !== true) return 'the Vessel page does not have focus';
  if (sample.drawingBufferWidth !== SAMPLE_CANVAS.width || sample.drawingBufferHeight !== SAMPLE_CANVAS.height)
    return 'drawingBuffer is not 1920x1080';
  if (sample.devicePixelRatio !== SAMPLE_CANVAS.devicePixelRatio) return 'devicePixelRatio is not 1';
  if (softwareRenderer(sample.gpu)) return 'software WebGL renderer: ' + sample.gpu;
  if (!sample.gpu || sample.gpu === 'unavailable') return 'GPU name is missing';
  if (!Array.isArray(sample.timestamps) || sample.timestamps.length < 2) return 'raw timestamps are missing';
  if (!Array.isArray(sample.intervals) || sample.intervals.length !== sample.timestamps.length - 1) return 'frame intervals do not match timestamps';
  for (let i = 0; i < sample.timestamps.length; i++) {
    const stamp = sample.timestamps[i];
    if (!Number.isFinite(stamp)) return 'timestamp is not finite';
    if (i > 0 && !(stamp > sample.timestamps[i - 1])) return 'timestamps are not strictly increasing';
  }
  for (const interval of sample.intervals) {
    if (!Number.isFinite(interval) || interval <= 0) return 'frame interval is missing or non-finite';
  }
  if (sample.scene === 'ab-dual-replay' && sample.replayLoaded !== true) return 'A/B replay poses are missing';
  if (sample.motionChanged !== true) return 'scene motion did not change';
  if (!(sample.drawCalls > 0) || !(sample.triangles > 0)) return 'the production renderer submitted no draws';
  if (sample.scene && !SAMPLE_SCENES.includes(sample.scene)) return 'unknown scene ' + sample.scene;
  return '';
}

export function acceptPostedSample(posted, expected) {
  if (!posted || typeof posted !== 'object') return {ok: false, reason: 'posted sample is missing'};
  if (posted.session !== expected.session) return {ok: false, reason: 'session identity does not match this run'};
  if (posted.gitSha !== expected.gitSha) return {ok: false, reason: 'git SHA does not match this checkout'};
  if (posted.requestId !== expected.requestId) return {ok: false, reason: 'request identity does not match this run'};
  if (expected.seenRequestIds?.has(posted.requestId) && posted.kind !== 'complete')
    return {ok: false, reason: 'reused request identity'};
  const reason = posted.kind === 'run' ? rejectReason(posted) : '';
  if (reason) return {ok: false, reason};
  return {ok: true, reason: ''};
}
