/**
 * Review scene for two proposals in one design frame.
 * G11 can construct this directly or take it from createCompareReview.
 * Side-by-side changes the viewport only. It does not translate the meshes.
 * The same camera, scale, orientation, section plane, and clip range are copied
 * onto both panes. No WebGL renderer is created here.
 */

import * as THREE from 'three';
import {navigationDamping} from './editor-contract.ts';
import {CompareRefusal} from './compare-diff.ts';
import type {CompareLayout, CompareSection, CompareSlot, CompareSlotId, CompareViewState} from './compare-diff.ts';

export type PaneViewport = {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
};

export type PaneCamera = {
  readonly x: number;
  readonly y: number;
  readonly z: number;
  readonly near: number;
  readonly far: number;
  readonly fov: number;
  readonly aspect: number;
  readonly viewport: PaneViewport;
};

export type PaneSnapshot = {
  readonly camerasMatch: boolean;
  readonly left: PaneCamera;
  readonly right: PaneCamera;
  readonly contentPosition: readonly [number, number, number];
  readonly contentScale: number;
  readonly contentQuaternion: readonly [number, number, number, number];
  readonly slotPositions: Readonly<Record<CompareSlotId, readonly [number, number, number] | null>>;
  readonly sharedClipPlane: boolean;
  readonly damping: boolean;
  readonly sectionConstant: number | null;
};

type LivePart = {
  readonly slotId: CompareSlotId;
  readonly featureId: string;
  readonly geometry: THREE.BufferGeometry;
  readonly material: THREE.MeshBasicMaterial;
  readonly mesh: THREE.Mesh;
  readonly group: THREE.Group;
  readonly listener: () => void;
};

const SLOT_COLOR: Readonly<Record<CompareSlotId, number>> = {
  original: 0x8aa0b4,
  A: 0x3dbebf,
  B: 0xd28a3a,
  C: 0x8d7de0,
};

export class CompareScene {
  readonly scene = new THREE.Scene();
  readonly content = new THREE.Group();
  readonly leftCamera: THREE.PerspectiveCamera;
  readonly rightCamera: THREE.PerspectiveCamera;
  private readonly parts = new Map<CompareSlotId, LivePart>();
  private readonly disposedIds: string[] = [];
  private readonly reducedMotion: boolean;
  private disposed = false;
  private sharedPlanes: THREE.Plane[] = [];
  private partListeners = 0;
  private layout: CompareLayout = 'single';
  private split = 0.5;
  private pair: {left: CompareSlotId; right: CompareSlotId} = {left: 'A', right: 'B'};
  private active: CompareSlotId = 'A';
  private width = 800;
  private height = 400;

  constructor(reducedMotion: boolean) {
    this.reducedMotion = reducedMotion;
    this.content.name = 'compare-content';
    this.content.position.set(0, 0, 0);
    this.scene.add(this.content);
    this.leftCamera = new THREE.PerspectiveCamera(40, 2, 0.05, 500);
    this.rightCamera = new THREE.PerspectiveCamera(40, 2, 0.05, 500);
    this.leftCamera.name = 'compare-camera-left';
    this.rightCamera.name = 'compare-camera-right';
    this.leftCamera.up.set(0, 0, 1);
    this.rightCamera.up.set(0, 0, 1);
  }

  get damping(): boolean {
    return navigationDamping(this.reducedMotion);
  }

  install(slot: CompareSlot): string {
    this.guard();
    this.destroySlot(slot.id);
    const positions = slot.positionsM ?? markerPositions(slot);
    const geometry = new THREE.BufferGeometry();
    geometry.name = `compare-geometry-${slot.id}`;
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
    geometry.computeBoundingSphere();
    const material = new THREE.MeshBasicMaterial({
      color: SLOT_COLOR[slot.id],
      transparent: true,
      opacity: 1,
      side: THREE.DoubleSide,
      clippingPlanes: this.sharedPlanes,
    });
    material.name = `compare-material-${slot.id}`;
    const mesh = new THREE.Mesh(geometry, material);
    mesh.name = `compare-${slot.id}`;
    mesh.position.set(0, 0, 0);
    mesh.quaternion.identity();
    mesh.scale.set(1, 1, 1);
    mesh.userData = {
      featureId: slot.binding.featureId,
      partId: slot.binding.partId,
      slotId: slot.id,
      selected: false,
      label: slot.label,
    };
    const group = new THREE.Group();
    group.name = `compare-slot-${slot.id}`;
    group.position.set(0, 0, 0);
    group.quaternion.identity();
    group.scale.set(1, 1, 1);
    group.add(mesh);
    const listener = (): void => undefined;
    geometry.addEventListener('dispose', listener);
    this.partListeners += 1;
    this.content.add(group);
    this.parts.set(slot.id, {slotId: slot.id, featureId: slot.binding.featureId, geometry, material, mesh, group, listener});
    this.applyVisibility();
    return geometry.uuid;
  }

  destroySlot(slotId: CompareSlotId): void {
    const part = this.parts.get(slotId);
    if (!part) return;
    part.geometry.removeEventListener('dispose', part.listener);
    this.partListeners = Math.max(0, this.partListeners - 1);
    part.mesh.removeFromParent();
    part.group.removeFromParent();
    part.geometry.dispose();
    part.material.dispose();
    part.geometry.deleteAttribute('position');
    this.disposedIds.push(part.geometry.uuid);
    this.parts.delete(slotId);
  }

  applyView(view: CompareViewState): void {
    this.guard();
    const camera = view.camera;
    for (const item of [this.leftCamera, this.rightCamera]) {
      item.up.set(camera.upX, camera.upY, camera.upZ);
      item.position.set(camera.x, camera.y, camera.z);
      item.fov = camera.fovDeg;
      item.near = view.clip.near;
      item.far = view.clip.far;
      item.aspect = this.width / Math.max(1, this.height);
      item.lookAt(camera.targetX, camera.targetY, camera.targetZ);
      item.updateProjectionMatrix();
    }
    this.content.position.set(0, 0, 0);
    this.content.scale.setScalar(view.scale);
    this.content.quaternion.set(view.orientation[0], view.orientation[1], view.orientation[2], view.orientation[3]);
    this.sharedPlanes = view.section ? [sectionPlane(view.section)] : [];
    for (const part of this.parts.values()) {
      part.material.clippingPlanes = this.sharedPlanes;
      part.material.needsUpdate = true;
      part.group.position.set(0, 0, 0);
      part.mesh.position.set(0, 0, 0);
    }
  }

  setFrame(
    layout: CompareLayout,
    split: number,
    pair: {readonly left: CompareSlotId; readonly right: CompareSlotId},
    active: CompareSlotId,
    width: number,
    height: number,
  ): void {
    this.guard();
    this.layout = layout;
    this.split = split;
    this.pair = {left: pair.left, right: pair.right};
    this.active = active;
    if (width > 0 && height > 0) {
      this.width = width;
      this.height = height;
    }
    this.applyVisibility();
  }

  select(featureId: string | null): void {
    for (const part of this.parts.values()) {
      part.mesh.userData.selected = featureId !== null && part.featureId === featureId;
    }
  }

  selected(slotId: CompareSlotId): boolean {
    return this.parts.get(slotId)?.mesh.userData.selected === true;
  }

  designPositions(slotId: CompareSlotId): Float64Array | null {
    const attribute = this.parts.get(slotId)?.geometry.getAttribute('position');
    if (!(attribute instanceof THREE.BufferAttribute)) return null;
    const out = new Float64Array(attribute.count * 3);
    for (let index = 0; index < attribute.count; index += 1) {
      out[index * 3] = attribute.getX(index);
      out[index * 3 + 1] = attribute.getY(index);
      out[index * 3 + 2] = attribute.getZ(index);
    }
    return out;
  }

  geometryId(slotId: CompareSlotId): string | null {
    return this.parts.get(slotId)?.geometry.uuid ?? null;
  }

  disposedGeometryIds(): readonly string[] {
    return [...this.disposedIds];
  }

  snapshot(): PaneSnapshot {
    const full = {x: 0, y: 0, width: this.width, height: this.height};
    const leftWidth = Math.round(this.width * this.split);
    const sideLeft = {x: 0, y: 0, width: leftWidth, height: this.height};
    const sideRight = {x: leftWidth, y: 0, width: Math.max(0, this.width - leftWidth), height: this.height};
    const splitView = this.layout === 'side-by-side';
    const left = cameraState(this.leftCamera, splitView ? sideLeft : full);
    const right = cameraState(this.rightCamera, splitView ? sideRight : full);
    const planes = [...this.parts.values()].map(part => part.material.clippingPlanes);
    const slotPositions = {
      original: localPosition(this.parts.get('original')?.group ?? null),
      A: localPosition(this.parts.get('A')?.group ?? null),
      B: localPosition(this.parts.get('B')?.group ?? null),
      C: localPosition(this.parts.get('C')?.group ?? null),
    };
    return {
      camerasMatch: sameCamera(this.leftCamera, this.rightCamera),
      left,
      right,
      contentPosition: [this.content.position.x, this.content.position.y, this.content.position.z],
      contentScale: this.content.scale.x,
      contentQuaternion: [this.content.quaternion.x, this.content.quaternion.y, this.content.quaternion.z, this.content.quaternion.w],
      slotPositions,
      sharedClipPlane: planes.length === 0 || planes.every(item => item === this.sharedPlanes),
      damping: this.damping,
      sectionConstant: this.sharedPlanes[0]?.constant ?? null,
    };
  }

  resources(): {readonly liveMeshes: number; readonly disposedGeometries: number; readonly partListeners: number; readonly renderer: 'none'} {
    return {
      liveMeshes: this.parts.size,
      disposedGeometries: this.disposedIds.length,
      partListeners: this.partListeners,
      renderer: 'none',
    };
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    for (const slotId of [...this.parts.keys()]) this.destroySlot(slotId);
    this.scene.clear();
    this.sharedPlanes = [];
  }

  private applyVisibility(): void {
    const visible = new Set<CompareSlotId>();
    if (this.layout === 'single') visible.add(this.active);
    else {
      visible.add(this.pair.left);
      visible.add(this.pair.right);
    }
    for (const part of this.parts.values()) {
      part.group.visible = visible.has(part.slotId);
      part.group.position.set(0, 0, 0);
      part.mesh.position.set(0, 0, 0);
      part.material.opacity = this.layout === 'overlay' && part.slotId === this.pair.right ? 0.45 : 1;
      part.material.clippingPlanes = this.sharedPlanes;
    }
    const aspect = this.width / Math.max(1, this.height);
    this.leftCamera.aspect = aspect;
    this.rightCamera.aspect = aspect;
    this.leftCamera.updateProjectionMatrix();
    this.rightCamera.updateProjectionMatrix();
  }

  private guard(): void {
    if (this.disposed) throw new CompareRefusal('released', '复核场景已关闭。');
  }
}

function markerPositions(slot: CompareSlot): Float32Array {
  const span = slot.spanM;
  const height = slot.heightM;
  return new Float32Array([
    0, -span / 2, 0,
    0, span / 2, 0,
    -0.01, 0, height,
  ]);
}

function sectionPlane(section: CompareSection): THREE.Plane {
  const normal = new THREE.Vector3();
  const signed = section.retainPositive ? 1 : -1;
  normal.setComponent(section.axis, signed);
  return new THREE.Plane(normal, -section.offsetM * signed);
}

function localPosition(group: THREE.Group | null): readonly [number, number, number] | null {
  if (!group) return null;
  return [group.position.x, group.position.y, group.position.z];
}

function cameraState(camera: THREE.PerspectiveCamera, viewport: PaneViewport): PaneCamera {
  return {
    x: camera.position.x,
    y: camera.position.y,
    z: camera.position.z,
    near: camera.near,
    far: camera.far,
    fov: camera.fov,
    aspect: camera.aspect,
    viewport,
  };
}

function sameRotation(a: THREE.Quaternion, b: THREE.Quaternion): boolean {
  // Both panes use the same lookAt inputs. Even q.dot(q) can be just below
  // one, so angleTo(q) need not be zero. Opposite signs also encode one pose.
  return a.equals(b) || (a.x === -b.x && a.y === -b.y && a.z === -b.z && a.w === -b.w);
}

function sameCamera(left: THREE.PerspectiveCamera, right: THREE.PerspectiveCamera): boolean {
  return left.position.distanceToSquared(right.position) === 0
    && left.up.distanceToSquared(right.up) === 0
    && left.near === right.near
    && left.far === right.far
    && left.fov === right.fov
    && left.aspect === right.aspect
    && sameRotation(left.quaternion, right.quaternion);
}
