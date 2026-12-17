import * as THREE from 'three';
import {assertTrustedRearDatum, lipInstallDefinition} from './lip-basis.ts';
import type {LipInstallCurve, LipScalars, OriginalRearDatum, Vec3} from './lip-basis.ts';
import {buildLipMesh} from './lip-geometry.ts';
import type {LipMeshData} from './lip-geometry.ts';
import {LipRefusal} from './lip-basis.ts';

export {
  LIP_DEMO_HEIGHTS_M,
  LIP_FRAME,
  LIP_MIN_FILLET_M,
  LIP_SECTION_RUN_M,
  LipRefusal,
  lipInstallCurve,
  lipInstallDefinition,
  originalRearDeckPoint,
  originalRearLocatingBasis,
  syntheticInstallCurve,
} from './lip-basis.ts';
export type {LipInstallCurve, LipInstallPoint, LipScalars, OriginalRearDatum, Vec3} from './lip-basis.ts';
export {assertLipNormalContinuity, assertLipTriangles, LIP_SECTION_STRIDE} from './lip-geometry.ts';

let sequence = 0;

/**
 * Editable rear-lip display part.
 * G5 wires `LipInstallPoint` and calls `bindOriginalRearLip` with `originalRearLocatingBasis()`.
 * Synthetic curves use `buildLipDisplay` and stay unbound.
 * Geometry is rebuilt from the scalars. The private material is never a shared studio material.
 */
export class LipDisplay {
  readonly id: string;
  readonly featureId = 'rear-lip' as const;
  readonly solverReady = false as const;
  readonly mapEligible = false as const;
  readonly scientificStatus = 'UNKNOWN' as const;
  readonly drag = 'not-inferred' as const;
  readonly mass = 'not-inferred' as const;
  readonly solidEligibility = 'not-inferred' as const;
  readonly facing = 'outward' as const;
  readonly frame = lipInstallDefinition.frame;
  readonly boundToOriginalRear: boolean;
  readonly datumContract: OriginalRearDatum['contract'] | null;
  readonly mesh: THREE.Mesh;
  readonly material: THREE.MeshPhongMaterial;
  private geometry: THREE.BufferGeometry;
  private data: LipMeshData;
  private scalars: LipScalars;
  private version: number;
  private released = false;
  private readonly retired: string[] = [];

  constructor(curve: LipInstallCurve, scalars: LipScalars, bound: OriginalRearDatum | null, version = 1) {
    this.id = `rear-lip-${++sequence}`;
    this.boundToOriginalRear = bound !== null;
    this.datumContract = bound?.contract ?? null;
    this.scalars = Object.freeze({...scalars});
    this.version = version;
    this.data = buildLipMesh(curve, this.scalars);
    this.material = new THREE.MeshPhongMaterial({
      color: new THREE.Color(0.74, 0.78, 0.82),
      specular: new THREE.Color(0.52, 0.54, 0.58),
      shininess: 56,
      side: THREE.FrontSide,
      flatShading: false,
    });
    this.geometry = upload(this.data, this.id);
    this.mesh = new THREE.Mesh(this.geometry, this.material);
    this.mesh.name = this.id;
    this.mesh.scale.set(1, 1, 1);
    this.syncUserData();
    this.curve = curve;
  }

  private readonly curve: LipInstallCurve;

  get versionId(): number { return this.version; }
  get releasedPart(): boolean { return this.released; }
  get scalarsM(): LipScalars { return this.scalars; }
  get geometryId(): string { return this.geometry.uuid; }
  get retiredGeometryIds(): readonly string[] { return Object.freeze([...this.retired]); }
  get boundsM(): LipMeshData['boundsM'] { return this.data.boundsM; }
  get positionsM(): Float64Array { return this.data.positions; }
  get normalsM(): Float64Array { return this.data.normals; }
  get indices(): Uint32Array { return this.data.indices; }
  get maxNormalJumpRad(): number { return this.data.maxNormalJumpRad; }
  get noseRadiusM(): number { return this.data.noseRadiusM; }
  get middleStation(): number { return this.data.middleStation; }
  get stations(): LipMeshData['stations'] { return this.data.stations; }
  get noseSectionIndices(): readonly number[] { return this.data.noseSectionIndices; }
  get currentGeometry(): THREE.BufferGeometry { return this.geometry; }

  resize(patch: Partial<LipScalars> = {}): void {
    this.replace(Object.freeze({
      heightM: patch.heightM ?? this.scalars.heightM,
      spanM: patch.spanM ?? this.scalars.spanM,
      angleRad: patch.angleRad ?? this.scalars.angleRad,
      filletM: patch.filletM ?? this.scalars.filletM,
    }));
  }

  setVersion(version: number, scalars?: LipScalars): void {
    if (!Number.isSafeInteger(version) || version < 1) throw new LipRefusal('parameter', '版本必须是从 1 开始的整数');
    this.replace(scalars ?? this.scalars);
    this.version = version;
    this.syncUserData();
  }

  /** Highlight belongs to this part's material. Shared studio materials are not written. */
  setHighlight(specular: readonly [number, number, number], shininess: number): void {
    if (this.released) throw new LipRefusal('released', '部件已卸载');
    if (specular.length !== 3 || specular.some(value => typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > 1)) {
      throw new LipRefusal('parameter', '高光颜色需为 0 到 1 的有限值');
    }
    if (typeof shininess !== 'number' || !Number.isFinite(shininess) || shininess < 0 || shininess > 128) {
      throw new LipRefusal('parameter', '高光指数需为 0 到 128 的有限值');
    }
    this.material.specular.setRGB(specular[0], specular[1], specular[2]);
    this.material.shininess = shininess;
  }

  release(): void {
    if (this.released) return;
    this.released = true;
    this.mesh.removeFromParent();
    this.retire(this.geometry);
    this.material.dispose();
    this.syncUserData();
  }

  private replace(scalars: LipScalars): void {
    if (this.released) throw new LipRefusal('released', '部件已卸载');
    const built = buildLipMesh(this.curve, scalars);
    const next = upload(built, this.id);
    const previous = this.geometry;
    this.geometry = next;
    this.mesh.geometry = next;
    this.mesh.scale.set(1, 1, 1);
    this.data = built;
    this.scalars = Object.freeze({...scalars});
    this.retire(previous);
    this.syncUserData();
  }

  private retire(geometry: THREE.BufferGeometry): void {
    this.retired.push(geometry.uuid);
    geometry.dispose();
    geometry.deleteAttribute('position');
    geometry.deleteAttribute('normal');
    geometry.setIndex(null);
  }

  private syncUserData(): void {
    this.mesh.userData = {
      featureId: this.featureId,
      id: this.id,
      version: this.version,
      owner: 'aeroTrim',
      facing: this.facing,
      solverReady: false,
      mapEligible: false,
      scientificStatus: 'UNKNOWN',
      drag: 'not-inferred',
      mass: 'not-inferred',
      solidEligibility: 'not-inferred',
      boundToOriginalRear: this.boundToOriginalRear,
      released: this.released,
    };
  }
}

function upload(data: LipMeshData, id: string): THREE.BufferGeometry {
  const geometry = new THREE.BufferGeometry();
  geometry.name = id;
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(data.positions, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(data.normals, 3));
  geometry.setIndex(new THREE.Uint32BufferAttribute(data.indices, 1));
  geometry.computeBoundingSphere();
  return geometry;
}

export function buildLipDisplay(curve: LipInstallCurve, scalars: LipScalars, version = 1): LipDisplay {
  return new LipDisplay(curve, scalars, null, version);
}

export function bindOriginalRearLip(datum: unknown, scalars: LipScalars, version = 1): LipDisplay {
  const basis = assertTrustedRearDatum(datum);
  return new LipDisplay(basis.curve, scalars, basis, version);
}
