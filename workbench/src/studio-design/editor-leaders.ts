import {LipRefusal} from './lip-basis.ts';
import {LIP_SECTION_STRIDE} from './lip.ts';
import type {LipDisplay} from './lip.ts';
import type {Vec3} from './lip-basis.ts';
import {displayDegrees, displayMillimetres, formatDisplayNumber} from './revision.ts';

export type DimensionLeader = {
  readonly id: 'height' | 'span' | 'angle';
  readonly from: Vec3;
  readonly to: Vec3;
  readonly measured: number;
  readonly unit: 'm' | 'rad';
  readonly label: string;
};

function vertex(lip: LipDisplay, index: number): Vec3 {
  const x = lip.positionsM[index * 3];
  const y = lip.positionsM[index * 3 + 1];
  const z = lip.positionsM[index * 3 + 2];
  if (x === undefined || y === undefined || z === undefined) throw new LipRefusal('parameter', '尺寸引线缺少唇面顶点');
  return [x, y, z];
}

function subtract(a: Vec3, b: Vec3): Vec3 {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function hypot(value: Vec3): number {
  return Math.hypot(value[0], value[1], value[2]);
}

/** Leaders follow the built lip, not a scaled stand-in. Labels use the stored scalars. */
export function dimensionLeaders(lip: LipDisplay): readonly DimensionLeader[] {
  const station = lip.stations[lip.middleStation];
  const first = lip.stations[0];
  const last = lip.stations[lip.stations.length - 1];
  if (!station || !first || !last) throw new LipRefusal('parameter', '尺寸引线缺少安装站位');
  const base = lip.middleStation * LIP_SECTION_STRIDE;
  let crown = vertex(lip, base);
  for (let section = 1; section < LIP_SECTION_STRIDE; section += 1) {
    const point = vertex(lip, base + section);
    if (point[2] > crown[2]) crown = point;
  }
  const angled = vertex(lip, base + 4);
  const deck: Vec3 = [crown[0], crown[1], station.positionM[2]];
  const spanDelta = subtract(last.positionM, first.positionM);
  const toward = subtract(angled, station.positionM);
  const towardLength = hypot(toward);
  const rear = station.rear;
  const measuredAngle = towardLength < 1e-9 ? 0 : Math.acos(Math.min(1, Math.max(-1, (rear[0] * toward[0] + rear[1] * toward[1] + rear[2] * toward[2]) / towardLength)));
  const scalars = lip.scalarsM;
  return Object.freeze([
    Object.freeze({
      id: 'height' as const,
      from: deck,
      to: crown,
      measured: crown[2] - station.positionM[2],
      unit: 'm' as const,
      label: formatDisplayNumber(displayMillimetres(scalars.heightM), 1, 'mm'),
    }),
    Object.freeze({
      id: 'span' as const,
      from: first.positionM,
      to: last.positionM,
      measured: hypot(spanDelta),
      unit: 'm' as const,
      label: formatDisplayNumber(displayMillimetres(scalars.spanM), 0, 'mm'),
    }),
    Object.freeze({
      id: 'angle' as const,
      from: station.positionM,
      to: angled,
      measured: measuredAngle,
      unit: 'rad' as const,
      label: formatDisplayNumber(displayDegrees(scalars.angleRad), 1, 'deg'),
    }),
  ]);
}
