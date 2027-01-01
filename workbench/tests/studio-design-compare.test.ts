import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import * as THREE from 'three';
import {REQUIRED_EVIDENCE, formatDisplayDecimal, screenRevision} from '../src/studio-design/checks.ts';
import type {AeroInput, ChecksReport, FastenerInput, MassPartInput, MotionInput, ScreenInput} from '../src/studio-design/checks.ts';
import {
  COMPARE_INTERFACE_NOTES,
  CompareRefusal,
  CompareScene,
  NEXT_EVIDENCE,
  createCompareReview,
  createHeadlessCompareHost,
  defaultCompareView,
  diffSlots,
  exactMassDelta,
  geometryResidualM,
  slotFromRevision,
  visualAcceptance,
  walkReviewItems,
} from '../src/studio-design/compare.ts';
import type {CompareElement, CompareEvent, CompareHooks, CompareSlot} from '../src/studio-design/compare.ts';
import {LIP_BODY_ID} from '../src/studio-design/lip-basis.ts';
import {REAR_LIP_DEFINITION} from '../src/studio-design/revision-lip.ts';
import {createBaseline, headRevision, saveDocument} from '../src/studio-design/revision.ts';
import type {DesignDocument, DesignRevision} from '../src/studio-design/revision.ts';
import {compareProposals, createReviewProposal, openManualReview, sealProposal} from '../src/studio-design/review.ts';
import type {ReviewProposal, ReviewSession} from '../src/studio-design/review.ts';

const FEATURE = 'rear-lip-1';
const PART = 'rear-deck';
const CONDITION = 'cruise';

function lipDocument(heightM: number, originalId = LIP_BODY_ID): DesignDocument {
  return createBaseline({
    originalId,
    label: 'baseline',
    definitions: [REAR_LIP_DEFINITION],
    features: [{
      featureId: FEATURE,
      partId: PART,
      definitionId: 'rear-lip',
      parameters: {
        heightM: {value: heightM, unit: 'm'},
        spanM: {value: 1.1, unit: 'm'},
        angleRad: {value: Math.PI / 18, unit: 'rad'},
        filletM: {value: 0.002, unit: 'm'},
      },
    }],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '比较夹具。不是实车验收。'},
  });
}

function positionsFor(heightM: number): Float64Array {
  return new Float64Array([0, -0.55, 0.9, 0, 0.55, 0.9, -0.02, 0, 0.9 + heightM]);
}

function slot(id: 'original' | 'A' | 'B' | 'C', doc: DesignDocument, positions: Float64Array | null = null): CompareSlot {
  return slotFromRevision(id, doc.originalId, headRevision(doc), FEATURE, {
    conditionId: CONDITION,
    positionsM: positions,
    label: headRevision(doc).label,
  });
}

function dispatch(target: CompareElement, type: string, extra: {key?: string; clientX?: number} = {}): CompareEvent {
  const event: CompareEvent = {
    type,
    key: extra.key ?? '',
    clientX: extra.clientX ?? 0,
    clientY: 0,
    target,
    defaultPrevented: false,
    preventDefault() { this.defaultPrevented = true; },
  };
  target.dispatch(event);
  return event;
}

function transform(source: Float64Array, matrix: THREE.Matrix4): Float64Array {
  const out = new Float64Array(source.length);
  const vector = new THREE.Vector3();
  for (let index = 0; index < source.length; index += 3) {
    vector.set(source[index] ?? 0, source[index + 1] ?? 0, source[index + 2] ?? 0).applyMatrix4(matrix);
    out[index] = vector.x;
    out[index + 1] = vector.y;
    out[index + 2] = vector.z;
  }
  return out;
}

function solid(current: DesignRevision, patch: Partial<MassPartInput> = {}): MassPartInput {
  return {
    partId: 'panel-1',
    materialId: 'alum',
    volumeKind: 'solid-material',
    volumeM3: '0.001',
    volumeUnit: 'm3',
    volumeUncertaintyM3: null,
    densityKgPerM3: '2700',
    densityUnit: 'kg/m3',
    densityUncertaintyKgPerM3: null,
    source: 'assumed',
    revisionId: current.revisionId,
    contentIdentity: current.contentIdentity,
    ...patch,
  };
}

function fastener(current: DesignRevision, massKg: string): FastenerInput {
  return {
    present: true,
    massKg,
    massUnit: 'kg',
    uncertaintyKg: null,
    source: 'assumed',
    revisionId: current.revisionId,
    contentIdentity: current.contentIdentity,
  };
}

function screen(current: DesignRevision, massKg: string, motion: MotionInput = {kind: 'absent'}, aero: AeroInput = {kind: 'absent'}): ChecksReport {
  const input: ScreenInput = {
    conditionId: CONDITION,
    parts: [solid(current)],
    fasteners: fastener(current, massKg),
    motion,
    aero,
  };
  return screenRevision(current, input);
}

function proposal(doc: DesignDocument, patch: Record<string, unknown>): ReviewProposal {
  const head = headRevision(doc);
  return createReviewProposal({
    id: 'A',
    mode: 'manual',
    source: 'manual',
    requestId: 'req-compare',
    baselineRevisionId: head.revisionId,
    baselineContentIdentity: head.contentIdentity,
    designVersion: 'dv-compare',
    featureId: FEATURE,
    conditionId: CONDITION,
    partId: PART,
    changes: [{id: 'height', featureId: FEATURE, partId: PART, parameter: 'heightM', value: 0.025, unit: 'm', role: 'shape', assurance: 'assumption'}],
    evidence: [{id: 'e1', ref: 'local:e1', contentIdentity: head.contentIdentity, featureId: FEATURE, conditionId: CONDITION}],
    missing: [{id: 'mass', item: '质量未知'}],
    suggestion: {id: 'gap', text: '核对尾门开合间隙', featureId: FEATURE, conditionId: CONDITION},
    summary: '比较夹具提案。FREE_TEXT_SENTINEL 只保存，不执行。',
    provenance: 'assumed',
    ...patch,
  });
}

function sealed(doc: DesignDocument, left: ReviewProposal, right: ReviewProposal, conditionId = CONDITION): ReviewSession {
  const opened = openManualReview(doc, {
    requestId: 'req-compare',
    featureId: FEATURE,
    conditionId,
    designVersion: 'dv-compare',
    proposals: [left, right],
  });
  return sealProposal(sealProposal(opened, left.id), right.id);
}

test('matching camera rotations survive lookAt roundoff without accepting different views', t => {
  const scene = new CompareScene(false);
  t.after(() => scene.dispose());
  const view = defaultCompareView();
  scene.applyView({...view, camera: {...view.camera, x: 1, y: 1, z: 1, targetX: 0, targetY: 0, targetZ: 0.71}});
  const left = scene.leftCamera.quaternion;
  const right = scene.rightCamera.quaternion;
  assert.ok(left.equals(right));
  assert.equal(scene.snapshot().camerasMatch, true);
  right.set(-left.x, -left.y, -left.z, -left.w);
  assert.equal(scene.snapshot().camerasMatch, true, 'q and -q represent the same rotation');
  scene.rightCamera.rotateY(1e-7);
  assert.equal(scene.snapshot().camerasMatch, false, 'a real rotation must not be hidden by a tolerance');
});

test('25 mm versus 40 mm is a 15 mm height difference and the same version is zero', () => {
  const low = lipDocument(0.025);
  const high = lipDocument(0.04);
  const beforeLow = saveDocument(low);
  const beforeHigh = saveDocument(high);
  const left = slot('A', low, positionsFor(0.025));
  const right = slot('B', high, positionsFor(0.04));
  const delta = diffSlots(left, right);
  assert.equal(delta.height.displayDelta, 15);
  assert.equal(delta.height.displayUnit, 'mm');
  assert.equal(delta.height.symbol, 'Δ');
  assert.match(delta.height.text, /15 mm/);
  assert.match(delta.height.text, /高度/);
  assert.equal(delta.span.displayDelta, 0);
  assert.equal(delta.span.zero, true);
  assert.match(delta.span.text, /跨度相同/);
  assert.equal(delta.angle.displayDelta, 0);
  assert.match(delta.angle.text, /角度相同/);
  assert.equal(delta.falseFromCamera, false);
  assert.equal(delta.scientificStatus, 'unvalidated');
  const samePositions = positionsFor(0.025);
  const again = slot('B', low, samePositions);
  const zero = diffSlots(left, again);
  assert.equal(zero.zero, true);
  assert.equal(zero.height.displayDelta, 0);
  assert.equal(zero.span.displayDelta, 0);
  assert.equal(zero.angle.displayDelta, 0);
  assert.equal(zero.geometryMaxM, 0);
  assert.equal(zero.falseFromCamera, false);
  assert.equal(saveDocument(low), beforeLow);
  assert.equal(saveDocument(high), beforeHigh);
});

test('identical geometry under two camera matrices is not a design difference', () => {
  const design = positionsFor(0.025);
  const cameraA = new THREE.Matrix4().makeTranslation(4, -6, 1.5).multiply(new THREE.Matrix4().makeRotationZ(0.4));
  const cameraB = new THREE.Matrix4().lookAt(new THREE.Vector3(5.2, -3.4, 2.2), new THREE.Vector3(0.4, 0, 0.7), new THREE.Vector3(0, 0, 1));
  const movedA = transform(design, cameraA);
  const movedB = transform(design, cameraB);
  assert.ok(geometryResidualM(movedA, movedB, null, null) > 1e-3);
  assert.equal(geometryResidualM(movedA, movedB, cameraA.elements, cameraB.elements), 0);
  assert.equal(geometryResidualM(design, design, null, null), 0);
  assert.throws(() => geometryResidualM(design, design, new THREE.Matrix4().makeScale(0, 0, 0).elements, null), (error: unknown) => error instanceof CompareRefusal && error.code === 'incomplete');
});

test('mismatched identity is refused and does not replace the open comparison or the design', () => {
  const low = lipDocument(0.025);
  const high = lipDocument(0.04);
  const foreign = lipDocument(0.04, 'other-body');
  const before = saveDocument(low);
  const review = createCompareReview();
  review.setSlot(slot('A', low));
  review.setSlot(slot('B', high));
  const measures = review.compare('A', 'B');
  const view = review.viewState();
  review.setSlot(slot('B', foreign));
  assert.throws(() => review.compare('A', 'B'), (error: unknown) => error instanceof CompareRefusal && error.code === 'identity-mismatch');
  assert.equal(review.measuresState(), measures);
  assert.equal(review.viewState(), view);
  assert.throws(() => review.setLayout('side-by-side'), (error: unknown) => error instanceof CompareRefusal && error.code === 'identity-mismatch');
  assert.equal(review.layoutMode(), 'single');
  const revision = headRevision(low);
  const forged: DesignRevision = {...revision, contentIdentity: headRevision(high).contentIdentity};
  assert.throws(() => diffSlots(slot('A', low), slotFromRevision('B', low.originalId, forged, FEATURE)), (error: unknown) => error instanceof CompareRefusal && error.code === 'identity-mismatch');
  const feature = revision.features[0];
  assert.ok(feature);
  const badUnit: DesignRevision = {
    ...revision,
    features: [{
      ...feature,
      parameters: {...feature.parameters, heightM: {value: 25, unit: 'mm' as 'm'}},
    }],
  };
  assert.throws(() => slotFromRevision('A', low.originalId, badUnit, FEATURE), (error: unknown) => error instanceof CompareRefusal && error.code === 'unit-mismatch');
  assert.equal(saveDocument(low), before);
  review.dispose();
});

test('old async results stay isolated and a mismatched async identity is refused', async () => {
  const low = lipDocument(0.025);
  const high = lipDocument(0.04);
  const review = createCompareReview();
  review.setView({...review.viewState(), camera: {...review.viewState().camera, x: 9, y: -1, z: 4}, scale: 1.5});
  const view = review.viewState();
  const slot40 = slot('A', high, positionsFor(0.04));
  const slot25 = slot('A', low, positionsFor(0.025));
  const token = review.beginAsync({slotId: 'A', originalId: high.originalId, featureId: FEATURE, partId: PART});
  const late = review.settleWhen(token, Promise.resolve(slot25));
  review.setSlot(slot40);
  const isolated = await late;
  assert.equal(isolated.applied, false);
  assert.equal(isolated.isolated, true);
  assert.equal(review.slot('A')?.binding.contentIdentity, slot40.binding.contentIdentity);
  assert.equal(review.viewState(), view);
  assert.equal(review.panes().left.x, 9);
  assert.equal(review.panes().camerasMatch, true);
  const kept = review.geometryId('A');
  const again = review.beginAsync({slotId: 'A', originalId: high.originalId, featureId: FEATURE, partId: PART});
  const applied = await review.settleWhen(again, Promise.resolve(slot('A', high, positionsFor(0.04))));
  assert.equal(applied.applied, true);
  assert.equal(applied.isolated, false);
  assert.equal(review.viewState(), view);
  assert.notEqual(review.geometryId('A'), kept);
  const mismatch = review.beginAsync({slotId: 'A', originalId: 'other-body', featureId: FEATURE, partId: PART});
  await assert.rejects(() => review.settleWhen(mismatch, Promise.resolve(slot25)), (error: unknown) => error instanceof CompareRefusal && error.code === 'identity-mismatch');
  assert.equal(review.slot('A')?.binding.originalId, high.originalId);
  assert.equal(review.viewState(), view);
  review.dispose();
});

test('switching versions keeps the shared view and destroys replaced parts', () => {
  const host = createHeadlessCompareHost();
  const review = createCompareReview({root: host, reducedMotion: true});
  const low = lipDocument(0.025);
  const high = lipDocument(0.04);
  const original = lipDocument(0.02);
  review.setSlot(slot('original', original, positionsFor(0.02)));
  review.setSlot(slot('A', low, positionsFor(0.025)));
  review.setSlot(slot('B', high, positionsFor(0.04)));
  review.setSlot(slot('C', low, positionsFor(0.025)));
  review.setView({
    ...review.viewState(),
    camera: {...review.viewState().camera, x: 7, y: -5, z: 2},
    scale: 2,
    section: {axis: 2, offsetM: 0.3, retainPositive: true},
    clip: {near: 0.2, far: 80},
  });
  const view = review.viewState();
  const before = review.designPositions('A');
  review.show('original');
  review.show('A');
  review.show('B');
  review.show('C');
  review.setLayout('side-by-side');
  review.setLayout('overlay');
  assert.equal(review.viewState(), view);
  assert.equal(review.panes().left.x, 7);
  assert.equal(review.panes().right.x, 7);
  assert.equal(review.panes().left.near, 0.2);
  assert.equal(review.panes().right.far, 80);
  assert.equal(review.panes().left.aspect, review.panes().right.aspect);
  assert.equal(review.panes().camerasMatch, true);
  assert.equal(review.panes().contentScale, 2);
  assert.equal(review.panes().sectionConstant, -0.3);
  assert.equal(review.panes().sharedClipPlane, true);
  assert.deepEqual(review.panes().contentPosition, [0, 0, 0]);
  assert.deepEqual(review.panes().slotPositions.A, [0, 0, 0]);
  assert.deepEqual(review.panes().slotPositions.B, [0, 0, 0]);
  assert.deepEqual(review.designPositions('A'), before);
  review.setLayout('side-by-side');
  const side = review.panes();
  assert.equal(side.left.viewport.width, side.right.viewport.x);
  assert.notEqual(side.left.viewport.x, side.right.viewport.x);
  assert.deepEqual(side.slotPositions.A, [0, 0, 0]);
  assert.deepEqual(side.slotPositions.B, [0, 0, 0]);
  assert.equal(side.camerasMatch, true);
  review.setLayout('overlay');
  assert.deepEqual(review.panes().left.viewport, review.panes().right.viewport);
  const first = review.geometryId('A');
  assert.ok(first);
  for (let index = 0; index < 29; index += 1) review.setSlot(slot('A', low, positionsFor(0.025)));
  assert.equal(review.resources().liveMeshes, 4);
  assert.equal(review.resources().disposedGeometries, 29);
  assert.equal(review.resources().partListeners, 4);
  assert.ok(review.disposedGeometryIds().includes(first));
  assert.notEqual(review.geometryId('A'), first);
  assert.equal(review.viewState(), view);
  const listeners = review.listenerCount();
  review.dispose();
  assert.equal(review.resources().liveMeshes, 0);
  assert.equal(review.resources().partListeners, 0);
  assert.equal(review.resources().renderer, 'none');
  assert.equal(review.listenerCount(), 0);
  assert.ok(listeners > 0);
  assert.throws(() => review.setSlot(slot('A', low)), (error: unknown) => error instanceof CompareRefusal && error.code === 'released');
});

test('shared panes, keyboard, reduced motion, and anomaly location stay on the mounts', () => {
  const host = createHeadlessCompareHost();
  const jumps: string[] = [];
  let selectionListener: ((detail: {featureId: string | null; partId: string | null}) => void) | null = null;
  let chooseCalls = 0;
  const hooks: CompareHooks = {
    subscribeSelection(listener) {
      selectionListener = listener as (detail: {featureId: string | null; partId: string | null}) => void;
      return () => { selectionListener = null; };
    },
    subscribeVersion(listener) {
      listener({label: 'A', revisionId: 'ignored', contentIdentity: 'ignored', headRevisionId: 'ignored', scientificStatus: 'unvalidated'});
      return () => undefined;
    },
    jumpToCheck(checkId) {
      jumps.push(checkId);
      selectionListener?.({featureId: FEATURE, partId: PART});
    },
    chooseCandidate() { chooseCalls += 1; },
  };
  const review = createCompareReview({root: host, hooks, reducedMotion: true});
  const low = lipDocument(0.025);
  const high = lipDocument(0.04);
  const before = saveDocument(low);
  review.setSlot(slot('A', low, positionsFor(0.025)));
  review.setSlot(slot('B', high, positionsFor(0.04)));
  review.setLayout('side-by-side');
  const view = review.viewState();
  assert.equal(review.motion().reduced, true);
  assert.equal(review.motion().damping, false);
  assert.equal(review.motion().transition, 'none');
  const readout = host.root.querySelector('[data-compare-role="readout"]');
  assert.ok(readout);
  assert.match(readout.textContent, /减弱动效：开/);
  assert.match(readout.textContent, /unvalidated/);
  const split = host.root.querySelector('[data-compare-role="split"]');
  assert.ok(split);
  assert.equal(split.getAttribute('role'), 'slider');
  const right = dispatch(split, 'keydown', {key: 'ArrowRight'});
  assert.equal(right.defaultPrevented, true);
  assert.equal(review.splitValue(), 0.55);
  assert.equal(review.viewState(), view);
  const candidate = host.root.querySelector('[data-compare-slot="A"]');
  assert.ok(candidate);
  assert.match(candidate.textContent, /高度 25 mm/);
  dispatch(candidate, 'keydown', {key: 'ArrowDown'});
  assert.equal(review.viewState(), view);
  assert.equal(chooseCalls, 0);
  const down = host.root.querySelector('[data-compare-role="split"]');
  assert.ok(down);
  dispatch(down, 'pointerdown', {clientX: 600});
  const panel = host.root.querySelector('[data-compare-root="true"]');
  assert.ok(panel);
  dispatch(panel, 'pointermove', {clientX: 160});
  dispatch(panel, 'pointerup');
  assert.equal(review.splitValue(), 0.2);
  assert.equal(review.panes().left.viewport.width, review.panes().right.viewport.x);
  assert.deepEqual(review.panes().slotPositions.A, [0, 0, 0]);
  const head = headRevision(low);
  const leftProposal = proposal(low, {
    id: 'A',
    changes: [
      {id: 'height', featureId: FEATURE, partId: PART, parameter: 'heightM', value: 0.025, unit: 'm', role: 'shape', assurance: 'assumption'},
      {id: 'span', featureId: FEATURE, partId: PART, parameter: 'spanM', value: 1.2, unit: 'm', role: 'shape', assurance: 'assumption'},
    ],
  });
  const rightProposal = proposal(low, {
    id: 'B',
    changes: [
      {id: 'height', featureId: FEATURE, partId: PART, parameter: 'heightM', value: 0.04, unit: 'm', role: 'shape', assurance: 'assumption'},
      {id: 'span', featureId: FEATURE, partId: PART, parameter: 'spanM', value: 1.3, unit: 'm', role: 'shape', assurance: 'assumption'},
    ],
  });
  const session = sealed(low, leftProposal, rightProposal);
  const comparison = compareProposals(session, low, {holderId: 'designer', lockToken: 'edit-lock'});
  const anomalies = review.setReview(comparison, session.proposals);
  assert.deepEqual(anomalies.map(item => item.parameter), comparison.diffs.map(item => item.parameter));
  assert.equal(anomalies.length, 2);
  assert.equal(anomalies[0]?.verdict, 'conflict');
  assert.equal(anomalies[0]?.symbol, '≠');
  assert.match(anomalies[0]?.text ?? '', /冲突/);
  assert.equal(anomalies[1]?.partId, PART);
  const button = host.root.querySelector('[data-compare-anomaly="1:spanM"]');
  assert.ok(button);
  dispatch(button, 'keydown', {key: 'Enter'});
  assert.equal(review.selection()?.featureId, FEATURE);
  assert.equal(review.selection()?.partId, PART);
  assert.equal(review.selection()?.parameter, 'spanM');
  assert.equal(jumps.at(-1), 'spanM');
  assert.equal(review.selectedSlot('A'), true);
  assert.equal(review.selectedSlot('B'), true);
  assert.equal(saveDocument(low), before);
  assert.equal(head.contentIdentity, headRevision(low).contentIdentity);
  const kept = host.root.querySelector('[data-keep="compare"]');
  assert.equal(kept?.textContent, 'keep-compare');
  const compareMount = host.root.querySelector('#studio-mount-compare');
  assert.equal(compareMount?.querySelector('[data-studio-placeholder="g5"]'), null);
  const requirements = host.root.querySelector('#studio-mount-requirements');
  assert.equal(requirements?.querySelector('[data-studio-placeholder="g5"]')?.textContent, '需求占位');
  review.dispose();
  assert.equal(selectionListener, null);
});

test('mass input, unknown evidence, and not-applicable review items name the next evidence in text', () => {
  const low = lipDocument(0.025);
  const high = lipDocument(0.04);
  const leftReport = screen(headRevision(low), '0.3');
  const rightReport = screen(headRevision(high), '0');
  const review = createCompareReview({reducedMotion: false});
  review.setSlot(slot('A', low));
  review.setSlot(slot('B', high));
  const rows = review.setChecks('A', leftReport, 'B', rightReport);
  const mass = rows.find(item => item.id === 'check:mass');
  const fastenerRow = rows.find(item => item.id === 'input:fastener');
  const clearance = rows.find(item => item.id === 'check:tailgate-clearance');
  const aero = rows.find(item => item.id === 'check:aero');
  assert.ok(mass);
  assert.equal(mass.delta, '-0.3');
  assert.match(mass.text, /质量/);
  assert.match(mass.text, /-0\.3/);
  assert.equal(formatDisplayDecimal('3.004', 2), '3.00');
  assert.equal(formatDisplayDecimal('2.996', 2), '3.00');
  assert.notEqual(exactMassDelta('2.996', '3.004'), '0');
  assert.ok(fastenerRow);
  assert.equal(fastenerRow.symbol, 'Δ');
  assert.match(fastenerRow.text, /安装件/);
  assert.match(fastenerRow.text, /0\.3/);
  assert.ok(clearance);
  assert.match(clearance.text, /未知/);
  assert.match(clearance.text, /\?/);
  assert.ok(clearance.nextEvidence?.includes(REQUIRED_EVIDENCE.hingeTrajectory));
  assert.ok(aero);
  assert.match(aero.text, /未知/);
  assert.ok(aero.nextEvidence?.includes(REQUIRED_EVIDENCE.sameConfigurationAero));
  const previous = review.evidenceState();
  assert.throws(() => review.setChecks('A', leftReport, 'B', leftReport), (error: unknown) => error instanceof CompareRefusal && error.code === 'identity-mismatch');
  assert.equal(review.evidenceState(), previous);
  const gapLeft = proposal(low, {id: 'A', evidence: [], missing: [{id: 'mass', item: '质量未知'}]});
  const gapRight = proposal(low, {id: 'B', evidence: [], missing: [{id: 'mass', item: '质量未知'}]});
  const gap = compareProposals(sealed(low, gapLeft, gapRight), low, null);
  const gapRows = walkReviewItems(gap, [gapLeft, gapRight]);
  assert.equal(gapRows[0]?.verdict, 'evidence-gap');
  assert.match(gapRows[0]?.text ?? '', /未知/);
  assert.match(gapRows[0]?.nextEvidence ?? '', /质量未知/);
  const parked = 'parked';
  const leftParked = proposal(low, {
    id: 'A',
    conditionId: parked,
    evidence: [{id: 'e1', ref: 'local:e1', contentIdentity: headRevision(low).contentIdentity, featureId: FEATURE, conditionId: parked}],
    suggestion: {id: 'gap', text: '核对尾门开合间隙', featureId: FEATURE, conditionId: parked},
  });
  const rightParked = proposal(low, {
    id: 'B',
    conditionId: parked,
    changes: [{id: 'height', featureId: FEATURE, partId: PART, parameter: 'heightM', value: 0.04, unit: 'm', role: 'shape', assurance: 'assumption'}],
    evidence: [{id: 'e1', ref: 'local:e1', contentIdentity: headRevision(low).contentIdentity, featureId: FEATURE, conditionId: parked}],
    suggestion: {id: 'gap', text: '核对尾门开合间隙', featureId: FEATURE, conditionId: parked},
  });
  const incomparable = compareProposals(sealed(low, leftParked, rightParked, CONDITION), low, null);
  const na = walkReviewItems(incomparable, [leftParked, rightParked]);
  assert.equal(na[0]?.applicability, 'not-applicable');
  assert.equal(na[0]?.symbol, '—');
  assert.match(na[0]?.text ?? '', /不适用/);
  assert.equal(na[0]?.nextEvidence, NEXT_EVIDENCE.incomparable);
  const millimetre = proposal(low, {
    id: 'B',
    changes: [{id: 'height', featureId: FEATURE, partId: PART, parameter: 'heightM', value: 40, unit: 'mm', role: 'shape', assurance: 'assumption'}],
  });
  const units = compareProposals(sealed(low, proposal(low, {id: 'A'}), millimetre), low, null);
  const unitRows = walkReviewItems(units, [proposal(low, {id: 'A'}), millimetre]);
  const heightRow = unitRows.find(item => item.parameter === 'heightM');
  assert.equal(heightRow?.applicability, 'not-applicable');
  assert.equal(heightRow?.nextEvidence, NEXT_EVIDENCE.units);
  assert.match(heightRow?.text ?? '', /不换算/);
  assert.doesNotMatch(heightRow?.text ?? '', /相差 15/);
  review.dispose();
});

test('real WebGL visual acceptance stays separate from the offline state tests', () => {
  const plan = visualAcceptance();
  const review = createCompareReview();
  assert.equal(review.resources().renderer, 'none');
  assert.equal(review.visualStatus().status, plan.status);
  if (!process.env.DISPLAY) {
    assert.equal(plan.status, 'NOT_RUN');
    if (plan.status === 'NOT_RUN') assert.match(plan.reason, /DISPLAY is unset/);
  } else {
    assert.equal(plan.status, 'READY');
  }
  const source = [
    readFileSync(new URL('../src/studio-design/compare.ts', import.meta.url), 'utf8'),
    readFileSync(new URL('../src/studio-design/compare-scene.ts', import.meta.url), 'utf8'),
    readFileSync(new URL('../src/studio-design/compare-diff.ts', import.meta.url), 'utf8'),
  ].join('\n');
  assert.doesNotMatch(source, /from '\.\/connect\.ts'/);
  assert.doesNotMatch(source, /from '\.\/editor\.ts'/);
  assert.doesNotMatch(source, /chooseCandidate\(/);
  assert.doesNotMatch(source, /confirmChoice\(/);
  assert.doesNotMatch(source, /validateLipScalars\(/);
  assert.match(COMPARE_INTERFACE_NOTES.join('\n'), /chooseCandidate/);
  assert.match(COMPARE_INTERFACE_NOTES.join('\n'), /checkFields/);
  assert.match(COMPARE_INTERFACE_NOTES.join('\n'), /partId/);
  assert.match(COMPARE_INTERFACE_NOTES.join('\n'), /not-applicable/);
  assert.match(COMPARE_INTERFACE_NOTES.join('\n'), /0\.05/);
  review.dispose();
});
