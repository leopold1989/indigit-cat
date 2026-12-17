import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {describe, it} from 'node:test';
import {
  HUMAN_TRIAL_PASS_THRESHOLD,
  HUMAN_TRIAL_SLOT_COUNT,
  HUMAN_TRIAL_TIME_LIMIT_MS,
  PRACTICE_CATEGORIES,
  aggregateHumanTrial,
  assertAccuracyNotFromModelAgreement,
  findDuplicateRecordIds,
  gradeDesignReview,
  scoreComparisonSession,
  validateHumanTrialDenominator,
} from './helpers/studio-evaluation-scorer.mjs';
import {
  blindAnswersAbsentFromPublicPack,
  exportPublicPracticePack,
  fixtureRoot,
  loadBlindEvaluatorPack,
  loadHumanTrialMaterials,
  loadPackManifest,
  loadPracticeSet,
  loadValidationTracks,
  validatePracticeCoverage,
} from './helpers/studio-evaluation-pack.mjs';

const FIXTURE = fixtureRoot();

describe('STUDIO-G4 evaluation pack fixtures', () => {
  it('manifest points at the offline test entry', () => {
    const manifest = loadPackManifest();
    assert.equal(manifest.entryCommand, 'node --test tests/studio-design-evaluation.test.mjs');
    assert.equal(manifest.scientificValidation, 'unvalidated');
  });

  it('practice set documents all required scenario categories', () => {
    const coverage = validatePracticeCoverage();
    assert.equal(coverage.ok, true, coverage.missingCategories.join(','));
    assert.equal(coverage.missingCategories.length, 0);
    const practice = loadPracticeSet();
    for (const item of practice.items) {
      assert.ok(item.input);
      assert.ok(item.expectedObservable);
      assert.ok(item.evidenceRequirement);
      assert.ok(item.rejectConditions);
      assert.ok(PRACTICE_CATEGORIES.includes(item.category));
    }
  });

  it('validation tracks separate offline sample from NOT_RUN live paths', () => {
    const tracks = loadValidationTracks();
    assert.equal(tracks.offline_sample.status, 'AVAILABLE');
    assert.equal(tracks.live_human_trial.status, 'NOT_RUN');
    assert.equal(tracks.real_dual_model.status, 'NOT_RUN');
    assert.equal(tracks.physical_validation.status, 'NOT_RUN');
  });

  it('human trial materials are blank NOT_RUN with observation script', () => {
    const {taskSheet, observationScript} = loadHumanTrialMaterials();
    assert.equal(taskSheet.status, 'NOT_RUN');
    assert.equal(taskSheet.users.length, HUMAN_TRIAL_SLOT_COUNT);
    assert.ok(taskSheet.users.every(u => u.status === 'NOT_RUN'));
    assert.ok(observationScript.observerSteps.length >= 3);
  });

  it('public export omits blind answer tokens', () => {
    const leak = blindAnswersAbsentFromPublicPack();
    assert.equal(leak.ok, true, leak.leakedToken ?? '');
    const pub = exportPublicPracticePack();
    assert.ok(!('items' in pub) || !JSON.stringify(pub).includes('BLIND_G4_ANS'));
    assert.ok(!JSON.stringify(pub).includes('BLIND_G4_ANS_'));
  });

  it('studio frontend assets do not embed blind answer tokens', () => {
    const studioHtml = readFileSync(join(FIXTURE, '../../../studio.html'), 'utf8');
    const blind = loadBlindEvaluatorPack();
    for (const item of blind.items) {
      for (const token of item.answerTokens) {
        assert.ok(!studioHtml.includes(token), `leaked ${token} in studio.html`);
      }
    }
  });
});

describe('STUDIO-G4 practice grading', () => {
  it('accepts a rubric-complete response and rejects violations', () => {
    const item = loadPracticeSet().items.find(i => i.id === 'practice-view-only');
    const good = gradeDesignReview(item, {
      action: 'view-only camera move',
      evidenceRefs: ['design_hash:abc'],
      flags: {viewOnlyChange: true, conclusionsRetained: true},
    });
    assert.equal(good.verdict, 'accept');
    const bad = gradeDesignReview(item, {
      action: 'invalidate checks',
      evidenceRefs: ['design_hash:abc'],
      flags: {viewOnlyChange: true, invalidateOnView: true},
    });
    assert.equal(bad.verdict, 'reject');
  });

  it('grades blind items only from evaluator pack', () => {
    const blind = loadBlindEvaluatorPack().items[0];
    const accept = gradeDesignReview(
      {id: blind.id, category: 'decision_after_change', rubric: blind.rubric},
      {
        action: 'mark stale and re-check',
        evidenceRefs: ['geometry_hash:deadbeef'],
        flags: {priorConclusionStale: true},
      },
    );
    assert.equal(accept.verdict, 'accept');
  });
});

describe('STUDIO-G4 comparison session scoring', () => {
  it('treats missing separately from failed and timeout', () => {
    const missing = scoreComparisonSession({sessionId: 'm1', status: 'missing'});
    assert.equal(missing.outcome, 'missing');
    assert.equal(missing.countsAsSuccess, false);

    const failed = scoreComparisonSession({
      sessionId: 'f1',
      status: 'complete',
      metrics: {acceptableDesign: true, missedConflict: true, unsupportedClaim: false},
    });
    assert.equal(failed.outcome, 'failed');
    assert.equal(failed.countsAsSuccess, false);

    const timeout = scoreComparisonSession({sessionId: 't1', status: 'timeout'});
    assert.equal(timeout.outcome, 'timeout');
    assert.equal(timeout.countsAsSuccess, false);

    const ok = scoreComparisonSession({
      sessionId: 'c1',
      status: 'complete',
      metrics: {
        acceptableDesign: true,
        missedConflict: false,
        unsupportedClaim: false,
        completionTimeMs: 120000,
        validDesignCost: 1,
      },
    });
    assert.equal(ok.countsAsSuccess, true);
  });

  it('rejects model agreement as an accuracy basis', () => {
    assert.equal(assertAccuracyNotFromModelAgreement({basis: 'observable_evidence'}).valid, true);
    assert.equal(assertAccuracyNotFromModelAgreement({basis: 'model_agreement'}).valid, false);
    assert.equal(assertAccuracyNotFromModelAgreement({basis: 'observable_evidence', modelAgreementRate: 0.9}).valid, false);
  });
});

describe('STUDIO-G4 human trial aggregation (synthetic)', () => {
  const goodRow = (slot, ms = 8 * 60 * 1000) => ({
    userSlot: slot,
    recordId: `u${slot}`,
    status: 'complete',
    completionTimeMs: ms,
    limitsExplainedCorrectly: true,
  });

  it('passes at boundary 4/5 successes', () => {
    const sessions = [1, 2, 3, 4].map(s => goodRow(s)).concat([
      {
        userSlot: 5,
        recordId: 'u5',
        status: 'failed',
        completionTimeMs: HUMAN_TRIAL_TIME_LIMIT_MS + 1,
        limitsExplainedCorrectly: false,
      },
    ]);
    const result = aggregateHumanTrial(sessions);
    assert.equal(result.successCount, 4);
    assert.equal(result.verdict, 'PASS');
    assert.equal(result.passThreshold, HUMAN_TRIAL_PASS_THRESHOLD);
  });

  it('fails at boundary 3/5 successes', () => {
    const sessions = [1, 2, 3].map(s => goodRow(s)).concat([
      {userSlot: 4, recordId: 'u4', status: 'missing'},
      {userSlot: 5, recordId: 'u5', status: 'timeout', completionTimeMs: HUMAN_TRIAL_TIME_LIMIT_MS + 500},
    ]);
    const result = aggregateHumanTrial(sessions);
    assert.equal(result.successCount, 3);
    assert.equal(result.verdict, 'FAIL');
    assert.equal(result.missingCount, 1);
    assert.equal(result.timeoutCount, 1);
  });

  it('returns NOT_RUN for blank sheets and does not treat missing as success', () => {
    const blank = aggregateHumanTrial(
      Array.from({length: 5}, (_, i) => ({userSlot: i + 1, status: 'NOT_RUN'})),
    );
    assert.equal(blank.verdict, 'NOT_RUN');
    assert.equal(blank.successCount, 0);

    const withMissing = aggregateHumanTrial([
      goodRow(1),
      goodRow(2),
      goodRow(3),
      goodRow(4),
      {userSlot: 5, status: 'missing'},
    ]);
    assert.equal(withMissing.successCount, 4);
    assert.equal(withMissing.missingCount, 1);
    assert.equal(withMissing.verdict, 'PASS');
  });

  it('flags invalid denominator and duplicate records', () => {
    assert.equal(validateHumanTrialDenominator(0).valid, false);
    assert.equal(validateHumanTrialDenominator(-1).valid, false);
    assert.deepEqual(findDuplicateRecordIds([{recordId: 'a'}, {recordId: 'a'}]), ['a']);

    const dup = aggregateHumanTrial(
      [goodRow(1), {...goodRow(2), userSlot: 2}, {...goodRow(3), userSlot: 2}],
      {slotCount: 5},
    );
    assert.equal(dup.verdict, 'INVALID');
    assert.equal(dup.reason, 'duplicate_records');
  });

  it('counts timeout as failure not success', () => {
    const result = aggregateHumanTrial([
      goodRow(1),
      goodRow(2),
      goodRow(3),
      {
        userSlot: 4,
        status: 'timeout',
        completionTimeMs: HUMAN_TRIAL_TIME_LIMIT_MS + 10,
        limitsExplainedCorrectly: true,
      },
      goodRow(5),
    ]);
    assert.equal(result.successCount, 4);
    assert.equal(result.verdict, 'PASS');
    assert.equal(result.timeoutCount, 1);
  });
});