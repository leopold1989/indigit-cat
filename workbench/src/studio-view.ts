import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {applyReviewFinish, assembleStudio, disposeAssembly} from './studio-assemble.ts';
import type {StudioAssembly} from './studio-assemble.ts';
import type {DisplayGroupId, NativeDisplayPacket} from './display-loader.ts';
import {FASTBACK_STUDIO_ANCHORS, hoodMatrix, wheelAboutCenter, wheelCenterFor} from './studio-motion.ts';
import type {WheelPose} from './studio-motion.ts';
import {quantizeHood} from './studio-session.ts';
import {navigationDamping, pixelRatioFor} from './studio-design/editor-contract.ts';
import type {DesignViewport, StudioCameraSnapshot} from './studio-design/editor-contract.ts';

export type StudioSelection = Readonly<{owner: string; component: string; instance: string}>;

const wheelInstances = ['FL', 'FR', 'RL', 'RR'] as const;

/** One shared disc, created once. Later visibility changes do not allocate geometry or materials. */
export function createWheelContacts(existing: readonly THREE.Mesh[]): THREE.Mesh[] {
  if (existing.length) return [...existing];
  const geometry = new THREE.CircleGeometry(FASTBACK_STUDIO_ANCHORS.wheelRadiusM * 0.72, 24);
  return wheelInstances.map(instance => {
    const material = new THREE.MeshBasicMaterial({color: 0x000000, transparent: true, opacity: 0.28, depthWrite: false});
    const mesh = new THREE.Mesh(geometry, material);
    const [x, y] = wheelCenterFor(instance);
    mesh.position.set(x, y, 0.004);
    mesh.name = 'contact-' + instance;
    mesh.userData.instance = instance;
    mesh.renderOrder = -1;
    mesh.visible = false;
    return mesh;
  });
}

/** Scene-root contact discs follow the live wheel instance. They do not inherit the wheels group's visibility. */
export function applyWheelContactVisibility(
  contacts: readonly THREE.Mesh[],
  scene: THREE.Object3D,
  wheels: THREE.Object3D | null,
  hiddenOwners: ReadonlySet<string>,
  hiddenWheels: ReadonlySet<string>,
  enabled: boolean,
): void {
  for (const shadow of contacts) {
    const instance = String(shadow.userData.instance ?? '');
    if (!enabled) {
      shadow.visible = false;
      shadow.removeFromParent();
      continue;
    }
    if (shadow.parent !== scene) scene.add(shadow);
    const mapped = !!wheels && wheels.children.some(child => String(child.userData.instance ?? '') === instance);
    shadow.visible = mapped && !!wheels?.visible && !hiddenOwners.has('wheels') && !hiddenWheels.has(instance);
  }
}

/** WebGL view of an admitted model-studio packet. Frame time here is software render latency, not vehicle validation. */
export class StudioView implements DesignViewport {
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera(40, 1, 0.05, 500);
  private readonly renderer: THREE.WebGLRenderer;
  private readonly controls: OrbitControls;
  private readonly clock = new THREE.Clock();
  private readonly samples: number[] = [];
  private assembly: StudioAssembly | null = null;
  private selected: THREE.Object3D | null = null;
  private hiddenOwners = new Set<string>();
  private hiddenWheels = new Set<string>();
  private wireframe = false;
  private hoodDeg = 0;
  private wheelPose: WheelPose = {kind: 'unavailable', reason: '尚无轮角样本'};
  private review: 'paint' | 'clay' = 'paint';
  private detailNear = true;
  private environment: THREE.Texture | null = null;
  private readonly pmrem: THREE.PMREMGenerator;
  private readonly contact: THREE.Mesh[] = [];
  private contactsEnabled = false;
  private revealBay = false;
  private manageBay = false;
  private disposed = false;
  private fittedFor = '';
  private frame = 0;
  private reducedMotion: MediaQueryList | null = null;
  private readonly designRoot = new THREE.Group();
  private readonly onReducedMotion = (): void => {
    if (this.disposed) return;
    this.controls.enableDamping = navigationDamping(this.reducedMotion?.matches ?? false);
  };
  readonly dom: HTMLCanvasElement;

  constructor(host: HTMLElement) {
    this.camera.up.set(0, 0, 1);
    this.scene.background = new THREE.Color(0x0b1119);
    this.scene.add(new THREE.HemisphereLight(0xd7e7f6, 0x1b242e, 0.72));
    const roof = new THREE.DirectionalLight(0xf7f4ee, 1.15);
    roof.position.set(0.4, -0.2, 8);
    const side = new THREE.DirectionalLight(0xd5e2f0, 0.72);
    side.position.set(0.2, 7.5, 2.4);
    const rim = new THREE.DirectionalLight(0x8eb7e8, 0.55);
    rim.position.set(-7.2, 1.2, 2.6);
    this.scene.add(roof, side, rim);
    const grid = new THREE.GridHelper(12, 24, 0x3d5366, 0x243240);
    grid.rotation.x = Math.PI / 2;
    grid.position.z = 0;
    this.scene.add(grid);
    const axes = new THREE.AxesHelper(1.2);
    this.scene.add(axes);
    try {
      this.renderer = new THREE.WebGLRenderer({antialias: true, alpha: false, powerPreference: 'high-performance'});
    } catch (error) {
      throw new Error('WebGL 不可用：' + (error instanceof Error ? error.message : String(error)));
    }
    this.renderer.setPixelRatio(pixelRatioFor(window.devicePixelRatio || 1));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.pmrem = new THREE.PMREMGenerator(this.renderer);
    this.environment = this.pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environment = this.environment;
    this.dom = this.renderer.domElement;
    this.dom.tabIndex = 0;
    this.dom.setAttribute('aria-label', '造型视图。拖动空白处旋转，滚轮缩放，点击尾唇或零件。版本条可用方向键。');
    host.append(this.dom);
    this.designRoot.name = 'studio-design';
    this.scene.add(this.designRoot);
    this.controls = new OrbitControls(this.camera, this.dom);
    this.reducedMotion = typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
    this.controls.enableDamping = navigationDamping(this.reducedMotion?.matches ?? false);
    this.reducedMotion?.addEventListener('change', this.onReducedMotion);
    this.controls.target.set(0.4, 0, 0.7);
    this.camera.position.set(5.2, -3.4, 2.2);
    this.controls.update();
    this.renderer.setAnimationLoop(() => this.frameOnce());
    this.renderer.domElement.addEventListener('webglcontextlost', event => { event.preventDefault(); this.dom.dataset.webgl = 'lost'; }, {passive: false});
    this.resize();
  }

  resize(): void {
    if (this.disposed) return;
    const width = Math.max(1, this.dom.parentElement?.clientWidth ?? 1);
    const height = Math.max(1, this.dom.parentElement?.clientHeight ?? 1);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setPixelRatio(pixelRatioFor(window.devicePixelRatio || 1));
    this.renderer.setSize(width, height, false);
  }

  addDesignObject(object: THREE.Object3D): void {
    if (this.disposed) return;
    this.designRoot.add(object);
    this.applyWireframe();
    this.applyVisibility();
  }

  removeDesignObject(object: THREE.Object3D): void {
    this.designRoot.remove(object);
  }

  cameraSnapshot(): StudioCameraSnapshot {
    return {
      x: this.camera.position.x,
      y: this.camera.position.y,
      z: this.camera.position.z,
      targetX: this.controls.target.x,
      targetY: this.controls.target.y,
      targetZ: this.controls.target.z,
    };
  }

  raycast(clientX: number, clientY: number, object: THREE.Object3D): boolean {
    if (this.disposed) return false;
    const rect = this.dom.getBoundingClientRect();
    if (!(rect.width > 0) || !(rect.height > 0)) return false;
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1), this.camera);
    return ray.intersectObject(object, true).some(hit => hit.object.visible && this.visibleChain(hit.object));
  }

  setNavigationEnabled(enabled: boolean): void {
    this.controls.enabled = enabled;
  }

  show(packet: NativeDisplayPacket): void {
    if (this.disposed) return;
    this.clearSelection();
    disposeAssembly(this.assembly);
    this.assembly = assembleStudio(packet);
    this.manageBay = packet.object === 'body';
    this.scene.add(this.assembly.root);
    this.contactsEnabled = packet.object === 'body';
    this.applyVisibility();
    this.applyWireframe();
    this.warmupHidden();
    this.applyHood();
    this.applyWheels();
    this.applyReview();
    this.placeContacts(packet.object === 'body');
    if (this.fittedFor !== packet.object) { this.fittedFor = packet.object; this.fit(packet); }
  }

  /** Explicit wheel sample. Unavailable leaves the static pose. This does not invent a spin from the render clock. */
  setWheelPose(pose: WheelPose): void {
    if (pose.kind === 'available') {
      if (![pose.frontAngleRad, pose.rearAngleRad, pose.steerAngleRad].every(Number.isFinite) || !pose.sourceIdentity.trim())
        throw new Error('轮角必须来自有限样本。');
    } else if (!pose.reason.trim()) throw new Error('缺少静止说明。');
    this.wheelPose = pose.kind === 'available' ? {...pose} : {kind: 'unavailable', reason: pose.reason};
    this.applyWheels();
  }

  /** Clay gray is a review of the same paint surfaces. It does not recolor glass, lamps or tyres. */
  setReviewSurface(mode: 'paint' | 'clay'): void {
    if (mode !== 'paint' && mode !== 'clay') throw new Error('未知表面评审。');
    this.review = mode;
    this.applyReview();
  }

  /** Rigid hood motion. The producer vertices stay put; only the hinge matrix and bay visibility change. */
  setHood(degrees: number, revealBay: boolean): void {
    this.hoodDeg = degrees;
    this.revealBay = revealBay;
    this.applyHood();
  }

  /** Swap one producer component. Used for hood struts and the teaching engine, not a full car rebuild. */
  replaceComponents(packet: NativeDisplayPacket, names: readonly string[], supportDeg: number | null = null): void {
    if (!this.assembly || this.disposed) { this.show(packet); return; }
    const drop = new Set(names);
    const removedGeom = new Set<THREE.BufferGeometry>();
    const removedMat = new Set<THREE.Material>();
    for (const owner of this.assembly.root.children) {
      for (const child of [...owner.children]) {
        if (!drop.has(String(child.userData.component))) continue;
        this.collectResources(child, removedGeom, removedMat);
        child.removeFromParent();
      }
    }
    for (const geometry of removedGeom) geometry.dispose();
    for (const material of removedMat) material.dispose();
    const incoming = assembleStudio(packet);
    for (const owner of [...incoming.root.children]) {
      let target = this.assembly.root.getObjectByName(owner.name);
      if (!target) { target = new THREE.Group(); target.name = owner.name; this.assembly.root.add(target); }
      for (const child of [...owner.children]) {
        if (supportDeg !== null) child.userData.supportDeg = supportDeg;
        target.add(child);
      }
    }
    incoming.root.clear();
    this.assembly = {
      root: this.assembly.root,
      parts: [...this.assembly.parts.filter(part => !drop.has(part.component)), ...incoming.parts],
      geometries: [...this.assembly.geometries.filter(geometry => !removedGeom.has(geometry)), ...incoming.geometries],
      materials: [...this.assembly.materials.filter(material => !removedMat.has(material)), ...incoming.materials],
    };
    this.applyVisibility();
    this.applyWireframe();
    this.applyHood();
    this.applyWheels();
    this.applyReview();
  }

  setHidden(owners: readonly string[], wheels: readonly string[]): void {
    this.hiddenOwners = new Set(owners);
    this.hiddenWheels = new Set(wheels);
    this.applyVisibility();
  }

  setWireframe(enabled: boolean): void {
    this.wireframe = enabled;
    this.applyWireframe();
  }

  pick(clientX: number, clientY: number): StudioSelection | null {
    if (!this.assembly) return null;
    const rect = this.dom.getBoundingClientRect();
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1), this.camera);
    const hits = ray.intersectObjects(this.assembly.root.children, true);
    const hit = hits.find(item => item.object.visible && this.visibleChain(item.object));
    if (!hit) return null;
    this.highlight(hit.object);
    const data = hit.object.userData as {owner?: string; component?: string; instance?: string};
    if (!data.component || !data.owner) return null;
    return {owner: data.owner, component: data.component, instance: data.instance ?? ''};
  }

  clearSelection(): void { this.highlight(null); }

  resetCamera(packet: NativeDisplayPacket | null): void {
    this.fittedFor = '';
    if (packet) { this.fittedFor = packet.object; this.fit(packet); }
  }

  frameP50(): number | null {
    if (!this.samples.length) return null;
    const sorted = [...this.samples].sort((a, b) => a - b);
    return sorted[Math.floor((sorted.length - 1) / 2)] ?? null;
  }

  snapshot(): {parts: number; owners: {name: string; visible: boolean}[]; selected: StudioSelection | null; wireframe: boolean; frameP50Ms: number | null; disposed: boolean; hoodDeg: number; revealBay: boolean; designAttached: number} {
    const owners = this.assembly ? this.assembly.root.children.map(child => ({name: child.name, visible: child.visible})) : [];
    const data = this.selected?.userData as {owner?: string; component?: string; instance?: string} | undefined;
    return {
      parts: this.assembly?.parts.length ?? 0, owners, wireframe: this.wireframe, frameP50Ms: this.frameP50(), disposed: this.disposed, hoodDeg: this.hoodDeg, revealBay: this.revealBay,
      selected: data?.component && data.owner ? {owner: data.owner, component: data.component, instance: data.instance ?? ''} : null,
      designAttached: this.designRoot.children.length,
    };
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.renderer.setAnimationLoop(null);
    this.clearSelection();
    this.reducedMotion?.removeEventListener('change', this.onReducedMotion);
    this.designRoot.clear();
    this.scene.remove(this.designRoot);
    disposeAssembly(this.assembly);
    this.assembly = null;
    this.contact[0]?.geometry.dispose();
    for (const shadow of this.contact) { (shadow.material as THREE.Material).dispose(); shadow.removeFromParent(); }
    this.contact.length = 0;
    this.scene.environment = null;
    this.environment?.dispose();
    this.environment = null;
    this.pmrem.dispose();
    this.controls.dispose();
    this.renderer.dispose();
    this.dom.remove();
  }

  private visibleChain(object: THREE.Object3D): boolean {
    let current: THREE.Object3D | null = object;
    while (current) { if (!current.visible) return false; current = current.parent; }
    return true;
  }

  private collectResources(object: THREE.Object3D, geometries: Set<THREE.BufferGeometry>, materials: Set<THREE.Material>): void {
    if (object instanceof THREE.Mesh || object instanceof THREE.LineSegments || object instanceof THREE.Points) {
      geometries.add(object.geometry);
      const material = object.material;
      if (Array.isArray(material)) for (const entry of material) materials.add(entry);
      else materials.add(material);
    }
  }

  /** Upload hidden bay buffers during the first load. Opacity stays 0 so the closed car does not flash the bay. */
  private warmupHidden(): void {
    if (!this.assembly) return;
    const hidden: {object: THREE.Object3D; material: THREE.Material; opacity: number; transparent: boolean; depthWrite: boolean}[] = [];
    for (const owner of this.assembly.root.children) for (const child of owner.children) {
      if (child.visible) continue;
      const material = child instanceof THREE.Mesh || child instanceof THREE.LineSegments || child instanceof THREE.Points ? child.material : null;
      if (!material || Array.isArray(material)) continue;
      hidden.push({object: child, material, opacity: material.opacity, transparent: material.transparent, depthWrite: material.depthWrite});
      child.visible = true;
      material.opacity = 0;
      material.transparent = true;
      material.depthWrite = false;
    }
    if (!hidden.length) return;
    this.renderer.render(this.scene, this.camera);
    for (const entry of hidden) {
      entry.object.visible = false;
      entry.material.opacity = entry.opacity;
      entry.material.transparent = entry.transparent;
      entry.material.depthWrite = entry.depthWrite;
    }
  }

  private applyHood(): void {
    if (!this.assembly) return;
    const matrix = hoodMatrix(Math.min(65, Math.max(0, this.hoodDeg)));
    const bay = new Set(['engine-bay', 'engine-moving', 'electric-bay', 'hood-inner']);
    for (const owner of this.assembly.root.children) for (const child of owner.children) {
      const component = String(child.userData.component ?? '');
      if (component === 'hood' || component === 'hood-inner') {
        child.matrix.fromArray(matrix);
        child.matrixWorldNeedsUpdate = true;
      }
      if (this.manageBay && bay.has(component)) child.visible = this.revealBay;
      if (component === 'hood-supports') child.visible = this.revealBay && child.userData.supportDeg === quantizeHood(Math.min(65, Math.max(0, this.hoodDeg)));
    }
  }

  private applyWheels(): void {
    if (!this.assembly) return;
    const pose = this.wheelPose;
    for (const owner of this.assembly.root.children) {
      if (owner.name !== 'wheels') continue;
      for (const child of owner.children) {
        const instance = String(child.userData.instance ?? '');
        if (!instance) continue;
        const data = child.userData as {baseMatrix?: number[]; motion?: string};
        if (!data.baseMatrix) data.baseMatrix = child.matrix.toArray();
        const front = instance.startsWith('F');
        const spin = pose.kind === 'available' ? (front ? pose.frontAngleRad : pose.rearAngleRad) : 0;
        const steer = pose.kind === 'available' && front ? pose.steerAngleRad : 0;
        const base = data.baseMatrix;
        child.matrix.fromArray(wheelAboutCenter(wheelCenterFor(instance), steer, data.motion === 'knuckle' ? 0 : spin, base));
        child.matrixWorldNeedsUpdate = true;
      }
    }
  }

  private applyReview(): void {
    for (const material of this.assembly?.materials ?? []) applyReviewFinish(material, this.review);
  }

  private placeContacts(enabled: boolean): void {
    this.contactsEnabled = enabled;
    this.syncContacts();
  }

  private syncContacts(): void {
    if (!this.contact.length) this.contact.push(...createWheelContacts([]));
    const wheels = this.assembly?.root.getObjectByName('wheels') ?? null;
    applyWheelContactVisibility(this.contact, this.scene, wheels, this.hiddenOwners, this.hiddenWheels, this.contactsEnabled);
  }

  private applyVisibility(): void {
    if (!this.assembly) return;
    for (const owner of this.assembly.root.children) {
      owner.visible = !this.hiddenOwners.has(owner.name);
      if (owner.name === 'wheels') for (const child of owner.children) child.visible = !this.hiddenWheels.has(child.userData.instance as string);
    }
    this.designRoot.visible = !this.hiddenOwners.has('body') && !this.hiddenOwners.has('aeroTrim');
    this.syncContacts();
  }

  private applyWireframe(): void {
    const paint = (material: THREE.Material) => {
      if (material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial || material instanceof THREE.MeshBasicMaterial) material.wireframe = this.wireframe;
    };
    for (const material of this.assembly?.materials ?? []) paint(material);
    this.designRoot.traverse(object => {
      if (!(object instanceof THREE.Mesh)) return;
      const material = object.material;
      if (Array.isArray(material)) for (const entry of material) paint(entry);
      else paint(material);
    });
  }

  private highlight(object: THREE.Object3D | null): void {
    this.restore(this.selected);
    this.selected = object;
    const material = object && 'material' in object ? object.material : null;
    if (material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial) {
      if (typeof material.userData.baseEmissive !== 'number') material.userData.baseEmissive = material.emissive.getHex();
      material.emissive.setHex(0x51d4d0);
      material.emissiveIntensity = 0.55;
    } else if (material instanceof THREE.MeshBasicMaterial || material instanceof THREE.LineBasicMaterial || material instanceof THREE.PointsMaterial) {
      if (typeof material.userData.baseColor !== 'number') material.userData.baseColor = material.color.getHex();
      material.color.setHex(0x9ff7f3);
    }
  }

  private restore(object: THREE.Object3D | null): void {
    const material = object && 'material' in object ? object.material : null;
    if ((material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshPhysicalMaterial) && typeof material.userData.baseEmissive === 'number') {
      material.emissive.setHex(material.userData.baseEmissive);
      material.emissiveIntensity = 1;
    } else if ((material instanceof THREE.MeshBasicMaterial || material instanceof THREE.LineBasicMaterial || material instanceof THREE.PointsMaterial) && typeof material.userData.baseColor === 'number') {
      material.color.setHex(material.userData.baseColor);
    }
  }

  private fit(packet: NativeDisplayPacket): void {
    const {min, max} = packet.boundsM;
    const center = new THREE.Vector3((min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2);
    const span = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2], 0.5);
    this.controls.target.copy(center);
    this.camera.position.set(center.x + span * 0.95, center.y - span * 0.72, center.z + span * 0.42);
    this.camera.near = Math.max(0.02, span / 200);
    this.camera.far = Math.max(200, span * 40);
    this.camera.updateProjectionMatrix();
    this.controls.update();
  }

  private frameOnce(): void {
    if (this.disposed) return;
    const dt = this.clock.getDelta() * 1000;
    if (this.frame++ > 1 && Number.isFinite(dt)) {
      this.samples.push(dt);
      if (this.samples.length > 120) this.samples.shift();
    }
    this.controls.update();
    this.updateDetail();
    this.renderer.render(this.scene, this.camera);
  }

  /** Near tread hides past 8.5 m and returns inside 6.5 m. The switch is camera distance, not a clock. */
  private updateDetail(): void {
    if (!this.assembly) return;
    const distance = this.camera.position.distanceTo(this.controls.target);
    if (this.detailNear && distance > 8.5) this.detailNear = false;
    else if (!this.detailNear && distance < 6.5) this.detailNear = true;
    for (const owner of this.assembly.root.children) for (const child of owner.children) {
      if (child.userData.detail !== 'near') continue;
      const instance = String(child.userData.instance ?? '');
      const hiddenWheel = owner.name === 'wheels' && this.hiddenWheels.has(instance);
      child.visible = this.detailNear && !hiddenWheel && !this.hiddenOwners.has(owner.name);
    }
  }
}

export type {DisplayGroupId};
