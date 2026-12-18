import {displayDegrees, displayMillimetres} from './revision.ts';
import type {DesignParameter, FeatureDefinition, ParameterUnit} from './revision.ts';

/**
 * Rear-lip feature definition. Ranges are editor bounds with explanations.
 * They are assumed design limits, not an official specification or an aero result.
 * The revision engine accepts this object as one registered definition.
 */
export const REAR_LIP_DEFINITION: FeatureDefinition = freezeDefinition({
  id: 'rear-lip',
  parameters: {
    heightM: {
      unit: 'm',
      min: 0,
      max: 0.08,
      explanation: '尾唇相对局部行李箱盖切面的竖向抬高，单位是 m。下界 0 表示与盖面齐平。上界 0.080 容纳总单中的 25 mm 与 40 mm 演示高度，并作为本编辑器假定的鸭尾唇上限。这不是厂家规格，也不是气动结果。',
    },
    spanM: {
      unit: 'm',
      min: 0.05,
      max: 1.6,
      explanation: '尾唇沿车体 Y 向的展长，单位是 m。下界 0.050 是本编辑器单独记录的最短唇段。上界 1.600 是假定的展向上限，留在原创展示车身尾部宽度之内，避免写进尾灯区。展示尺寸是 assumed，不是测量值。',
    },
    angleRad: {
      unit: 'rad',
      min: 0,
      max: Math.PI / 6,
      explanation: '尾唇绕车体 +Y 轴、相对局部行李箱盖切面的仰角，单位是 rad。正角使后缘抬起（X 向前、Y 向左、Z 向上）。下界 0 表示与盖面切向一致。上界 pi/6 是本编辑器假定的入射角上限。显示可换算为度，记录只接受 rad。这不是气动最优角。',
    },
    filletM: {
      unit: 'm',
      min: 0.0005,
      max: 0.02,
      explanation: '外露边缘的工艺圆角半径，单位是 m。下界 0.0005 是要求的最小圆角，更小的值拒绝而不是钳位。上界 0.020 低于 25 mm 演示唇高，避免圆角吞掉唇截面。这不是制造认证。',
    },
  },
});

export type LipDisplay = {
  readonly heightMm: number;
  readonly spanMm: number;
  readonly angleDeg: number;
  readonly filletMm: number;
};

function parameter(parameters: Readonly<Record<string, DesignParameter>>, name: string, unit: ParameterUnit): number {
  const item = parameters[name];
  if (!item || item.unit !== unit) throw new Error(`尾唇显示需要 ${name}（${unit}）。显示换算不写入记录。`);
  return item.value;
}

/** Display-only conversion of one stored lip. It does not modify the revision. */
export function lipDisplay(parameters: Readonly<Record<string, DesignParameter>>): LipDisplay {
  return {
    heightMm: displayMillimetres(parameter(parameters, 'heightM', 'm')),
    spanMm: displayMillimetres(parameter(parameters, 'spanM', 'm')),
    angleDeg: displayDegrees(parameter(parameters, 'angleRad', 'rad')),
    filletMm: displayMillimetres(parameter(parameters, 'filletM', 'm')),
  };
}

function freezeDefinition(definition: FeatureDefinition): FeatureDefinition {
  const parameters = definition.parameters;
  for (const constraint of Object.values(parameters)) Object.freeze(constraint);
  Object.freeze(parameters);
  return Object.freeze(definition);
}
