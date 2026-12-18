import {
  BRACKET_FACE_STEPS,
  BRACKET_FILLET_STEPS,
  BRACKET_FRAME,
  BRACKET_HALF_WIDTH_M,
  BRACKET_HOLE_RADIUS_M,
  BRACKET_HOLE_SEGMENTS,
  BRACKET_KEEP_OUT,
  BRACKET_MIN_EDGE_LAND_M,
  BRACKET_MIN_FILLET_M,
  BracketRefusal,
  assertBracketScalars,
} from './bracket-basis.ts';
import type {BracketParameter, BracketScalars, Vec3} from './bracket-basis.ts';

/**
 * Original bracket solid: a filleted plate plus two mounting bores.
 * Positions are metres in the bracket datum. The keep-out decision reads those
 * positions back; it does not treat the input scalar as the envelope.
 */

export type BracketMeshData = Readonly<{
  positions: Float64Array;
  normals: Float64Array;
  indices: Uint32Array;
  sectionIndices: readonly number[];
  holeRingIndices: readonly [readonly number[], readonly number[]];
  exposedFilletIndices: readonly number[];
  plateVertexCount: number;
  boundsM: Readonly<{min: Vec3; max: Vec3}>;
  maxNormalJumpRad: number;
  filletRadiusM: number;
  rimFilletRadiusM: number;
}>;

export type BracketCollision = Readonly<{
  location: string;
  keepOutId: typeof BRACKET_KEEP_OUT.id;
  witnessM: Vec3;
  overlapM: Readonly<{min: Vec3; max: Vec3}>;
  parameter: BracketParameter | null;
}>;

export type BracketInspection = Readonly<{
  feasible: boolean;
  units: 'm';
  frame: typeof BRACKET_FRAME;
  originM: Vec3;
  holeCentersM: readonly [Vec3, Vec3];
  holeRadiusM: number;
  envelopeM: Readonly<{min: Vec3; max: Vec3}>;
  filletRadiusM: number;
  rimFilletRadiusM: number;
  sectionClear: boolean;
  maxNormalJumpRad: number;
  keepOutId: typeof BRACKET_KEEP_OUT.id;
  collision: BracketCollision | null;
  materialStress: null;
  massKg: null;
  certification: 'not-claimed';
}>;

const NORMAL_JUMP_MAX_RAD = 0.5;

function sub(a: Vec3, b: Vec3): Vec3 {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}
function dot(a: Vec3, b: Vec3): number {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
function cross(a: Vec3, b: Vec3): Vec3 {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}
function len(a: Vec3): number {
  return Math.hypot(a[0], a[1], a[2]);
}
function scale(a: Vec3, factor: number): Vec3 {
  return [a[0] * factor, a[1] * factor, a[2] * factor];
}

class Builder {
  readonly positions: number[] = [];
  readonly normals: number[] = [];
  readonly indices: number[] = [];
  readonly section: number[] = [];
  readonly hole0: number[] = [];
  readonly hole1: number[] = [];
  readonly exposed: number[] = [];
  private readonly arcs: number[][] = [];
  plateVertexCount = 0;

  vertex(p: Vec3, n: Vec3, tag?: 'section' | 'hole0' | 'hole1' | 'exposed'): number {
    const length = len(n);
    if (!(length > 1e-12) || !Number.isFinite(p[0]) || !Number.isFinite(p[1]) || !Number.isFinite(p[2])) {
      throw new BracketRefusal('degenerate', '支架顶点或法线消失。');
    }
    const index = this.positions.length / 3;
    this.positions.push(p[0], p[1], p[2]);
    this.normals.push(n[0] / length, n[1] / length, n[2] / length);
    if (tag === 'section') this.section.push(index);
    if (tag === 'hole0') this.hole0.push(index);
    if (tag === 'hole1') this.hole1.push(index);
    if (tag === 'exposed') this.exposed.push(index);
    return index;
  }

  pos(index: number): Vec3 {
    const x = this.positions[index * 3];
    const y = this.positions[index * 3 + 1];
    const z = this.positions[index * 3 + 2];
    if (x === undefined || y === undefined || z === undefined) throw new BracketRefusal('degenerate', '支架顶点缺失。');
    return [x, y, z];
  }

  normal(index: number): Vec3 {
    const x = this.normals[index * 3];
    const y = this.normals[index * 3 + 1];
    const z = this.normals[index * 3 + 2];
    if (x === undefined || y === undefined || z === undefined) throw new BracketRefusal('degenerate', '支架法线缺失。');
    return [x, y, z];
  }

  arc(indices: readonly number[]): void {
    this.arcs.push([...indices]);
  }

  tri(a: number, b: number, c: number): void {
    const pa = this.pos(a);
    const pb = this.pos(b);
    const pc = this.pos(c);
    const raw = cross(sub(pb, pa), sub(pc, pa));
    const length = len(raw);
    if (length < 1e-14) return;
    const face = scale(raw, 1 / length);
    const hint = scale([
      this.normal(a)[0] + this.normal(b)[0] + this.normal(c)[0],
      this.normal(a)[1] + this.normal(b)[1] + this.normal(c)[1],
      this.normal(a)[2] + this.normal(b)[2] + this.normal(c)[2],
    ], 1 / 3);
    if (dot(face, hint) >= 0) this.indices.push(a, b, c);
    else this.indices.push(a, c, b);
  }

  grid(rows: readonly (readonly number[])[], wrap = false): void {
    const first = rows[0];
    if (!first || rows.length < 2) throw new BracketRefusal('degenerate', '支架网格不完整。');
    const cols = first.length;
    const span = wrap ? cols : cols - 1;
    for (let j = 0; j < rows.length - 1; j += 1) {
      const row = rows[j];
      const next = rows[j + 1];
      if (!row || !next) throw new BracketRefusal('degenerate', '支架网格缺行。');
      for (let i = 0; i < span; i += 1) {
        const i2 = wrap ? (i + 1) % cols : i + 1;
        const a = row[i];
        const b = row[i2];
        const c = next[i2];
        const d = next[i];
        if (a === undefined || b === undefined || c === undefined || d === undefined) {
          throw new BracketRefusal('degenerate', '支架网格缺角。');
        }
        this.tri(a, b, c);
        this.tri(a, c, d);
      }
    }
  }

  finishPlate(): void {
    this.plateVertexCount = this.positions.length / 3;
  }

  maxJump(): number {
    let max = 0;
    const visit = (left: number, right: number): void => {
      const angle = Math.acos(Math.min(1, Math.max(-1, dot(this.normal(left), this.normal(right)))));
      if (angle > max) max = angle;
      if (angle > NORMAL_JUMP_MAX_RAD) {
        throw new BracketRefusal('normal-jump', `相邻法线夹角 ${angle} rad，超过 ${NORMAL_JUMP_MAX_RAD} rad。`, 'surface', null);
      }
    };
    for (const arc of this.arcs) {
      for (let i = 1; i < arc.length; i += 1) {
        const left = arc[i - 1];
        const right = arc[i];
        if (left === undefined || right === undefined) throw new BracketRefusal('degenerate', '圆角取样缺失。');
        visit(left, right);
      }
    }
    const bins = new Map<string, number>();
    for (let index = 0; index < this.positions.length / 3; index += 1) {
      const p = this.pos(index);
      const key = `${Math.round(p[0] * 1e6)},${Math.round(p[1] * 1e6)},${Math.round(p[2] * 1e6)}`;
      const previous = bins.get(key);
      if (previous === undefined) bins.set(key, index);
      else visit(previous, index);
    }
    for (let i = 0; i < this.indices.length; i += 3) {
      const a = this.indices[i];
      const b = this.indices[i + 1];
      const c = this.indices[i + 2];
      if (a === undefined || b === undefined || c === undefined) throw new BracketRefusal('degenerate', '三角形索引缺失。');
      const raw = cross(sub(this.pos(b), this.pos(a)), sub(this.pos(c), this.pos(a)));
      const length = len(raw);
      if (!(length > 1e-14)) throw new BracketRefusal('degenerate', '支架出现零面积三角形。');
      const face = scale(raw, 1 / length);
      const hint = this.normal(a);
      if (dot(face, hint) <= 0.2) throw new BracketRefusal('normal-jump', '三角形绕序和顶点法线不一致。');
      if (a < this.plateVertexCount) {
        const centroid = scale([
          this.pos(a)[0] + this.pos(b)[0] + this.pos(c)[0],
          this.pos(a)[1] + this.pos(b)[1] + this.pos(c)[1],
          this.pos(a)[2] + this.pos(b)[2] + this.pos(c)[2],
        ], 1 / 3);
        if (dot(centroid, face) <= 0) throw new BracketRefusal('normal-jump', '板面法线没有朝外。');
      }
    }
    return max;
  }
}

function linspace(start: number, end: number, count: number): number[] {
  const values: number[] = [];
  for (let i = 0; i < count; i += 1) values.push(start + (end - start) * (i / (count - 1)));
  return values;
}

function must<T>(value: T | undefined, detail: string): T {
  if (value === undefined) throw new BracketRefusal('degenerate', detail);
  return value;
}

export function buildBracketMesh(scalars: BracketScalars): BracketMeshData {
  assertBracketScalars(scalars);
  const fillet = scalars.filletM;
  const halfX = scalars.outlineM;
  const halfY = BRACKET_HALF_WIDTH_M;
  const halfZ = scalars.thicknessM / 2;
  const innerX = halfX - fillet;
  const innerY = halfY - fillet;
  const innerZ = halfZ - fillet;
  const steps = BRACKET_FILLET_STEPS;
  const faceCount = BRACKET_FACE_STEPS + 1;
  const builder = new Builder();

  const addFace = (axis: 0 | 1 | 2, sign: 1 | -1): void => {
    const uAxis = ((axis + 1) % 3) as 0 | 1 | 2;
    const vAxis = ((axis + 2) % 3) as 0 | 1 | 2;
    const inners = [innerX, innerY, innerZ];
    const outers = [halfX, halfY, halfZ];
    const uValues = linspace(-must(inners[uAxis], '外形'), must(inners[uAxis], '外形'), faceCount);
    const vValues = linspace(-must(inners[vAxis], '外形'), must(inners[vAxis], '外形'), faceCount);
    const rows: number[][] = [];
    for (let v = 0; v < vValues.length; v += 1) {
      const row: number[] = [];
      for (let u = 0; u < uValues.length; u += 1) {
        const p: [number, number, number] = [0, 0, 0];
        p[axis] = sign * must(outers[axis], '外形');
        p[uAxis] = must(uValues[u], '取样');
        p[vAxis] = must(vValues[v], '取样');
        const n: [number, number, number] = [0, 0, 0];
        n[axis] = sign;
        const onSection = axis !== 1 && Math.abs(p[1]) <= 1e-12;
        row.push(builder.vertex(p, n, onSection ? 'section' : undefined));
      }
      rows.push(row);
    }
    builder.grid(rows);
  };

  const addEdge = (along: 0 | 1 | 2, signA: 1 | -1, signB: 1 | -1): void => {
    const aAxis = ((along + 1) % 3) as 0 | 1 | 2;
    const bAxis = ((along + 2) % 3) as 0 | 1 | 2;
    const inners = [innerX, innerY, innerZ];
    const alongInner = must(inners[along], '边');
    const stations = linspace(-alongInner, alongInner, faceCount);
    const rows: number[][] = [];
    for (const station of stations) {
      const row: number[] = [];
      for (let step = 0; step <= steps; step += 1) {
        const theta = (step / steps) * (Math.PI / 2);
        const p: [number, number, number] = [0, 0, 0];
        const n: [number, number, number] = [0, 0, 0];
        p[along] = station;
        p[aAxis] = signA * must(inners[aAxis], '边') + fillet * signA * Math.cos(theta);
        p[bAxis] = signB * must(inners[bAxis], '边') + fillet * signB * Math.sin(theta);
        n[aAxis] = signA * Math.cos(theta);
        n[bAxis] = signB * Math.sin(theta);
        const onSection = along === 1 && Math.abs(station) <= 1e-12;
        row.push(builder.vertex(p, n, onSection ? 'section' : undefined));
      }
      rows.push(row);
      builder.arc(row);
    }
    builder.grid(rows);
  };

  const addCorner = (sx: 1 | -1, sy: 1 | -1, sz: 1 | -1): void => {
    const rings: number[][] = [];
    for (let j = 0; j < steps; j += 1) {
      const phi = (j / steps) * (Math.PI / 2);
      const ring: number[] = [];
      for (let i = 0; i <= steps; i += 1) {
        const theta = (i / steps) * (Math.PI / 2);
        const local: Vec3 = [
          Math.cos(phi) * Math.cos(theta),
          Math.sin(phi),
          Math.cos(phi) * Math.sin(theta),
        ];
        const n: Vec3 = [sx * local[0], sy * local[1], sz * local[2]];
        const p: Vec3 = [sx * innerX + fillet * n[0], sy * innerY + fillet * n[1], sz * innerZ + fillet * n[2]];
        ring.push(builder.vertex(p, n));
      }
      rings.push(ring);
      builder.arc(ring);
    }
    const poleN: Vec3 = [0, sy, 0];
    const pole = builder.vertex([sx * innerX, sy * innerY + fillet * sy, sz * innerZ], poleN);
    for (let j = 0; j < rings.length - 1; j += 1) {
      const left = rings[j];
      const right = rings[j + 1];
      if (left && right) builder.grid([left, right]);
    }
    const last = rings[rings.length - 1];
    if (!last) throw new BracketRefusal('degenerate', '角点圆角缺失。');
    for (let i = 0; i < last.length - 1; i += 1) {
      const a = last[i];
      const b = last[i + 1];
      if (a === undefined || b === undefined) throw new BracketRefusal('degenerate', '角点圆角缺失。');
      builder.tri(pole, b, a);
    }
    for (let i = 0; i <= steps; i += 1) {
      const column = rings.map(ring => must(ring[i], '角点'));
      column.push(pole);
      builder.arc(column);
    }
  };

  ([1, -1] as const).forEach(sign => {
    addFace(0, sign);
    addFace(1, sign);
    addFace(2, sign);
  });
  ([0, 1, 2] as const).forEach(along => {
    ([1, -1] as const).forEach(signA => {
      ([1, -1] as const).forEach(signB => addEdge(along, signA, signB));
    });
  });
  ([1, -1] as const).forEach(sx => {
    ([1, -1] as const).forEach(sy => {
      ([1, -1] as const).forEach(sz => addCorner(sx, sy, sz));
    });
  });
  builder.finishPlate();

  const addHole = (slot: 0 | 1, centerY: number): void => {
    const tag = slot === 0 ? 'hole0' : 'hole1';
    const rings: number[][] = [];
    const levels = [-(halfZ - fillet), 0, halfZ - fillet];
    for (const z of levels) {
      const ring: number[] = [];
      for (let segment = 0; segment < BRACKET_HOLE_SEGMENTS; segment += 1) {
        const angle = (2 * Math.PI * segment) / BRACKET_HOLE_SEGMENTS;
        const cosine = Math.cos(angle);
        const sine = Math.sin(angle);
        const p: Vec3 = [BRACKET_HOLE_RADIUS_M * cosine, centerY + BRACKET_HOLE_RADIUS_M * sine, z];
        const n: Vec3 = [-cosine, -sine, 0];
        ring.push(builder.vertex(p, n, tag));
      }
      rings.push(ring);
      builder.arc([...ring, must(ring[0], '孔')]);
    }
    for (let level = 0; level < rings.length - 1; level += 1) {
      const row = rings[level];
      const next = rings[level + 1];
      if (row && next) builder.grid([row, next], true);
    }
    ([1, -1] as const).forEach(signZ => {
      const rows: number[][] = [];
      for (let step = 0; step <= steps; step += 1) {
        const ang = (step / steps) * (Math.PI / 2);
        const radial = BRACKET_HOLE_RADIUS_M + fillet - fillet * Math.cos(ang);
        const z = signZ * (halfZ - fillet) + signZ * fillet * Math.sin(ang);
        const nRadial = -Math.cos(ang);
        const ring: number[] = [];
        for (let segment = 0; segment < BRACKET_HOLE_SEGMENTS; segment += 1) {
          const angle = (2 * Math.PI * segment) / BRACKET_HOLE_SEGMENTS;
          const cosine = Math.cos(angle);
          const sine = Math.sin(angle);
          const p: Vec3 = [radial * cosine, centerY + radial * sine, z];
          const n: Vec3 = [nRadial * cosine, nRadial * sine, signZ * Math.sin(ang)];
          const index = builder.vertex(p, n, tag);
          if (slot === 0 && signZ === 1 && segment === BRACKET_HOLE_SEGMENTS / 4) builder.exposed.push(index);
          ring.push(index);
        }
        rows.push(ring);
        builder.arc([...ring, must(ring[0], '孔口')]);
      }
      builder.grid(rows, true);
      if (slot === 0 && signZ === 1) {
        const arc: number[] = [];
        for (const row of rows) arc.push(must(row[BRACKET_HOLE_SEGMENTS / 4], '孔口圆角'));
        builder.arc(arc);
      }
    });
  };

  addHole(0, scalars.spacingM / 2);
  addHole(1, -scalars.spacingM / 2);

  const plateMaxY = maxAbsAxis(builder.positions, builder.plateVertexCount, 1);
  let worstLand = Infinity;
  let worstLocation = 'hole:+Y ∩ plate:+Y';
  for (const [indices, location] of [
    [builder.hole0, 'hole:+Y ∩ plate:+Y'],
    [builder.hole1, 'hole:-Y ∩ plate:-Y'],
  ] as const) {
    let holeMax = 0;
    for (const index of indices) {
      const y = Math.abs(builder.pos(index)[1]);
      if (y > holeMax) holeMax = y;
    }
    const land = plateMaxY - holeMax;
    if (land < worstLand) {
      worstLand = land;
      worstLocation = location;
    }
  }
  if (worstLand < BRACKET_MIN_EDGE_LAND_M) {
    throw new BracketRefusal(
      'hole-near-boundary',
      `孔缘到板边只剩 ${worstLand} m，小于 ${BRACKET_MIN_EDGE_LAND_M} m。`,
      worstLocation,
      'spacingM',
    );
  }
  const center0 = centroid(builder, builder.hole0.filter(index => Math.abs(builder.pos(index)[2]) <= 1e-12));
  const center1 = centroid(builder, builder.hole1.filter(index => Math.abs(builder.pos(index)[2]) <= 1e-12));
  const reach0 = maxReach(builder, builder.hole0, center0);
  const reach1 = maxReach(builder, builder.hole1, center1);
  if (Math.hypot(center0[0] - center1[0], center0[1] - center1[1]) < reach0 + reach1 - 1e-9) {
    throw new BracketRefusal('hole-overlap', '两个安装孔的受检边缘相交。', 'hole:+Y ∩ hole:-Y', 'spacingM');
  }

  const jump = builder.maxJump();
  const positions = Float64Array.from(builder.positions);
  const normals = Float64Array.from(builder.normals);
  const indices = Uint32Array.from(builder.indices);
  const sectionIndices = orderSection(builder);
  const filletRadiusM = measureFillet(builder, sectionIndices, halfX, halfZ);
  const rimFilletRadiusM = measureRim(builder);
  if (filletRadiusM + 1e-8 < BRACKET_MIN_FILLET_M || rimFilletRadiusM + 1e-8 < BRACKET_MIN_FILLET_M) {
    throw new BracketRefusal('invalid-fillet', '受检外露圆角小于 0.0005 m。', 'exposed-edge', 'filletM');
  }
  return {
    positions,
    normals,
    indices,
    sectionIndices,
    holeRingIndices: [
      builder.hole0.filter(index => Math.abs(builder.pos(index)[2]) <= 1e-12),
      builder.hole1.filter(index => Math.abs(builder.pos(index)[2]) <= 1e-12),
    ],
    exposedFilletIndices: [...builder.exposed],
    plateVertexCount: builder.plateVertexCount,
    boundsM: boundsOf(positions, builder.plateVertexCount),
    maxNormalJumpRad: jump,
    filletRadiusM,
    rimFilletRadiusM,
  };
}

function maxAbsAxis(values: readonly number[], vertexCount: number, axis: number): number {
  let max = 0;
  for (let index = 0; index < vertexCount; index += 1) {
    const value = values[index * 3 + axis];
    if (value === undefined || !Number.isFinite(value)) throw new BracketRefusal('non-finite', '支架坐标不是有限值。');
    max = Math.max(max, Math.abs(value));
  }
  return max;
}

function centroid(builder: Builder, indices: readonly number[]): Vec3 {
  if (indices.length === 0) throw new BracketRefusal('degenerate', '安装孔中环缺失。');
  let x = 0;
  let y = 0;
  let z = 0;
  for (const index of indices) {
    const p = builder.pos(index);
    x += p[0];
    y += p[1];
    z += p[2];
  }
  return [x / indices.length, y / indices.length, z / indices.length];
}

function maxReach(builder: Builder, indices: readonly number[], center: Vec3): number {
  let max = 0;
  for (const index of indices) {
    const p = builder.pos(index);
    max = Math.max(max, Math.hypot(p[0] - center[0], p[1] - center[1]));
  }
  return max;
}

function orderSection(builder: Builder): number[] {
  const unique = new Map<string, number>();
  for (const index of builder.section) {
    const p = builder.pos(index);
    if (Math.abs(p[1]) > 1e-8) continue;
    const key = `${Math.round(p[0] * 1e8)},${Math.round(p[2] * 1e8)}`;
    if (!unique.has(key)) unique.set(key, index);
  }
  const ordered = [...unique.values()];
  ordered.sort((left, right) => Math.atan2(builder.pos(left)[2], builder.pos(left)[0]) - Math.atan2(builder.pos(right)[2], builder.pos(right)[0]));
  if (ordered.length < 12) throw new BracketRefusal('degenerate', '无遮挡截面取样不足。');
  return ordered;
}

function measureFillet(builder: Builder, section: readonly number[], halfX: number, halfZ: number): number {
  const arc = section
    .map(index => builder.pos(index))
    .filter(point => point[0] > 0 && point[2] > 0 && point[0] < halfX - 1e-6 && point[2] < halfZ - 1e-6);
  const a = arc[0];
  const b = arc[Math.floor(arc.length / 2)];
  const c = arc[arc.length - 1];
  if (!a || !b || !c) throw new BracketRefusal('invalid-fillet', '截面圆角取样不足。', 'section', 'filletM');
  return circumradius(a, b, c, 0, 2);
}

function measureRim(builder: Builder): number {
  if (builder.exposed.length < 3) throw new BracketRefusal('invalid-fillet', '孔口圆角取样不足。', 'hole:+Y', 'filletM');
  const points = builder.exposed.map(index => builder.pos(index));
  const a = must(points[0], '孔口');
  const b = must(points[Math.floor(points.length / 2)], '孔口');
  const c = must(points[points.length - 1], '孔口');
  return circumradius(a, b, c, 1, 2);
}

function circumradius(a: Vec3, b: Vec3, c: Vec3, u: 0 | 1 | 2, v: 0 | 1 | 2): number {
  const ab = Math.hypot(a[u] - b[u], a[v] - b[v]);
  const bc = Math.hypot(b[u] - c[u], b[v] - c[v]);
  const ca = Math.hypot(c[u] - a[u], c[v] - a[v]);
  const area = 0.5 * Math.abs((b[u] - a[u]) * (c[v] - a[v]) - (b[v] - a[v]) * (c[u] - a[u]));
  if (!(area > 1e-16)) throw new BracketRefusal('invalid-fillet', '圆角取样共线。', 'exposed-edge', 'filletM');
  return (ab * bc * ca) / (4 * area);
}

function boundsOf(positions: Float64Array, vertexCount: number): {min: Vec3; max: Vec3} {
  const min: [number, number, number] = [Infinity, Infinity, Infinity];
  const max: [number, number, number] = [-Infinity, -Infinity, -Infinity];
  for (let index = 0; index < vertexCount; index += 1) {
    for (let axis = 0; axis < 3; axis += 1) {
      const value = positions[index * 3 + axis];
      const low = min[axis];
      const high = max[axis];
      if (value === undefined || low === undefined || high === undefined || !Number.isFinite(value)) {
        throw new BracketRefusal('non-finite', '包络坐标不是有限值。');
      }
      min[axis] = Math.min(low, value);
      max[axis] = Math.max(high, value);
    }
  }
  return {min: Object.freeze(min), max: Object.freeze(max)};
}

function pointInKeepOut(point: Vec3): boolean {
  const min = BRACKET_KEEP_OUT.minM;
  const max = BRACKET_KEEP_OUT.maxM;
  return point[0] >= min[0] && point[0] <= max[0]
    && point[1] >= min[1] && point[1] <= max[1]
    && point[2] >= min[2] && point[2] <= max[2];
}

function insideRoundedBox(point: Vec3, half: Vec3, fillet: number): boolean {
  const q: Vec3 = [
    Math.abs(point[0]) - (half[0] - fillet),
    Math.abs(point[1]) - (half[1] - fillet),
    Math.abs(point[2]) - (half[2] - fillet),
  ];
  const outside = Math.hypot(Math.max(q[0], 0), Math.max(q[1], 0), Math.max(q[2], 0));
  const inside = Math.min(Math.max(q[0], q[1], q[2]), 0);
  return outside + inside <= fillet + 1e-9;
}

function read3(values: Float64Array, index: number): Vec3 {
  const x = values[index * 3];
  const y = values[index * 3 + 1];
  const z = values[index * 3 + 2];
  if (x === undefined || y === undefined || z === undefined) throw new BracketRefusal('degenerate', '受检顶点缺失。');
  return [x, y, z];
}

export function inspectBracket(mesh: BracketMeshData): BracketInspection {
  const envelope = boundsOf(mesh.positions, mesh.plateVertexCount);
  const half: Vec3 = [
    Math.max(Math.abs(envelope.min[0]), Math.abs(envelope.max[0])),
    Math.max(Math.abs(envelope.min[1]), Math.abs(envelope.max[1])),
    Math.max(Math.abs(envelope.min[2]), Math.abs(envelope.max[2])),
  ];
  const holes = mesh.holeRingIndices.map(ring => {
    let x = 0;
    let y = 0;
    let z = 0;
    for (const index of ring) {
      const point = read3(mesh.positions, index);
      x += point[0];
      y += point[1];
      z += point[2];
    }
    if (ring.length === 0) throw new BracketRefusal('degenerate', '受检孔环缺失。');
    const center: Vec3 = [x / ring.length, y / ring.length, z / ring.length];
    let radius = 0;
    for (const index of ring) {
      const point = read3(mesh.positions, index);
      radius += Math.hypot(point[0] - center[0], point[1] - center[1]);
    }
    return {center, radius: radius / ring.length};
  });
  const first = holes[0];
  const second = holes[1];
  if (!first || !second) throw new BracketRefusal('degenerate', '受检孔位缺失。');
  const centers = [first.center, second.center].sort((left, right) => left[1] - right[1]) as [Vec3, Vec3];
  let sectionClear = mesh.sectionIndices.length >= 12;
  for (const index of mesh.sectionIndices) {
    const point = read3(mesh.positions, index);
    if (Math.abs(point[1]) > 1e-7) sectionClear = false;
    for (const hole of holes) {
      if (Math.hypot(point[0] - hole.center[0], point[1] - hole.center[1], point[2] - hole.center[2]) <= hole.radius) {
        sectionClear = false;
      }
    }
  }
  const witnesses: Vec3[] = [];
  for (let index = 0; index < mesh.plateVertexCount; index += 1) {
    const point = read3(mesh.positions, index);
    if (pointInKeepOut(point)) witnesses.push(point);
  }
  for (let i = 0; i < 4; i += 1) {
    for (let j = 0; j < 4; j += 1) {
      for (let k = 0; k < 4; k += 1) {
        const point: Vec3 = [
          BRACKET_KEEP_OUT.minM[0] + (BRACKET_KEEP_OUT.maxM[0] - BRACKET_KEEP_OUT.minM[0]) * (i / 3),
          BRACKET_KEEP_OUT.minM[1] + (BRACKET_KEEP_OUT.maxM[1] - BRACKET_KEEP_OUT.minM[1]) * (j / 3),
          BRACKET_KEEP_OUT.minM[2] + (BRACKET_KEEP_OUT.maxM[2] - BRACKET_KEEP_OUT.minM[2]) * (k / 3),
        ];
        const inHole = holes.some(hole => Math.hypot(point[0] - hole.center[0], point[1] - hole.center[1]) <= hole.radius + 1e-9 && Math.abs(point[2]) <= half[2] + 1e-9);
        if (!inHole && insideRoundedBox(point, half, mesh.filletRadiusM)) witnesses.push(point);
      }
    }
  }
  let collision: BracketCollision | null = null;
  if (witnesses.length > 0) {
    const witness = witnesses.reduce((best, point) => point[0] > best[0] ? point : best);
    const overlapMin: Vec3 = [
      Math.max(envelope.min[0], BRACKET_KEEP_OUT.minM[0]),
      Math.max(envelope.min[1], BRACKET_KEEP_OUT.minM[1]),
      Math.max(envelope.min[2], BRACKET_KEEP_OUT.minM[2]),
    ];
    const overlapMax: Vec3 = [
      Math.min(envelope.max[0], BRACKET_KEEP_OUT.maxM[0]),
      Math.min(envelope.max[1], BRACKET_KEEP_OUT.maxM[1]),
      Math.min(envelope.max[2], BRACKET_KEEP_OUT.maxM[2]),
    ];
    const side = witness[0] >= (BRACKET_KEEP_OUT.minM[0] + BRACKET_KEEP_OUT.maxM[0]) / 2 ? 'plate:+X' : 'plate:-X';
    collision = {
      location: `${side} ∩ ${BRACKET_KEEP_OUT.id}`,
      keepOutId: BRACKET_KEEP_OUT.id,
      witnessM: Object.freeze([...witness] as unknown as Vec3),
      overlapM: {min: Object.freeze(overlapMin), max: Object.freeze(overlapMax)},
      parameter: null,
    };
  }
  return {
    feasible: collision === null && sectionClear,
    units: 'm',
    frame: BRACKET_FRAME,
    originM: [0, 0, 0],
    holeCentersM: centers,
    holeRadiusM: first.radius,
    envelopeM: envelope,
    filletRadiusM: mesh.filletRadiusM,
    rimFilletRadiusM: mesh.rimFilletRadiusM,
    sectionClear,
    maxNormalJumpRad: mesh.maxNormalJumpRad,
    keepOutId: BRACKET_KEEP_OUT.id,
    collision,
    materialStress: null,
    massKg: null,
    certification: 'not-claimed',
  };
}

export function parameterThatBreaks(reference: BracketScalars, candidate: BracketScalars): BracketParameter {
  const names: readonly BracketParameter[] = ['spacingM', 'thicknessM', 'outlineM', 'filletM'];
  const hits: BracketParameter[] = [];
  for (const name of names) {
    if (reference[name] === candidate[name]) continue;
    const trial: BracketScalars = {...reference, [name]: candidate[name]};
    try {
      const mesh = buildBracketMesh(trial);
      if (!inspectBracket(mesh).feasible) hits.push(name);
    } catch (error) {
      if (error instanceof BracketRefusal) hits.push(name);
      else throw error;
    }
  }
  const only = hits[0];
  if (!only || hits.length !== 1) {
    throw new BracketRefusal('degenerate', `干涉不能归到单一参数：${hits.join(',') || '无'}。`);
  }
  return only;
}
