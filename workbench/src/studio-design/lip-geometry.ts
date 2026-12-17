import {
  LIP_SECTION_RUN_M,
  LipRefusal,
  add,
  cross,
  dot,
  len,
  mul,
  norm,
  sub,
  validateInstallCurve,
  validateLipScalars,
} from './lip-basis.ts';
import type {LipInstallCurve, LipScalars, Vec3} from './lip-basis.ts';

export const LIP_UPPER = 10;
export const LIP_NOSE = 16;
export const LIP_LOWER = 10;
export const LIP_ROOT = 16;
export const LIP_SECTION_STRIDE = LIP_UPPER + LIP_NOSE + LIP_LOWER + LIP_ROOT;
const FILLET_STEPS = 8;
const AREA_MIN_M2 = 1e-16;
const NORMAL_JUMP_MAX_RAD = 0.55;

type V2 = Readonly<{x: number; y: number}>;

export type LipStation = Readonly<{positionM: Vec3; tangent: Vec3; up: Vec3; rear: Vec3}>;

export type LipMeshData = Readonly<{
  positions: Float64Array;
  normals: Float64Array;
  indices: Uint32Array;
  boundsM: Readonly<{min: Vec3; max: Vec3}>;
  stations: readonly LipStation[];
  middleStation: number;
  noseSectionIndices: readonly number[];
  noseCenterSection: V2;
  noseRadiusM: number;
  maxNormalJumpRad: number;
}>;

function v2(x: number, y: number): V2 {
  return {x, y};
}
function v2len(v: V2): number {
  return Math.hypot(v.x, v.y);
}
function v2sub(a: V2, b: V2): V2 {
  return {x: a.x - b.x, y: a.y - b.y};
}
function v2norm(v: V2): V2 {
  const n = v2len(v);
  if (n < 1e-12) return {x: 0, y: 0};
  return {x: v.x / n, y: v.y / n};
}
function rot90(v: V2): V2 {
  return {x: -v.y, y: v.x};
}

function spine(t: number, run: number, rise: number, angle: number): {p: V2; d: V2} {
  const s = t * t * (3 - 2 * t);
  const ds = 6 * t - 6 * t * t;
  const slope = Math.tan(angle);
  const g = 1 - t;
  const bump = slope * run * t * g * g;
  const db = slope * run * (g * g - 2 * t * g);
  return {p: v2(run * t, rise * s + bump), d: v2(run, rise * ds + db)};
}

type SectionVertex = Readonly<{p: V2; out: V2}>;

function capsule(run: number, rise: number, angle: number, radius: number): {loop: SectionVertex[]; noseCenter: V2} {
  const steps = 24;
  const centers: {p: V2; t: V2; n: V2}[] = [];
  for (let i = 0; i <= steps; i++) {
    const sample = spine(i / steps, run, rise, angle);
    if (sample.p.y > rise + 1e-4 || sample.p.y < -1e-5 || sample.p.x < -1e-5 || sample.p.x > run + 1e-5) {
      throw new LipRefusal('parameter', '角度无法在该高度上保持连续唇面，且不会高出指定高度');
    }
    const tangent = v2norm(sample.d);
    if (tangent.x === 0 && tangent.y === 0) throw new LipRefusal('degenerate-triangle', '唇面中心线切向消失');
    centers.push({p: sample.p, t: tangent, n: rot90(tangent)});
  }
  const upper: SectionVertex[] = [];
  for (let i = 0; i < LIP_UPPER; i++) {
    const center = centers[Math.round(i * steps / (LIP_UPPER - 1))];
    if (center === undefined) throw new LipRefusal('degenerate-triangle', '唇面上表面取样失败');
    upper.push({p: v2(center.p.x + radius * center.n.x, center.p.y + radius * center.n.y), out: center.n});
  }
  const tip = centers[centers.length - 1];
  const root = centers[0];
  if (tip === undefined || root === undefined) throw new LipRefusal('degenerate-triangle', '唇面端点缺失');
  const nose: SectionVertex[] = [];
  for (let i = 1; i <= LIP_NOSE; i++) {
    const a = i / (LIP_NOSE + 1) * Math.PI;
    const dir = v2norm(v2(Math.cos(a) * tip.n.x + Math.sin(a) * tip.t.x, Math.cos(a) * tip.n.y + Math.sin(a) * tip.t.y));
    nose.push({p: v2(tip.p.x + radius * dir.x, tip.p.y + radius * dir.y), out: dir});
  }
  const lower: SectionVertex[] = [];
  for (let i = 0; i < LIP_LOWER; i++) {
    const center = centers[Math.round((LIP_LOWER - 1 - i) * steps / (LIP_LOWER - 1))];
    if (center === undefined) throw new LipRefusal('degenerate-triangle', '唇面下表面取样失败');
    lower.push({p: v2(center.p.x - radius * center.n.x, center.p.y - radius * center.n.y), out: v2(-center.n.x, -center.n.y)});
  }
  const rootArc: SectionVertex[] = [];
  for (let i = 1; i <= LIP_ROOT; i++) {
    const a = i / (LIP_ROOT + 1) * Math.PI;
    const dir = v2norm(v2(-Math.cos(a) * root.n.x - Math.sin(a) * root.t.x, -Math.cos(a) * root.n.y - Math.sin(a) * root.t.y));
    rootArc.push({p: v2(root.p.x + radius * dir.x, root.p.y + radius * dir.y), out: dir});
  }
  const loop = [...upper, ...nose, ...lower, ...rootArc];
  const points = loop.map(vertex => vertex.p);
  if (points.length !== LIP_SECTION_STRIDE) throw new LipRefusal('degenerate-triangle', '唇面截面点数不一致');
  for (let i = 0; i < points.length; i++) {
    const a = points[i];
    const b = points[(i + 1) % points.length];
    if (a === undefined || b === undefined || v2len(v2sub(a, b)) < 1e-7) {
      throw new LipRefusal('degenerate-triangle', '唇面截面出现重复顶点');
    }
  }
  const onNose = [upper[LIP_UPPER - 1], ...nose, lower[0]];
  for (const vertex of onNose) {
    if (vertex === undefined || Math.abs(v2len(v2sub(vertex.p, tip.p)) - radius) > 1e-6) {
      throw new LipRefusal('invalid-fillet', '收尾圆角没有落在指定半径上');
    }
  }
  let area = 0;
  for (let i = 0; i < points.length; i++) {
    const a = points[i];
    const b = points[(i + 1) % points.length];
    if (a === undefined || b === undefined) throw new LipRefusal('degenerate-triangle', '唇面截面缺失');
    area += a.x * b.y - b.x * a.y;
  }
  if (!(Math.abs(area) > 1e-8)) throw new LipRefusal('degenerate-triangle', '唇面截面面积异常');
  return {loop, noseCenter: tip.p};
}

function pointAt(curve: LipInstallCurve, distance: number): {position: Vec3; tangent: Vec3} {
  let remaining = distance;
  const points = curve.points;
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    if (a === undefined || b === undefined) throw new LipRefusal('parameter', '安装曲线缺少站位');
    const segment = sub(b.positionM, a.positionM);
    const segmentLength = len(segment);
    if (remaining <= segmentLength + 1e-12 || i === points.length - 2) {
      const t = segmentLength < 1e-12 ? 0 : Math.min(1, Math.max(0, remaining / segmentLength));
      return {
        position: add(a.positionM, mul(segment, t)),
        tangent: norm(segment, 'direction', '安装曲线切向消失'),
      };
    }
    remaining -= segmentLength;
  }
  throw new LipRefusal('parameter', '跨度没有落在安装曲线上');
}

function frameOf(tangent: Vec3, previousRear: Vec3 | null): {up: Vec3; rear: Vec3} {
  let rear: Vec3;
  if (previousRear === null) {
    const worldUp: Vec3 = [0, 0, 1];
    let up = sub(worldUp, mul(tangent, dot(tangent, worldUp)));
    if (len(up) < 1e-6) up = norm(cross(tangent, [1, 0, 0]), 'direction', '无法建立唇面坐标');
    else up = norm(up, 'direction', '无法建立唇面坐标');
    rear = cross(up, tangent);
    if (rear[0] > 0) rear = mul(rear, -1);
  } else {
    rear = sub(previousRear, mul(tangent, dot(previousRear, tangent)));
    if (len(rear) < 1e-8) throw new LipRefusal('normal-jump', '安装曲线折转使唇面法线无法连续');
  }
  rear = norm(rear, 'direction', '唇面后向轴消失');
  const up = norm(cross(tangent, rear), 'direction', '唇面向上轴消失');
  return {up, rear};
}

function place(station: LipStation, point: V2): Vec3 {
  return add(station.positionM, add(mul(station.rear, point.x), mul(station.up, point.y)));
}

function read3(values: Float64Array, index: number): Vec3 {
  const x = values[index * 3];
  const y = values[index * 3 + 1];
  const z = values[index * 3 + 2];
  if (x === undefined || y === undefined || z === undefined || !Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) {
    throw new LipRefusal('non-finite', '唇面顶点不是有限值');
  }
  return [x, y, z];
}

export function assertLipTriangles(positions: Float64Array, indices: Uint32Array): void {
  if (indices.length % 3 !== 0 || indices.length === 0) throw new LipRefusal('degenerate-triangle', '唇面索引不是三角形');
  const count = positions.length / 3;
  for (let i = 0; i < indices.length; i += 3) {
    const a = indices[i];
    const b = indices[i + 1];
    const c = indices[i + 2];
    if (a === undefined || b === undefined || c === undefined || a === b || b === c || a === c) {
      throw new LipRefusal('degenerate-triangle', '三角形索引重复或缺失');
    }
    if (a >= count || b >= count || c >= count) throw new LipRefusal('degenerate-triangle', '三角形索引越界');
    const area = 0.5 * len(cross(sub(read3(positions, b), read3(positions, a)), sub(read3(positions, c), read3(positions, a))));
    if (!Number.isFinite(area) || area < AREA_MIN_M2) throw new LipRefusal('degenerate-triangle', '唇面含退化三角形');
  }
}

export function assertLipNormalContinuity(normals: Float64Array, indices: Uint32Array, maxRad: number): number {
  let max = 0;
  const count = normals.length / 3;
  const check = (ia: number, ib: number): void => {
    if (ia === ib || ia >= count || ib >= count) return;
    const a = read3(normals, ia);
    const b = read3(normals, ib);
    const angle = Math.acos(Math.min(1, Math.max(-1, dot(a, b))));
    if (!Number.isFinite(angle) || angle > maxRad) throw new LipRefusal('normal-jump', `相邻法线夹角 ${angle.toFixed(4)} rad，超过连续曲面限制`);
    if (angle > max) max = angle;
  };
  for (let i = 0; i < indices.length; i += 3) {
    const a = indices[i];
    const b = indices[i + 1];
    const c = indices[i + 2];
    if (a === undefined || b === undefined || c === undefined) throw new LipRefusal('degenerate-triangle', '法线检查缺少索引');
    check(a, b);
    check(b, c);
    check(c, a);
  }
  return max;
}

function distancesFor(span: number): number[] {
  const steps = Math.max(12, Math.ceil(span / 0.04));
  const values: number[] = [];
  for (let i = 0; i <= steps; i++) values.push(span * i / steps);
  return values;
}

/** Hand-built lip shell. Vertex positions carry height, span, angle and fillet; nothing is scaled as a mesh. */
export function buildLipMesh(curve: LipInstallCurve, scalars: LipScalars): LipMeshData {
  if (curve.frame !== 'right-handed X forward Y left Z up') throw new LipRefusal('parameter', '安装曲线必须在车体系');
  validateInstallCurve(curve.points);
  validateLipScalars(scalars, curve);
  const radius = scalars.filletM;
  const rise = scalars.heightM - radius;
  const section = capsule(LIP_SECTION_RUN_M, rise, scalars.angleRad, radius);
  const samples = distancesFor(scalars.spanM);
  const start = (curveLengthM(curve) - scalars.spanM) / 2;
  const stations: LipStation[] = [];
  let previousRear: Vec3 | null = null;
  for (const distance of samples) {
    const at = pointAt(curve, start + distance);
    const frame = frameOf(at.tangent, previousRear);
    previousRear = frame.rear;
    stations.push(Object.freeze({
      positionM: Object.freeze(at.position) as Vec3,
      tangent: Object.freeze(at.tangent) as Vec3,
      up: Object.freeze(frame.up) as Vec3,
      rear: Object.freeze(frame.rear) as Vec3,
    }));
  }
  const positions: number[] = [];
  const push = (value: Vec3): number => {
    positions.push(value[0], value[1], value[2]);
    return positions.length / 3 - 1;
  };
  const stationIds: number[][] = [];
  for (const station of stations) {
    const ids: number[] = [];
    for (const vertex of section.loop) ids.push(push(place(station, vertex.p)));
    stationIds.push(ids);
  }
  const indices: number[] = [];
  const addTri = (a: number, b: number, c: number): void => { indices.push(a, b, c); };
  for (let s = 0; s < stations.length - 1; s++) {
    const row = stationIds[s];
    const next = stationIds[s + 1];
    if (row === undefined || next === undefined) throw new LipRefusal('degenerate-triangle', '唇面网格行缺失');
    for (let k = 0; k < LIP_SECTION_STRIDE; k++) {
      const a = row[k];
      const b = next[k];
      const c = next[(k + 1) % LIP_SECTION_STRIDE];
      const d = row[(k + 1) % LIP_SECTION_STRIDE];
      if (a === undefined || b === undefined || c === undefined || d === undefined) throw new LipRefusal('degenerate-triangle', '唇面网格点缺失');
      addTri(a, b, c);
      addTri(a, c, d);
    }
  }
  const roundEnd = (stationIndex: number, axisSign: 1 | -1): void => {
    const station = stations[stationIndex];
    const equator = stationIds[stationIndex];
    if (station === undefined || equator === undefined) throw new LipRefusal('degenerate-triangle', '端部圆角缺少截面');
    const axis = mul(station.tangent, axisSign);
    const rings: number[][] = [equator];
    for (let step = 1; step <= FILLET_STEPS; step++) {
      const phi = step / (FILLET_STEPS + 1) * Math.PI / 2;
      const ids: number[] = [];
      for (let k = 0; k < LIP_SECTION_STRIDE; k++) {
        const sample = section.loop[k];
        if (sample === undefined) throw new LipRefusal('degenerate-triangle', '端部圆角缺少截面点');
        const outward = add(mul(station.rear, sample.out.x), mul(station.up, sample.out.y));
        const base = place(station, sample.p);
        ids.push(push(add(base, add(mul(outward, radius * (Math.cos(phi) - 1)), mul(axis, radius * Math.sin(phi))))));
      }
      rings.push(ids);
    }
    for (let ring = 0; ring < rings.length - 1; ring++) {
      const inner = rings[ring];
      const outer = rings[ring + 1];
      if (inner === undefined || outer === undefined) throw new LipRefusal('degenerate-triangle', '端部圆角环缺失');
      const phi = (ring + 0.5) / (FILLET_STEPS + 1) * Math.PI / 2;
      for (let k = 0; k < LIP_SECTION_STRIDE; k++) {
        const sample = section.loop[k];
        const a = inner[k];
        const b = inner[(k + 1) % LIP_SECTION_STRIDE];
        const c = outer[(k + 1) % LIP_SECTION_STRIDE];
        const d = outer[k];
        if (sample === undefined || a === undefined || b === undefined || c === undefined || d === undefined) {
          throw new LipRefusal('degenerate-triangle', '端部圆角点缺失');
        }
        const outward = add(mul(station.rear, sample.out.x), mul(station.up, sample.out.y));
        const expect = add(mul(outward, Math.cos(phi)), mul(axis, Math.sin(phi)));
        const wound = cross(sub(read3(Float64Array.from(positions), b), read3(Float64Array.from(positions), a)), sub(read3(Float64Array.from(positions), d), read3(Float64Array.from(positions), a)));
        if (dot(wound, expect) >= 0) {
          addTri(a, b, c);
          addTri(a, c, d);
        } else {
          addTri(a, d, c);
          addTri(a, c, b);
        }
      }
    }
  };
  roundEnd(0, -1);
  roundEnd(stations.length - 1, 1);

  const positionArray = Float64Array.from(positions);
  assertLipTriangles(positionArray, Uint32Array.from(indices));
  const normalAccum = new Float64Array(positionArray.length);
  for (let i = 0; i < indices.length; i += 3) {
    const ia = indices[i];
    const ib = indices[i + 1];
    const ic = indices[i + 2];
    if (ia === undefined || ib === undefined || ic === undefined) throw new LipRefusal('degenerate-triangle', '法线累加缺少索引');
    const fn = cross(sub(read3(positionArray, ib), read3(positionArray, ia)), sub(read3(positionArray, ic), read3(positionArray, ia)));
    for (const index of [ia, ib, ic]) {
      normalAccum[index * 3] = (normalAccum[index * 3] ?? 0) + fn[0];
      normalAccum[index * 3 + 1] = (normalAccum[index * 3 + 1] ?? 0) + fn[1];
      normalAccum[index * 3 + 2] = (normalAccum[index * 3 + 2] ?? 0) + fn[2];
    }
  }
  for (let i = 0; i < normalAccum.length; i += 3) {
    const accumulated: Vec3 = [normalAccum[i] ?? 0, normalAccum[i + 1] ?? 0, normalAccum[i + 2] ?? 0];
    const unit = norm(accumulated, 'normal-jump', '唇面顶点法线消失');
    normalAccum[i] = unit[0];
    normalAccum[i + 1] = unit[1];
    normalAccum[i + 2] = unit[2];
  }
  const indexArray = Uint32Array.from(indices);
  const maxNormalJumpRad = assertLipNormalContinuity(normalAccum, indexArray, NORMAL_JUMP_MAX_RAD);
  let min: Vec3 = [Infinity, Infinity, Infinity];
  let max: Vec3 = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < positionArray.length; i += 3) {
    const p = read3(positionArray, i / 3);
    min = [Math.min(min[0], p[0]), Math.min(min[1], p[1]), Math.min(min[2], p[2])];
    max = [Math.max(max[0], p[0]), Math.max(max[1], p[1]), Math.max(max[2], p[2])];
  }
  let middleStation = 0;
  let best = Infinity;
  for (let i = 0; i < samples.length; i++) {
    const distance = samples[i];
    if (distance === undefined) continue;
    const delta = Math.abs(distance - scalars.spanM / 2);
    if (delta < best) { best = delta; middleStation = i; }
  }
  const noseSectionIndices = Object.freeze([LIP_UPPER - 1, ...Array.from({length: LIP_NOSE}, (_, i) => LIP_UPPER + i), LIP_UPPER + LIP_NOSE]);
  const mid = stations[middleStation];
  const midIds = stationIds[middleStation];
  const crownLocal = noseSectionIndices[0];
  if (mid === undefined || midIds === undefined || crownLocal === undefined) throw new LipRefusal('degenerate-triangle', '缺少唇面冠点');
  const crownId = midIds[crownLocal];
  if (crownId === undefined) throw new LipRefusal('degenerate-triangle', '缺少唇面冠点');
  if (dot(read3(normalAccum, crownId), mid.up) <= 0.3) throw new LipRefusal('normal-jump', '唇面冠点法线没有朝向外侧');
  return Object.freeze({
    positions: positionArray,
    normals: normalAccum,
    indices: indexArray,
    boundsM: Object.freeze({min: Object.freeze(min) as Vec3, max: Object.freeze(max) as Vec3}),
    stations: Object.freeze(stations),
    middleStation,
    noseSectionIndices,
    noseCenterSection: section.noseCenter,
    noseRadiusM: radius,
    maxNormalJumpRad,
  });
}

function curveLengthM(curve: LipInstallCurve): number {
  let total = 0;
  for (let i = 1; i < curve.points.length; i++) {
    const previous = curve.points[i - 1];
    const current = curve.points[i];
    if (previous === undefined || current === undefined) throw new LipRefusal('parameter', '安装曲线缺少站位');
    total += len(sub(current.positionM, previous.positionM));
  }
  return total;
}
