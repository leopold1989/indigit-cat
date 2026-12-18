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
    };
    return material;
  }
  return batch.lighting
    ? new THREE.MeshPhongMaterial({...common, specular: new THREE.Color().setRGB(sr, sg, sb), shininess: batch.shininess})
    : new THREE.MeshBasicMaterial(common);
}

/** Clay review touches only body paint. Glass, lamps, rubber and metal stay put. */
export function applyReviewFinish(material: THREE.Material, mode: 'paint' | 'clay'): void {
  if (!(material instanceof THREE.MeshPhysicalMaterial) || material.userData.materialClass !== 'body-paint') return;
  const saved = material.userData.reviewPaint as {color: number; metalness: number; roughness: number; clearcoat: number; clearcoatRoughness: number} | undefined;
  if (!saved) return;
  if (mode === 'clay') {
    material.color.setHex(0xb7b8b4);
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
}

/** Merge admitted batches that share a component, instance, matrix and material. Vertices stay the producer values. */
export function assembleStudio(packet: NativeDisplayPacket): StudioAssembly {
  const groups = new Map<string, {batch: DisplayBatch; positions: number[]; normals: number[]; indices: number[]}>();
  for (const batch of packet.batches) {
    // Hidden batches stay in the scene so hood and phase changes can reveal them without a full export.
    const key = [batch.owner, batch.component, batch.instance, batch.visible, batch.primitive, matrixKey(batch.matrix), materialKey(batch)].join('\n');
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
