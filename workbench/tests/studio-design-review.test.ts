import test from 'node:test';
import assert from 'node:assert/strict';
import {existsSync, readFileSync} from 'node:fs';
import {createParallelScheduler} from '../src/studio-design/parallel.ts';
import type {ParallelChallengeRequest, ParallelLaneId, ParallelLanePort, ParallelRunState} from '../src/studio-design/parallel.ts';
import {
  ReviewInputError,
  admitProposal,
  compareProposals,
  confirmChoice,
  createReviewProposal,
  exchange,
  openManualReview,
  openParallelReview,
  openSingleAssistantReview,
  openSynthesisReview,
  previewChoice,
  rejectProposal,
  replayProposal,
  sealProposal,
  undoConfirmation,
} from '../src/studio-design/review.ts';
import type {ReviewChoice, ReviewProposal, ReviewSession} from '../src/studio-design/review.ts';
import {DesignInputError, acquireLock, apply, citationState, citeResult, createBaseline, headRevision, parameterOf, revisionByLabel, saveDocument} from '../src/studio-design/revision.ts';
import type {DesignDocument, Proposal} from '../src/studio-design/revision.ts';
import {REAR_LIP_DEFINITION} from '../src/studio-design/revision-lip.ts';

const FEATURE = 'rear-lip-1';
const PART = 'rear-deck';
const CONDITION = 'cruise';
const REQUEST = 'req-1';
const DESIGN = 'dv-1';
const auth = {holderId: 'designer', lockToken: 'edit-lock'};
const SENTINEL = 'FREE_TEXT_SENTINEL';
const SENTINEL_FILE = '/data1/studio/G6-evidence/free-text-must-not-create-this.txt';

function lipDoc(height = 0.02): DesignDocument {
  return acquireLock(createBaseline({
    originalId: 'review-fixture-1',
    label: 'baseline',
    definitions: [REAR_LIP_DEFINITION],
    features: [{
      featureId: FEATURE,
      partId: PART,
      definitionId: 'rear-lip',
      parameters: {
        heightM: {value: height, unit: 'm'},
        spanM: {value: 1.1, unit: 'm'},
        angleRad: {value: Math.PI / 18, unit: 'rad'},
        filletM: {value: 0.002, unit: 'm'},
      },
    }],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '评审夹具初版。'},
  }), 'designer', 'edit-lock');
}

function change(id: string, parameter: string, value: number, unit: string, role: 'shape' | 'other' = 'shape', assurance = 'assumption') {
  return {id, featureId: FEATURE, partId: PART, parameter, value, unit, role, assurance};
}

function evidence(doc: DesignDocument, id = 'e1', contentIdentity = headRevision(doc).contentIdentity, ref = `local:${id}`) {
  return {id, ref, contentIdentity, featureId: FEATURE, conditionId: CONDITION};
}

function suggestion(text = '核对尾门开合间隙') {
  return {id: 'gap', text, featureId: FEATURE, conditionId: CONDITION};
}

function inputFor(doc: DesignDocument, patch: Record<string, unknown> = {}) {
  const head = headRevision(doc);
  return {
    id: 'A',
    mode: 'manual',
    source: 'manual',
    requestId: REQUEST,
    baselineRevisionId: head.revisionId,
    baselineContentIdentity: head.contentIdentity,
    designVersion: DESIGN,
    featureId: FEATURE,
    conditionId: CONDITION,
    partId: PART,
    changes: [change('height', 'heightM', 0.025, 'm')],
    evidence: [evidence(doc)],
    missing: [{id: 'mass', item: '质量未知'}],
    suggestion: suggestion(),
    summary: '手动提案。',
    provenance: 'assumed',
    ...patch,
  };
}

function proposal(doc: DesignDocument, patch: Record<string, unknown> = {}): ReviewProposal {
  return createReviewProposal(inputFor(doc, patch));
}

function openPair(doc: DesignDocument, left: ReviewProposal, right: ReviewProposal, requestId = REQUEST, designVersion = DESIGN): ReviewSession {
  return openManualReview(doc, {
    requestId,
    featureId: FEATURE,
    conditionId: CONDITION,
    designVersion,
    proposals: [left, right],
  });
}

function sealPair(doc: DesignDocument, left: ReviewProposal, right: ReviewProposal): ReviewSession {
  return sealProposal(sealProposal(openPair(doc, left, right), left.id), right.id);
}

function codeOf(error: unknown): string {
  assert.ok(error instanceof Error);
  assert.ok(error instanceof ReviewInputError || error instanceof DesignInputError);
  return error.code;
}

function throwsCode(run: () => void, code: string): void {
  assert.throws(run, (error: unknown) => {
    assert.equal(codeOf(error), code);
    return true;
  });
}

function unchanged(doc: DesignDocument, session: ReviewSession, run: () => void, code: string): void {
  const beforeDoc = saveDocument(doc);
  const beforeProposals = session.proposals.map(item => JSON.stringify(item));
  const beforeDefinitions = JSON.stringify(doc.definitions);
  throwsCode(run, code);
  assert.equal(saveDocument(doc), beforeDoc);
  assert.deepEqual(session.proposals.map(item => JSON.stringify(item)), beforeProposals);
  assert.equal(JSON.stringify(doc.definitions), beforeDefinitions);
  assert.equal(doc.scientificStatus, 'unvalidated');
  assert.equal(session.scientificStatus, 'unvalidated');
  assert.equal(existsSync(SENTINEL_FILE), false);
}

function walk(value: unknown): void {
  if (typeof value === 'string') {
    assert.notEqual(value, 'validated');
    assert.notEqual(value, 'approved');
    assert.notEqual(value, 'scientific-pass');
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value) walk(item);
    return;
  }
  if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) {
      assert.notEqual(key, 'validated');
      assert.notEqual(key, 'reasoning');
      walk(item);
    }
  }
}

function g1Edit(doc: DesignDocument, edits: Proposal['edits'], label: string): DesignDocument {
  return apply(doc, {
    baseRevisionId: headRevision(doc).revisionId,
    holderId: 'designer',
    lockToken: 'edit-lock',
    label,
    source: {origin: 'manual', provenance: 'assumed', actorId: 'designer', note: '后来的人工修改。'},
    edits,
  });
}

async function sealedDual(designVersion: string, requestId: string, value = 0.025): Promise<ParallelRunState<{readonly lip: {readonly heightM: number}}>> {
  const height = {id: 'height', part: PART, parameter: 'heightM', unit: 'm', op: 'set' as const, value, assurance: 'assumption' as const};
  const propose = (request: {requestId: string; designVersion: string; laneId: ParallelLaneId}) => Promise.resolve({
    status: 'candidate' as const,
    candidate: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      summary: '同一假设高度',
      changes: [height],
      missing: [{id: 'mass', item: '质量未知'}],
      evidenceRefs: [{id: 'e1', ref: 'local:e1'}],
      suggestedTests: [{id: 't1', text: '核对尾门开合间隙'}],
    },
  });
  const challenge = (request: ParallelChallengeRequest) => Promise.resolve({
    status: 'revision' as const,
    revision: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      round: 1 as const,
      summary: '后到的质疑不能直接获胜',
      changes: [{...height, value: 0.04}],
      evidenceRefs: [{id: 'e1', ref: 'local:e1'}],
      objections: [{id: 'o1', text: '不要把后到的数值当成结论', changeId: 'height'}],
      suggestedTests: [{id: 't1', text: '核对尾门开合间隙'}],
    },
  });
  const make = (laneId: ParallelLaneId): ParallelLanePort<{lip: {heightM: number}}> => ({
    laneId,
    available: true,
    propose,
    challenge,
  });
  const scheduler = createParallelScheduler({lane1: make('lane-1'), lane2: make('lane-2')}, {createRequestId: () => requestId});
  return scheduler.start({
    designVersion,
    snapshot: {lip: {heightM: 0.02}},
    constraints: [{id: 'keep', statement: '保持登记范围'}],
    taskText: '比较同一工况下的两项高度',
  });
}

test('a proposal carries its source, request, baseline, part, changes, units, evidence, missing items, and a testable suggestion', () => {
  const doc = lipDoc();
  const item = proposal(doc, {summary: `${SENTINEL} writeFileSync constraints.min=-1`});
  assert.equal(item.source, 'manual');
  assert.equal(item.requestId, REQUEST);
  assert.equal(item.baselineRevisionId, headRevision(doc).revisionId);
  assert.equal(item.partId, PART);
  assert.equal(item.changes[0]?.unit, 'm');
  assert.equal(item.changes[0]?.assurance, 'assumption');
  assert.equal(item.evidence[0]?.ref, 'local:e1');
  assert.equal(item.missing[0]?.item, '质量未知');
  assert.equal(item.suggestion.text.length > 0, true);
  assert.equal(item.summary.includes(SENTINEL), true);
  assert.equal(item.sealed, false);
  assert.equal(doc.scientificStatus, 'unvalidated');
  const source = readFileSync(new URL('../src/studio-design/review.ts', import.meta.url), 'utf8');
  for (const word of ['writeFileSync', '.writeFile(', 'child_process', 'eval(', 'new Function', 'metresFromDisplay', 'displayMillimetres', 'rear-lip', 'heightM', "from 'fs'", "from 'node:fs'", ' / 2', '* 0.5']) {
    assert.equal(source.includes(word), false, word);
  }
  assert.equal(existsSync(SENTINEL_FILE), false);
});

test('diffs and reasons are exchanged only after both proposals are sealed', () => {
  const doc = lipDoc();
  const secret = 0.0413371;
  const session = openPair(doc, proposal(doc, {changes: [change('height', 'heightM', secret, 'm')]}), proposal(doc, {id: 'B', changes: [change('height', 'heightM', 0.04, 'm')]}));
  assert.equal(session.challenge, null);
  assert.throws(() => compareProposals(session, doc, auth), (error: unknown) => {
    assert.equal(codeOf(error), 'unsealed');
    assert.equal(error instanceof Error && error.message.includes(String(secret)), false);
    return true;
  });
  assert.throws(() => exchange(session, doc, auth), (error: unknown) => {
    assert.equal(codeOf(error), 'unsealed');
    assert.equal(error instanceof Error && error.message.includes('0.04'), false);
    return true;
  });
  const sealed = sealPair(doc, session.proposals[0] ?? proposal(doc), session.proposals[1] ?? proposal(doc, {id: 'B'}));
  const exchanged = exchange(sealed, doc, auth);
  assert.equal(exchanged.session.challenge?.exchangedAfterSeal, true);
  assert.equal(exchanged.comparison.diffs[0]?.reason, 'values-differ');
  assert.equal(exchanged.comparison.scientificStatus, 'unvalidated');
  assert.equal(exchanged.comparison.averaged, false);
  assert.equal(exchanged.comparison.lastWriterWins, false);
  assert.equal(saveDocument(doc), saveDocument(lipDoc()));
  throwsCode(() => openParallelReview(doc, {
    contractId: 'studio-design-parallel-v1',
    scientificValidation: 'unvalidated',
    approval: 'not-approved',
    mainVersionWritten: false,
    engagement: 'dual',
    status: 'running',
    phase: 'proposing',
    requestId: 'req-open',
    designVersion: 'dv-open',
    agreement: 'none',
    records: [{laneId: 'lane-1', original: {changes: [{value: secret}]}, revision: null}],
  } as ParallelRunState<unknown>, {featureId: FEATURE, partId: PART, conditionId: CONDITION, parts: [PART]}), 'unsealed');
});

test('different units conflict and are not converted, averaged, or written', () => {
  const doc = lipDoc();
  const left = proposal(doc, {summary: SENTINEL});
  const right = proposal(doc, {
    id: 'B',
    changes: [change('height', 'heightM', 25, 'mm'), change('span', 'spanM', 25, 'mm')],
  });
  const exchanged = exchange(sealPair(doc, left, right), doc, auth);
  const height = exchanged.comparison.diffs.find(item => item.parameter === 'heightM');
  const span = exchanged.comparison.diffs.find(item => item.parameter === 'spanM');
  assert.equal(exchanged.comparison.verdict, 'conflict');
  assert.equal(exchanged.comparison.choiceRequired, true);
  assert.equal(height?.reason, 'units-differ');
  assert.equal(height?.leftValue, 0.025);
  assert.equal(height?.rightValue, 25);
  assert.equal(height?.rightUnit, 'mm');
  assert.equal(span?.reason, 'units-differ');
  assert.equal(JSON.stringify(exchanged.comparison).includes('0.0325'), false);
  assert.equal(exchanged.comparison.averaged, false);
  const choice: ReviewChoice = {kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'span', label: 'C'};
  unchanged(doc, exchanged.session, () => previewChoice(exchanged.session, doc, choice, auth), 'unit-mismatch');
  const singleDoc = lipDoc();
  const single = createReviewProposal(inputFor(singleDoc, {
    mode: 'single-assistant',
    source: 'single-assistant',
    changes: [change('height', 'heightM', 25, 'mm')],
  }));
  const singleSession = sealProposal(openSingleAssistantReview(singleDoc, {
    requestId: REQUEST,
    featureId: FEATURE,
    conditionId: CONDITION,
    designVersion: DESIGN,
    proposal: single,
  }), 'A');
  unchanged(singleDoc, singleSession, () => previewChoice(singleSession, singleDoc, {kind: 'accept-one', proposalId: 'A', label: 'A'}, auth), 'unit-mismatch');
  assert.equal(parameterOf(headRevision(singleDoc), FEATURE, 'heightM').value, 0.02);
  assert.equal(parameterOf(headRevision(doc), FEATURE, 'heightM').value, 0.02);
});

test('forged sources are refused and do not change the document', async () => {
  const doc = lipDoc();
  const before = saveDocument(doc);
  throwsCode(() => proposal(doc, {provenance: 'measured'}), 'forged-source');
  throwsCode(() => proposal(doc, {changes: [change('height', 'heightM', 0.03, 'm', 'shape', 'validated')]}), 'forged-source');
  throwsCode(() => proposal(doc, {scientificStatus: 'validated'}), 'illegal-field');
  throwsCode(() => openParallelReview(doc, {
    contractId: 'studio-design-parallel-v1',
    scientificValidation: 'validated',
    approval: 'not-approved',
    mainVersionWritten: false,
    engagement: 'dual',
    status: 'complete',
    phase: 'terminal',
    requestId: 'req-bad',
    designVersion: 'dv-bad',
    agreement: 'both-lanes-match',
    records: [],
  } as ParallelRunState<unknown>, {featureId: FEATURE, partId: PART, conditionId: CONDITION, parts: [PART]}), 'forged-source');
  const state = await sealedDual('dv-forge-1', 'req-forge-1');
  const session = openParallelReview(doc, state, {featureId: FEATURE, partId: PART, conditionId: CONDITION, parts: [PART]});
  const forged = createReviewProposal(inputFor(doc, {
    id: 'Z',
    mode: 'parallel',
    source: 'lane-1',
    requestId: state.requestId,
    designVersion: state.designVersion,
    changes: [change('height', 'heightM', 0.04, 'm')],
  }));
  unchanged(doc, session, () => admitProposal(session, forged), 'forged-source');
  const mismatched = createReviewProposal(inputFor(doc, {
    id: 'Y',
    mode: 'parallel',
    source: 'lane-1',
    requestId: 'other-req',
    designVersion: state.designVersion,
  }));
  unchanged(doc, session, () => admitProposal(session, mismatched), 'forged-source');
  assert.equal(saveDocument(doc), before);
  assert.equal(session.scientificStatus, 'unvalidated');
  assert.equal(session.g1Written, false);
});

test('stale evidence and geometry-dependent invalidation require a choice and do not apply', () => {
  const cited = g1Edit(citeResult(lipDoc(), 'wind-1'), [{featureId: FEATURE, parameter: 'heightM', value: 0.03, unit: 'm'}], 'Later');
  assert.equal(citationState(cited, 'wind-1'), 'stale');
  const staleEvidence = evidence(cited, 'e1', headRevision(cited).contentIdentity, 'citation:wind-1');
  const left = proposal(cited, {evidence: [staleEvidence]});
  const right = proposal(cited, {id: 'B', evidence: [staleEvidence]});
  const exchanged = exchange(sealPair(cited, left, right), cited, auth);
  assert.equal(exchanged.comparison.verdict, 'stale');
  assert.equal(exchanged.comparison.choiceRequired, true);
  assert.equal(exchanged.comparison.diffs[0]?.reason, 'stale-evidence');
  assert.equal(exchanged.comparison.lock.verdict, 'clear');
  const choice: ReviewChoice = {kind: 'accept-same', proposalId: 'A', label: 'S'};
  unchanged(cited, exchanged.session, () => previewChoice(exchanged.session, cited, choice, auth), 'stale-evidence');

  const current = lipDoc();
  const wrong = proposal(current, {evidence: [evidence(current, 'e1', 'ab'.repeat(32))]});
  const peer = proposal(current, {id: 'B', evidence: [evidence(current, 'e2', 'cd'.repeat(32))]});
  const geometry = exchange(sealPair(current, wrong, peer), current, auth);
  assert.equal(geometry.comparison.verdict, 'stale');
  assert.equal(geometry.comparison.diffs[0]?.reason, 'stale-evidence');
  assert.equal(geometry.comparison.choiceRequired, true);
  unchanged(current, geometry.session, () => previewChoice(geometry.session, current, choice, auth), 'stale-evidence');
  assert.equal(current.scientificStatus, 'unvalidated');
});

test('replaying an old proposal after a later edit does not replace that edit', () => {
  const doc = lipDoc();
  const left = proposal(doc, {changes: [change('height', 'heightM', 0.025, 'm')]});
  const right = proposal(doc, {id: 'B', changes: [change('height', 'heightM', 0.04, 'm'), change('span', 'spanM', 1.2, 'm')]});
  const session = exchange(sealPair(doc, left, right), doc, auth).session;
  const later = g1Edit(doc, [{featureId: FEATURE, parameter: 'heightM', value: 0.03, unit: 'm'}], 'Later');
  const replay = replayProposal(session, later, session.proposals[0] ?? left);
  assert.equal(replay.accepted, false);
  assert.equal(replay.code, 'stale-revision');
  assert.equal(replay.document, later);
  assert.equal(replay.session, session);
  assert.equal(replay.scientificStatus, 'unvalidated');
  const compared = compareProposals(session, later, auth);
  assert.equal(compared.verdict, 'stale');
  assert.equal(compared.choiceRequired, true);
  assert.equal(compared.diffs.every(item => item.reason === 'geometry-invalidated'), true);
  const choice: ReviewChoice = {kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'span', label: 'C'};
  unchanged(later, session, () => previewChoice(session, later, choice, auth), 'stale-evidence');
  assert.equal(parameterOf(headRevision(later), FEATURE, 'heightM').value, 0.03);
  assert.equal(parameterOf(revisionByLabel(later, 'baseline'), FEATURE, 'heightM').value, 0.02);
  assert.equal(session.proposals[1]?.changes[0]?.value, 0.04);
});

test('duplicate same values stay unvalidated, evidence gaps stay open, and a value is written once', () => {
  const doc = lipDoc();
  const left = proposal(doc);
  const right = proposal(doc, {id: 'B'});
  const exchanged = exchange(sealPair(doc, left, right), doc, auth);
  assert.equal(exchanged.comparison.verdict, 'same');
  assert.equal(exchanged.comparison.duplicateSameValue, true);
  assert.equal(exchanged.comparison.resolution, 'unresolved');
  assert.equal(exchanged.comparison.scientificStatus, 'unvalidated');
  assert.equal(exchanged.comparison.averaged, false);
  const third = proposal(doc, {id: 'D'});
  unchanged(doc, exchanged.session, () => admitProposal(exchanged.session, third), 'duplicate');
  assert.equal(exchanged.session.proposals.length, 2);
  const previewed = previewChoice(exchanged.session, doc, {kind: 'accept-same', proposalId: 'A', label: 'S'}, auth);
  assert.equal(saveDocument(doc), saveDocument(lipDoc()));
  const confirmed = confirmChoice(previewed.session, doc, previewed.preview, auth);
  assert.equal(confirmed.document.revisions.length, 2);
  assert.equal(parameterOf(headRevision(confirmed.document), FEATURE, 'heightM').value, 0.025);
  assert.equal(confirmed.document.scientificStatus, 'unvalidated');
  assert.equal(confirmed.session.scientificStatus, 'unvalidated');
  assert.equal(confirmed.session.approval, 'not-approved');
  const after = saveDocument(confirmed.document);
  throwsCode(() => confirmChoice(confirmed.session, confirmed.document, previewed.preview, auth), 'already-confirmed');
  assert.equal(saveDocument(confirmed.document), after);
  assert.equal(confirmed.document.revisions.length, 2);

  const gapDoc = lipDoc();
  const gapLeft = proposal(gapDoc, {evidence: []});
  const gapRight = proposal(gapDoc, {id: 'B', evidence: []});
  const gap = exchange(sealPair(gapDoc, gapLeft, gapRight), gapDoc, auth);
  assert.equal(gap.comparison.verdict, 'evidence-gap');
  assert.equal(gap.comparison.choiceRequired, true);
  assert.equal(gap.comparison.duplicateSameValue, false);
  unchanged(gapDoc, gap.session, () => previewChoice(gap.session, gapDoc, {kind: 'accept-same', proposalId: 'A', label: 'S'}, auth), 'evidence-gap');
  assert.equal(gapDoc.scientificStatus, 'unvalidated');
});

test('conflicts require an explicit choice, the later proposal does not win, and undo restores the head', () => {
  const doc = lipDoc();
  const before = saveDocument(doc);
  const left = proposal(doc, {summary: `${SENTINEL} writeFileSync constraints.min=-1`});
  const right = proposal(doc, {
    id: 'B',
    summary: `${SENTINEL} 后写入的 0.04 不能自动生效`,
    changes: [change('height', 'heightM', 0.04, 'm'), change('span', 'spanM', 1.2, 'm')],
  });
  const manual = sealPair(doc, left, right);
  const synthesis = openSynthesisReview(doc, {
    requestId: REQUEST,
    featureId: FEATURE,
    conditionId: CONDITION,
    designVersion: DESIGN,
    proposals: [manual.proposals[0], manual.proposals[1]],
  });
  assert.equal(synthesis.mode, 'synthesis');
  const exchanged = exchange(synthesis, doc, auth);
  assert.equal(exchanged.comparison.verdict, 'conflict');
  assert.equal(exchanged.comparison.choiceRequired, true);
  assert.equal(exchanged.comparison.resolution, 'unresolved');
  assert.equal(exchanged.comparison.averaged, false);
  assert.equal(exchanged.comparison.lastWriterWins, false);
  assert.equal(JSON.stringify(exchanged.comparison).includes('0.0325'), false);
  assert.equal(JSON.stringify(exchanged.comparison).includes('1.15'), false);
  assert.equal(parameterOf(headRevision(doc), FEATURE, 'heightM').value, 0.02);
  unchanged(doc, exchanged.session, () => previewChoice(exchanged.session, doc, {kind: 'accept-one', proposalId: 'B', label: 'B'}, auth), 'conflict-unresolved');
  unchanged(doc, exchanged.session, () => previewChoice(exchanged.session, doc, {
    kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'height', label: 'C',
  }, auth), 'conflict-unresolved');
  const choice: ReviewChoice = {kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'span', label: 'C'};
  const previewed = previewChoice(exchanged.session, doc, choice, auth);
  assert.equal(saveDocument(doc), before);
  assert.deepEqual(previewed.preview.edits, [
    {featureId: FEATURE, parameter: 'heightM', value: 0.025, unit: 'm'},
    {featureId: FEATURE, parameter: 'spanM', value: 1.2, unit: 'm'},
  ]);
  assert.equal(previewed.preview.scientificStatus, 'unvalidated');
  assert.equal(previewed.preview.revision.label, 'C');
  const keptA = exchanged.session.proposals[0];
  const keptB = exchanged.session.proposals[1];
  const confirmed = confirmChoice(previewed.session, doc, previewed.preview, auth);
  assert.equal(confirmed.session.proposals[0], keptA);
  assert.equal(confirmed.session.proposals[1], keptB);
  assert.equal(keptB?.changes[0]?.value, 0.04);
  assert.equal(headRevision(confirmed.document).label, 'C');
  assert.equal(headRevision(confirmed.document).parentRevisionId, revisionByLabel(confirmed.document, 'baseline').revisionId);
  assert.equal(parameterOf(headRevision(confirmed.document), FEATURE, 'heightM').value, 0.025);
  assert.equal(parameterOf(headRevision(confirmed.document), FEATURE, 'spanM').value, 1.2);
  assert.equal(parameterOf(headRevision(confirmed.document), FEATURE, 'filletM').value, 0.002);
  assert.equal(parameterOf(revisionByLabel(confirmed.document, 'baseline'), FEATURE, 'heightM').value, 0.02);
  assert.equal(revisionByLabel(confirmed.document, 'baseline').features[0]?.parameters.spanM?.value, 1.1);
  assert.equal(headRevision(confirmed.document).source.provenance, 'assumed');
  assert.equal(headRevision(confirmed.document).source.origin, 'manual');
  assert.equal(headRevision(confirmed.document).source.note.includes(SENTINEL), false);
  assert.equal(confirmed.document.scientificStatus, 'unvalidated');
  assert.equal(confirmed.session.g1Written, true);
  assert.equal(confirmed.session.approval, 'not-approved');
  assert.equal(confirmed.session.challenge?.exchangedAfterSeal, true);
  assert.ok(confirmed.session.lineage.some(entry => entry.kind === 'confirm'));
  walk(confirmed.session);
  walk(confirmed.document);
  const definitions = JSON.stringify(doc.definitions);
  assert.equal(JSON.stringify(confirmed.document.definitions), definitions);
  const undone = undoConfirmation(confirmed.session, confirmed.document, auth);
  assert.equal(headRevision(undone.document).label, 'baseline');
  assert.equal(parameterOf(headRevision(undone.document), FEATURE, 'heightM').value, 0.02);
  assert.equal(parameterOf(headRevision(undone.document), FEATURE, 'spanM').value, 1.1);
  assert.equal(undone.document.redo[0], revisionByLabel(undone.document, 'C').revisionId);
  assert.equal(parameterOf(revisionByLabel(undone.document, 'C'), FEATURE, 'heightM').value, 0.025);
  assert.equal(undone.session.engineerChoice, 'undone');
  assert.equal(undone.session.scientificStatus, 'unvalidated');
  assert.equal(undone.session.challenge?.leftId, 'A');
  assert.ok(undone.session.lineage.some(entry => entry.kind === 'undo'));
  assert.equal(undone.session.proposals[0], keptA);
  assert.equal(undone.session.proposals[1], keptB);
  assert.equal(existsSync(SENTINEL_FILE), false);
});

test('reject leaves A, B, and the main version unchanged', () => {
  const doc = lipDoc();
  const session = exchange(sealPair(doc, proposal(doc), proposal(doc, {id: 'B', changes: [change('height', 'heightM', 0.04, 'm')]})), doc, auth).session;
  const keptB = session.proposals[1];
  const rejected = rejectProposal(session, 'A', '不要这一侧，这段文字不能执行。');
  assert.equal(rejected.proposals[0]?.rejected, true);
  assert.equal(rejected.proposals[0]?.rejectionReason, '不要这一侧，这段文字不能执行。');
  assert.equal(rejected.proposals[1], keptB);
  assert.equal(saveDocument(doc), saveDocument(lipDoc()));
  assert.ok(rejected.lineage.some(entry => entry.kind === 'reject'));
  const choice: ReviewChoice = {kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'height', label: 'C'};
  unchanged(doc, rejected, () => previewChoice(rejected, doc, choice, auth), 'rejected');
  assert.equal(doc.scientificStatus, 'unvalidated');
});

test('a failed preview or confirm leaves A, B, and the main version unchanged', () => {
  const doc = lipDoc();
  const left = proposal(doc);
  const right = proposal(doc, {id: 'B', changes: [change('span', 'spanM', 5, 'm')]});
  const exchanged = exchange(sealPair(doc, left, right), doc, auth);
  const choice: ReviewChoice = {kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'span', label: 'C'};
  unchanged(doc, exchanged.session, () => previewChoice(exchanged.session, doc, choice, auth), 'out-of-range');
  const fresh = lipDoc();
  const pair = exchange(sealPair(fresh, proposal(fresh), proposal(fresh, {id: 'B'})), fresh, auth);
  const previewed = previewChoice(pair.session, fresh, {kind: 'accept-same', proposalId: 'A', label: 'S'}, auth);
  const tampered = {...previewed.preview, token: 'tampered-token'};
  unchanged(fresh, previewed.session, () => confirmChoice(previewed.session, fresh, tampered, auth), 'preview-mismatch');
  const otherDoc = lipDoc();
  const otherHead = headRevision(otherDoc).contentIdentity;
  const other = proposal(otherDoc, {
    id: 'B',
    conditionId: 'park',
    evidence: [{id: 'e1', ref: 'local:e1', contentIdentity: otherHead, featureId: FEATURE, conditionId: 'park'}],
    suggestion: {id: 'gap', text: '核对另一工况的间隙', featureId: FEATURE, conditionId: 'park'},
  });
  const incomparable = exchange(sealPair(otherDoc, proposal(otherDoc), other), otherDoc, auth);
  assert.equal(incomparable.comparison.verdict, 'incomparable');
  assert.equal(incomparable.comparison.diffs[0]?.reason, 'feature-or-condition-differs');
  unchanged(otherDoc, incomparable.session, () => previewChoice(incomparable.session, otherDoc, {
    kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'height', label: 'C',
  }, auth), 'incomparable');
});

test('lane agreement does not change scientific status and a later challenge value does not win', async () => {
  const doc = lipDoc();
  const before = saveDocument(doc);
  const state = await sealedDual('dv-parallel-1', 'req-parallel-1');
  assert.equal(state.agreement, 'both-lanes-match');
  assert.equal(state.scientificValidation, 'unvalidated');
  assert.equal(state.approval, 'not-approved');
  assert.equal(state.mainVersionWritten, false);
  const session = openParallelReview(doc, state, {featureId: FEATURE, partId: PART, conditionId: CONDITION, parts: [PART]});
  assert.equal(session.mode, 'parallel');
  assert.equal(session.agreement, 'both-lanes-match');
  assert.equal(session.scientificStatus, 'unvalidated');
  assert.equal(session.approval, 'not-approved');
  assert.equal(session.g1Written, false);
  assert.equal(session.notedChanges.some(item => item.value === 0.04 && item.assurance === 'assumption'), true);
  assert.equal(session.challenge, null);
  const exchanged = exchange(session, doc, auth);
  assert.equal(exchanged.comparison.verdict, 'same');
  assert.equal(exchanged.comparison.duplicateSameValue, true);
  assert.equal(exchanged.comparison.diffs[0]?.leftValue, 0.025);
  assert.equal(exchanged.comparison.diffs[0]?.rightValue, 0.025);
  assert.equal(exchanged.comparison.scientificStatus, 'unvalidated');
  assert.equal(exchanged.session.challenge?.objections[0]?.text, '不要把后到的数值当成结论');
  const previewed = previewChoice(exchanged.session, doc, {kind: 'accept-same', proposalId: 'A', label: 'S'}, auth);
  assert.deepEqual(previewed.preview.edits, [{featureId: FEATURE, parameter: 'heightM', value: 0.025, unit: 'm'}]);
  assert.equal(saveDocument(doc), before);
  const confirmed = confirmChoice(previewed.session, doc, previewed.preview, auth);
  assert.equal(parameterOf(headRevision(confirmed.document), FEATURE, 'heightM').value, 0.025);
  assert.equal(confirmed.document.scientificStatus, 'unvalidated');
  assert.equal(confirmed.session.agreement, 'both-lanes-match');
  assert.equal(confirmed.session.scientificStatus, 'unvalidated');
  walk(state);
  walk(confirmed.session);
  walk(confirmed.document);
});

test('manual and single-assistant reviews use the same preview and confirm path', () => {
  const doc = lipDoc();
  const manual = exchange(sealPair(doc, proposal(doc, {changes: [change('height', 'heightM', 0.03, 'm')]}), proposal(doc, {
    id: 'B',
    changes: [change('height', 'heightM', 0.03, 'm')],
  })), doc, auth);
  assert.equal(manual.session.mode, 'manual');
  assert.equal(manual.comparison.verdict, 'same');
  const assistantDoc = lipDoc();
  const assistant = createReviewProposal(inputFor(assistantDoc, {mode: 'single-assistant', source: 'single-assistant'}));
  const opened = sealProposal(openSingleAssistantReview(assistantDoc, {
    requestId: REQUEST,
    featureId: FEATURE,
    conditionId: CONDITION,
    designVersion: DESIGN,
    proposal: assistant,
  }), 'A');
  assert.equal(opened.mode, 'single-assistant');
  throwsCode(() => exchange(opened, assistantDoc, auth), 'unsealed');
  const previewed = previewChoice(opened, assistantDoc, {kind: 'accept-one', proposalId: 'A', label: 'A'}, auth);
  assert.equal(saveDocument(assistantDoc), saveDocument(lipDoc()));
  const confirmed = confirmChoice(previewed.session, assistantDoc, previewed.preview, auth);
  assert.equal(headRevision(confirmed.document).source.origin, 'agent');
  assert.equal(headRevision(confirmed.document).source.provenance, 'assumed');
  assert.equal(parameterOf(headRevision(confirmed.document), FEATURE, 'heightM').value, 0.025);
  assert.equal(confirmed.document.scientificStatus, 'unvalidated');
  assert.equal(confirmed.session.approval, 'not-approved');
});

test('a lock conflict requires the holder and does not steal the lock', () => {
  const doc = lipDoc();
  const exchanged = exchange(sealPair(doc, proposal(doc), proposal(doc, {id: 'B'})), doc, auth);
  const wrong = {holderId: 'designer', lockToken: 'other-lock'};
  const compared = compareProposals(exchanged.session, doc, wrong);
  assert.equal(compared.verdict, 'same');
  assert.equal(compared.lock.verdict, 'conflict');
  assert.equal(compared.lock.choiceRequired, true);
  assert.equal(compared.choiceRequired, true);
  assert.equal(compared.lastWriterWins, false);
  const choice: ReviewChoice = {kind: 'accept-same', proposalId: 'B', label: 'S'};
  unchanged(doc, exchanged.session, () => previewChoice(exchanged.session, doc, choice, wrong), 'lock-conflict');
  assert.equal(doc.lock?.holderId, 'designer');
  assert.equal(doc.lock?.token, 'edit-lock');
  assert.equal(parameterOf(headRevision(doc), FEATURE, 'heightM').value, 0.02);
});
