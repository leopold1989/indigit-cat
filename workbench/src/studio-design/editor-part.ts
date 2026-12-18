import * as THREE from 'three';
import {LipRefusal} from './lip-basis.ts';
import {bindOriginalRearLip, buildLipDisplay, originalRearLocatingBasis, syntheticInstallCurve} from './lip.ts';
import type {LipDisplay, LipScalars} from './lip.ts';
import type {DesignViewport} from './editor-contract.ts';
import {dimensionLeaders} from './editor-leaders.ts';
import type {DimensionLeader} from './editor-leaders.ts';

const REST_SPECULAR: readonly [number, number, number] = [0.52, 0.54, 0.58];
const REST_SHININESS = 56;
const HOT_SPECULAR: readonly [number, number, number] = [0.62, 0.98, 0.96];
const HOT_SHININESS = 90;

export type PartKind = 'original' | 'synthetic';

type PointerLike = Event & {
  clientX?: number;
  clientY?: number;
  altKey?: boolean;
  shiftKey?: boolean;
  pointerId?: number;
};

export type PartPointer = {
  down(event: PointerLike): void;
  move(event: PointerLike): void;
  up(event: PointerLike): void;
};

type BoundListener = {target: EventTarget; type: string; fn: EventListener};

/** Temporary lip, outline, leaders, and pointer listeners. Release drops all of them. */
export class EditorPart {
  private lip: LipDisplay | null = null;
  private readonly root = new THREE.Group();
  private outline: THREE.LineSegments | null = null;
  private leaderLines: THREE.Line[] = [];
  private listeners: BoundListener[] = [];
  private highlighted = false;
  private kind: PartKind | null = null;
  private readonly viewport: DesignViewport | null;
  private readonly pointer: EventTarget | null;
  private readonly pointerHandler: PartPointer;

  constructor(viewport: DesignViewport | null, pointer: EventTarget | null, pointerHandler: PartPointer) {
    this.viewport = viewport;
    this.pointer = pointer;
    this.pointerHandler = pointerHandler;
    this.root.name = 'rear-install-feature';
  }

  get isOpen(): boolean { return this.lip !== null && !this.lip.releasedPart; }
  get current(): LipDisplay | null { return this.lip; }
  get installedKind(): PartKind | null { return this.kind; }
  get object(): THREE.Object3D { return this.root; }

  open(kind: PartKind, scalars: LipScalars): LipDisplay {
    this.close();
    const lip = kind === 'original'
      ? bindOriginalRearLip(originalRearLocatingBasis(), scalars)
      : buildLipDisplay(syntheticInstallCurve(1.7, [-2.34, -0.85, 0.9]), scalars);
    this.lip = lip;
    this.kind = kind;
    this.root.userData = {featureId: lip.featureId, owner: 'aeroTrim', synthetic: kind === 'synthetic'};
    this.root.add(lip.mesh);
    this.rebuildDecorations();
    this.bindPointer();
    this.viewport?.addDesignObject(this.root);
    this.highlight(true);
    return lip;
  }

  resize(scalars: LipScalars): void {
    if (!this.lip || this.lip.releasedPart) throw new LipRefusal('released', '部件已卸载');
    this.lip.resize(scalars);
    this.rebuildDecorations();
    if (this.highlighted) this.lip.setHighlight(HOT_SPECULAR, HOT_SHININESS);
  }

  highlight(on: boolean): void {
    if (!this.lip || this.lip.releasedPart) return;
    this.highlighted = on;
    this.lip.setHighlight(on ? HOT_SPECULAR : REST_SPECULAR, on ? HOT_SHININESS : REST_SHININESS);
  }

  leaders(): readonly DimensionLeader[] {
    if (!this.lip || this.lip.releasedPart) return [];
    return dimensionLeaders(this.lip);
  }

  listenerCount(): number { return this.listeners.length; }

  close(): void {
    for (const item of this.listeners) item.target.removeEventListener(item.type, item.fn, true);
    this.listeners = [];
    this.disposeDecorations();
    if (this.lip && !this.lip.releasedPart) this.lip.release();
    this.viewport?.removeDesignObject(this.root);
    this.root.clear();
    this.lip = null;
    this.kind = null;
    this.highlighted = false;
  }

  private bindPointer(): void {
    if (!this.pointer) return;
    const listen = (type: string, fn: (event: PointerLike) => void) => {
      const wrapped: EventListener = event => fn(event as PointerLike);
      this.pointer?.addEventListener(type, wrapped, true);
      this.listeners.push({target: this.pointer as EventTarget, type, fn: wrapped});
    };
    listen('pointerdown', event => this.pointerHandler.down(event));
    listen('pointermove', event => this.pointerHandler.move(event));
    listen('pointerup', event => this.pointerHandler.up(event));
    listen('pointercancel', event => this.pointerHandler.up(event));
  }

  private rebuildDecorations(): void {
    if (!this.lip) return;
    this.disposeDecorations();
    const edges = new THREE.EdgesGeometry(this.lip.currentGeometry, 1);
    this.outline = new THREE.LineSegments(edges, new THREE.LineBasicMaterial({color: 0x51d4d0}));
    this.outline.name = 'rear-lip-outline';
    this.root.add(this.outline);
    for (const leader of dimensionLeaders(this.lip)) {
      const geometry = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(leader.from[0], leader.from[1], leader.from[2]),
        new THREE.Vector3(leader.to[0], leader.to[1], leader.to[2]),
      ]);
      const line = new THREE.Line(geometry, new THREE.LineBasicMaterial({color: 0x51d4d0}));
      line.name = `rear-lip-leader-${leader.id}`;
      line.userData.leaderId = leader.id;
      this.root.add(line);
      this.leaderLines.push(line);
    }
  }

  private disposeDecorations(): void {
    if (this.outline) {
      this.outline.geometry.dispose();
      disposeMaterial(this.outline.material);
      this.outline.removeFromParent();
      this.outline = null;
    }
    for (const line of this.leaderLines) {
      line.geometry.dispose();
      disposeMaterial(line.material);
      line.removeFromParent();
    }
    this.leaderLines = [];
  }
}

function disposeMaterial(material: THREE.Material | THREE.Material[]): void {
  if (Array.isArray(material)) for (const entry of material) entry.dispose();
  else material.dispose();
}
