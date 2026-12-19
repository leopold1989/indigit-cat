/** Shared Studio hood sample driver. The page and isolated regression use this same function. */

export const HOOD_MAX_DEG = 65;
export const HOOD_SPEED_DEG_S = 32.5;
export const HOOD_TRAVEL_MS = 2000;
export const HOOD_DWELL_MS = 200;
export const HOOD_CYCLE_MS = HOOD_DWELL_MS + HOOD_TRAVEL_MS + HOOD_DWELL_MS + HOOD_TRAVEL_MS;
export const HOOD_CLOSED_DWELL_START_MS = 0;
export const HOOD_OPEN_DWELL_START_MS = HOOD_DWELL_MS + HOOD_TRAVEL_MS;

function nonNegativeMs(elapsedMs) {
  return Number.isFinite(elapsedMs) ? Math.max(0, elapsedMs) : 0;
}

export function hoodSampleDeg(elapsedMs) {
  const phase = nonNegativeMs(elapsedMs) % HOOD_CYCLE_MS;
  if (phase <= HOOD_DWELL_MS) return 0;
  if (phase <= HOOD_DWELL_MS + HOOD_TRAVEL_MS) {
    return ((phase - HOOD_DWELL_MS) / 1000) * HOOD_SPEED_DEG_S;
  }
  if (phase <= HOOD_OPEN_DWELL_START_MS + HOOD_DWELL_MS) return HOOD_MAX_DEG;
  const closingMs = phase - (HOOD_OPEN_DWELL_START_MS + HOOD_DWELL_MS);
  return Math.max(0, HOOD_MAX_DEG - (closingMs / 1000) * HOOD_SPEED_DEG_S);
}

function intervalOverlapsDwell(previousMs, nowMs, dwellStartInCycle) {
  const firstCycle = Math.max(0, Math.floor(previousMs / HOOD_CYCLE_MS) - 1);
  const lastCycle = Math.floor(nowMs / HOOD_CYCLE_MS) + 1;
  for (let cycle = firstCycle; cycle <= lastCycle; cycle++) {
    const start = cycle * HOOD_CYCLE_MS + dwellStartInCycle;
    const end = start + HOOD_DWELL_MS;
    if (previousMs < end && nowMs > start) return true;
  }
  return false;
}

/** Commanded hood angle for this rAF. If a slow frame skipped a dwell, submit that endpoint once. */
export function hoodSamplePose(elapsedMs, previousElapsedMs = null) {
  const now = nonNegativeMs(elapsedMs);
  const current = hoodSampleDeg(now);
  if (previousElapsedMs == null || !(now > previousElapsedMs)) return current;
  const previous = nonNegativeMs(previousElapsedMs);
  if (intervalOverlapsDwell(previous, now, HOOD_CLOSED_DWELL_START_MS) && current > 0.1) return 0;
  if (intervalOverlapsDwell(previous, now, HOOD_OPEN_DWELL_START_MS) && current < HOOD_MAX_DEG) return HOOD_MAX_DEG;
  return current;
}
