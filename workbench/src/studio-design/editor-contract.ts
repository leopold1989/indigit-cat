import type {Object3D} from 'three';
import type {DesignRevision, Proposal} from './revision.ts';

/**
 * Mounts and hooks agreed for later panels. G5 owns the elements.
 * G8 fills #studio-mount-compare and #studio-mount-candidates and calls the hooks.
 * G9 fills #studio-mount-requirements. The manual lock stays in #studio-editor.
 * G10 fills #studio-mount-packet. It reads the document and applyPreview; it does not write connect.ts.
 * G11 is the only later writer of connect.ts, and only to attach those modules.
 * Nodes marked [data-studio-placeholder="g5"] may be replaced.
 * Manual mode builds and edits when every mount is absent.
 */
export const STUDIO_MOUNTS = Object.freeze({
  designMode: 'studio-mode-design',
  compareMode: 'studio-mode-compare',
  checkMode: 'studio-mode-check',
  canvas: 'studio-view',
  compare: 'studio-mount-compare',
  rail: 'studio-rail',
  editor: 'studio-editor',
  requirements: 'studio-mount-requirements',
  candidates: 'studio-mount-candidates',
  checks: 'studio-mount-checks',
  packet: 'studio-mount-packet',
  versions: 'studio-version-strip',
});

export const STUDIO_LAYOUT = Object.freeze({
  canvasFr: 3,
  railFr: 1,
  narrowMaxPx: 860,
  pixelRatioCap: 2,
});

/**
 * G1 records spanM from 0.05 m and heightM from 0.
 * G2 refuses spanM below 0.20 m and heightM at or below 0.
 * Neither file is changed here. A value the revision would store but the mesh refuses
 * is rejected before apply, and the open document is left in place.
 * G1 also allows a fillet that G2 cannot fit in a short lip. The same refusal applies.
 */
export const EDITOR_INTERFACE_NOTES = Object.freeze([
  'G1 REAR_LIP_DEFINITION spanM.min is 0.05 m and heightM.min is 0. G2 validateLipScalars refuses spanM < 0.20 m and heightM <= 0. G5 does not edit either module. The editor checks the revision range first and the mesh second, then leaves the current design untouched when either check fails.',
]);

export const REAR_FEATURE_ID = 'rear-lip-1' as const;
export const REAR_PART_ID = 'rear-deck' as const;
export const REAR_OWNER = 'aeroTrim' as const;
export const MANUAL_HOLDER_ID = 'designer' as const;
export const MANUAL_LOCK_TOKEN = 'edit-lock' as const;

export type StudioCameraSnapshot = {
  readonly x: number;
  readonly y: number;
  readonly z: number;
  readonly targetX: number;
  readonly targetY: number;
  readonly targetZ: number;
};

export interface DesignViewport {
  addDesignObject(object: Object3D): void;
  removeDesignObject(object: Object3D): void;
  cameraSnapshot(): StudioCameraSnapshot;
  raycast(clientX: number, clientY: number, object: Object3D): boolean;
  setNavigationEnabled?(enabled: boolean): void;
}

export type DesignAcceptance = 'unbound' | 'synthetic-fixture' | 'original-body';

export type SelectionDetail = {
  readonly featureId: string | null;
  readonly partId: string | null;
  readonly owner: string | null;
  readonly boundToOriginalRear: boolean;
  readonly checkId: string | null;
  readonly acceptance: DesignAcceptance;
};

export type VersionDetail = {
  readonly label: string;
  readonly revisionId: string;
  readonly contentIdentity: string;
  readonly headRevisionId: string;
  readonly scientificStatus: 'unvalidated';
};

export type StudioEditorHooks = {
  subscribeSelection(listener: (detail: SelectionDetail) => void): () => void;
  subscribeVersion(listener: (detail: VersionDetail) => void): () => void;
  cameraSnapshot(): StudioCameraSnapshot;
  chooseCandidate(label: string): void;
  applyPreview(proposal: Proposal): DesignRevision;
  jumpToCheck(checkId: string): void;
};

export type MountPresence = {readonly present: readonly string[]; readonly absent: readonly string[]};

export function pixelRatioFor(devicePixelRatio: number): number {
  const ratio = Number.isFinite(devicePixelRatio) && devicePixelRatio > 0 ? devicePixelRatio : 1;
  return Math.min(ratio, STUDIO_LAYOUT.pixelRatioCap);
}

/** Orbit damping stays off when the user asks for reduced motion. */
export function navigationDamping(reducedMotion: boolean): boolean {
  return !reducedMotion;
}

export function adjacentVersion(count: number, index: number, key: string): number | null {
  if (count <= 0 || !Number.isInteger(index)) return null;
  if (key === 'ArrowRight') return Math.min(count - 1, index + 1);
  if (key === 'ArrowLeft') return Math.max(0, index - 1);
  return null;
}

export function mountPresence(root: {querySelector(selector: string): unknown} | null | undefined): MountPresence {
  const ids = Object.values(STUDIO_MOUNTS);
  if (!root) return {present: [], absent: ids};
  const present: string[] = [];
  const absent: string[] = [];
  for (const id of ids) {
    if (root.querySelector(`#${id}`)) present.push(id);
    else absent.push(id);
  }
  return {present, absent};
}
