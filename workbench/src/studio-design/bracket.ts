import * as THREE from 'three';
import {
  BRACKET_FEATURE_ID,
  BRACKET_FRAME,
  BRACKET_OWNER,
  BracketRefusal,
  assertTrustedBracketDatum,
  bracketLocatingDatum,
} from './bracket-basis.ts';
import type {BracketDatum, BracketScalars} from './bracket-basis.ts';
import {buildBracketMesh} from './bracket-geometry.ts';
import type {BracketMeshData} from './bracket-geometry.ts';

export {
  BRACKET_BASELINE_SCALARS,
  BRACKET_FEATURE_ID,
  BRACKET_FEASIBLE_SCALARS,
  BRACKET_FRAME,
  BRACKET_HALF_WIDTH_M,
  BRACKET_HOLE_RADIUS_M,
  BRACKET_INTERFERING_SCALARS,
  BRACKET_KEEP_OUT,
  BRACKET_MIN_FILLET_M,
  BRACKET_ORIGINAL_ID,
  BRACKET_OWNER,
  BRACKET_PART_ID,
  BracketRefusal,
  assertTrustedBracketDatum,
  bracketLocatingDatum,
} from './bracket-basis.ts';
export type {BracketDatum, BracketParameter, BracketScalars, Vec3} from './bracket-basis.ts';
export {buildBracketMesh, inspectBracket, parameterThatBreaks} from './bracket-geometry.ts';
export type {BracketInspection, BracketMeshData} from './bracket-geometry.ts';

let sequence = 0;

/**
 * Editable mounting-bracket display part.
 * Geometry is rebuilt from the scalars. The material belongs to this part.
 */
export class BracketDisplay {
  readonly id: string;
  readonly featureId = 'mount-bracket' as const;
  readonly revisionFeatureId = BRACKET_FEATURE_ID;
  readonly owner = BRACKET_OWNER;
  readonly solverReady = false as const;
  readonly scientificStatus = 'unvalidated' as const;
  readonly frame = BRACKET_FRAME;
  readonly units = 'm' as const;
  readonly datum: BracketDatum;
  readonly mesh: THREE.Mesh;
  readonly material: THREE.MeshPhongMaterial;
  private geometry: THREE.BufferGeometry;
  private data: BracketMeshData;
  private scalars: BracketScalars;
  private released = false;

  constructor(datum: BracketDatum, scalars: BracketScalars) {
    this.id = `mount-bracket-${++sequence}`;
    this.datum = datum;
    this.scalars = Object.freeze({...scalars});
    this.data = buildBracketMesh(this.scalars);
    this.material = new THREE.MeshPhongMaterial({
      color: new THREE.Color(0.55, 0.57, 0.6),
      specular: new THREE.Color(0.35, 0.36, 0.38),
      shininess: 42,
      side: THREE.FrontSide,
      flatShading: false,
    });
    this.material.map = null;
    this.geometry = upload(this.data, this.id);
    this.mesh = new THREE.Mesh(this.geometry, this.material);
    this.mesh.name = this.id;
    this.mesh.scale.set(1, 1, 1);
    this.syncUserData();
  }

  get releasedPart(): boolean { return this.released; }
  get scalarsM(): BracketScalars { return this.scalars; }
  get positionsM(): Float64Array { return this.data.positions; }
  get normalsM(): Float64Array { return this.data.normals; }
  get indices(): Uint32Array { return this.data.indices; }
  get boundsM(): BracketMeshData['boundsM'] { return this.data.boundsM; }
  get sectionIndices(): readonly number[] { return this.data.sectionIndices; }
  get maxNormalJumpRad(): number { return this.data.maxNormalJumpRad; }
  get filletRadiusM(): number { return this.data.filletRadiusM; }
  get meshData(): BracketMeshData { return this.data; }

  resize(scalars: BracketScalars): void {
    if (this.released) throw new BracketRefusal('released', '支架已卸载。');
    const built = buildBracketMesh(scalars);
    const next = upload(built, this.id);
    const previous = this.geometry;
    this.geometry = next;
    this.mesh.geometry = next;
    this.mesh.scale.set(1, 1, 1);
    this.data = built;
    this.scalars = Object.freeze({...scalars});
    previous.dispose();
    this.syncUserData();
  }

  release(): void {
    if (this.released) return;
    this.released = true;
    this.mesh.removeFromParent();
    this.geometry.dispose();
    this.material.dispose();
    this.syncUserData();
  }

  private syncUserData(): void {
    this.mesh.userData = {
      featureId: this.featureId,
      revisionFeatureId: this.revisionFeatureId,
      id: this.id,
      owner: this.owner,
      objectKind: 'mount-bracket',
      units: 'm',
      frame: this.frame,
      originM: this.datum.originM,
      solverReady: false,
      scientificStatus: 'unvalidated',
      boundToBracketDatum: true,
      originalId: this.datum.originalId,
      released: this.released,
    };
  }
}

function upload(data: BracketMeshData, id: string): THREE.BufferGeometry {
  const geometry = new THREE.BufferGeometry();
  geometry.name = id;
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(data.positions, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(data.normals, 3));
  geometry.setIndex(new THREE.Uint32BufferAttribute(data.indices, 1));
  geometry.computeBoundingSphere();
  return geometry;
}

export function bindBracketDisplay(datum: unknown, scalars: BracketScalars): BracketDisplay {
  return new BracketDisplay(assertTrustedBracketDatum(datum), scalars);
}

export function buildBracketDisplay(scalars: BracketScalars): BracketDisplay {
  return bindBracketDisplay(bracketLocatingDatum(), scalars);
}
