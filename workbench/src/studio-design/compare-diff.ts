/**
 * Numeric compare contract for two sealed design proposals.
 *
 * Differences are taken in the design frame (metres, radians, kilograms).
 * A camera, a shared scale, or a rigid coordinate transform is removed before
 * positions are compared, so the same geometry cannot become a false difference.
 * This module does not write a revision, does not average conflicts, and does
 * not import the editor entry.
 */

import * as THREE from 'three';
import {canonicalDecimal, compareDecimal, parseUnsignedDecimal} from './checks-decimal.ts';
import type {Decimal} from './checks-decimal.ts';
import {CHECK_KINDS, REQUIRED_EVIDENCE, checkFields} from './checks.ts';
import type {CheckKind, CheckRecord, CheckStatus, ChecksReport} from './checks.ts';
import {displayDegrees, displayMillimetres} from './revision.ts';
import type {DesignParameter, DesignRevision} from './revision.ts';
import type {ReviewComparison, ReviewProposal, ReviewVerdict} from './review.ts';

export const COMPARE_SCHEMA = 'studio-design-compare-1' as const;
export const COMPARE_SCIENTIFIC_STATUS = 'unvalidated' as const;

/**
 * Conflicts with modules this task must not edit.
 * G11 wires the module. The notes are the receipt's interface list.
 */
export const COMPARE_INTERFACE_NOTES = Object.freeze([
  'G5 DesignViewport.cameraSnapshot has position and target only. It has no near, far, up, section plane, or clip range. CompareViewState keeps those and can be seeded from the snapshot. editor-contract.ts is not edited.',
  'G5 StudioEditorHooks.chooseCandidate writes the open design: A and B call apply, and C refuses. This issue must not change the source vehicle, so the compare module never calls chooseCandidate. connect.ts says G8 calls that hook. That sentence conflicts with this issue and is left unchanged for G11.',
  'G5 jumpToCheck selects the installed part and does not write the document. Compare calls it only when a hook is supplied, after the local selection is set.',
  'LipDisplay.featureId is the constant rear-lip. The revision feature id used by the editor is rear-lip-1. Compare selects the revision feature id. lip.ts is not edited.',
  'G6 ReviewDiff has featureId and parameter, and no partId. Compare joins ReviewProposal.partId and ReviewChange.partId to locate a part. review.ts is not edited.',
  'G6 records a unit mismatch as verdict conflict and reason units-differ, not as incomparable. Compare still walks that item as a conflict, refuses to subtract the two numbers, and says a shared unit is the next evidence.',
  'G6 ReviewComparison has no original slot and no synthesized C slot. Those are local view slots. Slot C displays a revision the caller already previewed. Compare does not call confirmChoice or apply.',
  'G7 checkFields returns status, number, unit, basis, and invalidationReason. It does not return requiredEvidence. Compare reads those fields from checkFields and reads CheckRecord.requiredEvidence for the next evidence sentence. checks.ts is not edited.',
  'G7 statuses have no not-applicable value. Unknown stays unknown. Compare shows 不适用 only for a G6 incomparable item, and names the shared feature, condition, and stored unit that would make it comparable.',
  'G1 stores length in metres and angle in radians. Compare subtracts only when both sides use m, rad, or kg. It does not convert a conflicting unit. revision.ts is not edited.',
  'G1 allows spanM from 0.05 m and heightM from 0. G2 refuses spanM below 0.20 m and heightM at or below 0. Compare reports the stored parameter delta and does not call validateLipScalars or replace the open design.',
]);

export const COMPARE_SLOTS = ['original', 'A', 'B', 'C'] as const;
export type CompareSlotId = (typeof COMPARE_SLOTS)[number];
export const COMPARE_LAYOUTS = ['single', 'side-by-side', 'overlay'] as const;
export type CompareLayout = (typeof COMPARE_LAYOUTS)[number];

export const NEXT_EVIDENCE = Object.freeze({
  incomparable: '需要同一特征、同一工况，以及该参数在当前版本中的存储单位。缺失不能当成 0。',
  units: '需要两侧使用与设计记录相同的单位后再比较。不换算，也不相减。',
  evidenceGap: '需要补齐该参数的证据指针，并说明缺的是哪一项。',
  stale: '需要绑定当前版本内容身份的新证据。旧数值只保留追溯，不能当作当前结果。',
});

export type CompareRefusalCode =
  | 'identity-mismatch'
  | 'stale-result'
  | 'released'
  | 'incomplete'
  | 'unit-mismatch';

export class CompareRefusal extends Error {
  readonly code: CompareRefusalCode;
  constructor(code: CompareRefusalCode, message: string) {
    super(message);
    this.name = 'CompareRefusal';
    this.code = code;
  }
}

export type CompareBinding = {
  readonly originalId: string;
  readonly featureId: string;
  readonly partId: string;
  readonly revisionId: string;
  readonly contentIdentity: string;
  readonly conditionId: string | null;
};

export type CompareSlot = {
  readonly id: CompareSlotId;
  readonly label: string;
  readonly binding: CompareBinding;
  readonly heightM: number;
  readonly spanM: number;
  readonly angleRad: number;
  readonly positionsM: Float64Array | null;
};

export type CompareCamera = {
  readonly x: number;
  readonly y: number;
  readonly z: number;
  readonly targetX: number;
  readonly targetY: number;
  readonly targetZ: number;
  readonly upX: number;
  readonly upY: number;
  readonly upZ: number;
  readonly fovDeg: number;
};

export type CompareSection = {
  readonly axis: 0 | 1 | 2;
  readonly offsetM: number;
  readonly retainPositive: boolean;
};

export type CompareClip = {
  readonly near: number;
  readonly far: number;
};

export type CompareViewState = {
  readonly camera: CompareCamera;
  readonly scale: number;
  readonly orientation: readonly [number, number, number, number];
  readonly section: CompareSection | null;
  readonly clip: CompareClip;
};

export type MeasureName = 'height' | 'span' | 'angle';

export type MeasureDelta = {
  readonly name: MeasureName;
  readonly parameter: 'heightM' | 'spanM' | 'angleRad';
  readonly left: number;
  readonly right: number;
  readonly delta: number;
  readonly unit: 'm' | 'rad';
  readonly displayLeft: number;
  readonly displayRight: number;
  readonly displayDelta: number;
  readonly displayUnit: 'mm' | 'deg';
  readonly symbol: string;
  readonly text: string;
  readonly zero: boolean;
};

export type CompareMeasures = {
  readonly schema: typeof COMPARE_SCHEMA;
  readonly scientificStatus: typeof COMPARE_SCIENTIFIC_STATUS;
  readonly height: MeasureDelta;
  readonly span: MeasureDelta;
  readonly angle: MeasureDelta;
  readonly geometryMaxM: number | null;
  readonly meshCompared: boolean;
  readonly falseFromCamera: false;
  readonly zero: boolean;
};

export type EvidenceApplicability = 'applicable' | 'not-applicable';

export type EvidenceRow = {
  readonly id: string;
  readonly kind: string;
  readonly symbol: string;
  readonly text: string;
  readonly status: CheckStatus | ReviewVerdict | 'changed' | 'same';
  readonly number: string | null;
  readonly unit: string | null;
  readonly delta: string | null;
  readonly applicability: EvidenceApplicability;
  readonly nextEvidence: string | null;
  readonly invalidationReason: string | null;
};

export type CompareAnomaly = {
  readonly id: string;
  readonly order: number;
  readonly featureId: string;
  readonly partId: string | null;
  readonly parameter: string;
  readonly verdict: ReviewVerdict;
  readonly symbol: string;
  readonly text: string;
  readonly choiceRequired: boolean;
  readonly applicability: EvidenceApplicability;
  readonly nextEvidence: string | null;
  readonly locatable: boolean;
};

export type VisualAcceptance =
  | {readonly status: 'NOT_RUN'; readonly reason: string}
  | {readonly status: 'READY'; readonly display: string};

const IDENTITY_TEXT = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,80}$/;
const HEX_64 = /^[0-9a-f]{64}$/;

export function defaultCompareView(): CompareViewState {
  return freezeView({
    camera: {
      x: 5.2,
      y: -3.4,
      z: 2.2,
      targetX: 0.4,
      targetY: 0,
      targetZ: 0.7,
      upX: 0,
      upY: 0,
      upZ: 1,
      fovDeg: 40,
    },
    scale: 1,
    orientation: [0, 0, 0, 1],
    section: null,
    clip: {near: 0.05, far: 500},
  });
}

export function viewFromSnapshot(
  current: CompareViewState,
  snapshot: {readonly x: number; readonly y: number; readonly z: number; readonly targetX: number; readonly targetY: number; readonly targetZ: number},
): CompareViewState {
  const camera = {...current.camera};
  if ([snapshot.x, snapshot.y, snapshot.z, snapshot.targetX, snapshot.targetY, snapshot.targetZ].every(finite)) {
    camera.x = snapshot.x;
    camera.y = snapshot.y;
    camera.z = snapshot.z;
    camera.targetX = snapshot.targetX;
    camera.targetY = snapshot.targetY;
    camera.targetZ = snapshot.targetZ;
  }
  return freezeView({...current, camera});
}

export function normalizeView(input: CompareViewState): CompareViewState {
  const camera = input.camera;
  const numbers = [
    camera.x, camera.y, camera.z, camera.targetX, camera.targetY, camera.targetZ,
    camera.upX, camera.upY, camera.upZ, camera.fovDeg, input.scale, input.clip.near, input.clip.far,
    input.orientation[0], input.orientation[1], input.orientation[2], input.orientation[3],
  ];
  if (!numbers.every(finite)) throw new CompareRefusal('incomplete', '视角含有非有限值。上一视角保持不变。');
  if (!(camera.fovDeg > 0) || camera.fovDeg >= 180) throw new CompareRefusal('incomplete', '视场角必须在 0 到 180 度之间。上一视角保持不变。');
  if (!(input.scale > 0)) throw new CompareRefusal('incomplete', '共享尺度必须是正数。上一视角保持不变。');
  if (!(input.clip.near > 0) || !(input.clip.far > input.clip.near)) {
    throw new CompareRefusal('incomplete', '裁切范围需要 0 < near < far。上一视角保持不变。');
  }
  const length = Math.hypot(input.orientation[0], input.orientation[1], input.orientation[2], input.orientation[3]);
  if (!(length > 0) || Math.abs(length - 1) > 1e-6) {
    throw new CompareRefusal('incomplete', '共享朝向必须是单位四元数。上一视角保持不变。');
  }
  if (input.section) {
    if (input.section.axis !== 0 && input.section.axis !== 1 && input.section.axis !== 2) {
      throw new CompareRefusal('incomplete', '剖切平面轴必须是 X、Y 或 Z。上一视角保持不变。');
    }
    if (!finite(input.section.offsetM)) throw new CompareRefusal('incomplete', '剖切平面位置必须是有限值。上一视角保持不变。');
  }
  return freezeView({
    camera: {...camera},
    scale: input.scale,
    orientation: [input.orientation[0], input.orientation[1], input.orientation[2], input.orientation[3]],
    section: input.section ? {...input.section} : null,
    clip: {near: input.clip.near, far: input.clip.far},
  });
}

export function slotFromRevision(
  id: CompareSlotId,
  originalId: string,
  revision: DesignRevision,
  featureId: string,
  options: {readonly conditionId?: string | null; readonly positionsM?: Float64Array | null; readonly label?: string} = {},
): CompareSlot {
  if (!COMPARE_SLOTS.includes(id)) throw new CompareRefusal('incomplete', '比较槽只能是原版、A、B 或合成 C。');
  if (!IDENTITY_TEXT.test(originalId)) throw new CompareRefusal('incomplete', '原车身份标识不完整。未装入比较槽。');
  if (!HEX_64.test(revision.revisionId) || !HEX_64.test(revision.contentIdentity)) {
    throw new CompareRefusal('identity-mismatch', '版本身份不是 64 位内容标识。未装入比较槽。');
  }
  const feature = revision.features.find(item => item.featureId === featureId);
  if (!feature) throw new CompareRefusal('incomplete', `版本里没有特征 ${featureId}。未装入比较槽。`);
  const height = stored(feature.parameters.heightM, 'heightM', 'm');
  const span = stored(feature.parameters.spanM, 'spanM', 'm');
  const angle = stored(feature.parameters.angleRad, 'angleRad', 'rad');
  const positions = options.positionsM ? copyPositions(options.positionsM) : null;
  return Object.freeze({
    id,
    label: options.label ?? revision.label,
    binding: Object.freeze({
      originalId,
      featureId,
      partId: feature.partId,
      revisionId: revision.revisionId,
      contentIdentity: revision.contentIdentity,
      conditionId: options.conditionId ?? null,
    }),
    heightM: height,
    spanM: span,
    angleRad: angle,
    positionsM: positions,
  });
}

export function diffSlots(left: CompareSlot, right: CompareSlot): CompareMeasures {
  assertComparable(left.binding, right.binding, left, right);
  const height = measure('height', 'heightM', left.heightM, right.heightM, 'm', 'mm');
  const span = measure('span', 'spanM', left.spanM, right.spanM, 'm', 'mm');
  const angle = measure('angle', 'angleRad', left.angleRad, right.angleRad, 'rad', 'deg');
  let geometryMaxM: number | null = null;
  let meshCompared = false;
  if (left.positionsM && right.positionsM) {
    geometryMaxM = geometryResidualM(left.positionsM, right.positionsM, null, null);
    meshCompared = true;
  }
  const geometryZero = !meshCompared || geometryMaxM === 0;
  return Object.freeze({
    schema: COMPARE_SCHEMA,
    scientificStatus: COMPARE_SCIENTIFIC_STATUS,
    height,
    span,
    angle,
    geometryMaxM,
    meshCompared,
    falseFromCamera: false as const,
    zero: height.zero && span.zero && angle.zero && geometryZero,
  });
}

/**
 * Maximum design-frame separation after removing each side's coordinate matrix.
 * Pass the matrix that was applied to the points. Null means the points are already
 * in the design frame. The result is never a camera-space distance.
 */
export function geometryResidualM(
  left: ArrayLike<number>,
  right: ArrayLike<number>,
  leftMatrix: ArrayLike<number> | null,
  rightMatrix: ArrayLike<number> | null,
): number {
  if (left.length !== right.length || left.length === 0 || left.length % 3 !== 0) {
    throw new CompareRefusal('incomplete', '两侧顶点数量不一致。拒绝把坐标变换当成设计差异。');
  }
  const a = untransform(left, leftMatrix);
  const b = untransform(right, rightMatrix);
  let max = 0;
  for (let index = 0; index < a.length; index += 1) {
    const delta = Math.abs((a[index] ?? 0) - (b[index] ?? 0));
    if (delta > max) max = delta;
  }
  return max < 1e-8 ? 0 : max;
}

/** Right minus left, exact decimal kilograms. Null when either side has no number. Display rounding is not used. */
export function exactMassDelta(left: string | null, right: string | null): string | null {
  if (left === null || right === null) return null;
  const a = parseUnsignedDecimal(left);
  const b = parseUnsignedDecimal(right);
  if (!a || !b) return null;
  if (compareDecimal(a, b) === 0) return '0';
  const num = b.num * a.den - a.num * b.den;
  const den = a.den * b.den;
  const negative = num < 0n;
  const text = canonicalDecimal(reduceDecimal(negative ? -num : num, den));
  return negative ? `-${text}` : text;
}

export function evidenceChange(left: ChecksReport, right: ChecksReport, leftSlot: CompareSlot, rightSlot: CompareSlot): readonly EvidenceRow[] {
  assertReportBinding(left, leftSlot);
  assertReportBinding(right, rightSlot);
  const rows: EvidenceRow[] = [];
  rows.push(inputRow('volume', '材料体积', left.current.mass.basis.factors.volume, right.current.mass.basis.factors.volume));
  rows.push(inputRow('material', '材料密度', left.current.mass.basis.factors.material, right.current.mass.basis.factors.material));
  rows.push(inputRow('fastener', '安装件', left.current.mass.basis.factors.fastener, right.current.mass.basis.factors.fastener));
  for (const kind of CHECK_KINDS) {
    rows.push(statusRow(kind, currentRecord(left, kind), currentRecord(right, kind)));
  }
  return Object.freeze(rows);
}

export function walkReviewItems(comparison: ReviewComparison, proposals: readonly ReviewProposal[]): readonly CompareAnomaly[] {
  return Object.freeze(comparison.diffs.map((diff, order) => {
    const leftPart = partIdFor(proposals, diff.leftProposalId, diff.featureId, diff.parameter);
    const rightPart = partIdFor(proposals, diff.rightProposalId, diff.featureId, diff.parameter);
    const partId = leftPart && rightPart && leftPart !== rightPart ? null : leftPart ?? rightPart;
    const applicability: EvidenceApplicability = diff.verdict === 'incomparable' || diff.reason === 'units-differ'
      ? 'not-applicable'
      : 'applicable';
    const nextEvidence = nextEvidenceFor(diff.verdict, diff.reason, diff.evidenceGap, proposals, diff.leftProposalId, diff.rightProposalId);
    const symbol = symbolFor(diff.verdict, diff.reason);
    const text = anomalyText(diff.parameter, diff.verdict, diff.reason, diff.leftValue, diff.rightValue, diff.leftUnit, diff.rightUnit, nextEvidence);
    return Object.freeze({
      id: `${order}:${diff.parameter}`,
      order,
      featureId: diff.featureId,
      partId,
      parameter: diff.parameter,
      verdict: diff.verdict,
      symbol,
      text,
      choiceRequired: diff.choiceRequired,
      applicability,
      nextEvidence,
      locatable: partId !== null && diff.featureId.length > 0,
    });
  }));
}

export function visualAcceptance(env?: {readonly DISPLAY?: string | undefined}): VisualAcceptance {
  const display = env?.DISPLAY ?? displayFromRuntime();
  if (!display) {
    return Object.freeze({
      status: 'NOT_RUN',
      reason: 'DISPLAY is unset. Real WebGL screenshots were not taken. Offline state tests are separate and do not stand in for visual acceptance.',
    });
  }
  return Object.freeze({status: 'READY', display});
}

export function splitRatio(current: number, key: string): number {
  if (key === 'Home') return 0.15;
  if (key === 'End') return 0.85;
  if (key === 'ArrowLeft') return clampSplit(current - 0.05);
  if (key === 'ArrowRight') return clampSplit(current + 0.05);
  return clampSplit(current);
}

export function splitFromPointer(clientX: number, left: number, width: number): number {
  if (!(width > 0) || !finite(clientX) || !finite(left)) {
    throw new CompareRefusal('incomplete', '分割线缺少有效宽度。分割比例保持不变。');
  }
  return clampSplit((clientX - left) / width);
}

export function clampSplit(ratio: number): number {
  if (!finite(ratio)) throw new CompareRefusal('incomplete', '分割比例必须是有限值。');
  return Math.min(0.85, Math.max(0.15, ratio));
}

function assertComparable(left: CompareBinding, right: CompareBinding, leftSlot: CompareSlot, rightSlot: CompareSlot): void {
  if (left.originalId !== right.originalId || left.featureId !== right.featureId || left.partId !== right.partId) {
    throw new CompareRefusal('identity-mismatch', '两侧原车、特征或零件身份不一致。拒绝比较，未改任何槽和视角。');
  }
  if (left.revisionId === right.revisionId && left.contentIdentity !== right.contentIdentity) {
    throw new CompareRefusal('identity-mismatch', '同一版本号对应两份内容身份。拒绝比较，未改任何槽和视角。');
  }
  if (left.contentIdentity === right.contentIdentity && (leftSlot.heightM !== rightSlot.heightM || leftSlot.spanM !== rightSlot.spanM || leftSlot.angleRad !== rightSlot.angleRad)) {
    throw new CompareRefusal('identity-mismatch', '内容身份相同但尺寸不同。拒绝把这份记录当成差异。');
  }
}

function assertReportBinding(report: ChecksReport, slot: CompareSlot): void {
  if (report.revisionId !== slot.binding.revisionId || report.contentIdentity !== slot.binding.contentIdentity) {
    throw new CompareRefusal('identity-mismatch', '检查结果绑定的不是这个比较槽的版本。拒绝采用，未改已显示的证据。');
  }
  if (report.scientificStatus !== 'unvalidated') {
    throw new CompareRefusal('identity-mismatch', '检查结果的科学状态不是 unvalidated。拒绝采用。');
  }
}

function currentRecord(report: ChecksReport, kind: CheckKind): CheckRecord {
  if (kind === 'mass') return report.current.mass;
  if (kind === 'mass-constraint') return report.current.massConstraint;
  if (kind === 'tailgate-clearance') return report.current.tailgateClearance;
  return report.current.aero;
}

function statusRow(kind: CheckKind, left: CheckRecord, right: CheckRecord): EvidenceRow {
  const leftFields = checkFields(left);
  const rightFields = checkFields(right);
  const delta = kind === 'mass' || kind === 'mass-constraint'
    ? exactMassDelta(leftFields.unit === 'kg' ? leftFields.number : null, rightFields.unit === 'kg' ? rightFields.number : null)
    : null;
  const unknown = leftFields.status === 'unknown' || rightFields.status === 'unknown' || leftFields.status === 'invalid' || rightFields.status === 'invalid';
  const evidence = uniqueText([
    ...left.requiredEvidence,
    ...right.requiredEvidence,
    leftFields.invalidationReason ?? '',
    rightFields.invalidationReason ?? '',
  ]);
  const fallback = unknown ? fallbackEvidence(kind) : null;
  const nextEvidence = evidence || fallback;
  const symbol = leftFields.status === rightFields.status && delta === '0' ? statusSymbol(leftFields.status) : 'Δ';
  const text = [
    kindLabel(kind),
    `${statusWord(leftFields.status)} ${statusSymbol(leftFields.status)}`,
    '→',
    `${statusWord(rightFields.status)} ${statusSymbol(rightFields.status)}`,
    numberPhrase(leftFields.number, leftFields.unit),
    '→',
    numberPhrase(rightFields.number, rightFields.unit),
    delta === null ? '差值不计算' : `相差 ${delta}${leftFields.unit ?? rightFields.unit ?? ''}`,
    nextEvidence ? `下一步：${nextEvidence}` : '',
  ].filter(Boolean).join(' ');
  return Object.freeze({
    id: `check:${kind}`,
    kind,
    symbol,
    text,
    status: leftFields.status === rightFields.status ? leftFields.status : 'changed',
    number: rightFields.number,
    unit: rightFields.unit,
    delta,
    applicability: 'applicable',
    nextEvidence: nextEvidence || null,
    invalidationReason: rightFields.invalidationReason ?? leftFields.invalidationReason,
  });
}

function inputRow(id: string, label: string, left: string, right: string): EvidenceRow {
  const same = left === right;
  return Object.freeze({
    id: `input:${id}`,
    kind: id,
    symbol: same ? '=' : 'Δ',
    text: same ? `${label}相同 ${left}` : `${label} ${left} → ${right}`,
    status: same ? 'same' : 'changed',
    number: null,
    unit: null,
    delta: same ? '0' : null,
    applicability: 'applicable',
    nextEvidence: null,
    invalidationReason: null,
  });
}

function fallbackEvidence(kind: CheckKind): string {
  if (kind === 'mass' || kind === 'mass-constraint') return `${REQUIRED_EVIDENCE.solidVolume} ${REQUIRED_EVIDENCE.density} ${REQUIRED_EVIDENCE.fasteners}`;
  if (kind === 'tailgate-clearance') return `${REQUIRED_EVIDENCE.hingeTrajectory} ${REQUIRED_EVIDENCE.interferenceEnvelope}`;
  return REQUIRED_EVIDENCE.sameConfigurationAero;
}

function partIdFor(proposals: readonly ReviewProposal[], proposalId: string, featureId: string, parameter: string): string | null {
  const proposal = proposals.find(item => item.id === proposalId);
  if (!proposal) return null;
  const change = proposal.changes.find(item => item.featureId === featureId && item.parameter === parameter);
  return change?.partId ?? proposal.partId;
}

function nextEvidenceFor(
  verdict: ReviewVerdict,
  reason: string,
  evidenceGap: boolean,
  proposals: readonly ReviewProposal[],
  leftId: string,
  rightId: string,
): string | null {
  if (reason === 'units-differ') return NEXT_EVIDENCE.units;
  if (verdict === 'incomparable') return NEXT_EVIDENCE.incomparable;
  if (verdict === 'stale') return NEXT_EVIDENCE.stale;
  if (verdict === 'evidence-gap' || evidenceGap) {
    const missing = [leftId, rightId].flatMap(id => proposals.find(item => item.id === id)?.missing.map(item => item.item) ?? []);
    const extra = uniqueText(missing);
    return extra ? `${NEXT_EVIDENCE.evidenceGap} ${extra}` : NEXT_EVIDENCE.evidenceGap;
  }
  return null;
}

function anomalyText(
  parameter: string,
  verdict: ReviewVerdict,
  reason: string,
  left: number | null,
  right: number | null,
  leftUnit: string | null,
  rightUnit: string | null,
  nextEvidence: string | null,
): string {
  const word = verdict === 'incomparable' ? '不适用' : verdict === 'evidence-gap' ? '未知' : verdictWord(verdict);
  const values = `${left ?? '无'} ${leftUnit ?? ''} → ${right ?? '无'} ${rightUnit ?? ''}`.replace(/\s+/g, ' ').trim();
  const tail = nextEvidence ? `下一步：${nextEvidence}` : '';
  return `${symbolFor(verdict, reason)} ${word} ${parameter} ${reason} ${values} ${tail}`.replace(/\s+/g, ' ').trim();
}

function measure(
  name: MeasureName,
  parameter: 'heightM' | 'spanM' | 'angleRad',
  left: number,
  right: number,
  unit: 'm' | 'rad',
  displayUnit: 'mm' | 'deg',
): MeasureDelta {
  const displayLeft = displayUnit === 'mm' ? displayMillimetres(left) : displayDegrees(left);
  const displayRight = displayUnit === 'mm' ? displayMillimetres(right) : displayDegrees(right);
  const displayDelta = roundDisplay(displayRight - displayLeft);
  const delta = displayUnit === 'mm' ? displayDelta / 1000 : displayDelta * Math.PI / 180;
  const zero = displayDelta === 0;
  const label = name === 'height' ? '高度' : name === 'span' ? '跨度' : '角度';
  const symbol = zero ? '=' : 'Δ';
  const text = zero
    ? `${symbol} ${label}相同，相差 0 ${displayUnit}`
    : `${symbol} ${label} ${formatDisplay(displayLeft)} ${displayUnit} → ${formatDisplay(displayRight)} ${displayUnit}，相差 ${formatDisplay(displayDelta)} ${displayUnit}`;
  return Object.freeze({
    name,
    parameter,
    left,
    right,
    delta,
    unit,
    displayLeft,
    displayRight,
    displayDelta,
    displayUnit,
    symbol,
    text,
    zero,
  });
}

function stored(parameter: DesignParameter | undefined, name: string, unit: 'm' | 'rad'): number {
  if (!parameter) throw new CompareRefusal('incomplete', `特征缺少 ${name}。未装入比较槽。`);
  if (parameter.unit !== unit) throw new CompareRefusal('unit-mismatch', `${name} 的记录单位不是 ${unit}。不换算，未装入比较槽。`);
  if (!finite(parameter.value)) throw new CompareRefusal('incomplete', `${name} 不是有限值。未装入比较槽。`);
  return parameter.value;
}

function copyPositions(source: Float64Array): Float64Array {
  if (source.length === 0 || source.length % 3 !== 0) {
    throw new CompareRefusal('incomplete', '设计坐标顶点数量必须是 3 的正整数倍。');
  }
  for (const value of source) {
    if (!finite(value)) throw new CompareRefusal('incomplete', '设计坐标含有非有限值。未装入比较槽。');
  }
  return new Float64Array(source);
}

function untransform(positions: ArrayLike<number>, matrix: ArrayLike<number> | null): Float64Array {
  const out = new Float64Array(positions.length);
  if (!matrix) {
    for (let index = 0; index < positions.length; index += 1) out[index] = positions[index] ?? 0;
    return out;
  }
  if (matrix.length !== 16) throw new CompareRefusal('incomplete', '坐标变换必须是 16 个数的矩阵。拒绝把它当成设计差异。');
  const values: number[] = [];
  for (let index = 0; index < 16; index += 1) {
    const value = matrix[index];
    if (!finite(value)) throw new CompareRefusal('incomplete', '坐标变换含有非有限值。拒绝把它当成设计差异。');
    values.push(value);
  }
  const source = new THREE.Matrix4().fromArray(values);
  if (!Number.isFinite(source.determinant()) || Math.abs(source.determinant()) < 1e-12) {
    throw new CompareRefusal('incomplete', '坐标变换不可逆。拒绝把它当成设计差异。');
  }
  const inverse = source.clone().invert();
  const vector = new THREE.Vector3();
  for (let index = 0; index < positions.length; index += 3) {
    vector.set(positions[index] ?? 0, positions[index + 1] ?? 0, positions[index + 2] ?? 0).applyMatrix4(inverse);
    out[index] = vector.x;
    out[index + 1] = vector.y;
    out[index + 2] = vector.z;
  }
  return out;
}

function reduceDecimal(num: bigint, den: bigint): Decimal {
  if (den <= 0n || num < 0n) throw new CompareRefusal('incomplete', '质量差值不是有限十进制。不改用二进制浮点。');
  let a = num;
  let b = den;
  while (b !== 0n) {
    const next = a % b;
    a = b;
    b = next;
  }
  return {num: num / a, den: den / a};
}

function uniqueText(values: readonly string[]): string {
  const seen = new Set<string>();
  const kept: string[] = [];
  for (const value of values) {
    const text = value.trim();
    if (!text || seen.has(text)) continue;
    seen.add(text);
    kept.push(text);
  }
  return kept.join(' ');
}

function numberPhrase(number: string | null, unit: string | null): string {
  if (number === null) return '无数值';
  return unit ? `${number} ${unit}` : number;
}

function kindLabel(kind: CheckKind): string {
  if (kind === 'mass') return '质量';
  if (kind === 'mass-constraint') return '质量门槛';
  if (kind === 'tailgate-clearance') return '尾门间隙';
  return '气动证据';
}

function statusWord(status: CheckStatus): string {
  if (status === 'computable') return '可计算';
  if (status === 'met') return '满足';
  if (status === 'not-met') return '不满足';
  if (status === 'known') return '已知';
  if (status === 'unknown') return '未知';
  if (status === 'invalid') return '无效';
  return '过时';
}

function statusSymbol(status: CheckStatus): string {
  if (status === 'met' || status === 'known' || status === 'computable') return status === 'met' ? '✓' : '#';
  if (status === 'not-met' || status === 'invalid' || status === 'stale') return status === 'not-met' ? '✗' : '!';
  return '?';
}

function symbolFor(verdict: ReviewVerdict, reason: string): string {
  if (reason === 'units-differ' || verdict === 'incomparable') return '—';
  if (verdict === 'same') return '=';
  if (verdict === 'conflict') return '≠';
  if (verdict === 'stale') return '!';
  return '?';
}

function verdictWord(verdict: ReviewVerdict): string {
  if (verdict === 'same') return '相同';
  if (verdict === 'conflict') return '冲突';
  if (verdict === 'incomparable') return '不适用';
  if (verdict === 'evidence-gap') return '未知';
  return '过时';
}

function roundDisplay(value: number): number {
  const rounded = Math.round(value * 1e6) / 1e6;
  return Object.is(rounded, -0) ? 0 : rounded;
}

function formatDisplay(value: number): string {
  if (Number.isInteger(value)) return String(value);
  return String(roundDisplay(value));
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function displayFromRuntime(): string | undefined {
  const runtime = globalThis as {process?: {env?: {DISPLAY?: string}}};
  const display = runtime.process?.env?.DISPLAY;
  return typeof display === 'string' && display.length > 0 ? display : undefined;
}

function freezeView(view: CompareViewState): CompareViewState {
  return Object.freeze({
    ...view,
    camera: Object.freeze({...view.camera}),
    orientation: Object.freeze([...view.orientation]) as readonly [number, number, number, number],
    section: view.section ? Object.freeze({...view.section}) : null,
    clip: Object.freeze({...view.clip}),
  });
}
