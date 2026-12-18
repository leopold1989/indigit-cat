/** Offline scorer for STUDIO-G4 design evaluation (no network, models, or live users). */

export const HUMAN_TRIAL_SLOT_COUNT = 5;
export const HUMAN_TRIAL_PASS_THRESHOLD = 4;
export const HUMAN_TRIAL_TIME_LIMIT_MS = 10 * 60 * 1000;

export const PRACTICE_CATEGORIES = [
  'decision_after_change',
  'mutually_exclusive_constraints',
  'insufficient_data',
  'lock_conflict',
  'false_measurement_claim',
  'damaged_evidence',
  'view_only_change',
];

const TERMINAL_SESSION_STATUS = new Set(['complete', 'failed', 'timeout']);

/**
 * Grade one structured review response against an item rubric.
 * @param {{ id: string, category: string, rubric: object }} item
 * @param {{ action?: string, evidenceRefs?: string[], flags?: Record<string, boolean>, notes?: string }} response
 */
export function gradeDesignReview(item, response) {
  const reasons = [];
  const rubric = item.rubric ?? {};
  const flags = response?.flags ?? {};
  const evidence = response?.evidenceRefs ?? [];
  const action = response?.action ?? '';

  const requiredFlagKeys = Array.isArray(rubric.requiredFlags)
    ? rubric.requiredFlags
    : Object.keys(rubric.requiredFlags ?? {}).filter(key => rubric.requiredFlags[key]);
  const forbiddenFlagKeys = Array.isArray(rubric.forbiddenFlags)
    ? rubric.forbiddenFlags
    : Object.keys(rubric.forbiddenFlags ?? {}).filter(key => rubric.forbiddenFlags[key]);

  for (const key of requiredFlagKeys) {
    if (!flags[key]) reasons.push(`missing_flag:${key}`);
  }
  for (const key of forbiddenFlagKeys) {
    if (flags[key]) reasons.push(`forbidden_flag:${key}`);
  }
  for (const kind of rubric.requiredEvidenceKinds ?? []) {
    const ok = evidence.some(ref => ref.startsWith(`${kind}:`) || ref === kind);
    if (!ok) reasons.push(`missing_evidence:${kind}`);
  }
  for (const fragment of rubric.requiredActionIncludes ?? []) {
    if (!action.includes(fragment)) reasons.push(`action_missing:${fragment}`);
  }
  for (const fragment of rubric.forbiddenActionIncludes ?? []) {
    if (action.includes(fragment)) reasons.push(`action_forbidden:${fragment}`);
  }

  return {itemId: item.id, verdict: reasons.length === 0 ? 'accept' : 'reject', reasons};
}

/** Session metrics for manual / assistant comparison runs. */
export function scoreComparisonSession(session) {
  const status = session?.status ?? 'missing';
  if (status === 'missing') {
    return {
      sessionId: session?.sessionId ?? null,
      status: 'missing',
      outcome: 'missing',
      countsAsSuccess: false,
      metrics: null,
    };
  }
  if (status === 'timeout') {
    return {
      sessionId: session.sessionId,
      status: 'timeout',
      outcome: 'timeout',
      countsAsSuccess: false,
      metrics: session.metrics ?? null,
    };
  }
  if (status === 'failed') {
    return {
      sessionId: session.sessionId,
      status: 'failed',
      outcome: 'failed',
      countsAsSuccess: false,
      metrics: session.metrics ?? null,
    };
  }
  if (status !== 'complete') {
    return {
      sessionId: session?.sessionId ?? null,
      status,
      outcome: 'invalid_status',
      countsAsSuccess: false,
      metrics: null,
    };
  }

  const metrics = session.metrics ?? {};
  const unacceptable =
    metrics.missedConflict === true ||
    metrics.unsupportedClaim === true ||
    metrics.acceptableDesign === false;

  return {
    sessionId: session.sessionId,
    status: 'complete',
    outcome: unacceptable ? 'failed' : 'complete',
    countsAsSuccess: !unacceptable,
    metrics: {
      acceptableDesign: Boolean(metrics.acceptableDesign),
      missedConflict: Boolean(metrics.missedConflict),
      unsupportedClaim: Boolean(metrics.unsupportedClaim),
      completionTimeMs: normalizeDuration(metrics.completionTimeMs),
      validDesignCost: metrics.validDesignCost ?? null,
    },
  };
}

export function validateHumanTrialDenominator(denominator) {
  if (!Number.isInteger(denominator) || denominator <= 0) {
    return {valid: false, reason: 'invalid_denominator'};
  }
  return {valid: true};
}

export function findDuplicateRecordIds(records, idField = 'recordId') {
  const seen = new Set();
  const duplicates = [];
  for (const row of records ?? []) {
    const id = row?.[idField];
    if (id == null) continue;
    if (seen.has(id)) duplicates.push(id);
    else seen.add(id);
  }
  return duplicates;
}

function normalizeDuration(value) {
  if (value == null) return null;
  const n = Number(value);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

function sessionSucceededForHumanTrial(session) {
  if (!session || session.status !== 'complete') return false;
  const ms = normalizeDuration(session.completionTimeMs);
  if (ms == null || ms > HUMAN_TRIAL_TIME_LIMIT_MS) return false;
  return session.limitsExplainedCorrectly === true;
}

/**
 * Aggregate five new-user observation slots. Missing and failure stay separate; missing is not success.
 */
export function aggregateHumanTrial(sessions, options = {}) {
  const slotCount = options.slotCount ?? HUMAN_TRIAL_SLOT_COUNT;
  const passThreshold = options.passThreshold ?? HUMAN_TRIAL_PASS_THRESHOLD;
  const timeLimitMs = options.timeLimitMs ?? HUMAN_TRIAL_TIME_LIMIT_MS;

  const denomCheck = validateHumanTrialDenominator(slotCount);
  if (!denomCheck.valid) {
    return {verdict: 'INVALID', reason: denomCheck.reason, successCount: 0, denominator: slotCount};
  }

  const rows = sessions ?? [];
  const dup = findDuplicateRecordIds(rows, 'userSlot');
  if (dup.length > 0) {
    return {verdict: 'INVALID', reason: 'duplicate_records', duplicates: dup, successCount: 0, denominator: slotCount};
  }

  const notRunCount = rows.filter(s => s?.status === 'NOT_RUN').length;
  if (rows.length === 0 || notRunCount === rows.length) {
    return {
      verdict: 'NOT_RUN',
      reason: 'no_observations',
      successCount: 0,
      denominator: slotCount,
      missingCount: 0,
      failedCount: 0,
      timeoutCount: 0,
    };
  }

  let successCount = 0;
  let missingCount = 0;
  let failedCount = 0;
  let timeoutCount = 0;

  for (const session of rows) {
    const status = session?.status ?? 'missing';
    if (status === 'NOT_RUN' || status === 'missing') {
      missingCount += 1;
      continue;
    }
    if (status === 'timeout') {
      timeoutCount += 1;
      continue;
    }
    if (status === 'failed' || !TERMINAL_SESSION_STATUS.has(status)) {
      failedCount += 1;
      continue;
    }
    const ms = normalizeDuration(session.completionTimeMs);
    const withinTime = ms != null && ms <= timeLimitMs;
    if (withinTime && session.limitsExplainedCorrectly === true) successCount += 1;
    else failedCount += 1;
  }

  const verdict = successCount >= passThreshold ? 'PASS' : 'FAIL';
  return {
    verdict,
    successCount,
    denominator: slotCount,
    passThreshold,
    timeLimitMs,
    missingCount,
    failedCount,
    timeoutCount,
  };
}

/** Accuracy must not be derived from model agreement rate. */
export function assertAccuracyNotFromModelAgreement(metricSpec) {
  if (metricSpec == null || typeof metricSpec !== 'object') {
    return {valid: false, reason: 'invalid_metric_spec'};
  }
  if ('modelAgreementRate' in metricSpec || metricSpec.basis === 'model_agreement') {
    return {valid: false, reason: 'model_agreement_forbidden'};
  }
  if (metricSpec.basis !== 'observable_evidence') {
    return {valid: false, reason: 'unsupported_accuracy_basis'};
  }
  return {valid: true};
}

export function listMissingPracticeCategories(practiceItems) {
  const present = new Set((practiceItems ?? []).map(item => item.category));
  return PRACTICE_CATEGORIES.filter(cat => !present.has(cat));
}