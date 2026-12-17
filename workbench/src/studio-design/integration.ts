/**
 * First /studio design candidate.
 *
 * Composes the existing revision, lip, editor, compare, review, checks, packet,
 * and host modules. It does not edit those deliveries.
 *
 * Compare still does not call chooseCandidate. This module selects an existing
 * revision when a compare slot is opened. Creating C is an explicit preview and
 * confirm, not a compare click and not editor.chooseCandidate('C').
 *
 * Local lane handlers are an offline stand-in. They are not a real dual model.
 * scientificStatus stays unvalidated.
 */

import {CompareReview} from './compare.ts';
import type {CompareHooks} from './compare.ts';
import {slotFromRevision, viewFromSnapshot, defaultCompareView, visualAcceptance} from './compare-diff.ts';
import type {CompareSlotId, VisualAcceptance} from './compare-diff.ts';
import {checkFields, screenRevision} from './checks.ts';
import type {FastenerInput, MassPartInput, ScreenInput} from './checks.ts';
import {
  MANUAL_HOLDER_ID,
  MANUAL_LOCK_TOKEN,
  REAR_FEATURE_ID,
  REAR_PART_ID,
} from './editor-contract.ts';
import type {StudioEditorHooks} from './editor-contract.ts';
import {DesignEditor} from './editor.ts';
import {createHostBoundary, HostBoundaryError} from './host.ts';
import {LIP_BODY_ID, LIP_ENGINEERING_BODY_ID} from './lip-basis.ts';
import {encodeReviewPacket, exportReviewPacket, recheckReviewPacket, sha256Utf8, canonicalJson, PacketInputError} from './packet.ts';
import {createParallelScheduler} from './parallel.ts';
import type {ParallelChallengeRequest, ParallelLaneId, ParallelLanePort} from './parallel.ts';
import {
  ReviewInputError,
  confirmChoice,
  exchange,
  openParallelReview,
  previewChoice,
} from './review.ts';
import type {ReviewChoice, ReviewSession} from './review.ts';
import {
  apply,
  headContentIdentity,
  headRevision,
  parameterOf,
  revisionByLabel,
  saveDocument,
  selectRevision,
  setView,
} from './revision.ts';
import type {DesignDocument, DesignRevision, LockAuth, Proposal} from './revision.ts';

export const STUDIO_DESIGN_REQUEST = '比较两款尾唇，含安装件 ≤3 kg，保留尾门开合与尾灯区域';
export const INTEGRATION_CONDITION = 'rear-cruise';
export const INTEGRATION_DESIGN_VERSION = 'studio-g11-lip';
export const INTEGRATION_REQUEST_ID = 'studio-g11-req';
export const HEIGHT_A_M = 0.025;
export const HEIGHT_B_M = 0.04;
export const SPAN_B_M = 1.2;
export const MASS_VOLUME_M3 = '0.001';
export const MASS_DENSITY = '2700';
export const FASTENER_MASS_KG = '0.3';

export const INTEGRATION_INTERFACE_NOTES = Object.freeze([
  'G8 fills #studio-mount-compare and #studio-mount-candidates and does not call chooseCandidate. connect.ts now selects an existing revision from a compare slot via openComparedCandidate. A missing slot, including C before explicit approval, is withheld and does not write the design.',
  'G5 chooseCandidate("C") still refuses to invent C. C is created only by previewChoice and confirmChoice. editor.ts is not edited.',
  'G8 camera snapshot has no near, far, up, or clip. The shared compare view is seeded from that snapshot and then rotated inside CompareReview. compare.ts is not edited.',
  'Lamp area is a kept request. The registered span bound stays inside the editor limit described as avoiding the lamp region. This delivery does not add a lamp measurement.',
  'Tailgate swing is a kept request. Clearance stays unknown. Hood motion is not read as tailgate clearance.',
  'Local parallel handlers are an offline stand-in. realDualModel stays NOT_RUN. Human trial stays NOT_RUN. scientificValidation stays unvalidated.',
]);

const AUTH: LockAuth = {holderId: MANUAL_HOLDER_ID, lockToken: MANUAL_LOCK_TOKEN};
const OBJECTION_TEXT = '不要把后到的高度当成结论。高度冲突必须显式拒绝，不能平均，也不能让后写的一侧生效。';

export type IntegrationReport = {
  readonly request: typeof STUDIO_DESIGN_REQUEST;
  readonly requestAccepted: true;
  readonly selectedRear: true;
  readonly boundToOriginalRear: true;
  readonly acceptance: 'original-body';
  readonly originalId: typeof LIP_BODY_ID;
  readonly engineeringBodyId: typeof LIP_ENGINEERING_BODY_ID;
  readonly labels: {readonly original: 'baseline'; readonly A: 'A'; readonly B: 'B'; readonly C: 'C'};
  readonly editable: {readonly original: true; readonly A: true; readonly B: true};
  readonly sameView: true;
  readonly camerasMatch: true;
  readonly cameraRotationKeepsMeasures: true;
  readonly objection: {readonly text: string; readonly changeId: string | null; readonly count: 1};
  readonly conflictRejected: {readonly code: 'conflict-unresolved'; readonly parameter: 'heightM'; readonly documentUnchanged: true};
  readonly approved: {readonly label: 'C'; readonly heightM: number; readonly spanM: number; readonly explicit: true};
  readonly sourceOpens: true;
  readonly undoRedoReopen: true;
  readonly dimensionInvalidates: {readonly code: 'geometry-changed'; readonly parameter: 'heightM'};
  readonly cameraKeepsEvidence: true;
  readonly mass: {readonly status: 'computable'; readonly number: '3'; readonly unit: 'kg'; readonly basis: string};
  readonly massConstraint: {readonly status: 'met'; readonly number: '3'; readonly limitKg: '3'};
  readonly clearance: {readonly status: 'unknown'; readonly number: null};
  readonly drag: {readonly status: 'unknown'; readonly number: null};
  readonly packet: {readonly consistent: true; readonly identityProven: false; readonly physicalTruthProven: false; readonly tamperedCode: 'tampered-row'};
  readonly noHost: {readonly directEdit: true; readonly sent: false; readonly dualStart: 'disconnected'};
  readonly kept: {readonly fastenersIncluded: true; readonly massLimitKg: '3'; readonly tailgateSwing: true; readonly lampArea: 'kept-request-not-measured'};
  readonly chooseCandidateWiring: {readonly missingA: 'withheld'; readonly existingC: 'selected'};
  readonly scientificValidation: 'unvalidated';
  readonly humanTrial: 'NOT_RUN';
  readonly realDualModel: 'NOT_RUN';
  readonly offlineStandIn: true;
  readonly nativeDisplay: 'NOT_RUN';
  readonly visual: VisualAcceptance;
  readonly studyIdentity: 'N/A';
};

export function compareHooks(editor: DesignEditor): CompareHooks {
  const hooks: StudioEditorHooks = editor.hooks();
  return {
    subscribeSelection: listener => hooks.subscribeSelection(listener),
    subscribeVersion: listener => hooks.subscribeVersion(listener),
    cameraSnapshot: () => hooks.cameraSnapshot(),
    jumpToCheck: checkId => hooks.jumpToCheck(checkId),
  };
}

/** Select a revision that already exists. Does not create A, B, or C. */
export function openComparedCandidate(editor: DesignEditor, slotId: CompareSlotId): 'selected' | 'withheld' {
  const label = slotId === 'original' ? 'baseline' : slotId;
  if (!editor.document.revisions.some(revision => revision.label === label)) return 'withheld';
  editor.chooseCandidate(label);
  return 'selected';
}

export async function runFirstIntegration(editor: DesignEditor, options: {readonly compare?: CompareReview | null} = {}): Promise<IntegrationReport> {
  const ownedCompare = !options.compare;
  const compare = options.compare ?? new CompareReview({hooks: compareHooks(editor)});
  try {
    return await runCandidate(editor, compare);
  } finally {
    if (ownedCompare) compare.dispose();
  }
}

async function runCandidate(editor: DesignEditor, compare: CompareReview): Promise<IntegrationReport> {
  const missingA = openComparedCandidate(editor, 'A');
  if (missingA !== 'withheld') throw new Error('比较槽在版本存在之前不得写入设计。');
  if (editor.document.revisions.length !== 1) throw new Error('未创建候选时设计记录被改写。');

  editor.lock();
  editor.acceptOriginalBody({engineeringBodyId: LIP_ENGINEERING_BODY_ID, displayBodyId: LIP_BODY_ID});
  const selected = editor.snapshot();
  if (!selected.boundToOriginalRear || selected.acceptance !== 'original-body' || selected.selectedFeatureId !== REAR_FEATURE_ID) {
    throw new Error('没有选中原创车尾安装特征。');
  }

  let doc = editor.document;
  doc = sibling(doc, 'A', [{featureId: REAR_FEATURE_ID, parameter: 'heightM', value: HEIGHT_A_M, unit: 'm'}], '候选 A 使用演示高度 25 mm。');
  doc = selectRevision(doc, 'baseline', AUTH);
  doc = sibling(doc, 'B', [
    {featureId: REAR_FEATURE_ID, parameter: 'heightM', value: HEIGHT_B_M, unit: 'm'},
    {featureId: REAR_FEATURE_ID, parameter: 'spanM', value: SPAN_B_M, unit: 'm'},
  ], '候选 B 使用演示高度 40 mm，并加长展向。展长仍在避开尾灯区的编辑上限内。');
  doc = selectRevision(doc, 'baseline', AUTH);
  editor.reopenText(saveDocument(doc));
  stageAndCancel(editor, 'baseline', 'heightMm', 21, 'heightM', 0.02);
  stageAndCancel(editor, 'A', 'heightMm', 26, 'heightM', HEIGHT_A_M);
  stageAndCancel(editor, 'B', 'heightMm', 41, 'heightM', HEIGHT_B_M);
  editor.chooseCandidate('baseline');

  const identities = contentIds(editor.document);
  installSlot(compare, 'original', editor.document, revisionByLabel(editor.document, 'baseline'));
  installSlot(compare, 'A', editor.document, revisionByLabel(editor.document, 'A'));
  installSlot(compare, 'B', editor.document, revisionByLabel(editor.document, 'B'));
  const shared = viewFromSnapshot(defaultCompareView(), editor.cameraSnapshot());
  compare.setView(shared);
  compare.setLayout('side-by-side');
  compare.setPair('A', 'B');
  const measures = compare.compare('A', 'B');
  if (!compare.panes().camerasMatch) throw new Error('对照两侧不是同一视角。');
  const rotatedCamera = {
    x: shared.camera.x + 0.4,
    y: shared.camera.y - 0.2,
    z: shared.camera.z + 0.3,
    targetX: shared.camera.targetX,
    targetY: shared.camera.targetY,
    targetZ: shared.camera.targetZ,
  };
  compare.setView(viewFromSnapshot(compare.viewState(), rotatedCamera));
  const rotatedMeasures = compare.compare('A', 'B');
  if (!compare.panes().camerasMatch) throw new Error('旋转后两侧视角分开了。');
  if (measures.height.delta !== rotatedMeasures.height.delta || measures.span.delta !== rotatedMeasures.span.delta || measures.angle.delta !== rotatedMeasures.angle.delta) {
    throw new Error('旋转镜头改变了尺寸差。');
  }
  if (contentIds(editor.document).baseline !== identities.baseline || contentIds(editor.document).A !== identities.A) {
    throw new Error('旋转镜头改变了设计内容身份。');
  }

  const state = await offlineLanes();
  if (state.mainVersionWritten !== false || state.scientificValidation !== 'unvalidated') {
    throw new Error('离线替身写入了主版本或提升了科学状态。');
  }
  const opened = openParallelReview(editor.document, state, {
    featureId: REAR_FEATURE_ID,
    partId: REAR_PART_ID,
    conditionId: INTEGRATION_CONDITION,
    parts: [REAR_PART_ID],
    parameterRoles: {heightM: 'shape', spanM: 'other'},
  });
  const exchanged = exchange(opened, editor.document, AUTH);
  const objection = exchanged.session.challenge?.objections[0];
  if (!objection || exchanged.session.challenge?.objections.length !== 1) throw new Error('没有恰好一条有效质疑。');
  if (objection.text !== OBJECTION_TEXT) throw new Error('质疑文本与封存记录不一致。');
  if (exchanged.comparison.verdict !== 'conflict' || exchanged.comparison.averaged !== false || exchanged.comparison.lastWriterWins !== false) {
    throw new Error('高度冲突没有保持为未解决冲突。');
  }
  compare.setReview(exchanged.comparison, exchanged.session.proposals);
  const beforeConflict = saveDocument(editor.document);
  refuseChoice(exchanged.session, editor.document, {kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'height', label: 'C'});
  refuseChoice(exchanged.session, editor.document, {kind: 'accept-one', proposalId: 'B', label: 'B'});
  if (saveDocument(editor.document) !== beforeConflict) throw new Error('拒绝冲突时改写了设计。');

  const choice: ReviewChoice = {kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'span', label: 'C'};
  const previewed = previewChoice(exchanged.session, editor.document, choice, AUTH);
  if (saveDocument(editor.document) !== beforeConflict) throw new Error('预览写入了设计。');
  const confirmed = confirmChoice(previewed.session, editor.document, previewed.preview, AUTH);
  editor.reopenText(saveDocument(confirmed.document));
  const created = headRevision(editor.document);
  if (created.label !== 'C') throw new Error('明确批准后没有生成 C。');
  if (parameterOf(created, REAR_FEATURE_ID, 'heightM').value !== HEIGHT_A_M) throw new Error('C 没有采用 A 的高度。');
  if (parameterOf(created, REAR_FEATURE_ID, 'spanM').value !== SPAN_B_M) throw new Error('C 没有采用 B 的展长。');
  if (parameterOf(revisionByLabel(editor.document, 'baseline'), REAR_FEATURE_ID, 'heightM').value !== 0.02) throw new Error('源版本高度被覆盖。');
  if (editor.document.scientificStatus !== 'unvalidated' || confirmed.session.scientificStatus !== 'unvalidated' || confirmed.session.approval !== 'not-approved') {
    throw new Error('科学状态或批准状态被提升。');
  }
  const cIdentity = created.contentIdentity;
  const existingC = openComparedCandidate(editor, 'C');
  if (existingC !== 'selected' || headRevision(editor.document).label !== 'C') throw new Error('已生成的 C 不能从比较槽打开。');

  editor.chooseCandidate('baseline');
  if (headRevision(editor.document).label !== 'baseline' || parameterOf(headRevision(editor.document), REAR_FEATURE_ID, 'heightM').value !== 0.02) {
    throw new Error('源版本不能打开。');
  }
  editor.chooseCandidate('C');
  editor.undo();
  if (headRevision(editor.document).label !== 'baseline') throw new Error('撤销没有回到源版本。');
  editor.redo();
  if (headRevision(editor.document).contentIdentity !== cIdentity) throw new Error('重做没有回到 C。');
  editor.saveLocal();
  editor.reopenLocal();
  if (headRevision(editor.document).contentIdentity !== cIdentity || editor.document.originalId !== LIP_BODY_ID) {
    throw new Error('重新打开没有恢复 C。');
  }
  installSlot(compare, 'C', editor.document, headRevision(editor.document));

  const screened = screenRevision(headRevision(editor.document), massInput(headRevision(editor.document)));
  const mass = checkFields(screened.current.mass);
  const decision = checkFields(screened.current.massConstraint);
  const clearance = checkFields(screened.current.tailgateClearance);
  const drag = checkFields(screened.current.aero);
  if (mass.status !== 'computable' || mass.number !== '3' || mass.unit !== 'kg') throw new Error('质量依据不是含安装件的 3 kg。');
  if (decision.status !== 'met' || decision.number !== '3') throw new Error('质量门槛比较不正确。');
  if (clearance.status !== 'unknown' || clearance.number !== null) throw new Error('尾门间隙没有保持未知。');
  if (drag.status !== 'unknown' || drag.number !== null) throw new Error('阻力没有保持未知。');
  if (!mass.basis.simplification.includes('安装件') || !mass.basis.simplification.includes('≤ 3 kg')) throw new Error('质量依据没有写明安装件和上限。');

  const cameraDocument = setView(editor.document, {
    camera: {x: rotatedCamera.x, y: rotatedCamera.y, z: rotatedCamera.z, targetX: rotatedCamera.targetX, targetY: rotatedCamera.targetY, targetZ: rotatedCamera.targetZ},
    hoverFeatureId: REAR_FEATURE_ID,
  });
  if (headContentIdentity(cameraDocument) !== cIdentity || headRevision(cameraDocument).revisionId !== headRevision(editor.document).revisionId) {
    throw new Error('记录中的镜头旋转改变了版本身份。');
  }
  const cameraScreen = screenRevision(headRevision(cameraDocument), {
    ...massInput(headRevision(cameraDocument)),
    presentation: {camera: rotatedCamera, color: 'unchanged', label: 'view'},
  }, screened);
  if (cameraScreen.current.mass !== screened.current.mass || cameraScreen.current.tailgateClearance !== screened.current.tailgateClearance || cameraScreen.current.aero !== screened.current.aero) {
    throw new Error('旋转镜头使证据失效。');
  }

  const packet = exportReviewPacket({document: editor.document, review: confirmed.session, checks: screened});
  const accepted = recheckReviewPacket(encodeReviewPacket(packet));
  if (!accepted.consistent || accepted.identityProven !== false || accepted.physicalTruthProven !== false) {
    throw new Error('完整离线包没有按一致性边界通过。');
  }
  const tamperedCode = tamperHeight(packet);
  if (tamperedCode !== 'tampered-row') throw new Error('改动的行没有被拒绝。');

  const staleTarget = screened.current.mass.id;
  editor.typeDimensions({heightMm: 30});
  editor.commit();
  const grown = headRevision(editor.document);
  if (grown.contentIdentity === cIdentity) throw new Error('尺寸修改没有改变内容身份。');
  const invalidated = screenRevision(grown, massInput(grown), screened);
  const stale = invalidated.records.find(record => record.id === staleTarget);
  if (stale?.status !== 'stale' || stale.invalidationCode !== 'geometry-changed') throw new Error('尺寸修改没有使相关证据失效。');
  if (invalidated.current.tailgateClearance.status !== 'unknown' || invalidated.current.aero.status !== 'unknown') {
    throw new Error('新版本用外形补上了未知间隙或未知阻力。');
  }

  const noHost = await directWithoutHost(editor);
  if (editor.document.scientificStatus !== 'unvalidated') throw new Error('无宿主编辑提升了科学状态。');

  return {
    request: STUDIO_DESIGN_REQUEST,
    requestAccepted: true,
    selectedRear: true,
    boundToOriginalRear: true,
    acceptance: 'original-body',
    originalId: LIP_BODY_ID,
    engineeringBodyId: LIP_ENGINEERING_BODY_ID,
    labels: {original: 'baseline', A: 'A', B: 'B', C: 'C'},
    editable: {original: true, A: true, B: true},
    sameView: true,
    camerasMatch: true,
    cameraRotationKeepsMeasures: true,
    objection: {text: objection.text, changeId: objection.changeId, count: 1},
    conflictRejected: {code: 'conflict-unresolved', parameter: 'heightM', documentUnchanged: true},
    approved: {label: 'C', heightM: HEIGHT_A_M, spanM: SPAN_B_M, explicit: true},
    sourceOpens: true,
    undoRedoReopen: true,
    dimensionInvalidates: {code: 'geometry-changed', parameter: 'heightM'},
    cameraKeepsEvidence: true,
    mass: {status: 'computable', number: '3', unit: 'kg', basis: mass.basis.simplification},
    massConstraint: {status: 'met', number: '3', limitKg: '3'},
    clearance: {status: 'unknown', number: null},
    drag: {status: 'unknown', number: null},
    packet: {consistent: true, identityProven: false, physicalTruthProven: false, tamperedCode: 'tampered-row'},
    noHost: noHost,
    kept: {fastenersIncluded: true, massLimitKg: '3', tailgateSwing: true, lampArea: 'kept-request-not-measured'},
    chooseCandidateWiring: {missingA: 'withheld', existingC: 'selected'},
    scientificValidation: 'unvalidated',
    humanTrial: 'NOT_RUN',
    realDualModel: 'NOT_RUN',
    offlineStandIn: true,
    nativeDisplay: 'NOT_RUN',
    visual: visualAcceptance(),
    studyIdentity: 'N/A',
  };
}

function sibling(doc: DesignDocument, label: string, edits: Proposal['edits'], note: string): DesignDocument {
  return apply(doc, {
    baseRevisionId: headRevision(doc).revisionId,
    holderId: AUTH.holderId,
    lockToken: AUTH.lockToken,
    label,
    source: {origin: 'manual', provenance: 'assumed', actorId: AUTH.holderId, note},
    edits,
  });
}

function stageAndCancel(editor: DesignEditor, label: string, field: 'heightMm', display: number, parameter: 'heightM', stored: number): void {
  editor.chooseCandidate(label);
  editor.typeDimensions({[field]: display});
  if (!editor.transactionOpen) throw new Error(`${label} 不能进入尺寸事务。`);
  editor.cancel();
  if (editor.transactionOpen) throw new Error(`${label} 的尺寸事务没有取消。`);
  if (parameterOf(headRevision(editor.document), REAR_FEATURE_ID, parameter).value !== stored) {
    throw new Error(`${label} 的取消写入了尺寸。`);
  }
}

function installSlot(compare: CompareReview, id: CompareSlotId, doc: DesignDocument, revision: DesignRevision): void {
  compare.setSlot(slotFromRevision(id, doc.originalId, revision, REAR_FEATURE_ID, {
    conditionId: INTEGRATION_CONDITION,
    label: revision.label === 'baseline' ? '原版' : revision.label,
  }));
}

function contentIds(doc: DesignDocument): {baseline: string; A: string; B: string} {
  return {
    baseline: revisionByLabel(doc, 'baseline').contentIdentity,
    A: revisionByLabel(doc, 'A').contentIdentity,
    B: revisionByLabel(doc, 'B').contentIdentity,
  };
}

function refuseChoice(session: ReviewSession, doc: DesignDocument, choice: ReviewChoice): void {
  try {
    previewChoice(session, doc, choice, AUTH);
  } catch (error) {
    if (error instanceof ReviewInputError && error.code === 'conflict-unresolved') return;
    throw error;
  }
  throw new Error('冲突选择没有被拒绝。');
}

function massInput(current: DesignRevision): ScreenInput {
  const part: MassPartInput = {
    partId: 'rear-lip-solid',
    materialId: 'alum',
    volumeKind: 'solid-material',
    volumeM3: MASS_VOLUME_M3,
    volumeUnit: 'm3',
    volumeUncertaintyM3: null,
    densityKgPerM3: MASS_DENSITY,
    densityUnit: 'kg/m3',
    densityUncertaintyKgPerM3: null,
    source: 'assumed',
    revisionId: current.revisionId,
    contentIdentity: current.contentIdentity,
  };
  const fasteners: FastenerInput = {
    present: true,
    massKg: FASTENER_MASS_KG,
    massUnit: 'kg',
    uncertaintyKg: null,
    source: 'assumed',
    revisionId: current.revisionId,
    contentIdentity: current.contentIdentity,
  };
  return {conditionId: INTEGRATION_CONDITION, parts: [part], fasteners, motion: {kind: 'absent'}, aero: {kind: 'absent'}};
}

function tamperHeight(packet: {readonly body: {readonly numbers: readonly {readonly name?: unknown; readonly value?: unknown}[]}; readonly digest: {value: string}}): string {
  const parsed = JSON.parse(canonicalJson(packet)) as {body: {numbers: Record<string, unknown>[]}; digest: {value: string}};
  const row = parsed.body.numbers.find(item => item.name === 'heightM');
  if (!row) throw new Error('离线包没有高度行。');
  row.value = 0.099;
  parsed.digest.value = sha256Utf8(canonicalJson(parsed.body));
  try {
    recheckReviewPacket(new TextEncoder().encode(canonicalJson(parsed)));
  } catch (error) {
    if (error instanceof PacketInputError) return error.code;
    throw error;
  }
  return 'accepted';
}

async function offlineLanes() {
  const height = (id: string, value: number) => ({
    id, part: REAR_PART_ID, parameter: 'heightM', unit: 'm', op: 'set' as const, value, assurance: 'assumption' as const,
  });
  const span = {id: 'span', part: REAR_PART_ID, parameter: 'spanM', unit: 'm', op: 'set' as const, value: SPAN_B_M, assurance: 'assumption' as const};
  const propose = (request: {requestId: string; designVersion: string; laneId: ParallelLaneId}) => Promise.resolve({
    status: 'candidate' as const,
    candidate: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      summary: request.laneId === 'lane-1' ? '候选 A：演示高度 25 mm。' : '候选 B：演示高度 40 mm，展长 1.2 m。',
      changes: request.laneId === 'lane-1' ? [height('height', HEIGHT_A_M)] : [height('height', HEIGHT_B_M), span],
      missing: [{id: 'clearance', item: '尾门间隙未知'}, {id: 'drag', item: '阻力未知'}],
      evidenceRefs: [{id: 'e1', ref: `local:${request.laneId}`}],
      suggestedTests: [{id: 'gap', text: '核对尾门开合间隙，不要用机盖动画代替。'}],
    },
  });
  const challenge = (request: ParallelChallengeRequest) => Promise.resolve({
    status: 'revision' as const,
    revision: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      round: 1 as const,
      summary: request.laneId === 'lane-2' ? '后到的高度不能直接获胜。' : '保持已封存的外形假设。',
      changes: [height('height', request.laneId === 'lane-2' ? 0.05 : HEIGHT_A_M)],
      evidenceRefs: [{id: 'e1', ref: `local:${request.laneId}`}],
      objections: request.laneId === 'lane-2' ? [{id: 'o-height', text: OBJECTION_TEXT, changeId: 'height'}] : [],
      suggestedTests: [{id: 'gap', text: '核对尾门开合间隙，不要用机盖动画代替。'}],
    },
  });
  const make = (laneId: ParallelLaneId): ParallelLanePort<{readonly lip: {readonly heightM: number}}> => ({
    laneId,
    available: true,
    propose,
    challenge,
  });
  const scheduler = createParallelScheduler({lane1: make('lane-1'), lane2: make('lane-2')}, {createRequestId: () => INTEGRATION_REQUEST_ID});
  return scheduler.start({
    designVersion: INTEGRATION_DESIGN_VERSION,
    snapshot: {lip: {heightM: 0.02}},
    constraints: [
      {id: 'mass', statement: '含安装件不超过 3 kg'},
      {id: 'tailgate', statement: '保留尾门开合'},
      {id: 'lamp', statement: '保留尾灯区域'},
    ],
    taskText: STUDIO_DESIGN_REQUEST,
  });
}

async function directWithoutHost(editor: DesignEditor): Promise<{readonly directEdit: true; readonly sent: false; readonly dualStart: 'disconnected'}> {
  const before = saveDocument(editor.document);
  const head = headRevision(editor.document);
  const host = createHostBoundary({attachment: {kind: 'disconnected'}});
  const panel = host.panel();
  if (!panel.actions.directEdit.enabled || panel.actions.directEdit.sends !== false || panel.actions.dualLane.enabled) {
    throw new Error('无宿主时直接编辑或双路开关不正确。');
  }
  const edited = host.directEdit({
    id: 'direct',
    mode: 'manual',
    source: 'manual',
    requestId: 'studio-g11-direct',
    baselineRevisionId: head.revisionId,
    baselineContentIdentity: head.contentIdentity,
    designVersion: INTEGRATION_DESIGN_VERSION,
    featureId: REAR_FEATURE_ID,
    conditionId: INTEGRATION_CONDITION,
    partId: REAR_PART_ID,
    changes: [{
      id: 'height',
      featureId: REAR_FEATURE_ID,
      partId: REAR_PART_ID,
      parameter: 'heightM',
      value: 0.03,
      unit: 'm',
      role: 'shape',
      assurance: 'assumption',
    }],
    evidence: [{id: 'e-direct', ref: 'local:direct', contentIdentity: head.contentIdentity, featureId: REAR_FEATURE_ID, conditionId: INTEGRATION_CONDITION}],
    missing: [{id: 'drag', item: '阻力未知'}],
    suggestion: {id: 'gap', text: '核对尾门开合间隙，不要用机盖动画代替。', featureId: REAR_FEATURE_ID, conditionId: INTEGRATION_CONDITION},
    summary: '无宿主时的直接编辑。未发送。',
    provenance: 'assumed',
  });
  if (edited.mode !== 'direct-edit' || edited.sent !== false || edited.proposal.sealed !== false) throw new Error('无宿主直接编辑发送了提案。');
  try {
    await host.start('dual');
    throw new Error('无宿主时双路调用没有被拒绝。');
  } catch (error) {
    if (!(error instanceof HostBoundaryError) || error.code !== 'disconnected') throw error;
  }
  if (saveDocument(editor.document) !== before) throw new Error('无宿主路径改写了打开的设计。');
  editor.typeDimensions({heightMm: 31});
  if (!editor.transactionOpen) throw new Error('无宿主时不能直接改尺寸。');
  editor.cancel();
  if (saveDocument(editor.document) !== before) throw new Error('取消直接编辑后设计变了。');
  return {directEdit: true, sent: false, dualStart: 'disconnected'};
}
