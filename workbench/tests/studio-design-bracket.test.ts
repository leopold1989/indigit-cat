import assert from 'node:assert/strict';
import {mkdir, writeFile} from 'node:fs/promises';
import test from 'node:test';
import {canonicalJson, printReviewPacket, recheckReviewPacket, sha256Utf8} from '../src/studio-design/packet.ts';
import {PacketInputError} from '../src/studio-design/packet.ts';
import {geometryResidualM} from '../src/studio-design/compare-diff.ts';
import {LIP_BODY_ID, LIP_ENGINEERING_BODY_ID} from '../src/studio-design/lip-basis.ts';
import {DesignEditor, EditorRefusal} from '../src/studio-design/editor.ts';
import {DesignInputError, headRevision, parameterOf, saveDocument} from '../src/studio-design/revision.ts';
import {replayProposal} from '../src/studio-design/review.ts';
import {acquireLock} from '../src/studio-design/revision.ts';
import {
  BRACKET_BASELINE_SCALARS,
  BRACKET_FEATURE_ID,
  BRACKET_FEASIBLE_SCALARS,
  BRACKET_INTERFERING_SCALARS,
  BRACKET_KEEP_OUT,
  BRACKET_MIN_FILLET_M,
  BRACKET_ORIGINAL_ID,
  BracketRefusal,
  bindBracketDisplay,
  buildBracketDisplay,
  buildBracketMesh,
  inspectBracket,
  parameterThatBreaks,
} from '../src/studio-design/bracket.ts';
import type {BracketScalars, Vec3} from '../src/studio-design/bracket.ts';
import {
  bracketDemoEvidence,
  createBracketDocument,
  deliverStaleBracketReply,
  editBracket,
  matchBracketPacket,
  runBracketStudio,
} from '../src/studio-design/bracket-example.ts';
import {connectManualStudio, selectStudioExample} from '../src/studio-design/connect.ts';

import {studioEvidenceDir} from './studio-evidence-dir.mjs';

const evidenceDir = studioEvidenceDir('G12');

function refusal(code: string): (error: unknown) => boolean {
  return error => error instanceof BracketRefusal && error.code === code;
}

function designError(code: string): (error: unknown) => boolean {
  return error => error instanceof DesignInputError && error.code === code;
}

function sectionPoint(positions: Float64Array, index: number): Vec3 {
  const x = positions[index * 3];
  const y = positions[index * 3 + 1];
  const z = positions[index * 3 + 2];
  assert.ok(x !== undefined && y !== undefined && z !== undefined);
  return [x, y, z];
}

test('the bracket datum is original, located in metres, and is not the car', () => {
  const display = buildBracketDisplay(BRACKET_BASELINE_SCALARS);
  assert.equal(display.units, 'm');
  assert.equal(display.datum.originalId, BRACKET_ORIGINAL_ID);
  assert.notEqual(display.datum.originalId, LIP_BODY_ID);
  assert.deepEqual(display.datum.originM, [0, 0, 0]);
  assert.equal(display.datum.frame.includes('RH_X_FORWARD'), true);
  assert.equal(display.material.map, null);
  assert.equal(display.scientificStatus, 'unvalidated');
  assert.equal(display.mesh.userData.owner, 'fixtureMount');
  assert.throws(() => bindBracketDisplay({originalId: LIP_BODY_ID, trust: 'copied-car', units: 'm'}, BRACKET_BASELINE_SCALARS), refusal('untrusted-datum'));
  display.release();
  assert.throws(() => display.resize(BRACKET_FEASIBLE_SCALARS), refusal('released'));
});

test('a feasible bracket has an open section, stable normals, and a fillet of at least 0.5 mm', () => {
  const mesh = buildBracketMesh(BRACKET_FEASIBLE_SCALARS);
  const inspection = inspectBracket(mesh);
  assert.equal(inspection.feasible, true);
  assert.equal(inspection.collision, null);
  assert.equal(inspection.sectionClear, true);
  assert.equal(inspection.units, 'm');
  assert.equal(inspection.materialStress, null);
  assert.equal(inspection.massKg, null);
  assert.equal(inspection.certification, 'not-claimed');
  assert.ok(mesh.filletRadiusM >= BRACKET_MIN_FILLET_M);
  assert.ok(Math.abs(mesh.filletRadiusM - BRACKET_FEASIBLE_SCALARS.filletM) < 1e-6);
  assert.ok(mesh.rimFilletRadiusM >= BRACKET_MIN_FILLET_M);
  assert.ok(mesh.maxNormalJumpRad > 0.2 && mesh.maxNormalJumpRad < 0.5);
  const spacing = Math.abs(inspection.holeCentersM[1][1] - inspection.holeCentersM[0][1]);
  assert.ok(Math.abs(spacing - BRACKET_FEASIBLE_SCALARS.spacingM) < 1e-6);
  assert.ok(Math.abs(inspection.holeCentersM[0][0]) < 1e-6);
  assert.ok(Math.abs(inspection.envelopeM.max[0] - BRACKET_FEASIBLE_SCALARS.outlineM) < 1e-6);
  assert.ok(Math.abs(inspection.envelopeM.max[2] - BRACKET_FEASIBLE_SCALARS.thicknessM / 2) < 1e-6);
  assert.ok(inspection.envelopeM.max[0] < BRACKET_KEEP_OUT.minM[0]);
  const loop = mesh.sectionIndices.map(index => sectionPoint(mesh.positions, index));
  assert.ok(loop.length >= 12);
  let area = 0;
  for (let i = 0; i < loop.length; i += 1) {
    const a = loop[i];
    const b = loop[(i + 1) % loop.length];
    assert.ok(a && b);
    assert.ok(Math.abs(a[1]) < 1e-8);
    assert.ok(Math.hypot(a[0] - b[0], a[2] - b[2]) < 0.02);
    area += a[0] * b[2] - b[0] * a[2];
  }
  assert.ok(Math.abs(area) > 1e-6);
  const again = buildBracketMesh(BRACKET_FEASIBLE_SCALARS);
  assert.equal(geometryResidualM(mesh.positions, again.positions, null, null), 0);
});

test('one layout is feasible and one interferes at the +X face when outlineM grows', () => {
  const clear = inspectBracket(buildBracketMesh(BRACKET_FEASIBLE_SCALARS));
  const blocked = inspectBracket(buildBracketMesh(BRACKET_INTERFERING_SCALARS));
  assert.equal(clear.feasible, true);
  assert.equal(blocked.feasible, false);
  assert.equal(blocked.collision?.location, 'plate:+X ∩ keep-out-boss');
  assert.equal(parameterThatBreaks(BRACKET_FEASIBLE_SCALARS, BRACKET_INTERFERING_SCALARS), 'outlineM');
  assert.ok(blocked.collision && blocked.collision.overlapM.min[0] <= blocked.collision.witnessM[0]);
  assert.equal(blocked.materialStress, null);
  assert.equal(JSON.stringify(blocked).includes('MPa'), false);
  const delta = geometryResidualM(
    buildBracketMesh(BRACKET_FEASIBLE_SCALARS).positions,
    buildBracketMesh(BRACKET_INTERFERING_SCALARS).positions,
    null,
    null,
  );
  assert.ok(delta > 0.001);
});

test('holes near the boundary, an invalid thickness, and a locked edit leave the record unchanged', () => {
  const locked = acquireLock(createBracketDocument(), 'designer', 'edit-lock');
  const before = saveDocument(locked);
  const near: BracketScalars = {...BRACKET_BASELINE_SCALARS, spacingM: 0.088};
  assert.throws(() => editBracket(locked, 'Edge', near, '孔靠近板边。'), error => {
    return error instanceof BracketRefusal && error.code === 'hole-near-boundary' && error.parameter === 'spacingM' && error.location === 'hole:+Y ∩ plate:+Y';
  });
  const thin: BracketScalars = {...BRACKET_BASELINE_SCALARS, thicknessM: 0.0015};
  assert.throws(() => editBracket(locked, 'Thin', thin, '圆角放不下。'), refusal('invalid-thickness'));
  const negative: BracketScalars = {...BRACKET_BASELINE_SCALARS, thicknessM: -0.002};
  assert.throws(() => editBracket(locked, 'Neg', negative, '负板厚。'), refusal('invalid-thickness'));
  const missing: BracketScalars = {...BRACKET_BASELINE_SCALARS, thicknessM: Number.NaN};
  assert.throws(() => editBracket(locked, 'Nan', missing, '非有限板厚。'), refusal('non-finite'));
  const sharp: BracketScalars = {...BRACKET_BASELINE_SCALARS, filletM: 0.0004};
  assert.throws(() => editBracket(locked, 'Sharp', sharp, '圆角小于 0.5 mm。'), refusal('invalid-fillet'));
  const heavy: BracketScalars = {...BRACKET_BASELINE_SCALARS, thicknessM: 0.05};
  assert.throws(() => editBracket(locked, 'Heavy', heavy, '超过登记板厚。'), designError('out-of-range'));
  assert.equal(saveDocument(locked), before);

  const unlocked = createBracketDocument();
  const open = saveDocument(unlocked);
  assert.throws(() => editBracket(unlocked, 'Z', BRACKET_FEASIBLE_SCALARS, '没有锁。'), designError('lock-required'));
  assert.equal(saveDocument(unlocked), open);

  const foreign = acquireLock(createBracketDocument(), 'other', 'other-lock');
  const held = saveDocument(foreign);
  assert.throws(() => editBracket(foreign, 'Z', BRACKET_FEASIBLE_SCALARS, '锁被占用。'), designError('lock-conflict'));
  assert.equal(saveDocument(foreign), held);
});

test('the same studio edits, compares, approves, and exports the bracket without borrowing the car', async () => {
  const report = await runBracketStudio();
  assert.equal(report.objectKind, 'mount-bracket');
  assert.equal(report.originalId, BRACKET_ORIGINAL_ID);
  assert.notEqual(report.originalId, report.carOriginalId);
  assert.equal(report.identitiesIsolated, true);
  assert.equal(report.units, 'm');
  assert.equal(report.scientificValidation, 'unvalidated');
  assert.equal(report.humanTrial, 'NOT_RUN');
  assert.equal(report.realDualModel, 'NOT_RUN');
  assert.equal(report.nativeDisplay, 'NOT_RUN');
  assert.equal(report.offlineStandIn, true);
  assert.equal(report.materialStress, null);
  assert.equal(report.massKg, null);
  assert.equal(report.studyIdentity, 'N/A');
  if (!process.env.DISPLAY) assert.equal(report.visual.status, 'NOT_RUN');
  assert.equal(report.feasible.feasible, true);
  assert.equal(report.interfering.feasible, false);
  assert.equal(report.interfering.parameter, 'outlineM');
  assert.equal(report.interfering.collision?.location, 'plate:+X ∩ keep-out-boss');
  assert.equal(report.approved.feasible, true);
  assert.equal(report.approvedScalars.outlineM, BRACKET_FEASIBLE_SCALARS.outlineM);
  assert.equal(report.approvedScalars.spacingM, BRACKET_FEASIBLE_SCALARS.spacingM);
  assert.equal(report.approvedScalars.thicknessM, BRACKET_INTERFERING_SCALARS.thicknessM);
  assert.notEqual(report.approvedScalars.spacingM, BRACKET_INTERFERING_SCALARS.spacingM);
  assert.notEqual(report.approvedScalars.thicknessM, BRACKET_FEASIBLE_SCALARS.thicknessM);
  assert.notEqual(report.approvedScalars.outlineM, BRACKET_INTERFERING_SCALARS.outlineM);
  assert.equal(headRevision(report.document).label, 'C');
  assert.equal(parameterOf(headRevision(report.document), BRACKET_FEATURE_ID, 'filletM').value >= BRACKET_MIN_FILLET_M, true);
  assert.ok(report.geometryDeltaM > 0);
  assert.deepEqual(report.compareGap, {code: 'incomplete', parameter: 'heightM'});
  for (const name of ['spacingM', 'thicknessM', 'outlineM']) assert.equal(report.anomalies.includes(name), true);
  assert.equal(report.parallel.mainVersionWritten, false);
  assert.equal(report.parallel.scientificValidation, 'unvalidated');
  assert.equal(report.outlineChoiceRefused, 'conflict-unresolved');
  assert.equal(report.packet.consistent, true);
  assert.equal(report.packet.identityProven, false);
  assert.equal(report.packet.physicalTruthProven, false);
  assert.equal(report.packet.sameOriginalAsCar, false);
  assert.equal(report.gaps.length >= 3, true);
  const matched = matchBracketPacket(report.packetBytes, report.document);
  assert.equal(matched.identityProven, false);
  assert.equal(matched.sameOriginal, true);
  const page = printReviewPacket(report.packetBytes);
  assert.equal(page.includes('spacingM'), true);
  assert.equal(page.includes('MPa'), false);
  assert.equal(page.includes(BRACKET_ORIGINAL_ID), true);
  assert.equal(page.includes(LIP_BODY_ID), false);

  const replay = replayProposal(report.session, report.document, report.proposals[0]);
  assert.equal(replay.accepted, false);
  assert.equal(replay.code, 'stale-revision');
  assert.equal(saveDocument(replay.document), saveDocument(report.document));
  const stale = await deliverStaleBracketReply('studio-g12-bracket-v2', {
    kind: 'mount-bracket',
    originalId: BRACKET_ORIGINAL_ID,
    scalars: report.approvedScalars,
  }, report.session.designVersion);
  assert.equal(stale.ignored.some(item => item.code === 'stale-design-version'), true);
  assert.equal(stale.slots['lane-1'].original?.summary, '新模型上的提案。');
  assert.notEqual(stale.slots['lane-1'].original?.summary, 'OLD REPLY');

  const moved = editBracket(report.document, 'D', {...report.approvedScalars, thicknessM: 0.007}, '批准之后再改板厚。');
  assert.notEqual(headRevision(moved).contentIdentity, headRevision(report.document).contentIdentity);
  assert.throws(() => matchBracketPacket(report.packetBytes, moved), refusal('identity-mismatch'));
  assert.equal(saveDocument(report.document).includes(headRevision(report.document).contentIdentity), true);

  const swapped = JSON.parse(new TextDecoder().decode(report.packetBytes)) as {body: {original: {originalId: string; headContentIdentity: string}}; digest: {value: string}};
  swapped.body.original.originalId = LIP_BODY_ID;
  swapped.digest.value = sha256Utf8(canonicalJson(swapped.body));
  const swappedBytes = new TextEncoder().encode(canonicalJson(swapped));
  const consistent = recheckReviewPacket(swappedBytes);
  assert.equal(consistent.identityProven, false);
  assert.throws(() => matchBracketPacket(swappedBytes, report.document), refusal('identity-mismatch'));
  const tampered = JSON.parse(new TextDecoder().decode(report.packetBytes)) as {body: {original: {headContentIdentity: string}}; digest: {value: string}};
  tampered.body.original.headContentIdentity = 'ab'.repeat(32);
  tampered.digest.value = sha256Utf8(canonicalJson(tampered.body));
  assert.throws(() => recheckReviewPacket(new TextEncoder().encode(canonicalJson(tampered))), error => error instanceof PacketInputError && error.code === 'tampered-row');

  const editor = new DesignEditor();
  editor.lock();
  editor.acceptOriginalBody({engineeringBodyId: LIP_ENGINEERING_BODY_ID, displayBodyId: LIP_BODY_ID});
  editor.typeDimensions({heightMm: 25});
  editor.commit();
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.025);
  assert.equal(editor.document.originalId, LIP_BODY_ID);
  assert.equal(editor.document.scientificStatus, 'unvalidated');
  const lipText = saveDocument(editor.document);
  const bracketText = saveDocument(report.document);
  assert.equal(bracketText.includes('rear-lip'), false);
  assert.equal(bracketText.includes(LIP_BODY_ID), false);
  assert.equal(lipText.includes('mount-bracket'), false);
  assert.equal(lipText.includes(BRACKET_ORIGINAL_ID), false);
  assert.throws(() => editor.reopenText(bracketText), error => error instanceof EditorRefusal && error.code === 'identity');
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.025);
  assert.throws(() => matchBracketPacket(report.packetBytes, editor.document), refusal('identity-mismatch'));
  editor.dispose();

  const studio = connectManualStudio();
  assert.equal(studio.editor.document.originalId, LIP_BODY_ID);
  assert.equal(selectStudioExample('rear-lip').id, 'rear-lip');
  assert.equal(selectStudioExample('mount-bracket').id, 'mount-bracket');
  assert.notEqual(selectStudioExample('rear-lip').originalId, selectStudioExample('mount-bracket').originalId);
  studio.dispose();

  const demo = bracketDemoEvidence(report);
  await mkdir(evidenceDir, {recursive: true});
  await writeFile(`${evidenceDir}/bracket-demo.json`, `${JSON.stringify(demo.bracket, null, 2)}\n`);
  await writeFile(`${evidenceDir}/object-kinds.json`, `${JSON.stringify(demo.objects, null, 2)}\n`);
  await writeFile(`${evidenceDir}/contract-gaps.json`, `${JSON.stringify({gaps: demo.gaps, scientificValidation: 'unvalidated'}, null, 2)}\n`);
});
