/** Install datum and parameter checks for the editable rear-lip display part. */

export const LIP_FRAME = 'right-handed X forward Y left Z up' as const;
export const LIP_MIN_FILLET_M = 0.0005;
export const LIP_DEMO_HEIGHTS_M = Object.freeze([0.025, 0.040] as const);
/** Rearward centerline run of the lip section. Span is along the install curve, not this run. */
export const LIP_SECTION_RUN_M = 0.10;
export const LIP_MIN_SPAN_M = 0.20;
export const LIP_MAX_HEIGHT_M = 0.25;
export const LIP_MAX_ABS_ANGLE_RAD = 1.0;
/** Consecutive samples closer than this are the same station. */
export const LIP_REPEAT_M = 1e-4;
/** Direction change above this would crease the swept surface. */
export const LIP_MAX_TURN_RAD = 0.6;

export const LIP_NEUTRAL_CONTRACT = 'neutral-body-patches-1' as const;
export const LIP_BODY_ID = 'original-sculpted-fastback-display-v1' as const;
export const LIP_ENGINEERING_BODY_ID = 'original-sculpted-fastback-engineering-v2' as const;
/** neutral_body.hpp rear_cap station. */
export const LIP_REAR_CAP_X_M = -2.35;
/**
 * Root station of the original studio rear lip
 * (`x=-2.34+.14*u` at u=0 in src/studio_display.cpp). The curve below is
 * `vehicle::studio::top` at that station, the deck the display body actually uses.
 */
export const LIP_ROOT_X_M = -2.34;
export const LIP_LATERAL_T = Object.freeze([-0.94, 0.94] as const);

export type Vec3 = readonly [number, number, number];

/** One ordered station G5 can wire. Direction is the unit tangent of the install curve. */
export type LipInstallPoint = Readonly<{
  positionM: Vec3;
  direction: Vec3;
}>;

export type LipInstallCurve = Readonly<{
  frame: typeof LIP_FRAME;
  points: readonly LipInstallPoint[];
}>;

export type LipScalars = Readonly<{
  heightM: number;
  spanM: number;
  angleRad: number;
  filletM: number;
}>;

export type LipRefusalCode =
  | 'repeated-point'
  | 'short-baseline'
  | 'invalid-fillet'
  | 'non-finite'
  | 'degenerate-triangle'
  | 'normal-jump'
  | 'untrusted-datum'
  | 'direction'
  | 'parameter'
  | 'released';

export class LipRefusal extends Error {
  readonly code: LipRefusalCode;
  constructor(code: LipRefusalCode, detail: string) {
    super(`${code}: ${detail}`);
    this.name = 'LipRefusal';
    this.code = code;
  }
}

export type OriginalRearDatum = Readonly<{
  contract: typeof LIP_NEUTRAL_CONTRACT;
  bodyId: typeof LIP_BODY_ID;
  engineeringBodyId: typeof LIP_ENGINEERING_BODY_ID;
  frame: typeof LIP_FRAME;
  units: 'm';
  rearCapXM: typeof LIP_REAR_CAP_X_M;
  lipRootXM: typeof LIP_ROOT_X_M;
  lateralT: readonly [number, number];
  /** Checksum of the issued samples. Binding recomputes the curve; a copied token is not enough. */
  trust: string;
  curve: LipInstallCurve;
  curveLengthM: number;
}>;

type RoofStation = readonly [number, number, number];
function roof(x: number, z: number, slope: number): RoofStation {
  return [x, z, slope];
}
const roofStations: readonly RoofStation[] = Object.freeze([
  roof(-2.35, 0.91, 0.08),
  roof(-1.75, 1.02, 0.25),
  roof(-1.05, 1.30, 0.40),
  roof(-0.45, 1.45, 0.05),
  roof(0.30, 1.45, -0.10),
  roof(0.98, 0.975, -0.22),
  roof(1.55, 0.895, -0.15),
  roof(2.35, 0.79, -0.12),
]);

function station(index: number): RoofStation {
  const value = roofStations[index];
  if (value === undefined) throw new LipRefusal('untrusted-datum', '车顶站位缺失，拒绝绑定');
  return value;
}

/** Quintic Hermite center height. Same knots and slopes as vehicle::studio::centerHeight. */
function centerHeight(x: number): number {
  let upper = 0;
  while (upper < roofStations.length) {
    const knot = station(upper);
    if (x < knot[0]) break;
    upper += 1;
  }
  const index = Math.min(6, Math.max(0, upper - 1));
  const a = station(index);
  const b = station(index + 1);
  const h = b[0] - a[0];
  const t = Math.min(1, Math.max(0, (x - a[0]) / h));
  const t2 = t * t;
  const t3 = t2 * t;
  const t4 = t3 * t;
  const t5 = t4 * t;
  return a[1] * (1 - 10 * t3 + 15 * t4 - 6 * t5) + b[1] * (10 * t3 - 15 * t4 + 6 * t5)
    + a[2] * h * (t - 6 * t3 + 8 * t4 - 3 * t5) + b[2] * h * (-4 * t3 + 7 * t4 - 3 * t5);
}

function sq(value: number): number {
  return value * value;
}

function widthAt(x: number): number {
  return 0.91
    + 0.075 * Math.exp(-sq((x + 1.4) / 0.65))
    + 0.035 * Math.exp(-sq((x - 1.4) / 0.55))
    - 0.13 * (sq(x / 2.5) ** 3);
}

function shoulderAt(x: number): number {
  return 0.84 + 0.055 * Math.exp(-sq((x + 0.4) / 1.6)) - 0.07 * (sq(x / 2.5) ** 3);
}

function endBlend(x: number): number {
  const t = Math.min(1, Math.max(0, (Math.abs(x) - 1.82) / 0.53));
  return t * t * (3 - 2 * t);
}

/** Authored display deck point, metres. Port of vehicle::studio::top. */
export function originalRearDeckPoint(x: number, lateralT: number): Vec3 {
  const delta = centerHeight(x) - shoulderAt(x) - 0.02;
  const crown = 0.02 + 0.5 * (delta + Math.hypot(delta, 0.008));
  const exponent = 2.4 + 3.6 * Math.exp(-sq(sq(x / 0.87)));
  const lateral = Math.abs(lateralT);
  const shift = lateralT * lateralT * lateralT * lateralT;
  return Object.freeze([
    x - Math.sign(x) * 0.20 * endBlend(x) * shift,
    widthAt(x) * lateralT,
    shoulderAt(x) + crown * (1 - lateral ** exponent),
  ]);
}

export function add(a: Vec3, b: Vec3): Vec3 {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
}
export function sub(a: Vec3, b: Vec3): Vec3 {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}
export function mul(a: Vec3, scale: number): Vec3 {
  return [a[0] * scale, a[1] * scale, a[2] * scale];
}
export function dot(a: Vec3, b: Vec3): number {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
export function cross(a: Vec3, b: Vec3): Vec3 {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}
export function len(a: Vec3): number {
  return Math.hypot(a[0], a[1], a[2]);
}
export function norm(a: Vec3, code: LipRefusalCode, detail: string): Vec3 {
  const n = len(a);
  if (!Number.isFinite(n) || n < 1e-12) throw new LipRefusal(code, detail);
  return [a[0] / n, a[1] / n, a[2] / n];
}

function finiteVec(value: unknown, code: LipRefusalCode, detail: string): Vec3 {
  if (!Array.isArray(value) || value.length !== 3) throw new LipRefusal(code, detail);
  const x = value[0];
  const y = value[1];
  const z = value[2];
  if (typeof x !== 'number' || typeof y !== 'number' || typeof z !== 'number') throw new LipRefusal('parameter', detail);
  if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) throw new LipRefusal('non-finite', detail);
  return [x, y, z];
}

function trustToken(text: string): string {
  let a = 0x811c9dc5;
  let b = 0x9e3779b9;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    a = Math.imul(a ^ c, 0x01000193);
    b = Math.imul(b ^ c, 0x85ebca6b);
  }
  return (a >>> 0).toString(16).padStart(8, '0') + (b >>> 0).toString(16).padStart(8, '0');
}

function canonicalPoint(point: Vec3): string {
  return point.map(value => value.toFixed(9)).join(',');
}

export function curveLengthM(points: readonly LipInstallPoint[]): number {
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const previous = points[i - 1];
    const current = points[i];
    if (previous === undefined || current === undefined) throw new LipRefusal('parameter', '安装曲线缺少站位');
    total += len(sub(current.positionM, previous.positionM));
  }
  return total;
}

/** Ordered install curve. Synthetic curves are valid geometry input and are not an original-rear datum. */
export function lipInstallCurve(points: readonly LipInstallPoint[]): LipInstallCurve {
  const frozen = Object.freeze(points.map(point => Object.freeze({
    positionM: Object.freeze(finiteVec(point.positionM, 'parameter', '安装点位置无效')) as Vec3,
    direction: Object.freeze(finiteVec(point.direction, 'direction', '安装点方向无效')) as Vec3,
  })));
  validateInstallCurve(frozen);
  return Object.freeze({frame: LIP_FRAME, points: frozen});
}

export function validateInstallCurve(points: readonly LipInstallPoint[]): void {
  if (points.length < 2) throw new LipRefusal('short-baseline', '安装曲线至少需要两个有序站位');
  for (let i = 0; i < points.length; i++) {
    const point = points[i];
    if (point === undefined) throw new LipRefusal('parameter', '安装曲线缺少站位');
    finiteVec(point.positionM, 'parameter', '安装点位置无效');
    const direction = finiteVec(point.direction, 'direction', '安装曲线缺少明确方向');
    const magnitude = len(direction);
    if (Math.abs(magnitude - 1) > 1e-3) throw new LipRefusal('direction', '安装方向必须是单位向量');
    if (i < points.length - 1) {
      const next = points[i + 1];
      if (next === undefined) throw new LipRefusal('parameter', '安装曲线缺少站位');
      const chord = sub(next.positionM, point.positionM);
      const distance = len(chord);
      if (distance <= LIP_REPEAT_M) throw new LipRefusal('repeated-point', '安装曲线含重复点');
      const toward = norm(chord, 'repeated-point', '安装曲线含重复点');
      if (dot(direction, toward) < 0.5) throw new LipRefusal('direction', '安装方向与有序曲线不一致');
    } else {
      const previous = points[i - 1];
      if (previous === undefined) throw new LipRefusal('parameter', '安装曲线缺少站位');
      const toward = norm(sub(point.positionM, previous.positionM), 'repeated-point', '安装曲线含重复点');
      if (dot(direction, toward) < 0.5) throw new LipRefusal('direction', '安装方向与有序曲线不一致');
    }
    if (i > 0) {
      const previous = points[i - 1];
      if (previous === undefined) throw new LipRefusal('parameter', '安装曲线缺少站位');
      const turn = Math.acos(Math.min(1, Math.max(-1, dot(previous.direction, direction))));
      if (turn > LIP_MAX_TURN_RAD) throw new LipRefusal('normal-jump', '安装方向突变，拒绝生成会折断法线的曲面');
    }
  }
  if (curveLengthM(points) < LIP_MIN_SPAN_M) throw new LipRefusal('short-baseline', '安装曲线基线过短');
}

export function validateLipScalars(scalars: LipScalars, curve: LipInstallCurve): void {
  const values = [scalars.heightM, scalars.spanM, scalars.angleRad, scalars.filletM];
  if (values.some(value => typeof value !== 'number' || !Number.isFinite(value))) {
    throw new LipRefusal('non-finite', 'heightM、spanM、angleRad、filletM 必须是有限值');
  }
  if (scalars.filletM < LIP_MIN_FILLET_M) throw new LipRefusal('invalid-fillet', '外露边缘圆角半径小于 0.5 mm');
  if (scalars.heightM <= 0 || scalars.heightM > LIP_MAX_HEIGHT_M) {
    throw new LipRefusal('parameter', '高度需在 (0, 0.25] m，25 mm 与 40 mm 只是演示值');
  }
  if (scalars.heightM - scalars.filletM <= 0.002) throw new LipRefusal('invalid-fillet', '圆角无法放进该高度的连续收尾');
  if (Math.abs(scalars.angleRad) > LIP_MAX_ABS_ANGLE_RAD) throw new LipRefusal('parameter', '角度超出唇面可连续成形的范围');
  if (scalars.spanM < LIP_MIN_SPAN_M) throw new LipRefusal('short-baseline', '跨度过短');
  if (scalars.spanM > curveLengthM(curve.points) + 1e-9) throw new LipRefusal('parameter', '跨度超过安装曲线长度');
  if (scalars.spanM <= scalars.filletM * 4) throw new LipRefusal('invalid-fillet', '圆角无法放进该跨度的连续收尾');
}

/** Straight synthetic curve along +Y. Unit tests use this; it does not bind the original rear. */
export function syntheticInstallCurve(lengthM: number, originM: Vec3 = [-2.34, -lengthM / 2, 0.9]): LipInstallCurve {
  if (typeof lengthM !== 'number' || !Number.isFinite(lengthM)) throw new LipRefusal('non-finite', '合成安装曲线长度不是有限值');
  if (lengthM <= LIP_REPEAT_M) throw new LipRefusal('short-baseline', '合成安装曲线过短');
  finiteVec(originM, 'parameter', '合成安装曲线原点无效');
  const count = Math.max(2, Math.ceil(lengthM / 0.05) + 1);
  const direction = Object.freeze([0, 1, 0] as const);
  const points: LipInstallPoint[] = [];
  for (let i = 0; i < count; i++) {
    const distance = lengthM * i / (count - 1);
    points.push(Object.freeze({
      positionM: Object.freeze([originM[0], originM[1] + distance, originM[2]] as const),
      direction,
    }));
  }
  return lipInstallCurve(points);
}

function sampleOriginalRear(): LipInstallPoint[] {
  const count = 33;
  const [t0, t1] = LIP_LATERAL_T;
  const positions: Vec3[] = [];
  for (let i = 0; i < count; i++) {
    const t = t0 + (t1 - t0) * i / (count - 1);
    const position = originalRearDeckPoint(LIP_ROOT_X_M, t);
    if (!Number.isFinite(position[0]) || !Number.isFinite(position[1]) || !Number.isFinite(position[2])) {
      throw new LipRefusal('untrusted-datum', '原创车尾取样不是有限值，拒绝绑定');
    }
    positions.push(position);
  }
  return positions.map((position, index) => {
    const next = positions[Math.min(count - 1, index + 1)] ?? position;
    const previous = positions[Math.max(0, index - 1)] ?? position;
    const direction = Object.freeze(norm(sub(next, previous), 'untrusted-datum', '原创车尾方向无效，拒绝绑定') as Vec3);
    return Object.freeze({positionM: Object.freeze(position), direction});
  });
}

/** Usable original-rear install datum. Recomputed; not read from a caller-supplied mesh. */
export function originalRearLocatingBasis(): OriginalRearDatum {
  const points = sampleOriginalRear();
  validateInstallCurve(points);
  const curve = Object.freeze({frame: LIP_FRAME, points: Object.freeze(points)});
  const length = curveLengthM(points);
  const trust = trustToken([
    LIP_NEUTRAL_CONTRACT,
    LIP_BODY_ID,
    LIP_ENGINEERING_BODY_ID,
    String(LIP_REAR_CAP_X_M),
    String(LIP_ROOT_X_M),
    String(length.toFixed(9)),
    ...points.map(point => `${canonicalPoint(point.positionM)}/${canonicalPoint(point.direction)}`),
  ].join('|'));
  return Object.freeze({
    contract: LIP_NEUTRAL_CONTRACT,
    bodyId: LIP_BODY_ID,
    engineeringBodyId: LIP_ENGINEERING_BODY_ID,
    frame: LIP_FRAME,
    units: 'm' as const,
    rearCapXM: LIP_REAR_CAP_X_M,
    lipRootXM: LIP_ROOT_X_M,
    lateralT: LIP_LATERAL_T,
    trust,
    curve,
    curveLengthM: length,
  });
}

function record(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

function sameVec(a: Vec3, b: unknown, tolerance: number): boolean {
  if (!Array.isArray(b) || b.length !== 3) return false;
  const x = b[0];
  const y = b[1];
  const z = b[2];
  if (typeof x !== 'number' || typeof y !== 'number' || typeof z !== 'number') return false;
  return Math.abs(a[0] - x) <= tolerance && Math.abs(a[1] - y) <= tolerance && Math.abs(a[2] - z) <= tolerance;
}

/** Accept only the datum this module just sampled. Anything else refuses binding. */
export function assertTrustedRearDatum(datum: unknown): OriginalRearDatum {
  const basis = originalRearLocatingBasis();
  const detail = '没有可信的原创车尾安装基准，拒绝绑定';
  const row = record(datum);
  if (row === null) throw new LipRefusal('untrusted-datum', detail);
  if (row.contract !== basis.contract || row.bodyId !== basis.bodyId || row.engineeringBodyId !== basis.engineeringBodyId) throw new LipRefusal('untrusted-datum', detail);
  if (row.frame !== basis.frame || row.units !== 'm' || row.rearCapXM !== basis.rearCapXM || row.lipRootXM !== basis.lipRootXM) throw new LipRefusal('untrusted-datum', detail);
  if (row.trust !== basis.trust || typeof row.curveLengthM !== 'number' || Math.abs(row.curveLengthM - basis.curveLengthM) > 1e-9) throw new LipRefusal('untrusted-datum', detail);
  const curve = record(row.curve);
  if (curve === null || curve.frame !== LIP_FRAME || !Array.isArray(curve.points) || curve.points.length !== basis.curve.points.length) {
    throw new LipRefusal('untrusted-datum', detail);
  }
  const curvePoints: readonly unknown[] = curve.points;
  for (let i = 0; i < basis.curve.points.length; i++) {
    const expected = basis.curve.points[i];
    const actual = record(curvePoints[i]);
    if (expected === undefined || actual === null || !sameVec(expected.positionM, actual.positionM, 1e-9) || !sameVec(expected.direction, actual.direction, 1e-6)) {
      throw new LipRefusal('untrusted-datum', detail);
    }
  }
  return basis;
}

export const lipInstallDefinition = Object.freeze({
  featureId: 'rear-lip',
  partIdPrefix: 'rear-lip-',
  installPoint: Object.freeze({
    positionM: 'm, vehicle frame, X forward, Y left, Z up',
    direction: 'unit tangent of the ordered install curve in that frame',
  }),
  parameters: Object.freeze(['heightM', 'spanM', 'angleRad', 'filletM'] as const),
  units: Object.freeze({heightM: 'm', spanM: 'm', angleRad: 'rad', filletM: 'm'}),
  demoHeightsM: LIP_DEMO_HEIGHTS_M,
  minimumFilletM: LIP_MIN_FILLET_M,
  sectionRunM: LIP_SECTION_RUN_M,
  frame: LIP_FRAME,
  group: 'aeroTrim' as const,
  solverReady: false as const,
  mapEligible: false as const,
  scientificStatus: 'UNKNOWN' as const,
  drag: 'not-inferred' as const,
  mass: 'not-inferred' as const,
  solidEligibility: 'not-inferred' as const,
  datum: 'originalRearLocatingBasis',
  bind: 'bindOriginalRearLip',
  syntheticBuild: 'buildLipDisplay',
});
