import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {assembleStudio, createInspectionHold, disposeAssembly, PaintReview} from './studio-assemble.ts';
import type {InspectionHold, InspectionKind, ReviewSurfaceMode, StripePosition, StudioAssembly} from './studio-assemble.ts';
import {STRIPE_POSITIONS} from './studio-assemble.ts';
import type {DisplayGroupId, NativeDisplayPacket} from './display-loader.ts';
import {FASTBACK_STUDIO_ANCHORS, hoodMatrix, wheelAboutCenter, wheelCenterFor} from './studio-motion.ts';
import type {WheelPose} from './studio-motion.ts';
import {quantizeHood} from './studio-session.ts';
import {navigationDamping, pixelRatioFor} from './studio-design/editor-contract.ts';
import type {DesignViewport, StudioCameraSnapshot} from './studio-design/editor-contract.ts';

export type StudioSelection = Readonly<{owner: string; component: string; instance: string}>;

const wheelInstances = ['FL', 'FR', 'RL', 'RR'] as const;

/** Product camera. Review cameras never replace this default. */
export const PRODUCT_VIEW_DEFAULTS = Object.freeze({
  fovDeg: 40,
  position: Object.freeze([5.2, -3.4, 2.2] as const),
  target: Object.freeze([0.4, 0, 0.7] as const),
  up: Object.freeze([0, 0, 1] as const),
  near: 0.05,
  far: 500,
  review: 'paint' as const,
  inspection: 'off' as const,
  background: 0x0b1119,
});

/** Existing studio lights. This stage does not add a second light rig. */
export const PRODUCT_LIGHTS = Object.freeze({
  mode: 'studio-default' as const,
  hemisphere: Object.freeze({sky: 0xd7e7f6, ground: 0x1b242e, intensity: 0.72}),
  roof: Object.freeze({color: 0xf7f4ee, intensity: 1.15, position: Object.freeze([0.4, -0.2, 8] as const)}),
  side: Object.freeze({color: 0xd5e2f0, intensity: 0.72, position: Object.freeze([0.2, 7.5, 2.4] as const)}),
  rim: Object.freeze({color: 0x8eb7e8, intensity: 0.55, position: Object.freeze([-7.2, 1.2, 2.6] as const)}),
});

export const REVIEW_CANVAS = Object.freeze({width: 1280, height: 720, devicePixelRatio: 1, fovDeg: 28});
export const REVIEW_TARGET = Object.freeze([0, 0, 0.71] as const);
export const REVIEW_LIGHT_MODES = Object.freeze(['studio-default'] as const);
export const REVIEW_ORTHO_HALF_HEIGHT_M = 1.7;
export const REVIEW_BASELINE_COMMIT = '792af392595c990ed01a33997a928387ee027de6';
export const REVIEW_PACKAGE_NAMES = Object.freeze({nativeDisplay: 'native-display', baseBody: 'base-body'});
export const REVIEW_CAPTURE_REQUEST = Object.freeze({
  object: 'body' as const, mode: 0, phaseDeg: 0, hoodDeg: 0, electric: false, effects: false,
});
export const REVIEW_REPLAY_COMMANDS = Object.freeze([
  'cd workbench',
  'npm ci --ignore-scripts --no-audit --no-fund',
  'npm run build',
  'node --test tests/studio-review-entry.test.ts',
]);
export const SILHOUETTE_BACKGROUND = 0xd5dbe3;

export type ReviewProjection = 'perspective' | 'orthographic';
export type ReviewCamera = {
  readonly id: string;
  readonly group: ReviewProjection;
  readonly projection: ReviewProjection;
  readonly position: readonly [number, number, number];
  readonly target: readonly [number, number, number];
  readonly up: readonly [number, number, number];
  readonly fovDeg: number | null;
  readonly halfHeightM: number | null;
  readonly hideWheels: boolean;
  readonly hoodDeg: number;
  readonly lightMode: 'studio-default';
};
export type ReviewShotSurface = 'product-paint' | 'matte-clay' | 'silhouette' | 'stripes';
export type ReviewShotPlan = {
  readonly commit: string;
  readonly camera: string;
  readonly surface: ReviewShotSurface;
  readonly stripePosition: StripePosition | null;
  readonly lightMode: 'studio-default';
  readonly group: ReviewProjection;
};
export type ReviewCaptureRecord = {
  readonly status: 'captured';
  readonly kind: 'frame';
  readonly gitSha: string;
  readonly assetHash: string;
  readonly requestId: string;
  readonly camera: string;
  readonly lightMode: 'studio-default';
  readonly surface: ReviewShotSurface;
  readonly stripePosition: StripePosition | null;
  readonly gpu: string;
  readonly canvas: {readonly width: 1280; readonly height: 720; readonly devicePixelRatio: 1};
  readonly drawCalls: number;
  readonly triangles: number;
  readonly imageSha256: string;
  readonly imageEncoding: 'rgba8';
};
export type ReviewCaptureDiagnostic = {
  readonly status: 'NOT_RUN' | 'missing';
  readonly kind: 'diagnostic';
  readonly camera: string;
  readonly reason: string;
  readonly requestId: string | null;
  readonly assetHash: string | null;
  readonly imageSha256: null;
};
export type ReviewReadInput = {
  readonly webglAvailable: boolean;
  readonly packageLoaded: boolean;
  readonly carPresent: boolean;
  readonly rendered: boolean;
  readonly requestId: string | null;
  readonly expectedRequestId: string;
  readonly assetHash: string | null;
  readonly expectedAssetHash: string;
  readonly contextLost: boolean;
  readonly pixelBytes: number;
  readonly subjectPixels: number;
};

const NAMED_REVIEW_CAMERAS: readonly ReviewCamera[] = [
  perspectiveCamera('hero', [4.95, -4.85, 2.32]),
  perspectiveCamera('side', [0, -7.2, 0.86]),
  perspectiveCamera('rear', [-4.95, 4.85, 2.32]),
  perspectiveCamera('front', [6, 0, 1.1]),
  perspectiveCamera('wheel', [1.68, -2.18, 0.54], [1.4, -0.85, 0.4]),
  perspectiveCamera('lamp', [3.45, -1.52, 1.06], [2.32, -0.54, 0.73]),
  perspectiveCamera('roof', [-1.97, -3, 1.63], [-0.82, -0.6, 1.1]),
  perspectiveCamera('hidden', [3.2, -4.75, 1.95], REVIEW_TARGET, {hideWheels: true}),
];

function perspectiveCamera(
  id: string,
  position: readonly [number, number, number],
  target: readonly [number, number, number] = REVIEW_TARGET,
  extra: {hideWheels?: boolean; hoodDeg?: number} = {},
): ReviewCamera {
  return Object.freeze({
    id, group: 'perspective', projection: 'perspective', position: Object.freeze(position), target: Object.freeze(target),
    up: Object.freeze([0, 0, 1] as const), fovDeg: REVIEW_CANVAS.fovDeg, halfHeightM: null,
    hideWheels: extra.hideWheels ?? false, hoodDeg: extra.hoodDeg ?? 0, lightMode: 'studio-default',
  });
}

function orthographicCamera(
  id: string,
  position: readonly [number, number, number],
  up: readonly [number, number, number],
  hoodDeg = 0,
): ReviewCamera {
  return Object.freeze({
    id, group: 'orthographic', projection: 'orthographic', position: Object.freeze(position), target: REVIEW_TARGET,
    up: Object.freeze(up), fovDeg: null, halfHeightM: REVIEW_ORTHO_HALF_HEIGHT_M,
    hideWheels: false, hoodDeg, lightMode: 'studio-default' as const,
  });
}

function orbitCameras(): ReviewCamera[] {
  const shots: ReviewCamera[] = [];
  for (let theta = 0; theta <= 350; theta += 10) {
    const rad = theta * Math.PI / 180;
    shots.push(perspectiveCamera('orbit-' + String(theta).padStart(3, '0'), [7.2 * Math.cos(rad), 7.2 * Math.sin(rad), 1.52]));
  }
  return shots;
}

export const REVIEW_CAMERAS: readonly ReviewCamera[] = Object.freeze([
  ...NAMED_REVIEW_CAMERAS,
  ...orbitCameras(),
  orthographicCamera('ortho-front', [8, 0, 0.71], [0, 0, 1]),
  orthographicCamera('ortho-rear', [-8, 0, 0.71], [0, 0, 1]),
  orthographicCamera('ortho-side', [0, -8, 0.71], [0, 0, 1]),
  orthographicCamera('ortho-top', [0, 0, 8], [0, 1, 0]),
  orthographicCamera('ortho-hood-0', [0, -8, 1.15], [0, 0, 1], 0),
  orthographicCamera('ortho-hood-32', [0, -8, 1.15], [0, 0, 1], 32),
  orthographicCamera('ortho-hood-65', [0, -8, 1.15], [0, 0, 1], 65),
]);

export function reviewCameraById(id: string): ReviewCamera {
  const found = REVIEW_CAMERAS.find(camera => camera.id === id);
  if (!found) throw new Error('未知复核镜头。');
  return found;
}

export function requiredReviewShots(stageCommit: string): readonly ReviewShotPlan[] {
  const named = ['hero', 'wheel', 'roof', 'hidden'] as const;
  const paint = (commit: string): ReviewShotPlan[] => named.map(camera => ({
    commit, camera, surface: 'product-paint', stripePosition: null, lightMode: 'studio-default', group: 'perspective',
  }));
  const clay: ReviewShotPlan[] = named.map(camera => ({
    commit: stageCommit, camera, surface: 'matte-clay', stripePosition: null, lightMode: 'studio-default', group: 'perspective',
  }));
  const stripes: ReviewShotPlan[] = STRIPE_POSITIONS.map(position => ({
    commit: stageCommit, camera: 'hero', surface: 'stripes', stripePosition: position, lightMode: 'studio-default', group: 'perspective',
  }));
  return Object.freeze([...paint(REVIEW_BASELINE_COMMIT), ...paint(stageCommit), ...clay, ...stripes]);
}

/** Stop before readPixels unless this request has a car, a finished render and a live context. */
export function reviewReadDecision(input: ReviewReadInput): {read: true} | {read: false; status: 'NOT_RUN' | 'missing'; reason: string} {
  if (!input.webglAvailable) return {read: false, status: 'NOT_RUN', reason: '无 WebGL 显示，不能读取画布。'};
  if (!input.packageLoaded) return {read: false, status: 'missing', reason: '显示包尚未载入。'};
  if (!input.carPresent) return {read: false, status: 'missing', reason: '画面里没有车身。'};
  if (!input.requestId || input.requestId !== input.expectedRequestId || input.assetHash !== input.expectedAssetHash) return {read: false, status: 'missing', reason: '画布不属于这一次请求。'};
  if (input.contextLost) return {read: false, status: 'missing', reason: 'WebGL 上下文已丢失。'};
  if (!input.rendered) return {read: false, status: 'missing', reason: '显示包尚未完成渲染。'};
  if (input.pixelBytes <= 0 || input.subjectPixels <= 0) return {read: false, status: 'missing', reason: '画布为空。'};
  return {read: true};
}

export function subjectPixelCount(pixels: Uint8Array): number {
  if (pixels.length < 4) return 0;
  const r = pixels[0] ?? 0, g = pixels[1] ?? 0, b = pixels[2] ?? 0;
  let count = 0;
  for (let i = 0; i + 3 < pixels.length; i += 4) {
    if ((pixels[i] ?? 0) !== r || (pixels[i + 1] ?? 0) !== g || (pixels[i + 2] ?? 0) !== b) count += 1;
  }
  return count;
}

export type LivePerspective = {
  fov: number; aspect: number; near: number; far: number; zoom: number;
  position: [number, number, number]; target: [number, number, number];
};

export function readLivePerspective(camera: THREE.PerspectiveCamera, target: THREE.Vector3): LivePerspective {
  return {
    fov: camera.fov, aspect: camera.aspect, near: camera.near, far: camera.far, zoom: camera.zoom,
    position: [camera.position.x, camera.position.y, camera.position.z],
    target: [target.x, target.y, target.z],
  };
}

export function restoreLivePerspective(camera: THREE.PerspectiveCamera, target: THREE.Vector3, live: LivePerspective): void {
  camera.fov = live.fov;
  camera.aspect = live.aspect;
  camera.near = live.near;
  camera.far = live.far;
  camera.zoom = live.zoom;
  camera.up.set(PRODUCT_VIEW_DEFAULTS.up[0], PRODUCT_VIEW_DEFAULTS.up[1], PRODUCT_VIEW_DEFAULTS.up[2]);
  camera.position.set(live.position[0], live.position[1], live.position[2]);
  target.set(live.target[0], live.target[1], live.target[2]);
  camera.lookAt(target);
  camera.updateProjectionMatrix();
}

/** Perspective shots stay on a perspective camera. Orthographic shots stay on an orthographic camera. */
export function writeReviewCamera(camera: THREE.PerspectiveCamera | THREE.OrthographicCamera, target: THREE.Vector3, shot: ReviewCamera, aspect: number): void {
  if (shot.projection === 'perspective' && !(camera instanceof THREE.PerspectiveCamera)) throw new Error('透视镜头不能写进正交相机。');
  if (shot.projection === 'orthographic' && !(camera instanceof THREE.OrthographicCamera)) throw new Error('正交镜头不能写进透视相机。');
  camera.up.set(shot.up[0], shot.up[1], shot.up[2]);
  camera.position.set(shot.position[0], shot.position[1], shot.position[2]);
  target.set(shot.target[0], shot.target[1], shot.target[2]);
  camera.near = PRODUCT_VIEW_DEFAULTS.near;
  camera.far = PRODUCT_VIEW_DEFAULTS.far;
  camera.lookAt(target);
  if (camera instanceof THREE.PerspectiveCamera) {
    camera.fov = shot.fovDeg ?? REVIEW_CANVAS.fovDeg;
    camera.aspect = aspect;
  } else {
    const halfHeight = shot.halfHeightM ?? REVIEW_ORTHO_HALF_HEIGHT_M;
    const halfWidth = halfHeight * aspect;
    camera.left = -halfWidth;
    camera.right = halfWidth;
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
  }
  camera.updateProjectionMatrix();
}

export function surfaceFromKey(_current: ReviewSurfaceMode, key: string): ReviewSurfaceMode | null {
  if (key === 'ArrowRight' || key === 'ArrowDown') return 'clay';
  if (key === 'ArrowLeft' || key === 'ArrowUp') return 'paint';
  return null;
}

function gpuName(gl: WebGLRenderingContext | WebGL2RenderingContext): string {
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  const value = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  return typeof value === 'string' && value.trim() ? value : 'unavailable';
}

async function sha256Hex(bytes: Uint8Array): Promise<string> {
  const copy = new Uint8Array(bytes.byteLength);
  copy.set(bytes);
  const digest = await crypto.subtle.digest('SHA-256', copy);
  return [...new Uint8Array(digest)].map(byte => byte.toString(16).padStart(2, '0')).join('');
}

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
  private readonly camera = new THREE.PerspectiveCamera(PRODUCT_VIEW_DEFAULTS.fovDeg, 1, PRODUCT_VIEW_DEFAULTS.near, PRODUCT_VIEW_DEFAULTS.far);
  private readonly ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, PRODUCT_VIEW_DEFAULTS.near, PRODUCT_VIEW_DEFAULTS.far);
  private active: THREE.PerspectiveCamera | THREE.OrthographicCamera;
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
  private readonly paintReview = new PaintReview();
  private inspection: 'off' | InspectionKind = 'off';
  private stripePosition: StripePosition = 0;
  private inspectionHold: InspectionHold | null = null;
  private readonly inspectionSaved: {object: THREE.Mesh; material: THREE.Material | THREE.Material[]}[] = [];
  private savedBackground: THREE.Color | null = null;
  private shownRequest: {requestId: string; assetHash: string} | null = null;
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
    this.active = this.camera;
    this.camera.up.set(PRODUCT_VIEW_DEFAULTS.up[0], PRODUCT_VIEW_DEFAULTS.up[1], PRODUCT_VIEW_DEFAULTS.up[2]);
    this.ortho.up.set(PRODUCT_VIEW_DEFAULTS.up[0], PRODUCT_VIEW_DEFAULTS.up[1], PRODUCT_VIEW_DEFAULTS.up[2]);
    this.scene.background = new THREE.Color(PRODUCT_VIEW_DEFAULTS.background);
    this.scene.add(new THREE.HemisphereLight(PRODUCT_LIGHTS.hemisphere.sky, PRODUCT_LIGHTS.hemisphere.ground, PRODUCT_LIGHTS.hemisphere.intensity));
    const roof = new THREE.DirectionalLight(PRODUCT_LIGHTS.roof.color, PRODUCT_LIGHTS.roof.intensity);
    roof.position.set(PRODUCT_LIGHTS.roof.position[0], PRODUCT_LIGHTS.roof.position[1], PRODUCT_LIGHTS.roof.position[2]);
    const side = new THREE.DirectionalLight(PRODUCT_LIGHTS.side.color, PRODUCT_LIGHTS.side.intensity);
    side.position.set(PRODUCT_LIGHTS.side.position[0], PRODUCT_LIGHTS.side.position[1], PRODUCT_LIGHTS.side.position[2]);
    const rim = new THREE.DirectionalLight(PRODUCT_LIGHTS.rim.color, PRODUCT_LIGHTS.rim.intensity);
    rim.position.set(PRODUCT_LIGHTS.rim.position[0], PRODUCT_LIGHTS.rim.position[1], PRODUCT_LIGHTS.rim.position[2]);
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
    this.controls.target.set(PRODUCT_VIEW_DEFAULTS.target[0], PRODUCT_VIEW_DEFAULTS.target[1], PRODUCT_VIEW_DEFAULTS.target[2]);
    this.camera.position.set(PRODUCT_VIEW_DEFAULTS.position[0], PRODUCT_VIEW_DEFAULTS.position[1], PRODUCT_VIEW_DEFAULTS.position[2]);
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

  show(packet: NativeDisplayPacket, binding?: {requestId?: string}): void {
    if (this.disposed) return;
    this.releaseInspection();
    this.clearSelection();
    this.shownRequest = {
      requestId: binding?.requestId || packet.identity.displayAssetHash,
      assetHash: packet.identity.displayAssetHash,
    };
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
  setReviewSurface(mode: ReviewSurfaceMode): void {
    this.paintReview.setSurface(mode);
    this.applyReview();
  }

  /** Test-only silhouette, matte clay or reflection stripes. Product paint stays underneath. */
  setInspection(mode: 'off' | InspectionKind, stripePosition: StripePosition = 0): void {
    if (mode !== 'off' && mode !== 'silhouette' && mode !== 'matte-clay' && mode !== 'stripes') throw new Error('未知检查表面。');
    if (mode === 'stripes' && !STRIPE_POSITIONS.includes(stripePosition)) throw new Error('条纹位置只接受 0、1、2。');
    this.releaseInspection();
    if (mode === 'off' || !this.assembly) {
      this.inspection = 'off';
      return;
    }
    const hold = createInspectionHold(mode);
    this.inspectionHold = hold;
    this.inspection = mode;
    this.stripePosition = stripePosition;
    if (mode === 'silhouette' && this.scene.background instanceof THREE.Color) {
      this.savedBackground = this.scene.background.clone();
      this.scene.background.setHex(SILHOUETTE_BACKGROUND);
    }
    const replacement = hold.materialFor(stripePosition);
    for (const owner of this.assembly.root.children) for (const child of owner.children) {
      if (!(child instanceof THREE.Mesh) || Array.isArray(child.material)) continue;
      if (mode === 'matte-clay' && child.material.userData.materialClass !== 'body-paint') continue;
      this.inspectionSaved.push({object: child, material: child.material});
      child.material = replacement;
    }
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
    const inspection = this.inspection;
    const stripe = this.stripePosition;
    this.releaseInspection();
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
    if (inspection !== 'off') this.setInspection(inspection, stripe);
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

  snapshot(): {parts: number; owners: {name: string; visible: boolean}[]; selected: StudioSelection | null; wireframe: boolean; frameP50Ms: number | null; disposed: boolean; hoodDeg: number; revealBay: boolean; designAttached: number; review: ReviewSurfaceMode; inspection: 'off' | InspectionKind; requestId: string | null} {
    const owners = this.assembly ? this.assembly.root.children.map(child => ({name: child.name, visible: child.visible})) : [];
    const data = this.selected?.userData as {owner?: string; component?: string; instance?: string} | undefined;
    return {
      parts: this.assembly?.parts.length ?? 0, owners, wireframe: this.wireframe, frameP50Ms: this.frameP50(), disposed: this.disposed, hoodDeg: this.hoodDeg, revealBay: this.revealBay,
      selected: data?.component && data.owner ? {owner: data.owner, component: data.component, instance: data.instance ?? ''} : null,
      designAttached: this.designRoot.children.length, review: this.paintReview.surface(), inspection: this.inspection, requestId: this.shownRequest?.requestId ?? null,
    };
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.renderer.setAnimationLoop(null);
    this.releaseInspection();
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
    this.paintReview.apply(this.assembly?.materials ?? []);
  }

  private releaseInspection(): void {
    for (const saved of this.inspectionSaved) saved.object.material = saved.material;
    this.inspectionSaved.length = 0;
    this.inspectionHold?.release();
    this.inspectionHold = null;
    if (this.savedBackground && this.scene.background instanceof THREE.Color) this.scene.background.copy(this.savedBackground);
    this.savedBackground = null;
    this.inspection = 'off';
  }

  /**
   * Read the WebGL frame after the admitted package has rendered.
   * Restores the product camera, surface and lights. This is not a page screenshot.
   */
  async captureReviewFrame(options: {
    cameraId: string;
    expectedRequestId: string;
    expectedAssetHash: string;
    gitSha: string;
    surface?: ReviewShotSurface;
    stripePosition?: StripePosition;
  }): Promise<ReviewCaptureRecord | ReviewCaptureDiagnostic> {
    const shot = reviewCameraById(options.cameraId);
    const surface = options.surface ?? 'product-paint';
    const stripePosition = options.stripePosition ?? 0;
    const diagnostic = (status: 'NOT_RUN' | 'missing', reason: string): ReviewCaptureDiagnostic => ({
      status, kind: 'diagnostic', camera: shot.id, reason, requestId: this.shownRequest?.requestId ?? null,
      assetHash: this.shownRequest?.assetHash ?? null, imageSha256: null,
    });
    const carPresent = (this.assembly?.parts ?? []).some(part => part.primitive === 'mesh' && part.vertexCount > 0 && part.visible);
    const contextLost = () => this.dom.dataset.webgl === 'lost' || this.renderer.getContext().isContextLost();
    const before = reviewReadDecision({
      webglAvailable: true, packageLoaded: !!this.assembly && !!this.shownRequest, carPresent,
      rendered: true, requestId: this.shownRequest?.requestId ?? null, expectedRequestId: options.expectedRequestId,
      assetHash: this.shownRequest?.assetHash ?? null, expectedAssetHash: options.expectedAssetHash,
      contextLost: contextLost(), pixelBytes: 1, subjectPixels: 1,
    });
    if (!before.read) return diagnostic(before.status, before.reason);
    const live = readLivePerspective(this.camera, this.controls.target);
    const savedReview = this.paintReview.surface();
    const savedHiddenOwners = [...this.hiddenOwners];
    const savedHiddenWheels = [...this.hiddenWheels];
    const savedHood = this.hoodDeg;
    const savedReveal = this.revealBay;
    const controlsEnabled = this.controls.enabled;
    this.renderer.setAnimationLoop(null);
    try {
      this.releaseInspection();
      this.controls.enabled = false;
      this.renderer.setPixelRatio(REVIEW_CANVAS.devicePixelRatio);
      this.renderer.setSize(REVIEW_CANVAS.width, REVIEW_CANVAS.height, false);
      const aspect = REVIEW_CANVAS.width / REVIEW_CANVAS.height;
      if (shot.projection === 'orthographic') {
        writeReviewCamera(this.ortho, this.controls.target, shot, aspect);
        this.active = this.ortho;
      } else {
        writeReviewCamera(this.camera, this.controls.target, shot, aspect);
        this.active = this.camera;
      }
      if (shot.hideWheels) this.setHidden([...this.hiddenOwners, 'wheels'], [...this.hiddenWheels]);
      if (shot.hoodDeg !== this.hoodDeg) this.setHood(shot.hoodDeg, shot.hoodDeg > 0.1);
      if (surface === 'product-paint') this.setReviewSurface('paint');
      else if (surface === 'matte-clay') this.setInspection('matte-clay');
      else this.setInspection(surface, stripePosition);
      this.renderer.render(this.scene, this.active);
      if (contextLost()) return diagnostic('missing', 'WebGL 上下文已丢失。');
      const gl = this.renderer.getContext();
      const width = gl.drawingBufferWidth;
      const height = gl.drawingBufferHeight;
      if (width !== REVIEW_CANVAS.width || height !== REVIEW_CANVAS.height) return diagnostic('missing', '画布尺寸不是 1280×720。');
      const pixels = new Uint8Array(width * height * 4);
      gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
      const subject = subjectPixelCount(pixels);
      const after = reviewReadDecision({
        webglAvailable: true, packageLoaded: true, carPresent, rendered: true,
        requestId: this.shownRequest?.requestId ?? null, expectedRequestId: options.expectedRequestId,
        assetHash: this.shownRequest?.assetHash ?? null, expectedAssetHash: options.expectedAssetHash,
        contextLost: contextLost(), pixelBytes: pixels.byteLength, subjectPixels: subject,
      });
      if (!after.read) return diagnostic(after.status, after.reason);
      const info = this.renderer.info.render;
      return {
        status: 'captured', kind: 'frame', gitSha: options.gitSha, assetHash: options.expectedAssetHash,
        requestId: options.expectedRequestId, camera: shot.id, lightMode: shot.lightMode, surface,
        stripePosition: surface === 'stripes' ? stripePosition : null, gpu: gpuName(gl),
        canvas: {width: REVIEW_CANVAS.width, height: REVIEW_CANVAS.height, devicePixelRatio: REVIEW_CANVAS.devicePixelRatio},
        drawCalls: info.calls, triangles: info.triangles, imageSha256: await sha256Hex(pixels), imageEncoding: 'rgba8',
      };
    } finally {
      this.releaseInspection();
      this.setReviewSurface(savedReview);
      this.setHidden(savedHiddenOwners, savedHiddenWheels);
      this.setHood(savedHood, savedReveal);
      this.active = this.camera;
      restoreLivePerspective(this.camera, this.controls.target, live);
      this.controls.enabled = controlsEnabled;
      this.controls.update();
      this.resize();
      if (!this.disposed) this.renderer.setAnimationLoop(() => this.frameOnce());
    }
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
    this.renderer.render(this.scene, this.active);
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

export {STRIPE_POSITIONS};
export type {StripePosition, DisplayGroupId};
