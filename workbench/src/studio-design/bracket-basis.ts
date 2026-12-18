import {DESIGN_FRAME} from './revision.ts';

/**
 * Locating datum for one original mounting bracket.
 * The part is not a vehicle feature. Ranges and the keep-out are editor assumptions.
 * They are not a vendor model, a strength allowables set, or a manufacturing certificate.
 */

export const BRACKET_FRAME = DESIGN_FRAME;
export const BRACKET_ORIGINAL_ID = 'original-mechanical-bracket-display-v1' as const;
export const BRACKET_DATUM_CONTRACT = 'bracket-datum-1' as const;
export const BRACKET_FEATURE_ID = 'mount-bracket-1' as const;
export const BRACKET_PART_ID = 'bracket-plate' as const;
export const BRACKET_DEFINITION_ID = 'mount-bracket' as const;
export const BRACKET_OWNER = 'fixtureMount' as const;
export const BRACKET_HALF_WIDTH_M = 0.05;
export const BRACKET_HOLE_RADIUS_M = 0.004;
export const BRACKET_MIN_FILLET_M = 0.0005;
/** Remaining plate outside the hole rim. A smaller land is a near-boundary hole, not a clamped edit. */
export const BRACKET_MIN_EDGE_LAND_M = 0.002;
export const BRACKET_FACE_STEPS = 4;
export const BRACKET_FILLET_STEPS = 4;
export const BRACKET_HOLE_SEGMENTS = 16;

export const BRACKET_KEEP_OUT = Object.freeze({
  id: 'keep-out-boss' as const,
  units: 'm' as const,
  minM: Object.freeze([0.028, -0.01, -0.015] as const),
  maxM: Object.freeze([0.05, 0.01, 0.015] as const),
  note: '支架基准内的预留体积，表示邻近凸台占位。禁入区由受检几何判定。这不是厂家数模。',
});

export type Vec3 = readonly [number, number, number];

export type BracketScalars = Readonly<{
  spacingM: number;
  thicknessM: number;
  outlineM: number;
  filletM: number;
}>;

export type BracketParameter = keyof BracketScalars;

export type BracketRefusalCode =
  | 'non-finite'
  | 'invalid-fillet'
  | 'invalid-thickness'
  | 'hole-near-boundary'
  | 'hole-overlap'
  | 'degenerate'
  | 'normal-jump'
  | 'untrusted-datum'
  | 'released'
  | 'identity-mismatch';

export class BracketRefusal extends Error {
  readonly code: BracketRefusalCode;
  readonly location: string | null;
  readonly parameter: BracketParameter | null;
  constructor(code: BracketRefusalCode, detail: string, location: string | null = null, parameter: BracketParameter | null = null) {
    super(`${code}: ${detail}`);
    this.name = 'BracketRefusal';
    this.code = code;
    this.location = location;
    this.parameter = parameter;
  }
}

export type BracketDatum = Readonly<{
  contract: typeof BRACKET_DATUM_CONTRACT;
  originalId: typeof BRACKET_ORIGINAL_ID;
  frame: typeof BRACKET_FRAME;
  units: 'm';
  originM: Vec3;
  axisXM: Vec3;
  axisYM: Vec3;
  axisZM: Vec3;
  halfWidthM: number;
  holeRadiusM: number;
  keepOut: typeof BRACKET_KEEP_OUT;
  trust: string;
}>;

const ISSUED_DATUM_TEXT = [
  BRACKET_DATUM_CONTRACT,
  BRACKET_ORIGINAL_ID,
  BRACKET_FRAME,
  'm',
  '0,0,0',
  '1,0,0',
  '0,1,0',
  '0,0,1',
  String(BRACKET_HALF_WIDTH_M),
  String(BRACKET_HOLE_RADIUS_M),
  BRACKET_KEEP_OUT.id,
  BRACKET_KEEP_OUT.minM.join(','),
  BRACKET_KEEP_OUT.maxM.join(','),
].join('|');

function trustOf(text: string): string {
  let a = 0x811c9dc5;
  let b = 0x9e3779b9;
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    a = Math.imul(a ^ code, 0x01000193);
    b = Math.imul(b ^ code, 0x85ebca6b);
  }
  return `${(a >>> 0).toString(16).padStart(8, '0')}${(b >>> 0).toString(16).padStart(8, '0')}`;
}

export function bracketLocatingDatum(): BracketDatum {
  return Object.freeze({
    contract: BRACKET_DATUM_CONTRACT,
    originalId: BRACKET_ORIGINAL_ID,
    frame: BRACKET_FRAME,
    units: 'm' as const,
    originM: Object.freeze([0, 0, 0] as Vec3),
    axisXM: Object.freeze([1, 0, 0] as Vec3),
    axisYM: Object.freeze([0, 1, 0] as Vec3),
    axisZM: Object.freeze([0, 0, 1] as Vec3),
    halfWidthM: BRACKET_HALF_WIDTH_M,
    holeRadiusM: BRACKET_HOLE_RADIUS_M,
    keepOut: BRACKET_KEEP_OUT,
    trust: trustOf(ISSUED_DATUM_TEXT),
  });
}

export function assertTrustedBracketDatum(value: unknown): BracketDatum {
  const issued = bracketLocatingDatum();
  if (!value || typeof value !== 'object') {
    throw new BracketRefusal('untrusted-datum', '支架定位基准缺失。拒绝绑定。');
  }
  const record = value as Record<string, unknown>;
  if (record.contract !== issued.contract || record.originalId !== issued.originalId || record.units !== 'm' || record.frame !== issued.frame || record.trust !== issued.trust) {
    throw new BracketRefusal('untrusted-datum', '支架定位基准不可信。车身基准不能绑定到这件支架。');
  }
  return issued;
}

export function assertBracketScalars(scalars: BracketScalars): void {
  const fields: readonly BracketParameter[] = ['spacingM', 'thicknessM', 'outlineM', 'filletM'];
  for (const name of fields) {
    const value = scalars[name];
    if (typeof value !== 'number' || !Number.isFinite(value)) {
      throw new BracketRefusal('non-finite', `${name} 必须是有限数值。`, null, name);
    }
  }
  if (scalars.filletM < BRACKET_MIN_FILLET_M || scalars.filletM >= BRACKET_HALF_WIDTH_M || scalars.filletM >= scalars.outlineM) {
    throw new BracketRefusal('invalid-fillet', `外露圆角 ${scalars.filletM} m 小于 ${BRACKET_MIN_FILLET_M} m，或已经吃掉外形。拒绝而不是钳位。`, 'exposed-edge', 'filletM');
  }
  if (!(scalars.thicknessM > 0) || scalars.thicknessM / 2 <= scalars.filletM) {
    throw new BracketRefusal('invalid-thickness', `板厚 ${scalars.thicknessM} m 不能放下外露圆角。`, 'plate:thickness', 'thicknessM');
  }
  if (!(scalars.spacingM > 0) || !(scalars.outlineM > 0)) {
    throw new BracketRefusal('degenerate', '孔距和外形必须为正。', null, 'spacingM');
  }
}

export const BRACKET_BASELINE_SCALARS: BracketScalars = Object.freeze({
  spacingM: 0.048,
  thicknessM: 0.006,
  outlineM: 0.022,
  filletM: 0.001,
});

export const BRACKET_FEASIBLE_SCALARS: BracketScalars = Object.freeze({
  spacingM: 0.056,
  thicknessM: 0.008,
  outlineM: 0.024,
  filletM: 0.001,
});

export const BRACKET_INTERFERING_SCALARS: BracketScalars = Object.freeze({
  spacingM: 0.04,
  thicknessM: 0.005,
  outlineM: 0.04,
  filletM: 0.001,
});
