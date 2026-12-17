import {replay} from './revision.ts';
import type {ReplayStep} from './revision.ts';
import {REAR_LIP_DEFINITION} from './revision-lip.ts';

/**
 * Copyable prototype for successors.
 *
 * Call `prototypeRearLipDocument()` or `replay(PROTOTYPE_REAR_LIP_STEPS)`.
 * Baseline, sibling A/B and new C share one original. A is a manual edit.
 * B is an agent edit through the same apply check. C keeps A's height and B's span.
 * The last view step stores a camera and a hover target; it is not part of content identity.
 * Stored units stay m and rad. 25 mm and 40 mm are display heights only.
 * scientificStatus stays unvalidated. These numbers are assumed editor inputs.
 */
export const PROTOTYPE_REAR_LIP_STEPS: readonly ReplayStep[] = [
  {
    op: 'baseline',
    input: {
      originalId: 'original-sculpted-fastback-display-v1',
      label: 'baseline',
      definitions: [REAR_LIP_DEFINITION],
      features: [{
        featureId: 'rear-lip-1',
        partId: 'rear-deck',
        definitionId: 'rear-lip',
        parameters: {
          heightM: {value: 0.02, unit: 'm'},
          spanM: {value: 1.1, unit: 'm'},
          angleRad: {value: Math.PI / 18, unit: 'rad'},
          filletM: {value: 0.002, unit: 'm'},
        },
      }],
      source: {
        origin: 'baseline',
        provenance: 'assumed',
        actorId: 'designer',
        note: '初版尾唇，参数为 assumed 编辑初值，不是测量。',
      },
    },
  },
  {op: 'lock', holderId: 'designer', token: 'edit-lock'},
  {
    op: 'apply',
    baseLabel: 'baseline',
    holderId: 'designer',
    lockToken: 'edit-lock',
    label: 'A',
    source: {origin: 'manual', provenance: 'assumed', actorId: 'designer', note: '候选 A 使用演示高度 25 mm。'},
    edits: [{featureId: 'rear-lip-1', parameter: 'heightM', value: 0.025, unit: 'm'}],
  },
  {op: 'select', label: 'baseline', holderId: 'designer', lockToken: 'edit-lock'},
  {
    op: 'apply',
    baseLabel: 'baseline',
    holderId: 'designer',
    lockToken: 'edit-lock',
    label: 'B',
    source: {origin: 'agent', provenance: 'assumed', actorId: 'agent-a', note: '候选 B 使用演示高度 40 mm，并加长展向。'},
    edits: [
      {featureId: 'rear-lip-1', parameter: 'heightM', value: 0.04, unit: 'm'},
      {featureId: 'rear-lip-1', parameter: 'spanM', value: 1.2, unit: 'm'},
    ],
  },
  {op: 'select', label: 'baseline', holderId: 'designer', lockToken: 'edit-lock'},
  {
    op: 'apply',
    baseLabel: 'baseline',
    holderId: 'designer',
    lockToken: 'edit-lock',
    label: 'C',
    source: {origin: 'manual', provenance: 'assumed', actorId: 'designer', note: 'C 取 A 的高度与 B 的展长，其余沿用初版。'},
    edits: [
      {featureId: 'rear-lip-1', parameter: 'heightM', value: 0.025, unit: 'm'},
      {featureId: 'rear-lip-1', parameter: 'spanM', value: 1.2, unit: 'm'},
    ],
  },
  {
    op: 'view',
    view: {
      camera: {x: 4, y: -6, z: 1.5, targetX: -1.6, targetY: 0, targetZ: 0.8},
      hoverFeatureId: 'rear-lip-1',
    },
  },
  {op: 'cite', resultId: 'demo-geometry'},
];

export function prototypeRearLipDocument() {
  return replay(PROTOTYPE_REAR_LIP_STEPS);
}
