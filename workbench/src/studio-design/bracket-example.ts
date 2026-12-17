import {geometryResidualM, slotFromRevision, visualAcceptance, walkReviewItems} from './compare-diff.ts';
import {CompareRefusal} from './compare-diff.ts';
import {MANUAL_HOLDER_ID, MANUAL_LOCK_TOKEN} from './editor-contract.ts';
import {LIP_BODY_ID} from './lip-basis.ts';
import {
  encodeReviewPacket,
  exportReviewPacket,
  preflightReviewPacket,
  recheckReviewPacket,
} from './packet.ts';
import {createParallelScheduler} from './parallel.ts';
import type {ParallelChallengeRequest, ParallelLaneId, ParallelLanePort, ParallelRunState} from './parallel.ts';
import {
  ReviewInputError,
  compareProposals,
  confirmChoice,
  createReviewProposal,
  exchange,
  openManualReview,
  previewChoice,
  sealProposal,
} from './review.ts';
import type {ReviewProposal, ReviewSession} from './review.ts';
import {
  acquireLock,
  apply,
  createBaseline,
  headContentIdentity,
  headRevision,
  parameterOf,
  revisionByLabel,
  saveDocument,
  selectRevision,
} from './revision.ts';
import type {DesignDocument, DesignRevision, ParameterEdit} from './revision.ts';
import {
  BRACKET_BASELINE_SCALARS,
  BRACKET_DEFINITION_ID,
  BRACKET_FEATURE_ID,
  BRACKET_FEASIBLE_SCALARS,
  BRACKET_FRAME,
  BRACKET_INTERFERING_SCALARS,
  BRACKET_ORIGINAL_ID,
  BRACKET_OWNER,
  BRACKET_PART_ID,
  BracketRefusal,
} from './bracket-basis.ts';
import type {BracketParameter, BracketScalars} from './bracket-basis.ts';
import {BRACKET_DEFINITION} from './bracket-definition.ts';
import {buildBracketMesh, inspectBracket, parameterThatBreaks} from './bracket-geometry.ts';
import type {BracketInspection, BracketMeshData} from './bracket-geometry.ts';

/**
 * Second studio example. Edit, proposal, compare, approval, and export stay on
 * G1, G3, G6, G8, and G10. The rear-lip integration is not rebuilt here.
 * Shared contracts that cannot name a bracket parameter are listed in
 * BRACKET_CONTRACT_GAPS instead of copying those modules.
 */

export const BRACKET_REQUEST = '调整安装支架的孔距、板厚和外形，并避开基准里的禁入区';
export const BRACKET_CONDITION = 'bench-mount';
export const BRACKET_DESIGN_VERSION = 'studio-g12-bracket';
export const BRACKET_REQUEST_ID = 'studio-g12-req';

export const BRACKET_CONTRACT_GAPS = Object.freeze([
  'G5 DesignEditor only stores and drags the rear lip. reopenText rejects every originalId except the car body. The bracket is selected with selectStudioExample and edited through the G1 revision log. editor.ts was not copied.',
  'G8 slotFromRevision only reads heightM, spanM, and angleRad, so the lip compare canvas cannot label hole spacing, thickness, or outline. This example reuses geometryResidualM and walkReviewItems. CompareReview was not copied.',
  'G7 checks are mass, tailgate clearance, and aero. They do not judge a bracket keep-out. The packet omits those checks. No volume, density, or stress number is invented.',
  'studio.html still mounts the lip integration. A bracket control is outside this issue, so selecting the bracket in the browser page is NOT_RUN.',
]);

const AUTH = {holderId: MANUAL_HOLDER_ID, lockToken: MANUAL_LOCK_TOKEN};
type BracketSnapshot = Readonly<{kind: 'mount-bracket'; originalId: typeof BRACKET_ORIGINAL_ID; scalars: BracketScalars}>;

export type BracketStudioReport = Readonly<{
  request: typeof BRACKET_REQUEST;
  objectKind: 'mount-bracket';
  originalId: typeof BRACKET_ORIGINAL_ID;
  carOriginalId: typeof LIP_BODY_ID;
  identitiesIsolated: true;
  frame: typeof BRACKET_FRAME;
  units: 'm';
  owner: typeof BRACKET_OWNER;
  document: DesignDocument;
  session: ReviewSession;
  proposals: readonly [ReviewProposal, ReviewProposal];
  meshes: Readonly<{feasible: BracketMeshData; interfering: BracketMeshData; approved: BracketMeshData}>;
  feasible: BracketInspection;
  interfering: BracketInspection & {readonly parameter: BracketParameter};
  approved: BracketInspection;
  approvedScalars: BracketScalars;
  geometryDeltaM: number;
  compareGap: Readonly<{code: 'incomplete'; parameter: 'heightM'}>;
  anomalies: readonly string[];
  packetBytes: Uint8Array;
  packet: Readonly<{consistent: true; identityProven: false; physicalTruthProven: false; sameOriginalAsCar: false}>;
  parallel: Readonly<{status: 'complete'; mainVersionWritten: false; scientificValidation: 'unvalidated'; approval: 'not-approved'}>;
  outlineChoiceRefused: 'conflict-unresolved';
  materialStress: null;
  massKg: null;
  certification: 'not-claimed';
  scientificValidation: 'unvalidated';
  humanTrial: 'NOT_RUN';
  realDualModel: 'NOT_RUN';
  nativeDisplay: 'NOT_RUN';
  visual: ReturnType<typeof visualAcceptance>;
  studyIdentity: 'N/A';
  offlineStandIn: true;
  gaps: typeof BRACKET_CONTRACT_GAPS;
}>;

export function createBracketDocument(): DesignDocument {
  const bracketId: string = BRACKET_ORIGINAL_ID;
  const carId: string = LIP_BODY_ID;
  if (bracketId === carId) throw new BracketRefusal('identity-mismatch', '支架身份不能与车身相同。');
  return createBaseline({
    originalId: BRACKET_ORIGINAL_ID,
    label: 'baseline',
    definitions: [BRACKET_DEFINITION],
    features: [{
      featureId: BRACKET_FEATURE_ID,
      partId: BRACKET_PART_ID,
      definitionId: BRACKET_DEFINITION_ID,
      parameters: parametersOf(BRACKET_BASELINE_SCALARS),
    }],
    source: {
      origin: 'baseline',
      provenance: 'assumed',
      actorId: MANUAL_HOLDER_ID,
      note: '原创机械支架初值。参数是 assumed 编辑初值，不是测量，也不是厂家数模。',
    },
  });
}

export function scalarsOf(revision: DesignRevision): BracketScalars {
  const feature = revision.features.find(item => item.featureId === BRACKET_FEATURE_ID);
  if (!feature) throw new BracketRefusal('identity-mismatch', '当前版本没有支架特征。');
  return {
    spacingM: parameterOf(revision, BRACKET_FEATURE_ID, 'spacingM').value,
    thicknessM: parameterOf(revision, BRACKET_FEATURE_ID, 'thicknessM').value,
    outlineM: parameterOf(revision, BRACKET_FEATURE_ID, 'outlineM').value,
    filletM: parameterOf(revision, BRACKET_FEATURE_ID, 'filletM').value,
  };
}

export function editBracket(doc: DesignDocument, label: string, scalars: BracketScalars, note: string): DesignDocument {
  const before = saveDocument(doc);
  try {
    buildBracketMesh(scalars);
    const head = headRevision(doc);
    const edits = editsFrom(head, scalars);
    if (edits.length === 0) return doc;
    return apply(doc, {
      baseRevisionId: head.revisionId,
      holderId: AUTH.holderId,
      lockToken: AUTH.lockToken,
      label,
      source: {origin: 'manual', provenance: 'assumed', actorId: AUTH.holderId, note},
      edits,
    });
  } catch (error) {
    if (saveDocument(doc) !== before) throw new BracketRefusal('degenerate', '拒绝路径改写了支架记录。');
    throw error;
  }
}

function parametersOf(scalars: BracketScalars): DesignRevision['features'][number]['parameters'] {
  return {
    spacingM: {value: scalars.spacingM, unit: 'm'},
    thicknessM: {value: scalars.thicknessM, unit: 'm'},
    outlineM: {value: scalars.outlineM, unit: 'm'},
    filletM: {value: scalars.filletM, unit: 'm'},
  };
}

function editsFrom(revision: DesignRevision, scalars: BracketScalars): ParameterEdit[] {
  const current = scalarsOf(revision);
  const edits: ParameterEdit[] = [];
  const names: readonly BracketParameter[] = ['spacingM', 'thicknessM', 'outlineM', 'filletM'];
  for (const name of names) {
    if (Math.abs(current[name] - scalars[name]) > 1e-12) {
      edits.push({featureId: BRACKET_FEATURE_ID, parameter: name, value: scalars[name], unit: 'm'});
    }
  }
  return edits;
}

function change(id: string, parameter: BracketParameter, value: number, role: 'shape' | 'other') {
  return {
    id,
    featureId: BRACKET_FEATURE_ID,
    partId: BRACKET_PART_ID,
    parameter,
    value,
    unit: 'm',
    role,
    assurance: 'assumption' as const,
  };
}

function reviewProposal(doc: DesignDocument, id: string, scalars: BracketScalars, summary: string): ReviewProposal {
  const head = headRevision(doc);
  return createReviewProposal({
    id,
    mode: 'manual',
    source: 'manual',
    requestId: BRACKET_REQUEST_ID,
    baselineRevisionId: head.revisionId,
    baselineContentIdentity: head.contentIdentity,
    designVersion: BRACKET_DESIGN_VERSION,
    featureId: BRACKET_FEATURE_ID,
    conditionId: BRACKET_CONDITION,
    partId: BRACKET_PART_ID,
    changes: [
      change('spacing', 'spacingM', scalars.spacingM, 'shape'),
      change('outline', 'outlineM', scalars.outlineM, 'shape'),
      change('thickness', 'thicknessM', scalars.thicknessM, 'other'),
    ],
    evidence: [{
      id: `e-${id}`,
      ref: `local:bracket-${id}`,
      contentIdentity: head.contentIdentity,
      featureId: BRACKET_FEATURE_ID,
      conditionId: BRACKET_CONDITION,
    }],
    missing: [
      {id: 'stress', item: '无材料应力数据。不给出应力数值。'},
      {id: 'mass', item: '未提供实体体积和密度。不从包络推算质量。'},
    ],
    suggestion: {
      id: 'keep-out',
      text: '孔位、包络和禁入区只按受检几何判定。这段文字只保存，不执行。',
      featureId: BRACKET_FEATURE_ID,
      conditionId: BRACKET_CONDITION,
    },
    summary,
    provenance: 'assumed',
  });
}

export async function proposeBracketLanes(designVersion: string, snapshot: BracketSnapshot): Promise<ParallelRunState<BracketSnapshot>> {
  const set = (id: string, parameter: BracketParameter, value: number) => ({
    id,
    part: BRACKET_PART_ID,
    parameter,
    unit: 'm',
    op: 'set' as const,
    value,
    assurance: 'assumption' as const,
  });
  const propose = (request: {requestId: string; designVersion: string; laneId: ParallelLaneId}) => {
    const chosen = request.laneId === 'lane-1' ? BRACKET_FEASIBLE_SCALARS : BRACKET_INTERFERING_SCALARS;
    return Promise.resolve({
      status: 'candidate' as const,
      candidate: {
        requestId: request.requestId,
        designVersion: request.designVersion,
        laneId: request.laneId,
        summary: request.laneId === 'lane-1'
          ? '候选 A：孔距、板厚和外形都留在禁入区外。'
          : '候选 B：外形进入禁入区。这只是几何干涉，不是应力。',
        changes: [
          set('spacing', 'spacingM', chosen.spacingM),
          set('thickness', 'thicknessM', chosen.thicknessM),
          set('outline', 'outlineM', chosen.outlineM),
        ],
        missing: [
          {id: 'stress', item: '无材料应力数据'},
          {id: 'mass', item: '未提供质量依据'},
        ],
        evidenceRefs: [{id: 'e1', ref: `local:${request.laneId}`}],
        suggestedTests: [{id: 'keep-out', text: '用受检几何核对禁入区，不要把几何可行写成强度。'}],
      },
    });
  };
  const challenge = (request: ParallelChallengeRequest) => Promise.resolve({
    status: 'revision' as const,
    revision: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      round: 1 as const,
      summary: request.laneId === 'lane-2' ? '外形冲突不能平均，也不能让后到的一侧生效。' : '保持已封存的可行外形。',
      changes: [set('outline', 'outlineM', request.laneId === 'lane-1' ? BRACKET_FEASIBLE_SCALARS.outlineM : BRACKET_INTERFERING_SCALARS.outlineM)],
      evidenceRefs: [{id: 'e1', ref: `local:${request.laneId}`}],
      objections: request.laneId === 'lane-2'
        ? [{id: 'o-outline', text: '外形进入禁入区。不能把两套外形平均。', changeId: 'outline'}]
        : [],
      suggestedTests: [{id: 'keep-out', text: '用受检几何核对禁入区，不要把几何可行写成强度。'}],
    },
  });
  const make = (laneId: ParallelLaneId): ParallelLanePort<BracketSnapshot> => ({
    laneId,
    available: true,
    propose,
    challenge,
  });
  const scheduler = createParallelScheduler({lane1: make('lane-1'), lane2: make('lane-2')}, {
    createRequestId: () => `${BRACKET_REQUEST_ID}-${designVersion}`,
  });
  return scheduler.start({
    designVersion,
    snapshot,
    constraints: [
      {id: 'fillet', statement: '外露边缘圆角至少 0.0005 m'},
      {id: 'keep-out', statement: '安装孔、包络和禁入区由受检几何判定'},
    ],
    taskText: BRACKET_REQUEST,
  });
}

export async function deliverStaleBracketReply(designVersion: string, snapshot: BracketSnapshot, staleDesignVersion: string): Promise<ParallelRunState<BracketSnapshot>> {
  const scheduler = createParallelScheduler<BracketSnapshot>({
    lane1: {
      laneId: 'lane-1',
      available: true,
      propose: request => Promise.resolve({
        status: 'candidate',
        candidate: {
          requestId: request.requestId,
          designVersion: request.designVersion,
          laneId: 'lane-1',
          summary: '新模型上的提案。',
          changes: [{id: 'spacing', part: BRACKET_PART_ID, parameter: 'spacingM', unit: 'm', op: 'set', value: snapshot.scalars.spacingM, assurance: 'assumption'}],
          missing: [{id: 'stress', item: '无材料应力数据'}],
          evidenceRefs: [{id: 'e1', ref: 'local:fresh'}],
          suggestedTests: [{id: 'keep-out', text: '核对禁入区。'}],
        },
      }),
      challenge: () => Promise.resolve({status: 'reject', reason: '单路没有质疑。'}),
    },
    lane2: null,
  }, {createRequestId: () => `${BRACKET_REQUEST_ID}-stale`});
  const fresh = await scheduler.start({
    designVersion,
    snapshot,
    constraints: [{id: 'keep-out', statement: '禁入区由受检几何判定'}],
    taskText: BRACKET_REQUEST,
  }, {mode: 'single-direct'});
  return scheduler.receiveResult({
    requestId: fresh.requestId,
    designVersion: staleDesignVersion,
    laneId: 'lane-1',
    phase: 'propose',
    body: {
      status: 'candidate',
      candidate: {
        requestId: fresh.requestId,
        designVersion: staleDesignVersion,
        laneId: 'lane-1',
        summary: 'OLD REPLY',
        changes: [{id: 'spacing', part: BRACKET_PART_ID, parameter: 'spacingM', unit: 'm', op: 'set', value: 0.03, assurance: 'assumption'}],
        missing: [{id: 'stress', item: '无材料应力数据'}],
        evidenceRefs: [{id: 'e-old', ref: 'local:old'}],
        suggestedTests: [{id: 'keep-out', text: '这是换模型前的旧回复。'}],
      },
    },
  });
}

export function matchBracketPacket(bytes: Uint8Array, working: DesignDocument): {readonly consistent: true; readonly identityProven: false; readonly sameOriginal: boolean} {
  const before = saveDocument(working);
  const report = recheckReviewPacket(bytes);
  const flight = preflightReviewPacket(bytes, working);
  if (saveDocument(working) !== before) throw new BracketRefusal('identity-mismatch', '离线包预检改写了原稿。');
  const packetOriginal = report.packet.body.original.originalId;
  const packetContent = report.packet.body.original.headContentIdentity;
  const packetRevision = report.packet.body.original.headRevisionId;
  const head = headRevision(working);
  if (packetOriginal !== working.originalId || packetContent !== head.contentIdentity || packetRevision !== head.revisionId) {
    throw new BracketRefusal('identity-mismatch', `离线包身份是 ${packetOriginal}，工作原稿是 ${working.originalId}。内部摘要不能证明身份。未写入。`);
  }
  if (report.identityProven !== false || flight.sameOriginal !== true) {
    throw new BracketRefusal('identity-mismatch', '离线包不能把一致性写成身份证明。');
  }
  return {consistent: true, identityProven: false, sameOriginal: flight.sameOriginal};
}

export async function runBracketStudio(): Promise<BracketStudioReport> {
  let doc = acquireLock(createBracketDocument(), AUTH.holderId, AUTH.lockToken);
  const baselineMesh = buildBracketMesh(scalarsOf(headRevision(doc)));
  if (!inspectBracket(baselineMesh).feasible) throw new BracketRefusal('degenerate', '初版支架已经进入禁入区。');
  doc = editBracket(doc, 'A', BRACKET_FEASIBLE_SCALARS, '候选 A 调整孔距、板厚和外形，几何上避开禁入区。');
  doc = selectRevision(doc, 'baseline', AUTH);
  doc = editBracket(doc, 'B', BRACKET_INTERFERING_SCALARS, '候选 B 把外形伸进禁入区。这是几何干涉，不是应力。');
  doc = selectRevision(doc, 'baseline', AUTH);
  const feasibleMesh = buildBracketMesh(scalarsOf(revisionByLabel(doc, 'A')));
  const interferingMesh = buildBracketMesh(scalarsOf(revisionByLabel(doc, 'B')));
  const feasible = inspectBracket(feasibleMesh);
  const interfering = inspectBracket(interferingMesh);
  if (!feasible.feasible || feasible.collision) throw new BracketRefusal('degenerate', '可行方案被判成干涉。');
  if (interfering.feasible || !interfering.collision) throw new BracketRefusal('degenerate', '干涉方案没有被受检几何发现。');
  const parameter = parameterThatBreaks(BRACKET_FEASIBLE_SCALARS, BRACKET_INTERFERING_SCALARS);
  if (parameter !== 'outlineM' || !interfering.collision.location.includes('plate:+X')) {
    throw new BracketRefusal('degenerate', '碰撞位置或触发参数与受检几何不一致。');
  }
  const parallel = await proposeBracketLanes(BRACKET_DESIGN_VERSION, {
    kind: 'mount-bracket',
    originalId: BRACKET_ORIGINAL_ID,
    scalars: BRACKET_BASELINE_SCALARS,
  });
  if (parallel.mainVersionWritten !== false || parallel.scientificValidation !== 'unvalidated' || parallel.approval !== 'not-approved' || parallel.status !== 'complete') {
    throw new BracketRefusal('degenerate', '离线双路写入了主版本或提升了科学状态。');
  }
  const proposalA = reviewProposal(doc, 'A', BRACKET_FEASIBLE_SCALARS, '可行外形与孔距，板厚另选。数值保持假设。');
  const proposalB = reviewProposal(doc, 'B', BRACKET_INTERFERING_SCALARS, '外形进入禁入区。数值保持假设，不代表强度。');
  let session = openManualReview(doc, {
    requestId: BRACKET_REQUEST_ID,
    featureId: BRACKET_FEATURE_ID,
    conditionId: BRACKET_CONDITION,
    designVersion: BRACKET_DESIGN_VERSION,
    proposals: [proposalA, proposalB],
  });
  session = sealProposal(session, 'A');
  session = sealProposal(session, 'B');
  const exchanged = exchange(session, doc, AUTH);
  session = exchanged.session;
  const comparison = compareProposals(session, doc, AUTH);
  const beforeChoice = saveDocument(doc);
  try {
    previewChoice(session, doc, {kind: 'synthesize', shapeFromId: 'A', otherFromId: 'B', otherItemId: 'outline', label: 'C'}, AUTH);
    throw new BracketRefusal('degenerate', '干涉外形没有被显式拒绝。');
  } catch (error) {
    if (!(error instanceof ReviewInputError) || error.code !== 'conflict-unresolved') throw error;
  }
  if (saveDocument(doc) !== beforeChoice) throw new BracketRefusal('degenerate', '拒绝外形冲突时改写了支架。');
  const previewed = previewChoice(session, doc, {
    kind: 'synthesize',
    shapeFromId: 'A',
    otherFromId: 'B',
    otherItemId: 'thickness',
    label: 'C',
  }, AUTH);
  if (saveDocument(doc) !== beforeChoice) throw new BracketRefusal('degenerate', '预览写入了支架。');
  const confirmed = confirmChoice(previewed.session, doc, previewed.preview, AUTH);
  doc = confirmed.document;
  session = confirmed.session;
  const approvedScalars = scalarsOf(headRevision(doc));
  if (approvedScalars.outlineM !== BRACKET_FEASIBLE_SCALARS.outlineM || approvedScalars.spacingM !== BRACKET_FEASIBLE_SCALARS.spacingM) {
    throw new BracketRefusal('degenerate', '批准结果采用了干涉外形或孔距。');
  }
  if (approvedScalars.thicknessM !== BRACKET_INTERFERING_SCALARS.thicknessM) {
    throw new BracketRefusal('degenerate', '批准结果没有采用明确选出的板厚。');
  }
  const approvedMesh = buildBracketMesh(approvedScalars);
  const approved = inspectBracket(approvedMesh);
  if (!approved.feasible) throw new BracketRefusal('degenerate', '批准后的几何进入了禁入区。');
  if (doc.scientificStatus !== 'unvalidated' || session.approval !== 'not-approved') {
    throw new BracketRefusal('degenerate', '科学状态或批准状态被提升。');
  }
  const geometryDeltaM = geometryResidualM(feasibleMesh.positions, interferingMesh.positions, null, null);
  if (!(geometryDeltaM > 0)) throw new BracketRefusal('degenerate', '两套方案的受检几何没有差异。');
  let compareGap: BracketStudioReport['compareGap'];
  try {
    slotFromRevision('A', doc.originalId, revisionByLabel(doc, 'A'), BRACKET_FEATURE_ID);
    throw new BracketRefusal('degenerate', '唇面比较槽接受了没有高度参数的支架。');
  } catch (error) {
    if (!(error instanceof CompareRefusal) || error.code !== 'incomplete') throw error;
    compareGap = {code: 'incomplete', parameter: 'heightM'};
  }
  const anomalies = walkReviewItems(comparison, session.proposals).map(item => item.parameter);
  const packet = exportReviewPacket({document: doc, review: session});
  const packetBytes = encodeReviewPacket(packet);
  const checked = recheckReviewPacket(packetBytes);
  if (!checked.consistent || checked.identityProven !== false || checked.physicalTruthProven !== false) {
    throw new BracketRefusal('degenerate', '支架离线包越过了一致性边界。');
  }
  const carFlight = preflightReviewPacket(packetBytes, createCarProbe());
  if (carFlight.sameOriginal !== false || carFlight.packetOriginalId === LIP_BODY_ID) {
    throw new BracketRefusal('identity-mismatch', '支架包和车身原稿没有分开。');
  }
  return {
    request: BRACKET_REQUEST,
    objectKind: 'mount-bracket',
    originalId: BRACKET_ORIGINAL_ID,
    carOriginalId: LIP_BODY_ID,
    identitiesIsolated: true,
    frame: BRACKET_FRAME,
    units: 'm',
    owner: BRACKET_OWNER,
    document: doc,
    session,
    proposals: [proposalA, proposalB],
    meshes: {feasible: feasibleMesh, interfering: interferingMesh, approved: approvedMesh},
    feasible,
    interfering: {...interfering, parameter},
    approved,
    approvedScalars,
    geometryDeltaM,
    compareGap,
    anomalies,
    packetBytes,
    packet: {consistent: true, identityProven: false, physicalTruthProven: false, sameOriginalAsCar: false},
    parallel: {
      status: 'complete',
      mainVersionWritten: false,
      scientificValidation: 'unvalidated',
      approval: 'not-approved',
    },
    outlineChoiceRefused: 'conflict-unresolved',
    materialStress: null,
    massKg: null,
    certification: 'not-claimed',
    scientificValidation: 'unvalidated',
    humanTrial: 'NOT_RUN',
    realDualModel: 'NOT_RUN',
    nativeDisplay: 'NOT_RUN',
    visual: visualAcceptance(),
    studyIdentity: 'N/A',
    offlineStandIn: true,
    gaps: BRACKET_CONTRACT_GAPS,
  };
}

function createCarProbe(): DesignDocument {
  return createBaseline({
    originalId: LIP_BODY_ID,
    label: 'baseline',
    definitions: [BRACKET_DEFINITION],
    features: [{
      featureId: BRACKET_FEATURE_ID,
      partId: BRACKET_PART_ID,
      definitionId: BRACKET_DEFINITION_ID,
      parameters: parametersOf(BRACKET_BASELINE_SCALARS),
    }],
    source: {
      origin: 'baseline',
      provenance: 'assumed',
      actorId: MANUAL_HOLDER_ID,
      note: '只用于身份对照的车身标识。这不是尾唇几何。',
    },
  });
}

export const BRACKET_STUDIO_EXAMPLE = Object.freeze({
  id: 'mount-bracket' as const,
  objectKind: 'mount-bracket' as const,
  originalId: BRACKET_ORIGINAL_ID,
  owner: BRACKET_OWNER,
  units: 'm' as const,
  frame: BRACKET_FRAME,
  run: runBracketStudio,
});

export function bracketDemoEvidence(report: BracketStudioReport): {readonly bracket: unknown; readonly objects: unknown; readonly gaps: readonly string[]} {
  const show = (scalars: BracketScalars, inspection: BracketInspection, parameter: BracketParameter | null) => ({
    objectKind: 'mount-bracket',
    label: '机械支架',
    units: 'm',
    spacingM: scalars.spacingM,
    thicknessM: scalars.thicknessM,
    outlineM: scalars.outlineM,
    filletM: scalars.filletM,
    feasible: inspection.feasible,
    holeCentersM: inspection.holeCentersM,
    envelopeM: inspection.envelopeM,
    collision: inspection.collision ? {location: inspection.collision.location, parameter} : null,
    materialStress: null,
    massKg: null,
  });
  return {
    bracket: {
      objectKind: 'mount-bracket',
      originalId: report.originalId,
      units: report.units,
      frame: report.frame,
      feasible: show(BRACKET_FEASIBLE_SCALARS, report.feasible, null),
      interfering: show(BRACKET_INTERFERING_SCALARS, report.interfering, report.interfering.parameter),
      approved: show(report.approvedScalars, report.approved, null),
      materialStress: null,
      scientificValidation: 'unvalidated',
    },
    objects: {
      label: '两种对象的演示身份彼此独立',
      carRearLip: {objectKind: 'car-rear-lip', originalId: report.carOriginalId, featureId: 'rear-lip-1', entry: 'connectManualStudio'},
      mountBracket: {objectKind: 'mount-bracket', originalId: report.originalId, featureId: BRACKET_FEATURE_ID, entry: 'selectStudioExample'},
    },
    gaps: report.gaps,
  };
}
