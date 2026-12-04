import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {assembleStudio, disposeAssembly} from './studio-assemble.ts';
import type {StudioAssembly} from './studio-assemble.ts';
import type {DisplayGroupId, NativeDisplayPacket} from './display-loader.ts';

export type StudioSelection = Readonly<{owner: string; component: string; instance: string}>;

/** WebGL view of an admitted model-studio packet. Frame time here is software render latency, not vehicle validation. */
export class StudioView {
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
  private disposed = false;
  private fittedFor = '';
  private frame = 0;
  readonly dom: HTMLCanvasElement;

  constructor(host: HTMLElement) {
    this.camera.up.set(0, 0, 1);
    this.scene.background = new THREE.Color(0x0b1119);
    this.scene.add(new THREE.HemisphereLight(0xd7e7f6, 0x1b242e, 0.85));
    const key = new THREE.DirectionalLight(0xfff1dd, 2.1);
    key.position.set(6, -8, 10);
    const rim = new THREE.DirectionalLight(0x8eb7e8, 1.2);
    rim.position.set(-7, 6, 4);
    this.scene.add(key, rim);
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
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.dom = this.renderer.domElement;
    this.dom.tabIndex = 0;
    this.dom.setAttribute('aria-label', '造型视图。拖动旋转，滚轮缩放，点击零件。');
    host.append(this.dom);
    this.controls = new OrbitControls(this.camera, this.dom);
    this.controls.enableDamping = true;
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
    this.renderer.setSize(width, height, false);
  }

  show(packet: NativeDisplayPacket): void {
    if (this.disposed) return;
    this.clearSelection();
    disposeAssembly(this.assembly);
    this.assembly = assembleStudio(packet);
    this.scene.add(this.assembly.root);
    this.applyVisibility();
    this.applyWireframe();
    if (this.fittedFor !== packet.object) { this.fittedFor = packet.object; this.fit(packet); }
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

  snapshot(): {parts: number; owners: {name: string; visible: boolean}[]; selected: StudioSelection | null; wireframe: boolean; frameP50Ms: number | null; disposed: boolean} {
    const owners = this.assembly ? this.assembly.root.children.map(child => ({name: child.name, visible: child.visible})) : [];
    const data = this.selected?.userData as {owner?: string; component?: string; instance?: string} | undefined;
    return {
      parts: this.assembly?.parts.length ?? 0, owners, wireframe: this.wireframe, frameP50Ms: this.frameP50(), disposed: this.disposed,
      selected: data?.component && data.owner ? {owner: data.owner, component: data.component, instance: data.instance ?? ''} : null,
    };
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.renderer.setAnimationLoop(null);
    this.clearSelection();
    disposeAssembly(this.assembly);
    this.assembly = null;
    this.controls.dispose();
    this.renderer.dispose();
    this.dom.remove();
  }

  private visibleChain(object: THREE.Object3D): boolean {
    let current: THREE.Object3D | null = object;
    while (current) { if (!current.visible) return false; current = current.parent; }
    return true;
  }

  private applyVisibility(): void {
    if (!this.assembly) return;
    for (const owner of this.assembly.root.children) {
      owner.visible = !this.hiddenOwners.has(owner.name);
      if (owner.name === 'wheels') for (const child of owner.children) child.visible = !this.hiddenWheels.has(child.userData.instance as string);
    }
  }

  private applyWireframe(): void {
    for (const material of this.assembly?.materials ?? []) if (material instanceof THREE.MeshPhongMaterial || material instanceof THREE.MeshBasicMaterial) material.wireframe = this.wireframe;
  }

  private highlight(object: THREE.Object3D | null): void {
    this.restore(this.selected);
    this.selected = object;
    const material = object && 'material' in object ? object.material : null;
    if (material instanceof THREE.MeshPhongMaterial) {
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
    if (material instanceof THREE.MeshPhongMaterial && typeof material.userData.baseEmissive === 'number') {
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
    this.renderer.render(this.scene, this.camera);
  }
}

export type {DisplayGroupId};
