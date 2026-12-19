import * as THREE from 'three';
import type {DisplayBatch, DisplayGroupId, NativeDisplayPacket} from './display-loader.ts';

export type StudioPart = Readonly<{
  owner: DisplayGroupId;
  component: string;
  instance: string;
  primitive: 'mesh' | 'lines' | 'points';
  vertexCount: number;
  visible: boolean;
  matrix: readonly number[];
}>;

export type StudioAssembly = Readonly<{
  parts: readonly StudioPart[];
  geometries: readonly THREE.BufferGeometry[];
  materials: readonly THREE.Material[];
  root: THREE.Group;
}>;

function append(target: number[], source: readonly number[]): void {
  const start = target.length;
  target.length = start + source.length;
  for (let i = 0; i < source.length; i++) target[start + i] = source[i] ?? 0;
}

function matrixKey(matrix: readonly number[]): string {
  return matrix.map(value => Object.is(value, -0) ? '0' : String(value)).join(',');
}

function materialKey(batch: DisplayBatch): string {
  return [batch.primitive, batch.rgba.join(','), batch.specular.join(','), batch.shininess, batch.lighting, batch.blend, batch.materialClass].join('|');
}

function makeMaterial(batch: DisplayBatch): THREE.Material {
  const [r, g, b, a] = batch.rgba;
  const [sr, sg, sb] = batch.specular;
  if (r === undefined || g === undefined || b === undefined || a === undefined || sr === undefined || sg === undefined || sb === undefined)
    throw new Error('显示材质不完整。');
  const color = new THREE.Color().setRGB(r, g, b);
  const transparent = batch.blend || a < 1;
  if (batch.primitive === 'points') return new THREE.PointsMaterial({color, opacity: a, transparent, size: batch.pointSize, sizeAttenuation: false});
  if (batch.primitive === 'lines' || batch.primitive === 'line-strip') return new THREE.LineBasicMaterial({color, opacity: a, transparent});
  const common = {color, opacity: a, transparent, side: THREE.DoubleSide, depthWrite: !transparent};
  if (batch.lighting && batch.materialClass === 'body-paint') {
    const material = new THREE.MeshPhysicalMaterial({
      ...common, metalness: 0.52, roughness: 0.34, clearcoat: 0.7, clearcoatRoughness: 0.16, envMapIntensity: 0.85,
    });
    material.userData.materialClass = 'body-paint';
    material.userData.reviewPaint = {
      color: material.color.getHex(), metalness: material.metalness, roughness: material.roughness,
      clearcoat: material.clearcoat, clearcoatRoughness: material.clearcoatRoughness,
      opacity: material.opacity, transparent: material.transparent, depthWrite: material.depthWrite,
    };
    return material;
  }
  return batch.lighting
    ? new THREE.MeshPhongMaterial({...common, specular: new THREE.Color().setRGB(sr, sg, sb), shininess: batch.shininess})
    : new THREE.MeshBasicMaterial(common);
}

/** Display-only lamp state. It does not change the exported pose or any powertrain quantity. */
export function lampDisplayPart(materialPart: string): 'head' | 'tail' | null {
  // Only the design lens and guide are lit. Legacy /head-lamp and /tail-lamp
  // batches share materials with the grille and stay on their authored colour.
  if (materialPart.endsWith('/head-lamp-lens') || materialPart.endsWith('/head-lamp-guide')) return 'head';
  if (materialPart.endsWith('/tail-lamp-lens') || materialPart.endsWith('/tail-lamp-guide')) return 'tail';
  return null;
}

type LampLook = {color: THREE.Color; emissive: THREE.Color | null; intensity: number};

function lampLookOf(material: THREE.Material): LampLook | null {
  if (!(material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial || material instanceof THREE.MeshBasicMaterial || material instanceof THREE.LineBasicMaterial || material instanceof THREE.PointsMaterial)) return null;
  const emissive = material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial ? material.emissive.clone() : null;
  const intensity = material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial ? material.emissiveIntensity : 1;
  return {color: material.color.clone(), emissive, intensity};
}

function writeLampLook(material: THREE.Material, look: LampLook): void {
  if (!(material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial || material instanceof THREE.MeshBasicMaterial || material instanceof THREE.LineBasicMaterial || material instanceof THREE.PointsMaterial)) return;
  material.color.copy(look.color);
  if ((material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial) && look.emissive) {
    material.emissive.copy(look.emissive);
    material.emissiveIntensity = look.intensity;
  }
}

export function rememberLampBase(material: THREE.Material): void {
  const look = lampLookOf(material);
  if (look) material.userData.lampBase = look;
}

export function applyLampDisplay(material: THREE.Material, materialPart: string, lit: boolean): void {
  const kind = lampDisplayPart(materialPart);
  if (!kind) return;
  if (!(material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial || material instanceof THREE.MeshBasicMaterial)) return;
  if (!material.userData.lampBase) rememberLampBase(material);
  const base = material.userData.lampBase as LampLook;
  if (!lit) {
    writeLampLook(material, base);
    return;
  }
  // Kept below a bloom threshold. The unlit silhouette stays in the mesh.
  if (kind === 'head') {
    material.color.setRGB(0.92, 0.94, 0.88);
    if (material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial) {
      material.emissive.setRGB(0.55, 0.58, 0.42);
      material.emissiveIntensity = 0.45;
    }
  } else {
    material.color.setRGB(0.72, 0.08, 0.06);
    if (material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial) {
      material.emissive.setRGB(0.42, 0.04, 0.03);
      material.emissiveIntensity = 0.40;
    }
  }
}

/** Selection highlight sits on top of the current lamp look and restores that look exactly. */
export function captureSelectionLook(material: THREE.Material): void {
  const look = lampLookOf(material);
  if (look) material.userData.selectionLook = look;
}

export function restoreSelectionLook(material: THREE.Material): void {
  const look = material.userData.selectionLook as LampLook | undefined;
  if (look) writeLampLook(material, look);
}

export function applySelectionHighlight(material: THREE.Material): void {
  if (material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial) {
    material.emissive.setHex(0x51d4d0);
    material.emissiveIntensity = 0.55;
  } else if (material instanceof THREE.MeshBasicMaterial || material instanceof THREE.LineBasicMaterial || material instanceof THREE.PointsMaterial) {
    material.color.setHex(0x9ff7f3);
  }
}

/** Neutral clay gray. It is a review of body paint, not a new payload color. */
export const CLAY_COLOR = 0xb7b8b4;

export type ReviewSurfaceMode = 'paint' | 'clay';

type SavedPaint = {
  color: number; metalness: number; roughness: number; clearcoat: number; clearcoatRoughness: number;
  opacity: number; transparent: boolean; depthWrite: boolean;
};

/** Clay review touches only body paint. Glass, lamps, rubber and metal stay put. */
export function applyReviewFinish(material: THREE.Material, mode: ReviewSurfaceMode): void {
  if (!(material instanceof THREE.MeshPhysicalMaterial) || material.userData.materialClass !== 'body-paint') return;
  const saved = material.userData.reviewPaint as SavedPaint | undefined;
  if (!saved) return;
  if (mode === 'clay') {
    material.color.setHex(CLAY_COLOR);
    material.metalness = 0;
    material.roughness = 0.86;
    material.clearcoat = 0;
    material.clearcoatRoughness = 1;
    return;
  }
  material.color.setHex(saved.color);
  material.metalness = saved.metalness;
  material.roughness = saved.roughness;
  material.clearcoat = saved.clearcoat;
  material.clearcoatRoughness = saved.clearcoatRoughness;
  material.opacity = saved.opacity;
  material.transparent = saved.transparent;
  material.depthWrite = saved.depthWrite;
}

/** The product surface survives reload, ICE/EV, hood, view and I4. Those events do not reset it. */
export class PaintReview {
  private mode: ReviewSurfaceMode = 'paint';

  surface(): ReviewSurfaceMode { return this.mode; }

  setSurface(mode: ReviewSurfaceMode): void {
    if (mode !== 'paint' && mode !== 'clay') throw new Error('未知表面评审。');
    this.mode = mode;
  }

  apply(materials: readonly THREE.Material[]): void {
    for (const material of materials) applyReviewFinish(material, this.mode);
  }
}

/** Three stripe indices. The shift is index/3 so each index lands on a different band. */
export const STRIPE_POSITIONS = [0, 1, 2] as const;
export const STRIPE_FREQUENCY = 6;

export type StripePosition = (typeof STRIPE_POSITIONS)[number];

export function reflectView(normal: readonly [number, number, number], viewDirection: readonly [number, number, number]): [number, number, number] {
  const n = unit3(normal);
  const v = unit3(viewDirection);
  const dot = n[0] * v[0] + n[1] * v[1] + n[2] * v[2];
  return [-v[0] + 2 * dot * n[0], -v[1] + 2 * dot * n[1], -v[2] + 2 * dot * n[2]];
}

/** Reflection X, shared by every face with the same normal. A normal break moves the band. */
export function reflectionStripeCoordinate(normal: readonly [number, number, number], viewDirection: readonly [number, number, number], position: number): number {
  if (!STRIPE_POSITIONS.includes(position as StripePosition)) throw new Error('条纹位置只接受 0、1、2。');
  const reflected = reflectView(normal, viewDirection);
  const coordinate = reflected[0] * STRIPE_FREQUENCY + position / STRIPE_POSITIONS.length;
  return coordinate - Math.floor(coordinate);
}

function unit3(value: readonly [number, number, number]): [number, number, number] {
  const length = Math.hypot(value[0], value[1], value[2]);
  if (!(length > 0)) throw new Error('方向必须是非零向量。');
  return [value[0] / length, value[1] / length, value[2] / length];
}

export const STRIPE_VERTEX = `
varying vec3 vReflect;
void main() {
  vec3 worldNormal = normalize(mat3(modelMatrix) * normal);
  vec3 worldPosition = (modelMatrix * vec4(position, 1.0)).xyz;
  vec3 viewDirection = normalize(cameraPosition - worldPosition);
  vReflect = reflect(-viewDirection, worldNormal);
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`;

export const STRIPE_FRAGMENT = `
uniform float stripePosition;
varying vec3 vReflect;
void main() {
  float coordinate = vReflect.x * ${STRIPE_FREQUENCY}.0 + stripePosition / ${STRIPE_POSITIONS.length}.0;
  float band = fract(coordinate);
  gl_FragColor = vec4(vec3(step(0.5, band)), 1.0);
}
`;

export type InspectionKind = 'silhouette' | 'matte-clay' | 'stripes';

export type InspectionHold = {
  readonly kind: InspectionKind;
  readonly materials: readonly THREE.Material[];
  materialFor(stripePosition: number): THREE.Material;
  release(): void;
};

/** Test-only materials. They are not the product paint, and release() drops the GPU program. */
export function createInspectionHold(kind: InspectionKind): InspectionHold {
  const materials: THREE.Material[] = [];
  if (kind === 'silhouette') {
    const material = new THREE.MeshBasicMaterial({color: 0x000000, side: THREE.DoubleSide});
    material.userData.inspection = 'silhouette';
    materials.push(material);
  } else if (kind === 'matte-clay') {
    const material = new THREE.MeshStandardMaterial({color: CLAY_COLOR, roughness: 1, metalness: 0, side: THREE.DoubleSide});
    material.userData.inspection = 'matte-clay';
    materials.push(material);
  } else if (kind === 'stripes') {
    for (const position of STRIPE_POSITIONS) {
      const material = new THREE.ShaderMaterial({
        uniforms: {stripePosition: {value: position}},
        vertexShader: STRIPE_VERTEX,
        fragmentShader: STRIPE_FRAGMENT,
        side: THREE.DoubleSide,
      });
      material.userData.inspection = 'stripes';
      material.userData.stripePosition = position;
      materials.push(material);
    }
  } else throw new Error('未知检查表面。');
  let released = false;
  return {
    kind,
    materials,
    materialFor(position: number) {
      if (released) throw new Error('检查材质已释放。');
      if (kind !== 'stripes') return materials[0] ?? failInspection();
      const found = materials.find(material => material.userData.stripePosition === position);
      if (!found) throw new Error('条纹位置只接受 0、1、2。');
      return found;
    },
    release() {
      if (released) return;
      released = true;
      for (const material of materials) material.dispose();
    },
  };
}

function failInspection(): never { throw new Error('检查材质缺失。'); }

/** Merge admitted batches that share a component, instance, matrix and material. Vertices stay the producer values. */
export function assembleStudio(packet: NativeDisplayPacket): StudioAssembly {
  const groups = new Map<string, {batch: DisplayBatch; positions: number[]; normals: number[]; indices: number[]}>();
  for (const batch of packet.batches) {
    // Hidden batches stay in the scene so hood and phase changes can reveal them without a full export.
    const role = batch.nativeMaterial?.assemblyRole ?? '';
    const wheelRole = role === 'wheel-tyre' || role === 'wheel-rotor' || role === 'wheel-caliper' || role === 'wheel-tread' ? role : '';
    const materialPart = batch.nativeMaterial?.materialPart ?? '';
    const lampGroup = /\/(head|tail)-lamp/.test(materialPart) ? materialPart : '';
    const key = [batch.owner, batch.component, batch.instance, batch.visible, batch.primitive, matrixKey(batch.matrix), materialKey(batch), wheelRole, lampGroup].join('\n');
    let group = groups.get(key);
    if (!group) { group = {batch, positions: [], normals: [], indices: []}; groups.set(key, group); }
    const offset = group.positions.length / 3;
    append(group.positions, batch.positions);
    append(group.normals, batch.normals);
    for (const index of batch.indices) group.indices.push(index + offset);
  }
  const owners = new Map<string, THREE.Group>();
  const root = new THREE.Group();
  root.name = 'model-studio';
  const geometries: THREE.BufferGeometry[] = [];
  const materials: THREE.Material[] = [];
  const parts: StudioPart[] = [];
  for (const group of groups.values()) {
    let owner = owners.get(group.batch.owner);
    if (!owner) { owner = new THREE.Group(); owner.name = group.batch.owner; owners.set(group.batch.owner, owner); root.add(owner); }
    const geometry = new THREE.BufferGeometry();
    geometries.push(geometry);
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(group.positions, 3));
    geometry.setAttribute('normal', new THREE.Float32BufferAttribute(group.normals, 3));
    geometry.setIndex(group.indices);
    geometry.computeBoundingSphere();
    const material = makeMaterial(group.batch);
    if (packet.appearance === 'A' || packet.appearance === 'B') material.userData.appearance = packet.appearance;
    materials.push(material);
    let object: THREE.Object3D;
    if (group.batch.primitive === 'points') object = new THREE.Points(geometry, material);
    else if (group.batch.primitive === 'lines' || group.batch.primitive === 'line-strip') object = new THREE.LineSegments(geometry, material);
    else object = new THREE.Mesh(geometry, material);
    object.matrix.fromArray(group.batch.matrix.slice());
    object.matrixAutoUpdate = false;
    object.visible = group.batch.visible;
    object.name = group.batch.component + (group.batch.instance ? ':' + group.batch.instance : '');
    const assemblyRole = group.batch.nativeMaterial?.assemblyRole ?? '';
    object.userData = {
      owner: group.batch.owner, component: group.batch.component, instance: group.batch.instance,
      canonicalPart: group.batch.canonicalPart, supportDeg: null, assemblyRole,
      materialClass: group.batch.materialClass,
      materialPart: group.batch.nativeMaterial?.materialPart ?? '',
      motion: assemblyRole === 'wheel-caliper' ? 'knuckle' : '',
      detail: assemblyRole === 'wheel-tread' ? 'near' : '',
    };
    owner.add(object);
    parts.push(Object.freeze({
      owner: group.batch.owner, component: group.batch.component, instance: group.batch.instance,
      primitive: group.batch.primitive === 'points' ? 'points' : group.batch.primitive === 'lines' || group.batch.primitive === 'line-strip' ? 'lines' : 'mesh',
      vertexCount: group.positions.length / 3, visible: group.batch.visible, matrix: Object.freeze(group.batch.matrix.slice()),
    }));
  }
  return {parts: Object.freeze(parts), geometries, materials, root};
}

export function disposeAssembly(assembly: StudioAssembly | null): void {
  if (!assembly) return;
  assembly.root.removeFromParent();
  assembly.root.clear();
  for (const geometry of assembly.geometries) geometry.dispose();
  for (const material of assembly.materials) material.dispose();
}

export function packetInventory(packet: NativeDisplayPacket): Readonly<{
  components: Readonly<Record<string, {batches: number; visibleBatches: number}>>;
  groups: readonly {id: string; status: string; owner: string; reason: string}[];
  solverReady: false; mapEligible: false; scientificStatus: 'UNKNOWN';
}> {
  const components: Record<string, {batches: number; visibleBatches: number}> = {};
  for (const batch of packet.batches) {
    const row = components[batch.component] ?? {batches: 0, visibleBatches: 0};
    row.batches += 1;
    if (batch.visible) row.visibleBatches += 1;
    components[batch.component] = row;
  }
  return {
    components,
    groups: packet.groups.map(group => ({id: group.id, status: group.status, owner: group.owner, reason: group.reason})),
    solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN',
  };
}
