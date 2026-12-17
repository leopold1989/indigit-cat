import type {FeatureDefinition} from './revision.ts';
import {BRACKET_DEFINITION_ID, BRACKET_MIN_FILLET_M} from './bracket-basis.ts';

/**
 * Bracket parameters stored in metres.
 * The revision engine accepts this as one registered definition.
 * The numbers are editor bounds. They are not a strength, fatigue, or process certificate.
 */
export const BRACKET_DEFINITION: FeatureDefinition = freezeDefinition({
  id: BRACKET_DEFINITION_ID,
  parameters: {
    spacingM: {
      unit: 'm',
      min: 0.02,
      max: 0.1,
      explanation: '两安装孔圆心沿支架 Y 向的间距，单位是 m。下界 0.020 使两孔在假定孔径下仍分开。上界 0.100 是本编辑器的孔距记录上限。靠近板边的孔由受检几何拒绝，而不是钳位。这不是厂家孔距，也不是强度许可。',
    },
    thicknessM: {
      unit: 'm',
      min: 0.001,
      max: 0.02,
      explanation: '支架板厚，单位是 m，沿定位 Z 轴。下界 0.001 只是编辑器记录的下限。圆角放不下的厚度由几何检查拒绝。上界 0.020 是本演示假定的板厚上限。这不是强度、疲劳或制造认证。',
    },
    outlineM: {
      unit: 'm',
      min: 0.012,
      max: 0.06,
      explanation: '支架外形沿定位 X 轴的半长，单位是 m。Y 向半宽留在支架基准上。X 向半长决定外形是否进入禁入区。下界 0.012 留出圆角。上界 0.060 是本编辑器假定的外形上限。禁入区由受检几何判定，不在这里钳位。',
    },
    filletM: {
      unit: 'm',
      min: BRACKET_MIN_FILLET_M,
      max: 0.003,
      explanation: '外露边缘的圆角半径，单位是 m。下界 0.0005 是要求的最小圆角，更小的值拒绝而不是钳位。上界 0.003 留在演示板厚之内，避免圆角吞掉截面。这不是制造认证。',
    },
  },
});

function freezeDefinition(definition: FeatureDefinition): FeatureDefinition {
  for (const constraint of Object.values(definition.parameters)) Object.freeze(constraint);
  Object.freeze(definition.parameters);
  return Object.freeze(definition);
}
