import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {
  DESIGN_SCHEMA, DesignInputError, SCIENTIFIC_STATUS, acquireLock, apply, citationState, citeResult,
  createBaseline, displayDegrees, displayMillimetres, formatDisplayNumber, headContentIdentity, headRevision,
  metresFromDisplayMillimetres, parameterOf, preview, radiansFromDisplayDegrees, redo, releaseLock, reopenDocument,
  replay, revisionByLabel, saveDocument, selectRevision, setView, undo,
} from '../src/studio-design/revision.ts';
import type {BaselineInput, DesignDocument, FeatureDefinition, Proposal} from '../src/studio-design/revision.ts';
import {REAR_LIP_DEFINITION, lipDisplay} from '../src/studio-design/revision-lip.ts';
import {PROTOTYPE_REAR_LIP_STEPS, prototypeRearLipDocument} from '../src/studio-design/revision-example.ts';
import {TEACHING_RPM, createSession, reduceSession, teachingAdvance} from '../src/studio-session.ts';

const auth = {holderId: 'designer', lockToken: 'edit-lock'};

function lipInput(height = 0.02): BaselineInput {
  return {
    originalId: 'original-sculpted-fastback-display-v1',
    label: 'baseline',
    definitions: [REAR_LIP_DEFINITION],
    features: [{
      featureId: 'rear-lip-1',
      partId: 'rear-deck',
      definitionId: 'rear-lip',
      parameters: {
        heightM: {value: height, unit: 'm'},
        spanM: {value: 1.1, unit: 'm'},
        angleRad: {value: Math.PI / 18, unit: 'rad'},
        filletM: {value: 0.002, unit: 'm'},
      },
    }],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '测试初版。'},
  };
}

function locked(height = 0.02): DesignDocument {
  return acquireLock(createBaseline(lipInput(height)), 'designer', 'edit-lock');
}

function proposal(doc: DesignDocument, edits: Proposal['edits'], label = 'A', origin = 'manual'): Proposal {
  return {
    baseRevisionId: headRevision(doc).revisionId,
    holderId: 'designer',
    lockToken: 'edit-lock',
    label,
    source: {origin, provenance: 'assumed', actorId: origin === 'agent' ? 'agent-a' : 'designer', note: '测试编辑。'},
    edits,
  };
}

function heightEdit(value: number, unit = 'm') {
  return {featureId: 'rear-lip-1', parameter: 'heightM', value, unit};
}

function rejected(doc: DesignDocument, run: () => void, code: string): void {
  const before = saveDocument(doc);
  assert.throws(run, (error: unknown) => {
    assert.ok(error instanceof DesignInputError);
    assert.equal(error.code, code);
    return true;
  });
  assert.equal(saveDocument(doc), before);
}

test('rear lip registers explicit SI ranges and keeps fillet at or above 0.0005 m', () => {
  const parameters = REAR_LIP_DEFINITION.parameters;
  assert.deepEqual(Object.keys(parameters).sort(), ['angleRad', 'filletM', 'heightM', 'spanM']);
  assert.equal(parameters.heightM?.unit, 'm');
  assert.equal(parameters.spanM?.unit, 'm');
  assert.equal(parameters.filletM?.unit, 'm');
  assert.equal(parameters.angleRad?.unit, 'rad');
  assert.equal(parameters.filletM?.min, 0.0005);
  assert.equal(parameters.heightM?.min, 0);
  assert.equal(parameters.heightM?.max, 0.08);
  assert.equal(parameters.spanM?.min, 0.05);
  assert.equal(parameters.spanM?.max, 1.6);
  assert.equal(parameters.angleRad?.min, 0);
  assert.equal(parameters.angleRad?.max, Math.PI / 6);
  for (const constraint of Object.values(parameters)) {
    assert.equal(constraint.explanation.trim().length > 0, true);
    assert.equal(constraint.min <= constraint.max, true);
  }
  assert.equal(metresFromDisplayMillimetres(25), 0.025);
  assert.equal(metresFromDisplayMillimetres(40), 0.04);
  assert.ok(0.025 >= (parameters.heightM?.min ?? 1) && 0.025 <= (parameters.heightM?.max ?? 0));
  assert.ok(0.04 >= (parameters.heightM?.min ?? 1) && 0.04 <= (parameters.heightM?.max ?? 0));
});

test('display conversion does not change stored metres or radians', () => {
  const doc = locked();
  const stored = parameterOf(headRevision(doc), 'rear-lip-1', 'heightM');
  const shown = lipDisplay(headRevision(doc).features[0]?.parameters ?? {});
  assert.equal(stored.unit, 'm');
  assert.equal(stored.value, 0.02);
  assert.equal(shown.heightMm, 20);
  assert.equal(displayMillimetres(0.025), 25);
  assert.equal(displayDegrees(Math.PI / 18), 10);
  assert.equal(formatDisplayNumber(displayDegrees(Math.PI / 6), 3, 'deg'), '30.000 deg');
  assert.equal(radiansFromDisplayDegrees(30), Math.PI / 6);
  assert.equal(headRevision(doc).features[0]?.parameters.heightM?.unit, 'm');
  rejected(doc, () => apply(doc, proposal(doc, [heightEdit(25, 'mm')])), 'unit-mismatch');
  rejected(doc, () => apply(doc, proposal(doc, [{featureId: 'rear-lip-1', parameter: 'angleRad', value: 10, unit: 'deg'}])), 'unit-mismatch');
  const displayed = apply(doc, proposal(doc, [heightEdit(metresFromDisplayMillimetres(25))]));
  assert.equal(parameterOf(headRevision(displayed), 'rear-lip-1', 'heightM').value, 0.025);
  assert.equal(parameterOf(headRevision(displayed), 'rear-lip-1', 'heightM').unit, 'm');
});

test('the revision engine does not hardcode the lip or the display session', () => {
  const engine = readFileSync(new URL('../src/studio-design/revision.ts', import.meta.url), 'utf8');
  for (const word of ['heightM', 'spanM', 'angleRad', 'filletM', 'rear-lip', 'studio-session', "from 'three'"]) {
    assert.equal(engine.includes(word), false, word);
  }
  const mark: FeatureDefinition = {
    id: 'station-mark',
    parameters: {
      offsetM: {unit: 'm', min: 0, max: 1, explanation: '沿安装曲线的假定站位，单位 m。用于证明版本逻辑接受另行登记的参数。'},
    },
  };
  const doc = acquireLock(createBaseline({
    originalId: 'fixture-mark-1',
    label: 'baseline',
    definitions: [mark],
    features: [{
      featureId: 'mark-1',
      partId: 'fixture',
      definitionId: 'station-mark',
      parameters: {offsetM: {value: 0.2, unit: 'm'}},
    }],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '非车身夹具。'},
  }), 'designer', 'edit-lock');
  assert.equal(saveDocument(doc).includes('rear-lip'), false);
  const next = apply(doc, proposal(doc, [{featureId: 'mark-1', parameter: 'offsetM', value: 0.4, unit: 'm'}]));
  assert.equal(parameterOf(headRevision(next), 'mark-1', 'offsetM').value, 0.4);
  assert.equal(headRevision(next).source.origin, 'manual');
});

test('same inputs in two sessions have the same content identity and canonical bytes', () => {
  const first = prototypeRearLipDocument();
  const second = replay(PROTOTYPE_REAR_LIP_STEPS);
  assert.equal(saveDocument(first), saveDocument(second));
  assert.equal(headContentIdentity(first), headContentIdentity(second));
  assert.equal(saveDocument(reopenDocument(saveDocument(first))), saveDocument(first));
  assert.equal(first.scientificStatus, SCIENTIFIC_STATUS);
  assert.equal(first.schema, DESIGN_SCHEMA);
});

test('baseline, sibling A/B and new C stay isolated and keep sources', () => {
  const doc = prototypeRearLipDocument();
  const baseline = revisionByLabel(doc, 'baseline');
  const a = revisionByLabel(doc, 'A');
  const b = revisionByLabel(doc, 'B');
  const c = revisionByLabel(doc, 'C');
  assert.equal(a.parentRevisionId, baseline.revisionId);
  assert.equal(b.parentRevisionId, baseline.revisionId);
  assert.equal(c.parentRevisionId, baseline.revisionId);
  assert.equal(parameterOf(a, 'rear-lip-1', 'heightM').value, 0.025);
  assert.equal(parameterOf(a, 'rear-lip-1', 'spanM').value, 1.1);
  assert.equal(parameterOf(b, 'rear-lip-1', 'heightM').value, 0.04);
  assert.equal(parameterOf(b, 'rear-lip-1', 'spanM').value, 1.2);
  assert.equal(parameterOf(c, 'rear-lip-1', 'heightM').value, 0.025);
  assert.equal(parameterOf(c, 'rear-lip-1', 'spanM').value, 1.2);
  assert.equal(a.source.origin, 'manual');
  assert.equal(b.source.origin, 'agent');
  assert.equal(baseline.source.origin, 'baseline');
  assert.equal(doc.baselineRevisionId, baseline.revisionId);
  const onA = apply(selectRevision(doc, 'A', auth), proposal(selectRevision(doc, 'A', auth), [
    {featureId: 'rear-lip-1', parameter: 'filletM', value: 0.004, unit: 'm'},
  ], 'A2'));
  assert.equal(parameterOf(revisionByLabel(onA, 'A'), 'rear-lip-1', 'filletM').value, 0.002);
  assert.equal(parameterOf(revisionByLabel(onA, 'B'), 'rear-lip-1', 'filletM').value, 0.002);
  assert.equal(parameterOf(revisionByLabel(onA, 'A2'), 'rear-lip-1', 'filletM').value, 0.004);
  assert.equal(parameterOf(revisionByLabel(onA, 'C'), 'rear-lip-1', 'spanM').value, 1.2);
});

test('preview does not commit, and explicit apply is undoable and redoable', () => {
  const doc = locked();
  const nextProposal = proposal(doc, [heightEdit(0.025)]);
  const before = saveDocument(doc);
  const drafted = preview(doc, nextProposal);
  assert.equal(saveDocument(doc), before);
  assert.equal(drafted.contentIdentity === headContentIdentity(doc), false);
  const applied = apply(doc, nextProposal);
  assert.equal(headRevision(applied).revisionId, drafted.revisionId);
  assert.equal(headContentIdentity(applied), drafted.contentIdentity);
  assert.equal(saveDocument(doc), before);
  const back = undo(applied, auth);
  assert.equal(headRevision(back).label, 'baseline');
  assert.equal(headContentIdentity(back), headContentIdentity(doc));
  const forward = redo(back, auth);
  assert.equal(headRevision(forward).label, 'A');
  assert.equal(headContentIdentity(forward), headContentIdentity(applied));
  const branched = apply(back, proposal(back, [heightEdit(0.04)], 'B', 'agent'));
  assert.equal(headRevision(branched).source.origin, 'agent');
  assert.throws(() => redo(branched, auth), (error: unknown) => error instanceof DesignInputError && error.code === 'redo-empty');
  assert.equal(parameterOf(revisionByLabel(branched, 'A'), 'rear-lip-1', 'heightM').value, 0.025);
  assert.equal(parameterOf(headRevision(branched), 'rear-lip-1', 'heightM').value, 0.04);
});

test('reopen keeps the baseline and continues undo, redo and edit', () => {
  const applied = apply(locked(), proposal(locked(), [heightEdit(0.03)]));
  const waiting = undo(applied, auth);
  const opened = reopenDocument(saveDocument(waiting));
  assert.equal(headRevision(opened).label, 'baseline');
  assert.equal(opened.baselineRevisionId, revisionByLabel(opened, 'baseline').revisionId);
  const redone = redo(opened, auth);
  assert.equal(parameterOf(headRevision(redone), 'rear-lip-1', 'heightM').value, 0.03);
  const continued = apply(redone, proposal(redone, [{featureId: 'rear-lip-1', parameter: 'spanM', value: 1.2, unit: 'm'}], 'C'));
  const undone = undo(continued, auth);
  assert.equal(headContentIdentity(undone), headContentIdentity(redone));
  assert.equal(headContentIdentity(redo(undone, auth)), headContentIdentity(continued));
  assert.equal(saveDocument(reopenDocument(saveDocument(continued))), saveDocument(continued));
});

test('stale proposals and conflicting locks do not change the document', () => {
  const base = locked();
  const applied = apply(base, proposal(base, [heightEdit(0.025)]));
  const stale = proposal(base, [heightEdit(0.03)], 'B');
  rejected(applied, () => apply(applied, stale), 'stale-revision');
  rejected(applied, () => preview(applied, stale), 'stale-revision');
  rejected(applied, () => apply(applied, {...proposal(applied, [heightEdit(0.03)], 'B'), lockToken: 'other-lock'}), 'lock-conflict');
  rejected(applied, () => acquireLock(applied, 'agent-a', 'other-lock'), 'lock-conflict');
  rejected(base, () => apply(releaseLock(base, 'edit-lock'), proposal(base, [heightEdit(0.03)])), 'lock-required');
  rejected(applied, () => undo(applied, {holderId: 'agent-a', lockToken: 'edit-lock'}), 'lock-conflict');
  rejected(base, () => undo(base, auth), 'undo-empty');
});

test('illegal, out-of-range, non-finite, unit and incomplete edits are atomic', () => {
  const doc = locked(0.025);
  const cases: Array<[Proposal['edits'] | Proposal, string]> = [
    [[heightEdit(Number.NaN)], 'not-finite'],
    [[heightEdit(Number.POSITIVE_INFINITY)], 'not-finite'],
    [[heightEdit(0.08 + 0.001)], 'out-of-range'],
    [[{featureId: 'rear-lip-1', parameter: 'filletM', value: 0.0005 - 0.0000001, unit: 'm'}], 'out-of-range'],
    [[{featureId: 'rear-lip-1', parameter: 'massKg', value: 1, unit: 'm'}], 'illegal-field'],
    [[{featureId: 'missing', parameter: 'heightM', value: 0.03, unit: 'm'}], 'illegal-field'],
    [[heightEdit(0.03, 'mm'), {featureId: 'rear-lip-1', parameter: 'spanM', value: Number.NaN, unit: 'm'}], 'unit-mismatch'],
  ];
  for (const [edits, code] of cases) {
    rejected(doc, () => apply(doc, proposal(doc, edits as Proposal['edits'])), code);
  }
  rejected(doc, () => apply(doc, {...proposal(doc, [heightEdit(0.03)]), camera: {x: 1}} as Proposal), 'illegal-field');
  rejected(doc, () => apply(doc, proposal(doc, [
    heightEdit(0.03),
    {featureId: 'rear-lip-1', parameter: 'filletM', value: 0.0001, unit: 'm'},
  ])), 'out-of-range');
  assert.equal(parameterOf(headRevision(doc), 'rear-lip-1', 'heightM').value, 0.025);
  const edge = apply(doc, proposal(doc, [{featureId: 'rear-lip-1', parameter: 'filletM', value: 0.0005, unit: 'm'}]));
  assert.equal(parameterOf(headRevision(edge), 'rear-lip-1', 'filletM').value, 0.0005);
  assert.match((() => {
    try {
      apply(edge, proposal(edge, [{featureId: 'rear-lip-1', parameter: 'filletM', value: 0.0004, unit: 'm'}], 'D'));
      return '';
    } catch (error) {
      return error instanceof Error ? error.message : '';
    }
  })(), /0\.0005/);
});

test('incomplete records and old schema versions are rejected as a whole', () => {
  assert.throws(() => createBaseline({...lipInput(), features: []}), (error: unknown) => error instanceof DesignInputError && error.code === 'incomplete');
  const bare: FeatureDefinition = {id: 'gap', parameters: {offsetM: {unit: 'm', min: 0, max: 1, explanation: '   '}}};
  assert.throws(() => createBaseline({
    originalId: 'gap-1', label: 'baseline', definitions: [bare],
    features: [{featureId: 'gap-1', partId: 'part', definitionId: 'gap', parameters: {offsetM: {value: 0.2, unit: 'm'}}}],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '空白解释。'},
  }), (error: unknown) => error instanceof DesignInputError && error.code === 'incomplete');
  const millimetres: FeatureDefinition = {id: 'gap', parameters: {offsetM: {unit: 'mm' as 'm', min: 0, max: 1, explanation: '非法显示单位。'}}};
  assert.throws(() => createBaseline({
    originalId: 'gap-1', label: 'baseline', definitions: [millimetres],
    features: [{featureId: 'gap-1', partId: 'part', definitionId: 'gap', parameters: {offsetM: {value: 0.2, unit: 'mm'}}}],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '单位错误。'},
  }), (error: unknown) => error instanceof DesignInputError && error.code === 'unit-mismatch');
  const saved = saveDocument(locked());
  const parsed = JSON.parse(saved) as {schema: string; revisions: Array<{features: Array<{parameters: {heightM: {value: number}}}>}>};
  parsed.schema = 'studio-design-revision-0';
  assert.throws(() => reopenDocument(JSON.stringify(parsed)), (error: unknown) => error instanceof DesignInputError && error.code === 'unknown-schema');
  const missing = JSON.parse(saved) as {citations?: unknown};
  delete missing.citations;
  assert.throws(() => reopenDocument(JSON.stringify(missing)), (error: unknown) => error instanceof DesignInputError && error.code === 'incomplete');
  const shifted = JSON.parse(saved) as {revisions: Array<{contentIdentity: string; features: Array<{parameters: {heightM: {value: number}}}>}>};
  const revision = shifted.revisions[0];
  if (!revision) throw new Error('missing revision');
  revision.features[0]!.parameters.heightM.value = 0.03;
  assert.throws(() => reopenDocument(JSON.stringify(shifted)), (error: unknown) => error instanceof DesignInputError && error.code === 'identity-mismatch');
  const status = JSON.parse(saved) as {scientificStatus: string};
  status.scientificStatus = 'validated';
  assert.throws(() => reopenDocument(JSON.stringify(status)), (error: unknown) => error instanceof DesignInputError && error.code === 'illegal-field');
});

test('camera and hover are not design identity; geometry changes stale citations', () => {
  const doc = apply(locked(), proposal(locked(), [heightEdit(0.025)]));
  const cited = citeResult(doc, 'mass-screen');
  assert.equal(citationState(cited, 'mass-screen'), 'current');
  const viewed = setView(cited, {
    camera: {x: 3, y: -4, z: 1.2, targetX: -1.5, targetY: 0, targetZ: 0.7},
    hoverFeatureId: 'rear-lip-1',
  });
  assert.equal(headContentIdentity(viewed), headContentIdentity(cited));
  assert.equal(citationState(viewed, 'mass-screen'), 'current');
  assert.notEqual(saveDocument(viewed), saveDocument(cited));
  const moved = apply(viewed, proposal(viewed, [heightEdit(0.04)], 'B'));
  assert.notEqual(headContentIdentity(moved), headContentIdentity(viewed));
  assert.equal(citationState(moved, 'mass-screen'), 'stale');
  const panned = setView(moved, {camera: {x: 5, y: 1, z: 2, targetX: 0, targetY: 0, targetZ: 1}, hoverFeatureId: null});
  assert.equal(headContentIdentity(panned), headContentIdentity(moved));
  assert.equal(citationState(panned, 'mass-screen'), 'stale');
  const restored = undo(moved, auth);
  assert.equal(citationState(restored, 'mass-screen'), 'current');
  const sameGeometry = apply(selectRevision(viewed, 'baseline', auth), proposal(selectRevision(viewed, 'baseline', auth), [heightEdit(0.025)], 'B', 'agent'));
  assert.equal(headContentIdentity(sameGeometry), revisionByLabel(sameGeometry, 'A').contentIdentity);
  assert.notEqual(headRevision(sameGeometry).revisionId, revisionByLabel(sameGeometry, 'A').revisionId);
  assert.equal(citationState(selectRevision(citeResult(selectRevision(sameGeometry, 'A', auth), 'shared'), 'B', auth), 'shared'), 'current');
});

test('manual and agent edits share one rejection for the same bad field', () => {
  const doc = locked();
  const bad = {featureId: 'rear-lip-1', parameter: 'filletM', value: Number.NaN, unit: 'm'} as const;
  rejected(doc, () => apply(doc, proposal(doc, [bad], 'A', 'manual')), 'not-finite');
  rejected(doc, () => apply(doc, proposal(doc, [bad], 'A', 'agent')), 'not-finite');
  const manual = apply(doc, proposal(doc, [heightEdit(0.025)], 'A', 'manual'));
  const agent = apply(selectRevision(manual, 'baseline', auth), proposal(selectRevision(manual, 'baseline', auth), [heightEdit(0.025)], 'B', 'agent'));
  assert.equal(headContentIdentity(agent), revisionByLabel(agent, 'A').contentIdentity);
  assert.equal(revisionByLabel(agent, 'B').source.origin, 'agent');
});

test('prototype example exposes baseline, A, B, C, a view and a current geometry citation', () => {
  const doc = prototypeRearLipDocument();
  assert.deepEqual(doc.revisions.map(revision => revision.label), ['baseline', 'A', 'B', 'C']);
  assert.equal(headRevision(doc).label, 'C');
  assert.equal(doc.view.hoverFeatureId, 'rear-lip-1');
  assert.equal(citationState(doc, 'demo-geometry'), 'current');
  const withoutView = replay(PROTOTYPE_REAR_LIP_STEPS.filter(step => step.op !== 'view' && step.op !== 'cite'));
  assert.equal(headContentIdentity(withoutView), headContentIdentity(doc));
  assert.equal(withoutView.view.camera, null);
});

test('studio session clock behavior is unchanged', () => {
  assert.deepEqual(TEACHING_RPM, [5, 15, 30]);
  assert.equal(teachingAdvance(0, 1, 15), 90);
  assert.equal(teachingAdvance(700, 1, 15), 70);
  let state = createSession();
  assert.equal(state.clock, 'hood');
  assert.equal(state.rpm, 15);
  state = reduceSession(state, {type: 'play'});
  state = reduceSession(state, {type: 'tick', elapsedS: 0.5});
  assert.equal(state.playing, true);
  assert.equal(state.pose.hoodDeg, 10);
  state = reduceSession(state, {type: 'pause'});
  state = reduceSession(state, {type: 'tick', elapsedS: 1});
  assert.equal(state.pose.hoodDeg, 10);
});
