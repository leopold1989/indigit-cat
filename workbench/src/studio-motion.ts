/** Hood hinge used by vehicle::studio::hoodTransform. Z is top(1.02, 0) from the frozen exterior. */
const HINGE_X = 1.02;
const HINGE_Z = 0.96648787952468473;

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
