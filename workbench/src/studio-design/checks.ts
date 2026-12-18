/**
 * Per-version mass screen and evidence state for later review and export.
 *
 * Mass is explicit solid volume (m³) × density (kg/m³) + fastener mass (kg),
 * compared with the unchanged engineering limit of ≤ 3 kg. The comparison uses
 * exact decimals. A display string is never the decision.
 *
 * Material volume is not the bounding-box volume. A display shell is not a solid.
 * Missing fasteners, illegal numbers, and a volume bound to another version do not
 * become zero.
 *
 * Four results stay separate: computable mass, the limit decision, tailgate
 * clearance, and aero evidence. Hood motion is not tailgate motion. Lip shape
 * is not a CdA.
 *
 * Geometry, material, condition, and source changes mark only the results that
 * use that input. Camera, color, and labels are ignored. Old records stay in the
 * ledger. G8 and G10 should read status, number, unit, basis, and invalidationReason.
 *
 * Identifiers come from the G1 revision record (revisionId and contentIdentity).
 * This module does not render, chat, or solve, and it does not read feature parameters.
 * scientificStatus stays unvalidated.
 */

import {PROVENANCE_LEVELS, SCIENTIFIC_STATUS} from './revision.ts';
import type {DesignRevision} from './revision.ts';
import {
  MASS_LIMIT_KG,
  addDecimal,
  addInterval,
  canonicalDecimal,
  classifyAgainstMassLimit,
  compareDecimal,
  multiplyDecimal,
  multiplyNonNegativeInterval,
  parseUnsignedDecimal,
  pointInterval,
} from './checks-decimal.ts';
import type {Decimal, DecimalInterval} from './checks-decimal.ts';

export {
  MASS_LIMIT_KG,
  canonicalDecimal,
  classifyAgainstMassLimit,
  exactMassKg,
  formatDisplayDecimal,
  parseUnsignedDecimal,
} from './checks-decimal.ts';

export const CHECKS_SCHEMA = 'studio-design-checks-1' as const;
export const MASS_LIMIT_COMPARISON = '<=' as const;

export const MASS_SIMPLIFICATION =
  '质量初筛等于显式实体材料体积（m³）乘以密度（kg/m³），再加上安装件质量（kg）。'
  + '材料体积不是外包络体积。展示壳面不是实体。'
  + '未提供的安装件、非法量纲、以及未绑定本版本的体积都不能当作 0。'
  + '不确定范围随输入给出；未给出额外不确定度时，区间退化为该精确十进制值，这不是测量不确定度评定。'
  + `工程门槛是质量 ≤ ${MASS_LIMIT_KG} kg，保持不变。科学状态维持 unvalidated。`;

export const CLEARANCE_SIMPLIFICATION =
  '尾门间隙只来自绑定本版本内容身份的铰链轨迹和干涉包络。机盖动画不是尾门开合。缺少轨迹或包络时保持 unknown，不用其他动画填 0。';

export const AERO_SIMPLIFICATION =
  '气动证据只接受与本版本几何内容身份和同一工况绑定的依据。不从尾唇外形推算 CdA。缺少同配置依据时保持 unknown。';

export const MASS_METHOD =
  '把每个实体材料体积（m³）与密度（kg/m³）按精确十进制相乘，再加安装件质量（kg）。比较前不做显示舍入，也不把二进制浮点当作判定值。';

export const CONSTRAINT_METHOD =
  '用质量闭区间与不变的工程门槛 ≤ 3 kg 做精确十进制比较。上端 ≤ 3 为满足，下端 > 3 为不满足，两端落在门槛两侧为 unknown。显示字符串不参与比较。';

export const CLEARANCE_METHOD =
  '读取绑定本版本的尾门铰链轨迹和干涉包络，报告其中给出的最小间隙（m）。缺一项则保持 unknown。机盖动画不读取为间隙。';

export const AERO_METHOD =
  '只转写与本版本几何和同一工况绑定的气动依据（m²）。不从尾唇高度、跨度、角度或圆角推算 CdA。';

export const REQUIRED_EVIDENCE = {
  solidVolume: '需要绑定本版本内容身份的实体材料体积（m³）。材料体积不是外包络体积，展示壳面不能充当实体。',
  density: '需要材料密度（kg/m³）和来源。',
  fasteners: '需要绑定本版本的安装件质量（kg）。缺失不能记为 0。',
  hingeTrajectory: '需要绑定本版本内容身份的尾门铰链轨迹。机盖动画不能代替尾门开合。',
  interferenceEnvelope: '需要绑定本版本内容身份的尾门干涉包络。',
  sameConfigurationAero: '需要与本版本几何内容身份和同一工况绑定的气动依据。不能从尾唇外形推算 CdA。',
  tighterMassInterval: '需要更窄的质量不确定范围，使整个区间落在 ≤ 3 kg 的一侧。显示舍入不能用来判定。',
} as const;

const STALE_REASON = {
  'geometry-changed': '几何内容身份已变化。此结果只绑定旧版本，保留追溯，不能当作当前物理结果。',
  'material-changed': '材料标识、密度或密度不确定度已变化。只使质量和质量约束过时。',
  'volume-changed': '同一几何内容身份下的材料体积已变化。只使质量和质量约束过时。',
  'fastener-changed': '安装件质量已变化。只使质量和质量约束过时。',
  'source-changed': '来源已变化。只使使用该来源的结果过时。',
  'condition-changed': '工况已变化。只使气动证据过时。旧气动依据不能用于新工况，也不能从外形补算 CdA。',
  'clearance-changed': '尾门铰链轨迹、干涉包络或间隙已变化。只使尾门间隙过时。机盖动画不能填这个结果。',
  'aero-changed': '同配置气动依据已变化。只使气动证据过时。没有从尾唇外形推算 CdA。',
  'evidence-removed': '原先用于该结果的证据已不在本次输入中。旧数值保留追溯，当前不能沿用。',
} as const;

export type StaleCode = keyof typeof STALE_REASON;

export const CHECK_KINDS = ['mass', 'mass-constraint', 'tailgate-clearance', 'aero'] as const;
export type CheckKind = (typeof CHECK_KINDS)[number];

export const CHECK_STATUSES = [
  'computable',
  'met',
  'not-met',
  'known',
  'unknown',
  'invalid',
  'stale',
] as const;
export type CheckStatus = (typeof CHECK_STATUSES)[number];

export type CheckProvenance = (typeof PROVENANCE_LEVELS)[number];
export type CheckUnit = 'kg' | 'm' | 'm2';

export type UncertaintyInput = {
  readonly low: string;
  readonly high: string;
};

export type MassPartInput = {
  readonly partId: string;
  readonly materialId: string;
  readonly volumeKind: 'solid-material' | 'display-shell' | 'bounding-box';
  readonly volumeM3: string;
  readonly volumeUnit: string;
  readonly volumeUncertaintyM3: UncertaintyInput | null;
  readonly densityKgPerM3: string;
  readonly densityUnit: string;
  readonly densityUncertaintyKgPerM3: UncertaintyInput | null;
  readonly source: CheckProvenance;
  readonly revisionId: string;
  readonly contentIdentity: string;
};

export type FastenerInput =
  | {
    readonly present: true;
    readonly massKg: string;
    readonly massUnit: string;
    readonly uncertaintyKg: UncertaintyInput | null;
    readonly source: CheckProvenance;
    readonly revisionId: string;
    readonly contentIdentity: string;
  }
  | {readonly present: false};

export type BoundEvidence = {
  readonly documentId: string;
  readonly revisionId: string;
  readonly contentIdentity: string;
  readonly source: CheckProvenance;
};

export type MotionInput =
  | {readonly kind: 'absent'}
  | {readonly kind: 'hood-animation'; readonly animationId?: string}
  | {
    readonly kind: 'tailgate';
    readonly hingeTrajectory: BoundEvidence | null;
    readonly interferenceEnvelope: BoundEvidence | null;
    readonly clearanceM: string;
    readonly clearanceUnit: string;
    readonly clearanceUncertaintyM: UncertaintyInput | null;
    readonly source: CheckProvenance;
  };

export type AeroInput =
  | {readonly kind: 'absent'}
  | {readonly kind: 'lip-shape'}
  | {
    readonly kind: 'same-configuration';
    readonly conditionId: string;
    readonly cdaM2: string;
    readonly cdaUnit: string;
    readonly cdaUncertaintyM2: UncertaintyInput | null;
    readonly source: CheckProvenance;
    readonly revisionId: string;
    readonly contentIdentity: string;
  };

export type ScreenInput = {
  readonly parts: readonly MassPartInput[];
  readonly fasteners: FastenerInput;
  readonly motion: MotionInput;
  readonly aero: AeroInput;
  readonly conditionId: string;
  readonly presentation?: {
    readonly camera?: unknown;
    readonly color?: unknown;
    readonly label?: unknown;
  };
};

export type CheckSource = {
  readonly role: 'volume' | 'density' | 'fastener' | 'hinge-trajectory' | 'interference-envelope' | 'aero' | 'limit';
  readonly source: string;
  readonly revisionId: string | null;
  readonly contentIdentity: string | null;
  readonly detail: string;
};

export type CheckUncertainty = {
  readonly low: string;
  readonly high: string;
  readonly unit: string;
  readonly note: string;
};

/** Physical inputs that decide staleness. Revision labels, cameras, colors, and display text are absent. */
export type CheckFactors = {
  readonly contentIdentity: string;
  readonly volume: string;
  readonly material: string;
  readonly fastener: string;
  readonly massSource: string;
  readonly conditionId: string;
  readonly clearance: string;
  readonly clearanceSource: string;
  readonly aero: string;
  readonly aeroSource: string;
};

export type CheckBasis = {
  readonly simplification: string;
  readonly formula: string;
  readonly method: string;
  readonly sources: readonly CheckSource[];
  readonly units: readonly string[];
  readonly uncertainty: CheckUncertainty | null;
  readonly revisionId: string;
  readonly contentIdentity: string;
  readonly conditionId: string | null;
  readonly scientificStatus: typeof SCIENTIFIC_STATUS;
  readonly factors: CheckFactors;
};

export type CheckRecord = {
  readonly id: string;
  readonly kind: CheckKind;
  readonly status: CheckStatus;
  readonly number: string | null;
  readonly unit: CheckUnit | null;
  readonly basis: CheckBasis;
  readonly reasonCode: string | null;
  readonly reason: string | null;
  readonly invalidationReason: string | null;
  readonly invalidationCode: StaleCode | null;
  readonly requiredEvidence: readonly string[];
  readonly fingerprint: string;
  readonly supersedes: string | null;
  readonly disposition: 'current' | 'retained' | 'stale';
};

export type ChecksReport = {
  readonly schema: typeof CHECKS_SCHEMA;
  readonly scientificStatus: typeof SCIENTIFIC_STATUS;
  readonly massLimitKg: typeof MASS_LIMIT_KG;
  readonly massLimitComparison: typeof MASS_LIMIT_COMPARISON;
  readonly revisionId: string;
  readonly contentIdentity: string;
  readonly simplification: string;
  readonly records: readonly CheckRecord[];
  readonly current: {
    readonly mass: CheckRecord;
    readonly massConstraint: CheckRecord;
    readonly tailgateClearance: CheckRecord;
    readonly aero: CheckRecord;
  };
};

/** Fields G8 and G10 should read. Status is the decision; the display string is not. */
export function checkFields(record: CheckRecord): {
  readonly status: CheckStatus;
  readonly number: string | null;
  readonly unit: CheckUnit | null;
  readonly basis: CheckBasis;
  readonly invalidationReason: string | null;
} {
  return {
    status: record.status,
    number: record.number,
    unit: record.unit,
    basis: record.basis,
    invalidationReason: record.invalidationReason,
  };
}

const HEX_64 = /^[0-9a-f]{64}$/;
const ID_TEXT = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/;
const INPUT_KEYS = ['parts', 'fasteners', 'motion', 'aero', 'conditionId', 'presentation'];
const ZERO: Decimal = {num: 0n, den: 1n};

type Binding = {readonly revisionId: string; readonly contentIdentity: string};
type ChannelFailure = {
  readonly status: 'invalid' | 'unknown';
  readonly reasonCode: string;
  readonly reason: string;
  readonly requiredEvidence: readonly string[];
};

type MassOutcome = {
  readonly failure: ChannelFailure | null;
  readonly nominal: Decimal | null;
  readonly interval: DecimalInterval | null;
  readonly sources: readonly CheckSource[];
  readonly volume: string;
  readonly material: string;
  readonly fastener: string;
  readonly massSource: string;
};

type EvidenceOutcome = {
  readonly failure: ChannelFailure | null;
  readonly number: string | null;
  readonly unit: CheckUnit | null;
  readonly uncertainty: CheckUncertainty | null;
  readonly sources: readonly CheckSource[];
  readonly key: string;
  readonly sourceKey: string;
  readonly known: boolean;
};

type Draft = {
  readonly kind: CheckKind;
  readonly status: CheckStatus;
  readonly number: string | null;
  readonly unit: CheckUnit | null;
  readonly basis: CheckBasis;
  readonly reasonCode: string | null;
  readonly reason: string | null;
  readonly requiredEvidence: readonly string[];
  readonly fingerprint: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function exact(value: unknown, keys: readonly string[]): Record<string, unknown> | null {
  if (!isRecord(value)) return null;
  const present = Object.keys(value);
  if (present.length !== keys.length) return null;
  for (const key of keys) {
    if (!Object.hasOwn(value, key)) return null;
  }
  return value;
}

function isId(value: unknown): value is string {
  return typeof value === 'string' && ID_TEXT.test(value);
}

function isProvenance(value: unknown): value is CheckProvenance {
  return typeof value === 'string' && (PROVENANCE_LEVELS as readonly string[]).includes(value);
}

function bindingOf(revision: DesignRevision | null): Binding | null {
  if (!isRecord(revision)) return null;
  const revisionId = revision.revisionId;
  const contentIdentity = revision.contentIdentity;
  if (typeof revisionId !== 'string' || !HEX_64.test(revisionId)) return null;
  if (typeof contentIdentity !== 'string' || !HEX_64.test(contentIdentity)) return null;
  return {revisionId, contentIdentity};
}

function classifyBinding(revisionId: unknown, contentIdentity: unknown, revision: Binding): 'ok' | 'unbound' | 'mismatch' {
  if (typeof revisionId !== 'string' || typeof contentIdentity !== 'string') return 'unbound';
  if (!HEX_64.test(revisionId) || !HEX_64.test(contentIdentity)) return 'unbound';
  if (revisionId !== revision.revisionId || contentIdentity !== revision.contentIdentity) return 'mismatch';
  return 'ok';
}

function uncertaintyNote(low: string, high: string, propagated: boolean): string {
  if (low === high) return '未提供额外不确定度，区间等于该精确十进制值。这不是测量不确定度评定。';
  if (propagated) return '闭区间来自输入的体积、密度和安装件不确定度，端点按精确十进制相乘相加。';
  return '闭区间来自该证据自带的不确定度，端点是精确十进制。';
}

function readSpan(nominal: Decimal, uncertainty: unknown): {interval: DecimalInterval} | {error: 'shape' | 'value'} {
  if (uncertainty === null) return {interval: pointInterval(nominal)};
  const record = exact(uncertainty, ['low', 'high']);
  if (!record) return {error: 'shape'};
  const low = parseUnsignedDecimal(record.low);
  const high = parseUnsignedDecimal(record.high);
  if (!low || !high) return {error: 'value'};
  if (compareDecimal(low, high) > 0) return {error: 'value'};
  if (compareDecimal(low, nominal) > 0 || compareDecimal(nominal, high) > 0) return {error: 'value'};
  return {interval: {low, high}};
}

function spanText(interval: DecimalInterval): {low: string; high: string} {
  return {low: canonicalDecimal(interval.low), high: canonicalDecimal(interval.high)};
}

function emptyFactors(contentIdentity: string, conditionId: string): CheckFactors {
  return {
    contentIdentity,
    volume: 'missing',
    material: 'missing',
    fastener: 'absent',
    massSource: 'none',
    conditionId,
    clearance: 'absent',
    clearanceSource: 'none',
    aero: 'absent',
    aeroSource: 'none',
  };
}

function fingerprintOf(kind: CheckKind, factors: CheckFactors): string {
  if (kind === 'mass' || kind === 'mass-constraint') {
    return `${kind}|${factors.contentIdentity}|${factors.volume}|${factors.material}|${factors.fastener}|${factors.massSource}`;
  }
  if (kind === 'tailgate-clearance') {
    return `${kind}|${factors.contentIdentity}|${factors.clearance}|${factors.clearanceSource}`;
  }
  return `${kind}|${factors.contentIdentity}|${factors.conditionId}|${factors.aero}|${factors.aeroSource}`;
}

function limitSource(): CheckSource {
  return {
    role: 'limit',
    source: 'engineering-threshold',
    revisionId: null,
    contentIdentity: null,
    detail: `质量 ≤ ${MASS_LIMIT_KG} kg，工程门槛保持不变`,
  };
}

function basisFor(
  revision: Binding,
  conditionId: string | null,
  factors: CheckFactors,
  simplification: string,
  formula: string,
  method: string,
  units: readonly string[],
  sources: readonly CheckSource[],
  uncertainty: CheckUncertainty | null,
): CheckBasis {
  return {
    simplification,
    formula,
    method,
    sources,
    units,
    uncertainty,
    revisionId: revision.revisionId,
    contentIdentity: revision.contentIdentity,
    conditionId,
    scientificStatus: SCIENTIFIC_STATUS,
    factors,
  };
}

function readPart(value: unknown): MassPartInput | ChannelFailure {
  const record = exact(value, [
    'partId', 'materialId', 'volumeKind', 'volumeM3', 'volumeUnit', 'volumeUncertaintyM3',
    'densityKgPerM3', 'densityUnit', 'densityUncertaintyKgPerM3', 'source', 'revisionId', 'contentIdentity',
  ]);
  if (!record || !isId(record.partId) || !isId(record.materialId) || !isProvenance(record.source)) {
    return {status: 'invalid', reasonCode: 'illegal-field', reason: '质量零件的字段不完整或标识非法。未把该零件记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.solidVolume, REQUIRED_EVIDENCE.density]};
  }
  if (record.volumeKind !== 'solid-material' && record.volumeKind !== 'display-shell' && record.volumeKind !== 'bounding-box') {
    return {status: 'invalid', reasonCode: 'illegal-field', reason: '体积种类必须是实体材料、展示壳面或外包络。未计算质量。', requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]};
  }
  return record as unknown as MassPartInput;
}

function evaluateMass(input: ScreenInput, revision: Binding): MassOutcome {
  if (!Array.isArray(input.parts)) {
    return {
      failure: {status: 'invalid', reasonCode: 'incomplete', reason: '质量零件表缺失。未把质量记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]},
      nominal: null,
      interval: null,
      sources: [],
      volume: 'missing',
      material: 'missing',
      fastener: 'absent',
      massSource: 'none',
    };
  }
  const seen = new Set<string>();
  const parts: MassPartInput[] = [];
  for (const item of input.parts) {
    const read = readPart(item);
    if ('reasonCode' in read && !('partId' in read)) {
      return {failure: read, nominal: null, interval: null, sources: [], volume: 'illegal-field', material: 'missing', fastener: 'absent', massSource: 'none'};
    }
    const part = read as MassPartInput;
    if (seen.has(part.partId)) {
      return {
        failure: {status: 'invalid', reasonCode: 'illegal-field', reason: `零件 ${part.partId} 重复。未把重复件累加或记为 0。`, requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]},
        nominal: null,
        interval: null,
        sources: [],
        volume: 'illegal-field',
        material: 'missing',
        fastener: 'absent',
        massSource: 'none',
      };
    }
    seen.add(part.partId);
    parts.push(part);
  }
  parts.sort((left, right) => left.partId < right.partId ? -1 : left.partId > right.partId ? 1 : 0);
  if (parts.length === 0) {
    const fastener = evaluateFastener(input.fasteners, revision);
    if (fastener.failure && fastener.failure.status === 'invalid') {
      return {failure: fastener.failure, nominal: null, interval: null, sources: [], volume: 'missing', material: 'missing', fastener: fastener.fastener, massSource: 'none'};
    }
    const required: string[] = [REQUIRED_EVIDENCE.solidVolume];
    if (fastener.failure?.reasonCode === 'missing-fasteners') required.push(REQUIRED_EVIDENCE.fasteners);
    return {
      failure: {status: 'unknown', reasonCode: 'missing-parts', reason: '没有绑定本版本的实体零件。缺失零件不能记为 0。', requiredEvidence: required},
      nominal: null,
      interval: null,
      sources: [],
      volume: 'missing',
      material: 'missing',
      fastener: fastener.fastener,
      massSource: 'none',
    };
  }
  for (const part of parts) {
    if (part.volumeKind === 'display-shell') {
      return {
        failure: {status: 'invalid', reasonCode: 'display-shell-not-solid', reason: `零件 ${part.partId} 是展示壳面。壳面不能充当实体，体积不能进入质量。`, requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]},
        nominal: null,
        interval: null,
        sources: [],
        volume: `display-shell|${part.partId}`,
        material: 'missing',
        fastener: 'absent',
        massSource: 'none',
      };
    }
    if (part.volumeKind === 'bounding-box') {
      return {
        failure: {status: 'invalid', reasonCode: 'bounding-box-not-material-volume', reason: `零件 ${part.partId} 给出的是外包络体积。外包络不是材料体积，不能进入质量。`, requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]},
        nominal: null,
        interval: null,
        sources: [],
        volume: `bounding-box|${part.partId}`,
        material: 'missing',
        fastener: 'absent',
        massSource: 'none',
      };
    }
    const bound = classifyBinding(part.revisionId, part.contentIdentity, revision);
    if (bound === 'unbound') {
      return {
        failure: {status: 'invalid', reasonCode: 'volume-unbound', reason: `零件 ${part.partId} 的体积没有绑定本版本。未绑定的体积不能记为 0。`, requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]},
        nominal: null,
        interval: null,
        sources: [],
        volume: `unbound|${part.partId}`,
        material: 'missing',
        fastener: 'absent',
        massSource: 'none',
      };
    }
    if (bound === 'mismatch') {
      return {
        failure: {status: 'invalid', reasonCode: 'version-mismatch', reason: `零件 ${part.partId} 的体积绑定的不是本版本。错配的体积不能记为 0，也不能沿用到这个版本。`, requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]},
        nominal: null,
        interval: null,
        sources: [],
        volume: `mismatch|${part.partId}`,
        material: 'missing',
        fastener: 'absent',
        massSource: 'none',
      };
    }
    if (part.volumeUnit !== 'm3' || part.densityUnit !== 'kg/m3') {
      return {
        failure: {status: 'invalid', reasonCode: 'unit-mismatch', reason: `零件 ${part.partId} 的单位必须是 m³ 和 kg/m³。不换算错误单位，也不把该零件记为 0。`, requiredEvidence: [REQUIRED_EVIDENCE.solidVolume, REQUIRED_EVIDENCE.density]},
        nominal: null,
        interval: null,
        sources: [],
        volume: `unit|${part.partId}`,
        material: 'missing',
        fastener: 'absent',
        massSource: 'none',
      };
    }
  }
  const fastener = evaluateFastener(input.fasteners, revision);
  if (fastener.failure && fastener.failure.reasonCode !== 'missing-fasteners') {
    return {...fastenerBlocked(fastener.failure, fastener.fastener), sources: []};
  }
  const parsed: {
    part: MassPartInput;
    volume: Decimal;
    density: Decimal;
    volumeInterval: DecimalInterval;
    densityInterval: DecimalInterval;
  }[] = [];
  for (const part of parts) {
    const volume = parseUnsignedDecimal(part.volumeM3);
    const density = parseUnsignedDecimal(part.densityKgPerM3);
    if (!volume || !density) {
      return {
        failure: {status: 'invalid', reasonCode: 'illegal-number', reason: `零件 ${part.partId} 的体积或密度不是非负十进制数。非法数值不能记为 0。`, requiredEvidence: [REQUIRED_EVIDENCE.solidVolume, REQUIRED_EVIDENCE.density]},
        nominal: null,
        interval: null,
        sources: [],
        volume: `illegal-number|${part.partId}`,
        material: 'missing',
        fastener: fastener.fastener,
        massSource: 'none',
      };
    }
    const volumeSpan = readSpan(volume, part.volumeUncertaintyM3);
    const densitySpan = readSpan(density, part.densityUncertaintyKgPerM3);
    if ('error' in volumeSpan || 'error' in densitySpan) {
      const shape = ('error' in volumeSpan && volumeSpan.error === 'shape') || ('error' in densitySpan && densitySpan.error === 'shape');
      return {
        failure: {
          status: 'invalid',
          reasonCode: shape ? 'illegal-field' : 'illegal-uncertainty',
          reason: `零件 ${part.partId} 的不确定范围非法。不能收成一个点，也不能记为 0。`,
          requiredEvidence: [REQUIRED_EVIDENCE.solidVolume, REQUIRED_EVIDENCE.density],
        },
        nominal: null,
        interval: null,
        sources: [],
        volume: `illegal-uncertainty|${part.partId}`,
        material: 'missing',
        fastener: fastener.fastener,
        massSource: 'none',
      };
    }
    parsed.push({part, volume, density, volumeInterval: volumeSpan.interval, densityInterval: densitySpan.interval});
  }
  if (fastener.failure) {
    return {
      failure: fastener.failure,
      nominal: null,
      interval: null,
      sources: [],
      volume: parsed.map(item => volumeToken(item)).join(';'),
      material: parsed.map(item => materialToken(item)).join(';'),
      fastener: 'absent',
      massSource: 'none',
    };
  }
  let nominal = ZERO;
  let interval = pointInterval(ZERO);
  const sources: CheckSource[] = [];
  for (const item of parsed) {
    nominal = addDecimal(nominal, multiplyDecimal(item.volume, item.density));
    interval = addInterval(interval, multiplyNonNegativeInterval(item.volumeInterval, item.densityInterval));
    sources.push({
      role: 'volume',
      source: item.part.source,
      revisionId: revision.revisionId,
      contentIdentity: revision.contentIdentity,
      detail: `${item.part.partId} 实体材料体积 ${canonicalDecimal(item.volume)} m3`,
    });
    sources.push({
      role: 'density',
      source: item.part.source,
      revisionId: revision.revisionId,
      contentIdentity: revision.contentIdentity,
      detail: `${item.part.materialId} 密度 ${canonicalDecimal(item.density)} kg/m3`,
    });
  }
  nominal = addDecimal(nominal, fastener.nominal as Decimal);
  interval = addInterval(interval, fastener.interval as DecimalInterval);
  sources.push({
    role: 'fastener',
    source: fastener.source as string,
    revisionId: revision.revisionId,
    contentIdentity: revision.contentIdentity,
    detail: `安装件 ${canonicalDecimal(fastener.nominal as Decimal)} kg`,
  });
  return {
    failure: null,
    nominal,
    interval,
    sources,
    volume: parsed.map(item => volumeToken(item)).join(';'),
    material: parsed.map(item => materialToken(item)).join(';'),
    fastener: fastener.fastener,
    massSource: `${parsed.map(item => `${item.part.partId}|${item.part.source}`).join(';')}|fastener|${fastener.source as string}`,
  };
}

function volumeToken(item: {part: MassPartInput; volume: Decimal; volumeInterval: DecimalInterval}): string {
  const ends = spanText(item.volumeInterval);
  return `${item.part.partId}|solid|${canonicalDecimal(item.volume)}|${ends.low}|${ends.high}`;
}

function materialToken(item: {part: MassPartInput; density: Decimal; densityInterval: DecimalInterval}): string {
  const ends = spanText(item.densityInterval);
  return `${item.part.materialId}|${canonicalDecimal(item.density)}|${ends.low}|${ends.high}`;
}

function fastenerBlocked(failure: ChannelFailure, fastener: string): MassOutcome {
  return {failure, nominal: null, interval: null, sources: [], volume: 'unchecked', material: 'missing', fastener, massSource: 'none'};
}

function evaluateFastener(value: unknown, revision: Binding): {
  failure: ChannelFailure | null;
  nominal: Decimal | null;
  interval: DecimalInterval | null;
  fastener: string;
  source: string | null;
} {
  if (!isRecord(value) || (value.present !== true && value.present !== false)) {
    return {failure: {status: 'invalid', reasonCode: 'incomplete', reason: '安装件记录缺失。缺失不能记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]}, nominal: null, interval: null, fastener: 'absent', source: null};
  }
  if (value.present === false) {
    if (Object.keys(value).length !== 1) {
      return {failure: {status: 'invalid', reasonCode: 'illegal-field', reason: '安装件缺失记录里不能夹带质量。缺失不能记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]}, nominal: null, interval: null, fastener: 'absent', source: null};
    }
    return {failure: {status: 'unknown', reasonCode: 'missing-fasteners', reason: '安装件质量缺失。缺失不能记为 0，也不能只报告材料体积那一部分。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]}, nominal: null, interval: null, fastener: 'absent', source: null};
  }
  const record = exact(value, ['present', 'massKg', 'massUnit', 'uncertaintyKg', 'source', 'revisionId', 'contentIdentity']);
  if (!record || !isProvenance(record.source)) {
    return {failure: {status: 'invalid', reasonCode: 'illegal-field', reason: '安装件字段不完整。不能把缺字段记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]}, nominal: null, interval: null, fastener: 'illegal-field', source: null};
  }
  const bound = classifyBinding(record.revisionId, record.contentIdentity, revision);
  if (bound === 'unbound') {
    return {failure: {status: 'invalid', reasonCode: 'volume-unbound', reason: '安装件质量没有绑定本版本。未绑定不能记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]}, nominal: null, interval: null, fastener: 'unbound', source: null};
  }
  if (bound === 'mismatch') {
    return {failure: {status: 'invalid', reasonCode: 'version-mismatch', reason: '安装件质量绑定的不是本版本。错配不能记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]}, nominal: null, interval: null, fastener: 'mismatch', source: null};
  }
  if (record.massUnit !== 'kg') {
    return {failure: {status: 'invalid', reasonCode: 'unit-mismatch', reason: '安装件质量的单位必须是 kg。不换算，也不记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]}, nominal: null, interval: null, fastener: 'unit', source: null};
  }
  const mass = parseUnsignedDecimal(record.massKg);
  if (!mass) {
    return {failure: {status: 'invalid', reasonCode: 'illegal-number', reason: '安装件质量不是非负十进制数。非法数值不能记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]}, nominal: null, interval: null, fastener: 'illegal-number', source: null};
  }
  const span = readSpan(mass, record.uncertaintyKg);
  if ('error' in span) {
    return {
      failure: {status: 'invalid', reasonCode: span.error === 'shape' ? 'illegal-field' : 'illegal-uncertainty', reason: '安装件不确定范围非法。不能记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.fasteners]},
      nominal: null,
      interval: null,
      fastener: 'illegal-uncertainty',
      source: null,
    };
  }
  const ends = spanText(span.interval);
  return {failure: null, nominal: mass, interval: span.interval, fastener: `present|${canonicalDecimal(mass)}|${ends.low}|${ends.high}`, source: record.source};
}

function readBound(value: unknown, revision: Binding): {ok: true; documentId: string; source: CheckProvenance} | {ok: false; code: 'incomplete' | 'unbound' | 'mismatch'} {
  const record = exact(value, ['documentId', 'revisionId', 'contentIdentity', 'source']);
  if (!record || !isId(record.documentId) || !isProvenance(record.source)) return {ok: false, code: 'incomplete'};
  const bound = classifyBinding(record.revisionId, record.contentIdentity, revision);
  if (bound !== 'ok') return {ok: false, code: bound};
  return {ok: true, documentId: record.documentId, source: record.source};
}

function evaluateMotion(value: unknown, revision: Binding): EvidenceOutcome {
  if (!isRecord(value) || typeof value.kind !== 'string') {
    return evidenceFailure('unknown', 'missing-tailgate-evidence', '没有尾门运动证据。缺少铰链轨迹和干涉包络时保持 unknown。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'absent', 'none');
  }
  if (value.kind === 'hood-animation') {
    return evidenceFailure('unknown', 'hood-animation-is-not-tailgate', '机盖动画不是尾门开合。不能用它充当铰链轨迹或干涉包络。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'hood', 'none');
  }
  if (value.kind === 'absent') {
    if (Object.keys(value).length !== 1) {
      return evidenceFailure('invalid', 'illegal-field', '尾门证据缺失记录含有多余字段。不能把多余字段当成间隙。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'absent', 'none');
    }
    return evidenceFailure('unknown', 'missing-tailgate-evidence', '没有尾门运动证据。缺少铰链轨迹和干涉包络时保持 unknown。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'absent', 'none');
  }
  if (value.kind !== 'tailgate') {
    return evidenceFailure('unknown', 'missing-tailgate-evidence', '这份运动记录不是尾门铰链轨迹。保持 unknown。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'absent', 'none');
  }
  const record = exact(value, ['kind', 'hingeTrajectory', 'interferenceEnvelope', 'clearanceM', 'clearanceUnit', 'clearanceUncertaintyM', 'source']);
  if (!record || !isProvenance(record.source)) {
    return evidenceFailure('invalid', 'illegal-field', '尾门间隙字段不完整。不能把缺字段记为 0。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'illegal-field', 'none');
  }
  const required: string[] = [];
  if (record.hingeTrajectory === null) required.push(REQUIRED_EVIDENCE.hingeTrajectory);
  if (record.interferenceEnvelope === null) required.push(REQUIRED_EVIDENCE.interferenceEnvelope);
  if (required.length > 0) {
    const code = record.hingeTrajectory === null && record.interferenceEnvelope === null
      ? 'missing-tailgate-evidence'
      : record.hingeTrajectory === null
        ? 'missing-hinge-trajectory'
        : 'missing-interference-envelope';
    return evidenceFailure('unknown', code, '尾门间隙还缺证据。已有的另一项不能单独变成间隙，也不能记为 0。', required, 'absent', 'none');
  }
  const hinge = readBound(record.hingeTrajectory, revision);
  const envelope = readBound(record.interferenceEnvelope, revision);
  if (!hinge.ok || !envelope.ok) {
    const code = !hinge.ok && hinge.code === 'mismatch' || !envelope.ok && envelope.code === 'mismatch'
      ? 'version-mismatch'
      : !hinge.ok && hinge.code === 'unbound' || !envelope.ok && envelope.code === 'unbound'
        ? 'volume-unbound'
        : 'incomplete';
    const reason = code === 'version-mismatch'
      ? '尾门轨迹或干涉包络绑定的不是本版本。错配证据不能当作本版本间隙。'
      : code === 'volume-unbound'
        ? '尾门轨迹或干涉包络没有绑定本版本。未绑定不能记为 0。'
        : '尾门轨迹或干涉包络的记录不完整。不能记为 0。';
    return evidenceFailure('invalid', code, reason, [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], code, 'none');
  }
  if (record.clearanceUnit !== 'm') {
    return evidenceFailure('invalid', 'unit-mismatch', '尾门间隙的单位必须是 m。不换算，也不记为 0。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'unit', 'none');
  }
  const clearance = parseUnsignedDecimal(record.clearanceM);
  if (!clearance) {
    return evidenceFailure('invalid', 'illegal-number', '尾门间隙不是非负十进制数。非法数值不能记为 0。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'illegal-number', 'none');
  }
  const span = readSpan(clearance, record.clearanceUncertaintyM);
  if ('error' in span) {
    return evidenceFailure('invalid', span.error === 'shape' ? 'illegal-field' : 'illegal-uncertainty', '尾门间隙的不确定范围非法。不能记为 0。', [REQUIRED_EVIDENCE.hingeTrajectory, REQUIRED_EVIDENCE.interferenceEnvelope], 'illegal-uncertainty', 'none');
  }
  const ends = spanText(span.interval);
  return {
    failure: null,
    number: canonicalDecimal(clearance),
    unit: 'm',
    uncertainty: {low: ends.low, high: ends.high, unit: 'm', note: uncertaintyNote(ends.low, ends.high, false)},
    sources: [
      {role: 'hinge-trajectory', source: hinge.source, revisionId: revision.revisionId, contentIdentity: revision.contentIdentity, detail: `尾门铰链轨迹 ${hinge.documentId}`},
      {role: 'interference-envelope', source: envelope.source, revisionId: revision.revisionId, contentIdentity: revision.contentIdentity, detail: `干涉包络 ${envelope.documentId}`},
    ],
    key: `tailgate|${hinge.documentId}|${envelope.documentId}|${canonicalDecimal(clearance)}|${ends.low}|${ends.high}`,
    sourceKey: record.source,
    known: true,
  };
}

function evaluateAero(value: unknown, revision: Binding, conditionId: string): EvidenceOutcome {
  if (!isRecord(value) || typeof value.kind !== 'string') {
    return evidenceFailure('unknown', 'missing-aero-basis', '没有同配置气动依据。不能从尾唇外形推算 CdA。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'absent', 'none');
  }
  if (value.kind === 'lip-shape') {
    return evidenceFailure('unknown', 'lip-shape-is-not-cda', '尾唇外形不是气动依据。没有从唇高、跨度、角度或圆角推算 CdA。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'lip-shape', 'none');
  }
  if (value.kind === 'absent') {
    if (Object.keys(value).length !== 1) {
      return evidenceFailure('invalid', 'illegal-field', '气动证据缺失记录含有多余字段。多余字段不能当成 CdA。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'absent', 'none');
    }
    return evidenceFailure('unknown', 'missing-aero-basis', '没有同配置气动依据。不能从尾唇外形推算 CdA。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'absent', 'none');
  }
  if (value.kind !== 'same-configuration') {
    return evidenceFailure('unknown', 'missing-aero-basis', '这份记录不是同配置气动依据。不能从外形补算 CdA。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'absent', 'none');
  }
  const record = exact(value, ['kind', 'conditionId', 'cdaM2', 'cdaUnit', 'cdaUncertaintyM2', 'source', 'revisionId', 'contentIdentity']);
  if (!record || !isProvenance(record.source) || !isId(record.conditionId)) {
    return evidenceFailure('invalid', 'illegal-field', '气动依据字段不完整。不能把缺字段记为 CdA。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'illegal-field', 'none');
  }
  if (record.conditionId !== conditionId) {
    return evidenceFailure('unknown', 'aero-configuration-mismatch', `气动依据的工况是 ${String(record.conditionId)}，当前工况是 ${conditionId}。不同工况的 CdA 不能沿用，也不能从外形补算。`, [`需要工况 ${conditionId} 上、绑定本版本几何的气动依据。不能从尾唇外形推算 CdA。`], 'other-condition', 'none');
  }
  const bound = classifyBinding(record.revisionId, record.contentIdentity, revision);
  if (bound !== 'ok') {
    const code = bound === 'mismatch' ? 'version-mismatch' : 'volume-unbound';
    const reason = bound === 'mismatch'
      ? '气动依据绑定的不是本版本几何。错配不能当作本配置的 CdA，也不能从外形补算。'
      : '气动依据没有绑定本版本。未绑定不能记为 CdA。';
    return evidenceFailure('invalid', code, reason, [REQUIRED_EVIDENCE.sameConfigurationAero], bound, 'none');
  }
  if (record.cdaUnit !== 'm2') {
    return evidenceFailure('invalid', 'unit-mismatch', '气动依据的单位必须是 m²。不换算，也不从外形推算。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'unit', 'none');
  }
  const cda = parseUnsignedDecimal(record.cdaM2);
  if (!cda) {
    return evidenceFailure('invalid', 'illegal-number', '气动依据不是非负十进制数。非法数值不能记为 0，也不能改从外形推算。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'illegal-number', 'none');
  }
  const span = readSpan(cda, record.cdaUncertaintyM2);
  if ('error' in span) {
    return evidenceFailure('invalid', span.error === 'shape' ? 'illegal-field' : 'illegal-uncertainty', '气动依据的不确定范围非法。不能改从外形推算。', [REQUIRED_EVIDENCE.sameConfigurationAero], 'illegal-uncertainty', 'none');
  }
  const ends = spanText(span.interval);
  const number = canonicalDecimal(cda);
  return {
    failure: null,
    number,
    unit: 'm2',
    uncertainty: {low: ends.low, high: ends.high, unit: 'm2', note: uncertaintyNote(ends.low, ends.high, false)},
    sources: [{
      role: 'aero',
      source: record.source,
      revisionId: revision.revisionId,
      contentIdentity: revision.contentIdentity,
      detail: `同配置气动依据 ${number} m2，工况 ${conditionId}。不是由尾唇外形推算。`,
    }],
    key: `cda|${number}|${ends.low}|${ends.high}`,
    sourceKey: record.source,
    known: true,
  };
}

function evidenceFailure(
  status: 'invalid' | 'unknown',
  reasonCode: string,
  reason: string,
  requiredEvidence: readonly string[],
  key: string,
  sourceKey: string,
): EvidenceOutcome {
  return {failure: {status, reasonCode, reason, requiredEvidence}, number: null, unit: null, uncertainty: null, sources: [], key, sourceKey, known: false};
}

function draftsFrom(input: ScreenInput, revision: Binding, conditionId: string): {
  mass: Draft;
  massConstraint: Draft;
  tailgateClearance: Draft;
  aero: Draft;
  massStatus: CheckStatus;
} {
  const massOutcome = evaluateMass(input, revision);
  const motion = evaluateMotion(input.motion, revision);
  const aero = evaluateAero(input.aero, revision, conditionId);
  const factors: CheckFactors = {
    contentIdentity: revision.contentIdentity,
    volume: massOutcome.volume,
    material: massOutcome.material,
    fastener: massOutcome.fastener,
    massSource: massOutcome.massSource,
    conditionId,
    clearance: motion.key,
    clearanceSource: motion.sourceKey,
    aero: aero.key,
    aeroSource: aero.sourceKey,
  };
  const mass = massDraft(massOutcome, revision, conditionId, factors);
  const constraint = constraintDraft(massOutcome, revision, conditionId, factors);
  return {
    mass,
    massConstraint: constraint,
    tailgateClearance: evidenceDraft('tailgate-clearance', motion, revision, conditionId, factors, CLEARANCE_SIMPLIFICATION, '报告的最小尾门间隙，单位 m', CLEARANCE_METHOD, ['m']),
    aero: evidenceDraft('aero', aero, revision, conditionId, factors, AERO_SIMPLIFICATION, '转写的同配置气动依据，单位 m2；不是由外形推算', AERO_METHOD, ['m2']),
    massStatus: mass.status,
  };
}

function massDraft(outcome: MassOutcome, revision: Binding, conditionId: string, factors: CheckFactors): Draft {
  if (outcome.failure || !outcome.nominal || !outcome.interval) {
    const failure = outcome.failure ?? {status: 'invalid' as const, reasonCode: 'incomplete', reason: '质量没有算完。未记为 0。', requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]};
    return draft('mass', failure.status, null, null, revision, conditionId, factors, MASS_SIMPLIFICATION, 'm = Σ(V_m3 × ρ_kg_per_m3) + m_fastener_kg', MASS_METHOD, ['m3', 'kg/m3', 'kg'], [], null, failure.reasonCode, failure.reason, failure.requiredEvidence);
  }
  const ends = spanText(outcome.interval);
  const number = canonicalDecimal(outcome.nominal);
  return draft('mass', 'computable', number, 'kg', revision, conditionId, factors, MASS_SIMPLIFICATION, 'm = Σ(V_m3 × ρ_kg_per_m3) + m_fastener_kg', MASS_METHOD, ['m3', 'kg/m3', 'kg'], outcome.sources, {
    low: ends.low,
    high: ends.high,
    unit: 'kg',
    note: uncertaintyNote(ends.low, ends.high, true),
  }, null, null, []);
}

function constraintDraft(outcome: MassOutcome, revision: Binding, conditionId: string, factors: CheckFactors): Draft {
  const sources = [limitSource()];
  if (outcome.failure || !outcome.nominal || !outcome.interval) {
    const failure = outcome.failure ?? {status: 'invalid' as const, reasonCode: 'incomplete', reason: '质量没有算完。', requiredEvidence: [REQUIRED_EVIDENCE.solidVolume]};
    return draft('mass-constraint', 'unknown', null, null, revision, conditionId, factors, MASS_SIMPLIFICATION, 'met iff high ≤ 3 kg; not-met iff low > 3 kg; otherwise unknown', CONSTRAINT_METHOD, ['kg'], sources, null, failure.reasonCode, `质量不可用（${failure.reasonCode}），不能判定是否 ≤ 3 kg。${failure.reason}`, failure.requiredEvidence);
  }
  const judgement = classifyAgainstMassLimit(outcome.interval.low, outcome.interval.high);
  const ends = spanText(outcome.interval);
  const number = canonicalDecimal(outcome.nominal);
  const uncertainty = {low: ends.low, high: ends.high, unit: 'kg', note: uncertaintyNote(ends.low, ends.high, true)};
  if (judgement === 'unknown') {
    return draft('mass-constraint', 'unknown', number, 'kg', revision, conditionId, factors, MASS_SIMPLIFICATION, 'met iff high ≤ 3 kg; not-met iff low > 3 kg; otherwise unknown', CONSTRAINT_METHOD, ['kg'], sources, uncertainty, 'interval-crosses-limit', `质量区间 [${ends.low}, ${ends.high}] kg 跨过门槛 3 kg。名义值 ${number} kg 和显示舍入都不能当作判定。`, [REQUIRED_EVIDENCE.tighterMassInterval]);
  }
  if (judgement === 'invalid') {
    return draft('mass-constraint', 'invalid', null, null, revision, conditionId, factors, MASS_SIMPLIFICATION, 'met iff high ≤ 3 kg; not-met iff low > 3 kg; otherwise unknown', CONSTRAINT_METHOD, ['kg'], sources, null, 'illegal-uncertainty', '质量区间端点顺序非法。不能判定是否 ≤ 3 kg。', [REQUIRED_EVIDENCE.tighterMassInterval]);
  }
  return draft('mass-constraint', judgement, number, 'kg', revision, conditionId, factors, MASS_SIMPLIFICATION, 'met iff high ≤ 3 kg; not-met iff low > 3 kg; otherwise unknown', CONSTRAINT_METHOD, ['kg'], sources, uncertainty, null, null, []);
}

function evidenceDraft(
  kind: 'tailgate-clearance' | 'aero',
  outcome: EvidenceOutcome,
  revision: Binding,
  conditionId: string,
  factors: CheckFactors,
  simplification: string,
  formula: string,
  method: string,
  units: readonly string[],
): Draft {
  if (outcome.failure || !outcome.known) {
    const failure = outcome.failure ?? {status: 'unknown' as const, reasonCode: 'incomplete', reason: '证据不完整。', requiredEvidence: []};
    return draft(kind, failure.status, null, null, revision, conditionId, factors, simplification, formula, method, units, [], null, failure.reasonCode, failure.reason, failure.requiredEvidence);
  }
  return draft(kind, 'known', outcome.number, outcome.unit, revision, conditionId, factors, simplification, formula, method, units, outcome.sources, outcome.uncertainty, null, null, []);
}

function draft(
  kind: CheckKind,
  status: CheckStatus,
  number: string | null,
  unit: CheckUnit | null,
  revision: Binding,
  conditionId: string,
  factors: CheckFactors,
  simplification: string,
  formula: string,
  method: string,
  units: readonly string[],
  sources: readonly CheckSource[],
  uncertainty: CheckUncertainty | null,
  reasonCode: string | null,
  reason: string | null,
  requiredEvidence: readonly string[],
): Draft {
  return {
    kind,
    status,
    number,
    unit,
    basis: basisFor(revision, kind === 'aero' ? conditionId : null, factors, simplification, formula, method, units, sources, uncertainty),
    reasonCode,
    reason,
    requiredEvidence,
    fingerprint: fingerprintOf(kind, factors),
  };
}

function staleCode(kind: CheckKind, oldFactors: CheckFactors, nextFactors: CheckFactors, freshStatus: CheckStatus, massStatus: CheckStatus): StaleCode | null {
  if (nextFactors.contentIdentity === 'unbound') return null;
  if (oldFactors.contentIdentity !== nextFactors.contentIdentity) return 'geometry-changed';
  if ((kind === 'mass' || kind === 'mass-constraint') && massStatus === 'invalid') return null;
  if (kind === 'tailgate-clearance' && freshStatus === 'invalid') return null;
  if (kind === 'aero' && freshStatus === 'invalid') return null;
  if (kind === 'mass' || kind === 'mass-constraint') {
    if (oldFactors.volume !== nextFactors.volume) return nextFactors.volume === 'missing' ? 'evidence-removed' : 'volume-changed';
    if (oldFactors.material !== nextFactors.material) return 'material-changed';
    if (oldFactors.fastener !== nextFactors.fastener) return nextFactors.fastener === 'absent' ? 'evidence-removed' : 'fastener-changed';
    if (oldFactors.massSource !== nextFactors.massSource) return 'source-changed';
    return null;
  }
  if (kind === 'tailgate-clearance') {
    if (oldFactors.clearance !== nextFactors.clearance) {
      return nextFactors.clearance === 'absent' || nextFactors.clearance === 'hood' ? 'evidence-removed' : 'clearance-changed';
    }
    if (oldFactors.clearanceSource !== nextFactors.clearanceSource) return 'source-changed';
    return null;
  }
  if (oldFactors.conditionId !== nextFactors.conditionId) return 'condition-changed';
  if (oldFactors.aero !== nextFactors.aero) {
    return nextFactors.aero === 'absent' || nextFactors.aero === 'lip-shape' ? 'evidence-removed' : 'aero-changed';
  }
  if (oldFactors.aeroSource !== nextFactors.aeroSource) return 'source-changed';
  return null;
}

function publish(draftRecord: Draft, id: string, supersedes: string | null): CheckRecord {
  return {
    id,
    kind: draftRecord.kind,
    status: draftRecord.status,
    number: draftRecord.number,
    unit: draftRecord.unit,
    basis: draftRecord.basis,
    reasonCode: draftRecord.reasonCode,
    reason: draftRecord.reason,
    invalidationReason: null,
    invalidationCode: null,
    requiredEvidence: draftRecord.requiredEvidence,
    fingerprint: draftRecord.fingerprint,
    supersedes,
    disposition: 'current',
  };
}

function markStale(record: CheckRecord, code: StaleCode): CheckRecord {
  const reason = STALE_REASON[code];
  return {
    ...record,
    status: 'stale',
    reasonCode: code,
    reason,
    invalidationCode: code,
    invalidationReason: reason,
    disposition: 'stale',
  };
}

function retain(record: CheckRecord): CheckRecord {
  return {...record, disposition: 'retained'};
}

function freezeDeep<T>(value: T): T {
  if (value === null || typeof value !== 'object' || Object.isFrozen(value)) return value;
  for (const child of Object.values(value)) freezeDeep(child);
  return Object.freeze(value);
}

function digits(text: string): number {
  let value = 0;
  for (const char of text) value = value * 10 + (char.charCodeAt(0) - 48);
  return value;
}

function idFactory(prior: ChecksReport | null): (kind: CheckKind) => string {
  let sequence = 0;
  if (prior) {
    for (const record of prior.records) {
      const match = /:(\d+)$/.exec(record.id);
      const found = match?.[1];
      if (found !== undefined) sequence = Math.max(sequence, digits(found));
    }
  }
  return kind => {
    sequence += 1;
    return `${kind}:${sequence}`;
  };
}

function currentOf(report: ChecksReport, kind: CheckKind): CheckRecord {
  if (kind === 'mass') return report.current.mass;
  if (kind === 'mass-constraint') return report.current.massConstraint;
  if (kind === 'tailgate-clearance') return report.current.tailgateClearance;
  return report.current.aero;
}

function refusedDrafts(revision: Binding, conditionId: string, reasonCode: string, reason: string): Draft[] {
  const factors = emptyFactors(revision.contentIdentity || 'unbound', conditionId || 'invalid');
  return CHECK_KINDS.map(kind => draft(
    kind,
    'invalid',
    null,
    null,
    revision.revisionId ? revision : {revisionId: '', contentIdentity: ''},
    conditionId,
    factors,
    kind === 'aero' ? AERO_SIMPLIFICATION : kind === 'tailgate-clearance' ? CLEARANCE_SIMPLIFICATION : MASS_SIMPLIFICATION,
    '未计算',
    '输入被拒绝，没有把缺失或非法字段记为 0，也没有改写 ≤ 3 kg 的工程门槛。',
    [],
    kind === 'mass-constraint' ? [limitSource()] : [],
    null,
    reasonCode,
    reason,
    [],
  ));
}

function assemble(revision: Binding, fresh: readonly Draft[], prior: ChecksReport | null, massStatus: CheckStatus): ChecksReport {
  const mint = idFactory(prior);
  const history: CheckRecord[] = [];
  if (prior) {
    const live = new Set(CHECK_KINDS.map(kind => currentOf(prior, kind).id));
    for (const record of prior.records) {
      if (!live.has(record.id)) history.push(record);
    }
  }
  const current: {mass?: CheckRecord; massConstraint?: CheckRecord; tailgateClearance?: CheckRecord; aero?: CheckRecord} = {};
  for (const item of fresh) {
    const old = prior ? currentOf(prior, item.kind) : null;
    if (!old) {
      current[item.kind === 'mass' ? 'mass' : item.kind === 'mass-constraint' ? 'massConstraint' : item.kind === 'tailgate-clearance' ? 'tailgateClearance' : 'aero'] = publish(item, mint(item.kind), null);
      continue;
    }
    const code = staleCode(item.kind, old.basis.factors, item.basis.factors, item.status, massStatus);
    let chosen: CheckRecord;
    if (item.fingerprint === old.fingerprint && item.basis.revisionId === old.basis.revisionId) {
      chosen = old;
    } else if (item.fingerprint === old.fingerprint && code === null) {
      history.push(retain(old));
      chosen = publish(item, mint(item.kind), old.id);
    } else if (code === null) {
      history.push(retain(old));
      chosen = publish(item, mint(item.kind), null);
    } else {
      history.push(markStale(old, code));
      chosen = publish(item, mint(item.kind), old.id);
    }
    if (item.kind === 'mass') current.mass = chosen;
    else if (item.kind === 'mass-constraint') current.massConstraint = chosen;
    else if (item.kind === 'tailgate-clearance') current.tailgateClearance = chosen;
    else current.aero = chosen;
  }
  const mass = current.mass;
  const massConstraint = current.massConstraint;
  const tailgateClearance = current.tailgateClearance;
  const aero = current.aero;
  if (!mass || !massConstraint || !tailgateClearance || !aero) {
    throw new Error('检查结果不完整。');
  }
  return freezeDeep({
    schema: CHECKS_SCHEMA,
    scientificStatus: SCIENTIFIC_STATUS,
    massLimitKg: MASS_LIMIT_KG,
    massLimitComparison: MASS_LIMIT_COMPARISON,
    revisionId: revision.revisionId,
    contentIdentity: revision.contentIdentity,
    simplification: MASS_SIMPLIFICATION,
    records: [...history, mass, massConstraint, tailgateClearance, aero],
    current: {mass, massConstraint, tailgateClearance, aero},
  });
}

/**
 * Screen one G1 revision. Pass the previous report to keep old evidence and stale only the affected results.
 * `input.presentation` (camera, color, label) is ignored.
 */
export function screenRevision(revision: DesignRevision, input: ScreenInput, prior?: ChecksReport | null): ChecksReport {
  const binding = bindingOf(revision);
  const safePrior = prior ?? null;
  if (!binding) {
    const empty = {revisionId: '', contentIdentity: ''};
    const fresh = refusedDrafts(empty, 'invalid', 'revision-identity', '版本标识不是 G1 的 revisionId 与 contentIdentity。没有计算质量，也没有把缺版本记为 0。');
    return assemble(empty, fresh, safePrior, 'invalid');
  }
  if (!isRecord(input) || INPUT_KEYS.some(key => key !== 'presentation' && !Object.hasOwn(input, key)) || Object.keys(input).some(key => !INPUT_KEYS.includes(key))) {
    const fresh = refusedDrafts(binding, 'invalid', 'illegal-field', '检查输入含有未登记字段或缺少通道。工程门槛保持 ≤ 3 kg，本次没有把输入记为质量。');
    return assemble(binding, fresh, safePrior, 'invalid');
  }
  if (!isId(input.conditionId)) {
    const fresh = refusedDrafts(binding, 'invalid', 'illegal-field', '工况标识非法。没有计算质量，也没有改写工程门槛。');
    return assemble(binding, fresh, safePrior, 'invalid');
  }
  const evaluated = draftsFrom(input, binding, input.conditionId);
  return assemble(binding, [evaluated.mass, evaluated.massConstraint, evaluated.tailgateClearance, evaluated.aero], safePrior, evaluated.massStatus);
}
