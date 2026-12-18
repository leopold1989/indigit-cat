/**
 * Studio Fastback anchors read from include/vehicle/studio_model.hpp.
 * wheelX=1.4, wheelY=0.86, wheelRadius=0.35, centre Z=0.35.
 * Roof stations span x=-2.35..2.35 (4.70 m). The shell bbox is measured by the native display test.
 * These numbers belong to this studio body only.
 */
export const FASTBACK_STUDIO_ANCHORS = Object.freeze({
  visualSurfaceId: 'original-sculpted-fastback-visual-v1',
  stationSpanM: 4.7,
  wheelbaseM: 2.8,
  trackM: 1.72,
  wheelX: 1.4,
  wheelY: 0.86,
  wheelRadiusM: 0.35,
  wheelCenterZ: 0.35,
  hingeX: 1.02,
  hingeZ: 0.96648787952468473,
});

/** Hood hinge used by vehicle::studio::hoodTransform. Z is top(1.02, 0) from the frozen exterior. */
const HINGE_X = FASTBACK_STUDIO_ANCHORS.hingeX;
const HINGE_Z = FASTBACK_STUDIO_ANCHORS.hingeZ;

export type WheelPose = Readonly<{
  kind: 'available';
  frontAngleRad: number;
  rearAngleRad: number;
  steerAngleRad: number;
  sourceIdentity: string;
} | {
  kind: 'unavailable';
  reason: string;
}>;

/** Column-major Ry(θ). */
function rotationY(radians: number): number[] {
  const c = Math.cos(radians), s = Math.sin(radians);
  return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1];
}

function rotationZ(radians: number): number[] {
  const c = Math.cos(radians), s = Math.sin(radians);
  return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
}

function translation(x: number, y: number, z: number): number[] {
  return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
}

function multiply(a: readonly number[], b: readonly number[]): number[] {
  const out = new Array<number>(16).fill(0);
  for (let column = 0; column < 4; column++) for (let row = 0; row < 4; row++) {
    let value = 0;
    for (let k = 0; k < 4; k++) value += (a[k * 4 + row] ?? 0) * (b[column * 4 + k] ?? 0);
    out[column * 4 + row] = value;
  }
  return out;
}

/** qz(steer) * qy(spin), matching SceneTools' hub quaternion. wxyz. */
export function hubQuaternionWxyz(steerRad: number, spinRad: number): [number, number, number, number] {
  if (!Number.isFinite(steerRad) || !Number.isFinite(spinRad)) throw new Error('轮角必须是有限值。');
  const cw = Math.cos(steerRad / 2), sw = Math.sin(steerRad / 2);
  const cy = Math.cos(spinRad / 2), sy = Math.sin(spinRad / 2);
  return [cw * cy, -sw * sy, cw * sy, sw * cy];
}

/** Inverse rotor spin about the wheel centre, so a knuckle child keeps steer only. */
export function knuckleCounterMatrix(pivot: readonly [number, number, number], spinRad: number): number[] {
  if (pivot.length !== 3 || !pivot.every(Number.isFinite) || !Number.isFinite(spinRad)) throw new Error('轮心或轮角无效。');
  const [px, py, pz] = pivot;
  return multiply(translation(px ?? 0, py ?? 0, pz ?? 0), multiply(rotationY(-spinRad), translation(-(px ?? 0), -(py ?? 0), -(pz ?? 0))));
}

/** Body-space wheel matrix: translate to centre, steer, spin, return, then the producer matrix. */
export function wheelAboutCenter(center: readonly [number, number, number], steerRad: number, spinRad: number, base: readonly number[]): number[] {
  if (center.length !== 3 || !center.every(Number.isFinite) || base.length !== 16 || !base.every(Number.isFinite)) throw new Error('轮心变换无效。');
  const [px, py, pz] = center;
  const placed = multiply(translation(px ?? 0, py ?? 0, pz ?? 0), multiply(rotationZ(steerRad), multiply(rotationY(spinRad), translation(-(px ?? 0), -(py ?? 0), -(pz ?? 0)))));
  return multiply(placed, base);
}

export function wheelCenterFor(instance: string): [number, number, number] {
  if (instance !== 'FL' && instance !== 'FR' && instance !== 'RL' && instance !== 'RR') throw new Error('未知轮实例。');
  const {wheelX, wheelY, wheelCenterZ} = FASTBACK_STUDIO_ANCHORS;
  return [instance.startsWith('F') ? wheelX : -wheelX, instance.endsWith('L') ? wheelY : -wheelY, wheelCenterZ];
}

function rotateAboutY(point: readonly [number, number, number], w: number, qy: number): [number, number, number] {
  const tx = 2 * qy * point[2];
  const tz = 2 * -qy * point[0];
  return [point[0] + tx * w + qy * tz, point[1], point[2] + tz * w - qy * tx];
}

/** Column-major body matrix. Degrees are the producer hood angle, not a new surface. */
export function hoodMatrix(degrees: number): number[] {
  if (!Number.isFinite(degrees) || degrees < 0 || degrees > 65) throw new Error('机盖角度必须在 0–65°。');
  const angle = -degrees * Math.PI / 180;
  const w = Math.cos(angle / 2);
  const qy = Math.sin(angle / 2);
  const rotated = (point: readonly [number, number, number]) => rotateAboutY(point, w, qy);
  const hinge = rotated([HINGE_X, 0, HINGE_Z]);
  const shift: [number, number, number] = [HINGE_X - hinge[0], -hinge[1], HINGE_Z - hinge[2]];
  const apply = (point: readonly [number, number, number]) => {
    const next = rotated(point);
    return [next[0] + shift[0], next[1] + shift[1], next[2] + shift[2]] as const;
  };
  const origin = apply([0, 0, 0]);
  const x = apply([1, 0, 0]);
  const y = apply([0, 1, 0]);
  const z = apply([0, 0, 1]);
  const basis = (end: readonly [number, number, number]) => [end[0] - origin[0], end[1] - origin[1], end[2] - origin[2]];
  const X = basis(x), Y = basis(y), Z = basis(z);
  return [X[0] ?? 0, X[1] ?? 0, X[2] ?? 0, 0, Y[0] ?? 0, Y[1] ?? 0, Y[2] ?? 0, 0, Z[0] ?? 0, Z[1] ?? 0, Z[2] ?? 0, 0, origin[0], origin[1], origin[2], 1];
}

export function matricesMatch(actual: readonly number[], expected: readonly number[], tolerance = 1e-9): boolean {
  if (actual.length !== expected.length) return false;
  return actual.every((value, index) => Math.abs(value - (expected[index] ?? Number.NaN)) <= tolerance);
}
