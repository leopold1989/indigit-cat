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

/** Fixed lower strut joint. Matches vehicle::studio::hoodSupportAnchor. */
export function hoodSupportAnchor(side: number): [number, number, number] {
  if (side !== -1 && side !== 1) throw new Error('支撑侧只接受 -1 或 1。');
  return [1.48, side * 0.50, 0.815];
}

function applyHoodMatrix(matrix: readonly number[], point: readonly [number, number, number]): [number, number, number] {
  const [x, y, z] = point;
  return [
    (matrix[0] ?? 0) * x + (matrix[4] ?? 0) * y + (matrix[8] ?? 0) * z + (matrix[12] ?? 0),
    (matrix[1] ?? 0) * x + (matrix[5] ?? 0) * y + (matrix[9] ?? 0) * z + (matrix[13] ?? 0),
    (matrix[2] ?? 0) * x + (matrix[6] ?? 0) * y + (matrix[10] ?? 0) * z + (matrix[14] ?? 0),
  ];
}

function invertHoodMatrix(matrix: readonly number[]): number[] {
  const r00 = matrix[0] ?? 0, r01 = matrix[4] ?? 0, r02 = matrix[8] ?? 0;
  const r10 = matrix[1] ?? 0, r11 = matrix[5] ?? 0, r12 = matrix[9] ?? 0;
  const r20 = matrix[2] ?? 0, r21 = matrix[6] ?? 0, r22 = matrix[10] ?? 0;
  const tx = matrix[12] ?? 0, ty = matrix[13] ?? 0, tz = matrix[14] ?? 0;
  return [
    r00, r01, r02, 0,
    r10, r11, r12, 0,
    r20, r21, r22, 0,
    -(r00 * tx + r10 * ty + r20 * tz),
    -(r01 * tx + r11 * ty + r21 * tz),
    -(r02 * tx + r12 * ty + r22 * tz),
    1,
  ];
}

function normalize(vector: readonly [number, number, number]): [number, number, number] {
  const length = Math.hypot(vector[0], vector[1], vector[2]);
  if (!(length > 1e-12)) throw new Error('支撑轴线长度无效。');
  return [vector[0] / length, vector[1] / length, vector[2] / length];
}

function rotateFromTo(from: readonly [number, number, number], to: readonly [number, number, number], vector: readonly [number, number, number]): [number, number, number] {
  const axis: [number, number, number] = [
    from[1] * to[2] - from[2] * to[1],
    from[2] * to[0] - from[0] * to[2],
    from[0] * to[1] - from[1] * to[0],
  ];
  const axisLength = Math.hypot(axis[0], axis[1], axis[2]);
  const cosine = from[0] * to[0] + from[1] * to[1] + from[2] * to[2];
  if (axisLength < 1e-12) {
    if (cosine > 0) return [vector[0], vector[1], vector[2]];
    const helper: [number, number, number] = Math.abs(from[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
    return rotateFromTo(from, normalize([
      from[1] * helper[2] - from[2] * helper[1],
      from[2] * helper[0] - from[0] * helper[2],
      from[0] * helper[1] - from[1] * helper[0],
    ]), vector);
  }
  const ux = axis[0] / axisLength, uy = axis[1] / axisLength, uz = axis[2] / axisLength;
  const sine = axisLength;
  const vx = vector[0], vy = vector[1], vz = vector[2];
  const cx = uy * vz - uz * vy, cy = uz * vx - ux * vz, cz = ux * vy - uy * vx;
  const dot = ux * vx + uy * vy + uz * vz;
  return [
    vx * cosine + cx * sine + ux * dot * (1 - cosine),
    vy * cosine + cy * sine + uy * dot * (1 - cosine),
    vz * cosine + cz * sine + uz * dot * (1 - cosine),
  ];
}

/** Keep the lower joint fixed and move the upper joint with the live hood matrix. Rails stay put. */
export function retargetHoodStrutPoint(
  point: readonly [number, number, number],
  side: number,
  restTop: readonly [number, number, number],
  liveTop: readonly [number, number, number],
): [number, number, number] {
  const bottom = hoodSupportAnchor(side);
  const restAxis: [number, number, number] = [restTop[0] - bottom[0], restTop[1] - bottom[1], restTop[2] - bottom[2]];
  const liveAxis: [number, number, number] = [liveTop[0] - bottom[0], liveTop[1] - bottom[1], liveTop[2] - bottom[2]];
  const restLength = Math.hypot(restAxis[0], restAxis[1], restAxis[2]);
  const liveLength = Math.hypot(liveAxis[0], liveAxis[1], liveAxis[2]);
  const u0 = normalize(restAxis);
  const u1 = normalize(liveAxis);
  const delta: [number, number, number] = [point[0] - bottom[0], point[1] - bottom[1], point[2] - bottom[2]];
  const axial = delta[0] * u0[0] + delta[1] * u0[1] + delta[2] * u0[2];
  const radial: [number, number, number] = [delta[0] - u0[0] * axial, delta[1] - u0[1] * axial, delta[2] - u0[2] * axial];
  const turned = rotateFromTo(u0, u1, radial);
  const scaled = axial * (liveLength / restLength);
  return [bottom[0] + u1[0] * scaled + turned[0], bottom[1] + u1[1] * scaled + turned[1], bottom[2] + u1[2] * scaled + turned[2]];
}

export function hoodSupportLiveTop(restTop: readonly [number, number, number], restDeg: number, liveDeg: number): [number, number, number] {
  const closed = applyHoodMatrix(invertHoodMatrix(hoodMatrix(restDeg)), restTop);
  return applyHoodMatrix(hoodMatrix(liveDeg), closed);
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
