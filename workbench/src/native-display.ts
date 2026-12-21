import * as THREE from 'three';
import {DisplayError, loadNativeDisplay, readNativeDisplay} from './display-loader.ts';
import type {DisplayBatch, DisplayGroupId, DisplayReader, DisplayRequest, DisplayTrust, NativeDisplayPacket} from './display-loader.ts';
import {makeFaithfulMaterial} from './display-finish.ts';
import {displayBatchMergeKey} from './studio-assemble.ts';

type DisplayObject = THREE.Mesh | THREE.LineSegments | THREE.Points;
type BatchSlot = Readonly<{batchIndex: number; vertexStart: number; vertexCount: number; indexStart: number; indexCount: number}>;
type MergeGroup = {
  batch: DisplayBatch;
  visible: boolean;
  positions: Float32Array;
  normals: Float32Array;
  indices: number[];
  vertexCount: number;
  slots: {batchIndex: number; vertexStart: number; vertexCount: number; indexStart: number; indexCount: number}[];
};

function copyFloat32(target: Float32Array, offset: number, source: readonly number[]): void {
  for (let i = 0; i < source.length; i++) target[offset + i] = source[i] ?? 0;
}

function makeObject(batch: DisplayBatch, geometry: THREE.BufferGeometry, material: THREE.Material): DisplayObject {
  switch (batch.primitive) {
    case 'points': return new THREE.Points(geometry, material);
    case 'lines': case 'line-strip': return new THREE.LineSegments(geometry, material);
    case 'triangles': case 'triangle-fan': case 'quads': case 'quad-strip': return new THREE.Mesh(geometry, material);
    default: { const missing: never = batch.primitive; throw new DisplayError('Format', String(missing)); }
  }
}

/** GPU copies of an admitted native packet. Attach root below the existing body pose, never below a wheel offset. */
export class NativeDisplay {
  readonly packet: NativeDisplayPacket;
  readonly root = new THREE.Group();
  readonly objects: readonly DisplayObject[];
  readonly draws: readonly DisplayObject[];
  private readonly slots: readonly BatchSlot[];
  private readonly geometries: THREE.BufferGeometry[] = [];
  private readonly materials: THREE.Material[] = [];
  private readonly owners = new Map<string, THREE.Group>();
  private readonly painted: THREE.Color[] = [];
  private disposed = false;
  constructor(packet: NativeDisplayPacket) {
    this.packet = packet;
    this.root.name = 'native-qt-display';
    const objects: DisplayObject[] = [];
    const draws: DisplayObject[] = [];
    const slots: BatchSlot[] = new Array(packet.batches.length);
    const hiddenStructureOwners = new Set<DisplayGroupId>();
    // The sculpted producer masks entire structure owners when showStructure is false.
    if (packet.surface === 'sculpted-scene' && !packet.showStructure)
      for (const [owner, component] of [['engine', 'scene-engine'], ['drivetrain', 'scene-drivetrain'], ['suspension', 'scene-suspension']] as const) {
        const batches = packet.batches.filter(b => b.owner === owner);
        if (batches.length && batches.every(b => b.component === component && !b.visible)) hiddenStructureOwners.add(owner);
      }
    try {
      const grouped = new Map<string, {batch: DisplayBatch; visible: boolean; batches: {batch: DisplayBatch; batchIndex: number}[]}>();
      packet.batches.forEach((batch, batchIndex) => {
        const visible = batch.visible || hiddenStructureOwners.has(batch.owner);
        const key = displayBatchMergeKey(batch, batchIndex, false, visible);
        let group = grouped.get(key);
        if (!group) { group = {batch, visible, batches: []}; grouped.set(key, group); }
        group.batches.push({batch, batchIndex});
      });
      const groups: MergeGroup[] = [];
      const slotByBatch: ({group: MergeGroup; slot: BatchSlot} | undefined)[] = new Array(packet.batches.length);
      for (const entry of grouped.values()) {
        let vertexCount = 0, indexCount = 0;
        for (const item of entry.batches) { vertexCount += item.batch.vertexCount; indexCount += item.batch.indexCount; }
        const group: MergeGroup = {batch: entry.batch, visible: entry.visible, positions: new Float32Array(vertexCount * 3), normals: new Float32Array(vertexCount * 3), indices: [], vertexCount, slots: []};
        let vertexStart = 0, indexStart = 0;
        for (const item of entry.batches) {
          copyFloat32(group.positions, vertexStart * 3, item.batch.positions);
          copyFloat32(group.normals, vertexStart * 3, item.batch.normals);
          for (const index of item.batch.indices) group.indices.push(index + vertexStart);
          const slot = {batchIndex: item.batchIndex, vertexStart, vertexCount: item.batch.vertexCount, indexStart, indexCount: item.batch.indexCount};
          group.slots.push(slot);
          slotByBatch[item.batchIndex] = {group, slot};
          vertexStart += item.batch.vertexCount;
          indexStart += item.batch.indexCount;
        }
        groups.push(group);
      }
      packet.batches.forEach((batch, batchIndex) => {
        const located = slotByBatch[batchIndex];
        if (!located) throw new DisplayError('Component', 'native batch slot');
        const parent = this.parentFor(batch, hiddenStructureOwners);
        const geometry = new THREE.BufferGeometry();
        this.geometries.push(geometry);
        const start = located.slot.vertexStart * 3, end = start + batch.vertexCount * 3;
        geometry.setAttribute('position', new THREE.BufferAttribute(located.group.positions.subarray(start, end), 3));
        geometry.setAttribute('normal', new THREE.BufferAttribute(located.group.normals.subarray(start, end), 3));
        geometry.setIndex(new THREE.Uint32BufferAttribute(batch.indices, 1));
        const material = this.material(batch);
        material.visible = false;
        this.materials.push(material);
        const object = makeObject(batch, geometry, material);
        object.name = batch.component + ':' + batchIndex;
        object.visible = batch.visible || hiddenStructureOwners.has(batch.owner);
        object.matrix.fromArray(batch.matrix);
        object.matrixAutoUpdate = false;
        const assemblyRole = batch.nativeMaterial?.assemblyRole ?? '';
        object.userData = {component: batch.component, canonicalPart: batch.canonicalPart, owner: batch.owner, instance: batch.instance, source: batch.source, primitive: batch.primitive, glPrimitive: batch.glPrimitive, materialClass: batch.materialClass, assemblyRole, motion: assemblyRole === 'wheel-caliper' ? 'knuckle' : ''};
        parent.add(object);
        objects.push(object);
        slots[batchIndex] = located.slot;
      });
      for (const group of groups) {
        const batch = group.batch;
        const parent = this.parentFor(batch, hiddenStructureOwners);
        const geometry = new THREE.BufferGeometry();
        this.geometries.push(geometry);
        geometry.setAttribute('position', new THREE.BufferAttribute(group.positions, 3));
        geometry.setAttribute('normal', new THREE.BufferAttribute(group.normals, 3));
        geometry.setIndex(group.indices);
        const material = this.material(batch);
        this.materials.push(material);
        const object = makeObject(batch, geometry, material);
        object.name = 'draw:' + batch.component + ':' + group.slots[0]?.batchIndex;
        object.visible = group.visible;
        object.matrix.fromArray(batch.matrix);
        object.matrixAutoUpdate = false;
        const assemblyRole = batch.nativeMaterial?.assemblyRole ?? '';
        object.userData = {component: batch.component, canonicalPart: batch.canonicalPart, owner: batch.owner, instance: batch.instance, source: batch.source, primitive: batch.primitive, glPrimitive: batch.glPrimitive, materialClass: batch.materialClass, assemblyRole, motion: assemblyRole === 'wheel-caliper' ? 'knuckle' : '', detail: assemblyRole === 'wheel-tread' ? 'near' : '', batchSlots: group.slots};
        parent.add(object);
        draws.push(object);
      }
      this.objects = Object.freeze(objects);
      this.draws = Object.freeze(draws);
      this.slots = Object.freeze(slots);
    } catch (error) { this.dispose(); throw error; }
  }

  /** Map a merged hit back to the producer batch. Part IDs stay the packet index. */
  batchIndexAt(object: THREE.Object3D, vertexIndex?: number, indexOffset?: number): number {
    const slots = (object.userData.batchSlots as BatchSlot[] | undefined) ?? [];
    if (typeof vertexIndex === 'number') {
      const found = slots.find(slot => vertexIndex >= slot.vertexStart && vertexIndex < slot.vertexStart + slot.vertexCount);
      if (found) return found.batchIndex;
    }
    if (typeof indexOffset === 'number') {
      const found = slots.find(slot => indexOffset >= slot.indexStart && indexOffset < slot.indexStart + slot.indexCount);
      if (found) return found.batchIndex;
    }
    const first = slots[0];
    if (!first) throw new DisplayError('Component', 'native pick');
    return first.batchIndex;
  }

  batchSlot(batchIndex: number): BatchSlot {
    const slot = this.slots[batchIndex];
    if (!slot) throw new DisplayError('Component', 'native batch slot');
    return slot;
  }

  private parentFor(batch: DisplayBatch, hiddenStructureOwners: Set<DisplayGroupId>): THREE.Group {
    let owner = this.owners.get(batch.owner);
    if (!owner) { owner = new THREE.Group(); owner.name = batch.owner; owner.visible = !hiddenStructureOwners.has(batch.owner); this.owners.set(batch.owner, owner); this.root.add(owner); }
    if (!batch.instance) return owner;
    const key = batch.owner + ':' + batch.instance;
    let instance = this.owners.get(key);
    if (!instance) { instance = new THREE.Group(); instance.name = batch.instance; this.owners.set(key, instance); owner.add(instance); }
    return instance;
  }

  private material(batch: DisplayBatch): THREE.Material {
    const material = makeFaithfulMaterial(batch);
    material.userData = {...material.userData, rgba: batch.rgba, specular: batch.specular, shininess: batch.shininess, lighting: batch.lighting, blend: batch.blend, lineWidth: batch.lineWidth, pointSize: batch.pointSize, materialClass: batch.materialClass};
    if (batch.materialClass === 'body-paint' && 'color' in material && material.color instanceof THREE.Color) this.painted.push(material.color);
    return material;
  }
  /** Changes only the producer's explicit paint classification. Native alpha/specular and fixed materials remain intact. */
  setPaint(srgb: number): void {
    if (this.disposed) throw new DisplayError('Asset', 'display disposed');
    if (!Number.isInteger(srgb) || srgb < 0 || srgb > 0xffffff) throw new DisplayError('Format', 'sRGB paint');
    for (const color of this.painted) color.setHex(srgb);
  }
  /** Merged groups resolve to their native owner; unavailable groups do not acquire invented geometry. */
  setVisibility(id: DisplayGroupId, visible: boolean): void {
    if (this.disposed) throw new DisplayError('Asset', 'display disposed');
    if (typeof visible !== 'boolean') throw new DisplayError('Format', 'visibility');
    const group = this.packet.groups.find(g => g.id === id), owner = group ? this.owners.get(group.owner) : undefined;
    if (!group || !owner || group.status === 'unavailable') throw new DisplayError('Component', 'unavailable group ' + id);
    owner.visible = visible;
  }
  /** CPU typed-array ownership. Identity views share merged position/normal buffers; producer indices stay per batch. */
  allocationReport(): Readonly<{identityGeometries: number; drawGeometries: number; uniquePositionNormalBuffers: number; typedArrayBytes: number; identityIndexBytes: number; drawIndexBytes: number}> {
    const buffers = new Set<ArrayBufferLike>();
    let typedArrayBytes = 0, identityIndexBytes = 0, drawIndexBytes = 0;
    for (const object of this.objects) {
      const position = object.geometry.getAttribute('position');
      const normal = object.geometry.getAttribute('normal');
      if (position && !buffers.has(position.array.buffer)) { buffers.add(position.array.buffer); typedArrayBytes += position.array.buffer.byteLength; }
      if (normal && !buffers.has(normal.array.buffer)) { buffers.add(normal.array.buffer); typedArrayBytes += normal.array.buffer.byteLength; }
      if (object.geometry.index) { identityIndexBytes += object.geometry.index.array.byteLength; typedArrayBytes += object.geometry.index.array.byteLength; }
    }
    for (const object of this.draws) {
      if (object.geometry.index) { drawIndexBytes += object.geometry.index.array.byteLength; typedArrayBytes += object.geometry.index.array.byteLength; }
    }
    return {identityGeometries: this.objects.length, drawGeometries: this.draws.length, uniquePositionNormalBuffers: buffers.size, typedArrayBytes, identityIndexBytes, drawIndexBytes};
  }
  state() {
    return {identity: this.packet.identity, surface: this.packet.surface, object: this.packet.object, mode: this.packet.mode,
      groups: this.packet.groups.map(g => ({...g, batchCount: this.packet.batches.filter(b => b.canonicalPart === g.id).length, ownerVisible: this.owners.get(g.owner)?.visible ?? false})),
      wheelInstances: [...new Set(this.packet.batches.filter(b => b.instance !== '').map(b => b.instance))],
      batchCount: this.objects.length, visibleBatchCount: this.objects.filter(o => { let p: THREE.Object3D | null = o; while (p) { if (!p.visible) return false; p = p.parent; } return true; }).length,
      boundsM: this.packet.boundsM, disposed: this.disposed, solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN'};
  }
  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.root.removeFromParent();
    this.root.clear();
    this.geometries.forEach(g => g.dispose());
    this.materials.forEach(m => m.dispose());
    this.owners.clear();
    this.painted.length = 0;
  }
}

/** Stable composition root. Validation and allocation finish before replacing or disposing the last valid objects. */
export class NativeDisplaySlot {
  readonly root = new THREE.Group();
  private current: NativeDisplay | null = null;
  private epoch = 0;
  private disposed = false;
  private loading: AbortController | null = null;
  get display(): NativeDisplay | null {return this.current;}
  async read(reader: DisplayReader, trust: DisplayTrust): Promise<NativeDisplayPacket['identity']> {return this.replace(() => readNativeDisplay(reader, trust));}
  async load(request: DisplayRequest): Promise<NativeDisplayPacket['identity']> {return this.replace(signal => loadNativeDisplay({...request, signal: AbortSignal.any([signal, ...(request.signal ? [request.signal] : [])])}));}
  private async replace(load: (signal: AbortSignal) => Promise<NativeDisplayPacket>): Promise<NativeDisplayPacket['identity']> {
    if (this.disposed) throw new DisplayError('Asset', 'slot disposed');
    const epoch = ++this.epoch; this.loading?.abort(); const controller = new AbortController(); this.loading = controller;
    try {
      const packet = await load(controller.signal);
      if (this.disposed || epoch !== this.epoch) throw new DisplayError('Superseded', 'display load');
      const candidate = new NativeDisplay(packet), previous = this.current;
      this.root.add(candidate.root); this.current = candidate; previous?.dispose(); return packet.identity;
    } finally { if (epoch === this.epoch) this.loading = null; }
  }
  dispose(): void { if (this.disposed) return; this.disposed = true; this.epoch++; this.loading?.abort(); this.loading = null; this.current?.dispose(); this.current = null; this.root.removeFromParent(); this.root.clear(); }
}
