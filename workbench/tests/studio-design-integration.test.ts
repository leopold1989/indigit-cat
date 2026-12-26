import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {connectManualStudio} from '../src/studio-design/connect.ts';
import {EditorRefusal} from '../src/studio-design/editor.ts';
import {openComparedCandidate, runFirstIntegration} from '../src/studio-design/integration.ts';
import {LIP_BODY_ID, LIP_ENGINEERING_BODY_ID} from '../src/studio-design/lip-basis.ts';
import {createSession, reduceSession, requestPose} from '../src/studio-session.ts';

import {studioEvidenceDir} from './studio-evidence-dir.mjs';

const evidenceDir = studioEvidenceDir('G11');

test('a compare slot does not create a missing revision', () => {
  const studio = connectManualStudio();
  assert.equal(studio.integration, null);
  assert.equal(openComparedCandidate(studio.editor, 'A'), 'withheld');
  assert.equal(openComparedCandidate(studio.editor, 'C'), 'withheld');
  assert.equal(studio.editor.document.revisions.length, 1);
  assert.equal(studio.editor.document.scientificStatus, 'unvalidated');
  studio.dispose();
});

test('the first candidate composes rear selection, A/B, one objection, C, evidence, and the offline packet', async () => {
  const studio = connectManualStudio();
  const report = await runFirstIntegration(studio.editor);
  assert.equal(report.requestAccepted, true);
  assert.equal(report.selectedRear, true);
  assert.equal(report.boundToOriginalRear, true);
  assert.equal(report.acceptance, 'original-body');
  assert.equal(report.originalId, LIP_BODY_ID);
  assert.equal(report.engineeringBodyId, LIP_ENGINEERING_BODY_ID);
  assert.equal(report.editable.original && report.editable.A && report.editable.B, true);
  assert.equal(report.sameView, true);
  assert.equal(report.camerasMatch, true);
  assert.equal(report.cameraRotationKeepsMeasures, true);
  assert.equal(report.objection.count, 1);
  assert.match(report.objection.text, /不能平均/);
  assert.equal(report.conflictRejected.code, 'conflict-unresolved');
  assert.equal(report.conflictRejected.documentUnchanged, true);
  assert.equal(report.approved.label, 'C');
  assert.equal(report.approved.explicit, true);
  assert.equal(report.approved.heightM, 0.025);
  assert.equal(report.approved.spanM, 1.2);
  assert.equal(report.sourceOpens, true);
  assert.equal(report.undoRedoReopen, true);
  assert.equal(report.dimensionInvalidates.code, 'geometry-changed');
  assert.equal(report.cameraKeepsEvidence, true);
  assert.equal(report.mass.status, 'computable');
  assert.equal(report.mass.number, '3');
  assert.equal(report.mass.unit, 'kg');
  assert.match(report.mass.basis, /安装件/);
  assert.match(report.mass.basis, /≤ 3 kg/);
  assert.equal(report.massConstraint.status, 'met');
  assert.equal(report.clearance.status, 'unknown');
  assert.equal(report.clearance.number, null);
  assert.equal(report.drag.status, 'unknown');
  assert.equal(report.drag.number, null);
  assert.equal(report.packet.consistent, true);
  assert.equal(report.packet.identityProven, false);
  assert.equal(report.packet.physicalTruthProven, false);
  assert.equal(report.packet.tamperedCode, 'tampered-row');
  assert.equal(report.noHost.directEdit, true);
  assert.equal(report.noHost.sent, false);
  assert.equal(report.noHost.dualStart, 'disconnected');
  assert.equal(report.chooseCandidateWiring.missingA, 'withheld');
  assert.equal(report.chooseCandidateWiring.existingC, 'selected');
  assert.equal(report.scientificValidation, 'unvalidated');
  assert.equal(report.humanTrial, 'NOT_RUN');
  assert.equal(report.realDualModel, 'NOT_RUN');
  assert.equal(report.offlineStandIn, true);
  assert.equal(report.nativeDisplay, 'NOT_RUN');
  assert.equal(report.studyIdentity, 'N/A');
  assert.equal(report.kept.lampArea, 'kept-request-not-measured');
  if (!process.env.DISPLAY) assert.equal(report.visual.status, 'NOT_RUN');
  assert.equal(studio.editor.document.scientificStatus, 'unvalidated');
  const labels = studio.editor.document.revisions.map(revision => revision.label);
  assert.deepEqual(labels, ['baseline', 'A', 'B', 'C', 'e1']);
  mkdirSync(evidenceDir, {recursive: true});
  writeFileSync(`${evidenceDir}/integration-report.json`, JSON.stringify({
    ...report,
    limits: {
      nativeDisplay: 'NOT_RUN',
      humanTrial: 'NOT_RUN',
      realDualModel: 'NOT_RUN',
      scientificValidation: 'unvalidated',
      note: 'The offline lane handlers are a stand-in. They are not the studio mesh and they are not scientific acceptance.',
    },
  }, null, 2));
  studio.dispose();
});

test('a wrong body identity is refused and the studio session still separates hood from the engine', () => {
  const studio = connectManualStudio();
  studio.editor.lock();
  const before = studio.editor.document.originalId;
  assert.throws(() => studio.editor.acceptOriginalBody({engineeringBodyId: 'other-body'}), (error: unknown) => {
    assert.ok(error instanceof EditorRefusal);
    assert.equal(error.code, 'identity');
    return true;
  });
  assert.equal(studio.editor.document.originalId, before);
  assert.match(studio.editor.diagnosticText, /拒绝绑定/);
  studio.dispose();

  const body = reduceSession(createSession(), {type: 'hood', degrees: 65});
  assert.equal(requestPose(body.pose).object, 'body');
  assert.equal(requestPose(body.pose).hoodDeg, 65);
  assert.equal(requestPose(body.pose).mode, 0);
  const engine = reduceSession(reduceSession(body, {type: 'object', object: 'engine'}), {type: 'mode', mode: 2});
  assert.equal(requestPose(engine.pose).object, 'engine');
  assert.equal(requestPose(engine.pose).mode, 2);
  assert.equal(requestPose(engine.pose).hoodDeg, 0);
  const failed = reduceSession(createSession(), {type: 'fail', message: '显示导出失败。上一幅有效画面仍保留。'});
  assert.equal(failed.error, '显示导出失败。上一幅有效画面仍保留。');
  assert.equal(failed.playing, false);
});

test('compare still does not call chooseCandidate; the composition entry does', () => {
  const compare = readFileSync(new URL('../src/studio-design/compare.ts', import.meta.url), 'utf8');
  const integration = readFileSync(new URL('../src/studio-design/integration.ts', import.meta.url), 'utf8');
  const connect = readFileSync(new URL('../src/studio-design/connect.ts', import.meta.url), 'utf8');
  assert.doesNotMatch(compare, /chooseCandidate\(/);
  assert.match(integration, /openComparedCandidate/);
  assert.match(integration, /editor\.chooseCandidate\(label\)/);
  assert.match(connect, /mountStudioIntegration/);
  assert.doesNotMatch(connect, /G8 calls that hook/);
});
