import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {applyLampDisplay, applySelectionHighlight, assembleStudio, captureSelectionLook, createInspectionHold, disposeAssembly, lampDisplayPart, PaintReview, restoreSelectionLook} from './studio-assemble.ts';
import type {InspectionHold, InspectionKind, ReviewSurfaceMode, StripePosition, StudioAssembly} from './studio-assemble.ts';
import {STRIPE_POSITIONS} from './studio-assemble.ts';
import {releaseSceneBindings} from './scene-tools.ts';
import type {DisplayGroupId, NativeDisplayPacket} from './display-loader.ts';
import {FASTBACK_STUDIO_ANCHORS, hoodMatrix, hoodSupportAnchor, hoodSupportLiveTop, retargetHoodStrutPoint, wheelAboutCenter, wheelCenterFor} from './studio-motion.ts';
import type {WheelPose} from './studio-motion.ts';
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

/** Previous studio lights. Kept for the old-light / new-light comparison. */
export const PRODUCT_LIGHTS = Object.freeze({
  mode: 'studio-default' as const,
  hemisphere: Object.freeze({sky: 0xd7e7f6, ground: 0x1b242e, intensity: 0.72}),
  roof: Object.freeze({color: 0xf7f4ee, intensity: 1.15, position: Object.freeze([0.4, -0.2, 8] as const)}),
  side: Object.freeze({color: 0xd5e2f0, intensity: 0.72, position: Object.freeze([0.2, 7.5, 2.4] as const)}),
  rim: Object.freeze({color: 0x8eb7e8, intensity: 0.55, position: Object.freeze([-7.2, 1.2, 2.6] as const)}),
});

/** Calibrated studio lights. Roof reads the crown, side reads the fender and rear shoulder, rim separates the tail. */
export const CALIBRATED_LIGHTS = Object.freeze({
  mode: 'studio-calibrated' as const,
  hemisphere: Object.freeze({sky: 0xd5e4f2, ground: 0x1a222b, intensity: 0.46}),
  roof: Object.freeze({color: 0xf4f1ea, intensity: 0.78, position: Object.freeze([3.6, -0.4, 6.4] as const)}),
  side: Object.freeze({color: 0xd7e3f0, intensity: 0.58, position: Object.freeze([0.6, -6.8, 1.7] as const)}),
  rim: Object.freeze({color: 0x8eb7e8, intensity: 0.26, position: Object.freeze([-6.4, 1.6, 2.2] as const)}),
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
/** Reads the canvas when Chrome and DISPLAY exist. The node test above does not. */
export const REVIEW_CAPTURE_COMMAND = 'node tests/studio-review-capture.mjs';
/** Roles the capture entry may store. Filenames come from the verified shot, not from the browser. */
export const REVIEW_CAPTURE_ROLES = Object.freeze(['shot', 'lod-far', 'lod-near'] as const);
/**
 * imageSha256 hashes the raw readPixels buffer. pngSha256 hashes the PNG file.
 * They are not interchangeable: the PNG is top-down, filtered, and zlib-wrapped.
 */
export const REVIEW_HASH_NOTE = 'imageSha256 是 readPixels 的原始 RGBA8（宽×高×4，左下原点，无文件头，不压缩）。pngSha256 是 PNG 文件字节的 SHA-256。PNG 从上到下存行，每行多一个过滤字节，并带有签名、IHDR 和 zlib 包装。同一幅画面的两个哈希不相等。复算时对 .rgba 文件做 SHA-256 得到 imageSha256，对 .png 文件做 SHA-256 得到 pngSha256。';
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
  /** Forty-character commit. Capture files are named from this field. */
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
  readonly pngSha256: string;
  readonly imageEncoding: 'rgba8';
  readonly hashNote: typeof REVIEW_HASH_NOTE;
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
  readonly wholeVehicle: boolean;
  readonly bodyShellVisible: boolean;
  readonly otherPartsOnly: boolean;
  readonly loading: boolean;
  readonly rendered: boolean;
  /** Scene checks run before the draw. Frame checks also require triangles and subject pixels. */
  readonly stage: 'scene' | 'frame';
  readonly triangles: number;
  readonly requestId: string | null;
  readonly expectedRequestId: string;
  readonly assetHash: string | null;
  readonly expectedAssetHash: string;
  readonly contextLost: boolean;
  readonly pixelBytes: number;
  readonly subjectPixels: number;
  readonly frameGeneration: number;
  readonly readGeneration: number;
};

export type VehicleBinding = {readonly requestId: string; readonly assetHash: string; readonly object: 'body' | 'engine'};
export type PartBinding = {readonly requestId: string; readonly assetHash: string; readonly component: string};
export type AdmissionBook = {
  readonly phase: 'idle' | 'loading' | 'shown';
  readonly generation: number;
  readonly vehicle: VehicleBinding | null;
  readonly parts: readonly PartBinding[];
};

export function emptyAdmission(): AdmissionBook {
  return {phase: 'idle', generation: 0, vehicle: null, parts: []};
}

/** Suspend capture before the whole package returns. The previous picture keeps its old identity. */
export function beginPackageChange(book: AdmissionBook): AdmissionBook {
  return {phase: 'loading', generation: book.generation + 1, vehicle: book.vehicle, parts: book.parts};
}

/** Bind a whole package only after it has been validated and placed in the scene. Parts are dropped. */
export function commitShownVehicle(book: AdmissionBook, vehicle: VehicleBinding): AdmissionBook {
  return {phase: 'shown', generation: book.generation + 1, vehicle, parts: []};
}

/** A cancelled or failed load restores the previous whole-package identity and invalidates an in-flight read. */
export function cancelPackageChange(book: AdmissionBook): AdmissionBook {
  if (book.phase !== 'loading') return book;
  return {
    phase: book.vehicle ? 'shown' : 'idle',
    generation: book.generation + 1,
    vehicle: book.vehicle,
    parts: book.parts,
  };
}

/** A support part is recorded beside the whole package. It does not become the canvas identity. */
export function notePartAdmission(book: AdmissionBook, part: PartBinding): AdmissionBook {
  if (book.phase !== 'shown' || !book.vehicle) return book;
  const parts = book.parts.filter(item => item.component !== part.component);
  return {phase: 'shown', generation: book.generation, vehicle: book.vehicle, parts: [...parts, part]};
}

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

/** Stop before readPixels unless this request is the current whole vehicle, with a visible body shell. */
export function reviewReadDecision(input: ReviewReadInput): {read: true} | {read: false; status: 'NOT_RUN' | 'missing'; reason: string} {
  if (!input.webglAvailable) return {read: false, status: 'NOT_RUN', reason: '无 WebGL 显示，不能读取画布。'};
  if (input.loading) return {read: false, status: 'missing', reason: '显示包正在载入。'};
  if (input.frameGeneration !== input.readGeneration) return {read: false, status: 'missing', reason: '失败残帧不能冒充新的请求。'};
  if (!input.packageLoaded) return {read: false, status: 'missing', reason: '显示包尚未载入。'};
  if (!input.wholeVehicle) return {read: false, status: 'missing', reason: '当前不是有效整车。'};
  if (!input.bodyShellVisible) return {read: false, status: 'missing', reason: input.otherPartsOnly ? '画面里只剩下其他部件。' : '画面里没有车身。'};
  if (!input.requestId || input.requestId !== input.expectedRequestId || input.assetHash !== input.expectedAssetHash) return {read: false, status: 'missing', reason: '画布不属于这一次请求。'};
  if (input.contextLost) return {read: false, status: 'missing', reason: 'WebGL 上下文已丢失。'};
  if (input.stage === 'scene') return {read: true};
  if (!input.rendered) return {read: false, status: 'missing', reason: '显示包尚未完成渲染。'};
  if (input.triangles <= 0) return {read: false, status: 'missing', reason: '没有实际绘制。'};
  if (input.pixelBytes <= 0 || input.subjectPixels <= 0) return {read: false, status: 'missing', reason: '画布为空。'};
  return {read: true};
}

/** Pixels that differ from the corner. Matching `excluded` samples (ground grid, axes) are not the subject. */
export function subjectPixelCount(pixels: Uint8Array, excluded?: Uint8Array): number {
  if (pixels.length < 4) return 0;
  const backgroundR = pixels[0] ?? 0, backgroundG = pixels[1] ?? 0, backgroundB = pixels[2] ?? 0;
  const furniture = excluded && excluded.length === pixels.length ? excluded : null;
  let count = 0;
  for (let i = 0; i + 3 < pixels.length; i += 4) {
    const r = pixels[i] ?? 0, g = pixels[i + 1] ?? 0, b = pixels[i + 2] ?? 0;
    if (r === backgroundR && g === backgroundG && b === backgroundB) continue;
    if (furniture && r === (furniture[i] ?? 0) && g === (furniture[i + 1] ?? 0) && b === (furniture[i + 2] ?? 0)) continue;
    count += 1;
  }
  return count;
}

export function cameraDistance(position: readonly [number, number, number], target: readonly [number, number, number]): number {
  return Math.hypot(position[0] - target[0], position[1] - target[1], position[2] - target[2]);
}

/** Live view: near tread hides past 8.5 m and returns inside 6.5 m. */
export function liveDetailNear(previous: boolean, distanceM: number): boolean {
  if (previous && distanceM > 8.5) return false;
  if (!previous && distanceM < 6.5) return true;
  return previous;
}

/** Thresholds are defined at 720 px and 28°. Larger buffers or narrower FOV count as a closer view. */
export const DETAIL_PROJECTION_REF = Object.freeze({height: 720, fovDeg: 28});

export function projectedDetailDistance(distanceM: number, bufferHeight: number, fovDeg: number, zoom = 1): number {
  const height = bufferHeight > 0 ? bufferHeight : DETAIL_PROJECTION_REF.height;
  const fov = Number.isFinite(fovDeg) && fovDeg > 0 ? fovDeg : DETAIL_PROJECTION_REF.fovDeg;
  const scale = Number.isFinite(zoom) && zoom > 0 ? zoom : 1;
  return distanceM * (DETAIL_PROJECTION_REF.height / height) * Math.tan(fov * Math.PI / 360) / Math.tan(DETAIL_PROJECTION_REF.fovDeg * Math.PI / 360) / scale;
}

/** Skip the per-child detail walk when hysteresis, visibility and assembly identity are unchanged. */
export function detailScanNeeded(dirty: boolean, previousNear: boolean, nextNear: boolean): boolean {
  return dirty || previousNear !== nextNear;
}

export type StudioFitBounds = Readonly<{min: readonly [number, number, number]; max: readonly [number, number, number]}>;
export type StudioFitPose = Readonly<{
  target: readonly [number, number, number];
  position: readonly [number, number, number];
  near: number;
  far: number;
}>;

const FIT_MARGIN = 0.06;
const FIT_DIRECTION = Object.freeze(new THREE.Vector3(0.95, -0.72, 0.42).normalize());

function boundsCorners(bounds: StudioFitBounds): THREE.Vector3[] {
  const corners: THREE.Vector3[] = [];
  for (const x of [bounds.min[0], bounds.max[0]])
    for (const y of [bounds.min[1], bounds.max[1]])
      for (const z of [bounds.min[2], bounds.max[2]])
        corners.push(new THREE.Vector3(x, y, z));
  return corners;
}

function cornersFit(camera: THREE.PerspectiveCamera, corners: readonly THREE.Vector3[], limit: number): boolean {
  camera.updateMatrixWorld();
  camera.updateProjectionMatrix();
  for (const corner of corners) {
    const ndc = corner.clone().project(camera);
    if (!Number.isFinite(ndc.x) || !Number.isFinite(ndc.y) || Math.abs(ndc.x) > limit || Math.abs(ndc.y) > limit) return false;
  }
  return true;
}

function flatPointsFit(camera: THREE.PerspectiveCamera, points: ArrayLike<number>, limit: number): boolean {
  camera.updateMatrixWorld();
  camera.updateProjectionMatrix();
  const scratch = new THREE.Vector3();
  for (let i = 0; i + 2 < points.length; i += 3) {
    scratch.set(points[i] ?? 0, points[i + 1] ?? 0, points[i + 2] ?? 0).project(camera);
    if (!Number.isFinite(scratch.x) || !Number.isFinite(scratch.y) || Math.abs(scratch.x) > limit || Math.abs(scratch.y) > limit) return false;
  }
  return points.length >= 3;
}

/** Visible producer vertices in body coordinates. Hidden batches stay out of the fit. */
export function studioVisibleFitPoints(packet: NativeDisplayPacket): Float64Array {
  let count = 0;
  for (const batch of packet.batches) if (batch.visible) count += batch.vertexCount;
  const points = new Float64Array(count * 3);
  let offset = 0;
  for (const batch of packet.batches) {
    if (!batch.visible) continue;
    const m = batch.matrix;
    for (let i = 0; i < batch.vertexCount; i++) {
      const x = batch.positions[i * 3] ?? 0, y = batch.positions[i * 3 + 1] ?? 0, z = batch.positions[i * 3 + 2] ?? 0;
      points[offset++] = (m[0] ?? 0) * x + (m[4] ?? 0) * y + (m[8] ?? 0) * z + (m[12] ?? 0);
      points[offset++] = (m[1] ?? 0) * x + (m[5] ?? 0) * y + (m[9] ?? 0) * z + (m[13] ?? 0);
      points[offset++] = (m[2] ?? 0) * x + (m[6] ?? 0) * y + (m[10] ?? 0) * z + (m[14] ?? 0);
    }
  }
  return points;
}

/**
 * Keep the previously complete wide-span camera when visible geometry already fits.
 * Empty AABB corners must not push that camera farther. Pull back only when the live aspect would clip visible geometry.
 */
export function studioFitPose(bounds: StudioFitBounds, aspect: number, fovDeg: number = PRODUCT_VIEW_DEFAULTS.fovDeg, visiblePoints?: ArrayLike<number>): StudioFitPose {
  const target: [number, number, number] = [
    (bounds.min[0] + bounds.max[0]) / 2,
    (bounds.min[1] + bounds.max[1]) / 2,
    (bounds.min[2] + bounds.max[2]) / 2,
  ];
  const span = Math.max(bounds.max[0] - bounds.min[0], bounds.max[1] - bounds.min[1], bounds.max[2] - bounds.min[2], 0.5);
  const near = Math.max(0.02, span / 200);
  const far = Math.max(200, span * 40);
  const safeAspect = aspect > 0 && Number.isFinite(aspect) ? aspect : 1;
  const camera = new THREE.PerspectiveCamera(fovDeg, safeAspect, near, far);
  camera.up.set(0, 0, 1);
  const center = new THREE.Vector3(...target);
  const corners = boundsCorners(bounds);
  const useVisible = visiblePoints !== undefined && visiblePoints.length >= 3;
  const fits = (limit: number) => useVisible ? flatPointsFit(camera, visiblePoints, limit) : cornersFit(camera, corners, limit);
  const place = (distance: number) => {
    camera.position.copy(center).addScaledVector(FIT_DIRECTION, distance);
    camera.lookAt(center);
  };
  let distance = Math.hypot(span * 0.95, span * 0.72, span * 0.42);
  place(distance);
  if (!fits(1)) {
    let lo = distance;
    let hi = Math.max(distance * 2, span);
    place(hi);
    while (!fits(1 - FIT_MARGIN) && hi < span * 40) {
      hi *= 1.5;
      place(hi);
    }
    for (let i = 0; i < 28; i++) {
      const mid = (lo + hi) / 2;
      place(mid);
      if (fits(1 - FIT_MARGIN)) hi = mid;
      else lo = mid;
    }
    distance = hi;
    place(distance);
  }
  return {
    target,
    position: [camera.position.x, camera.position.y, camera.position.z],
    near,
    far,
  };
}

export function studioBoundsNdc(bounds: StudioFitBounds, pose: StudioFitPose, aspect: number, fovDeg: number = PRODUCT_VIEW_DEFAULTS.fovDeg): {minX: number; maxX: number; minY: number; maxY: number} {
  const camera = new THREE.PerspectiveCamera(fovDeg, aspect > 0 ? aspect : 1, pose.near, pose.far);
  camera.up.set(0, 0, 1);
  camera.position.set(...pose.position);
  camera.lookAt(new THREE.Vector3(...pose.target));
  camera.updateMatrixWorld();
  camera.updateProjectionMatrix();
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const corner of boundsCorners(bounds)) {
    const ndc = corner.project(camera);
    minX = Math.min(minX, ndc.x); maxX = Math.max(maxX, ndc.x);
    minY = Math.min(minY, ndc.y); maxY = Math.max(maxY, ndc.y);
  }
  return {minX, maxX, minY, maxY};
}

type HoodSupportRest = {restDeg: number; positions: Float32Array; normals: Float32Array; tops: {left: [number, number, number]; right: [number, number, number]}};

function sideOf(y: number): -1 | 1 {
  return y < 0 ? -1 : 1;
}

function restTopForSide(positions: ArrayLike<number>, side: -1 | 1): [number, number, number] {
  const bottom = hoodSupportAnchor(side);
  let maxDistance = 0;
  const sidePoints: Array<[number, number, number]> = [];
  for (let i = 0; i + 2 < positions.length; i += 3) {
    const point: [number, number, number] = [positions[i] ?? 0, positions[i + 1] ?? 0, positions[i + 2] ?? 0];
    if (sideOf(point[1]) !== side) continue;
    sidePoints.push(point);
    maxDistance = Math.max(maxDistance, Math.hypot(point[0] - bottom[0], point[1] - bottom[1], point[2] - bottom[2]));
  }
  const cap = sidePoints.filter(point => Math.hypot(point[0] - bottom[0], point[1] - bottom[1], point[2] - bottom[2]) > maxDistance * 0.85);
  if (!cap.length) return [bottom[0], bottom[1], bottom[2]];
  const top: [number, number, number] = [0, 0, 0];
  for (const point of cap) { top[0] += point[0]; top[1] += point[1]; top[2] += point[2]; }
  return [top[0] / cap.length, top[1] / cap.length, top[2] / cap.length];
}

/** Capture producer strut vertices so a later hood angle can keep the lower joint fixed. */
export function captureHoodSupportRest(root: THREE.Object3D, restDeg: number): void {
  root.traverse(object => {
    if (!(object instanceof THREE.Mesh) || String(object.userData.component ?? '') !== 'hood-supports') return;
    if (String(object.userData.assemblyRole ?? '') !== 'support-strut') return;
    const position = object.geometry.getAttribute('position');
    const normal = object.geometry.getAttribute('normal');
    if (!position || !normal) return;
    const positions = Float32Array.from(position.array as ArrayLike<number>);
    object.userData.hoodSupportRest = {
      restDeg,
      positions,
      normals: Float32Array.from(normal.array as ArrayLike<number>),
      tops: {left: restTopForSide(positions, -1), right: restTopForSide(positions, 1)},
    } satisfies HoodSupportRest;
  });
}

/** Retarget both merged strut meshes to the live hood angle. Rails stay at the producer rest pose. */
export function retargetHoodSupports(root: THREE.Object3D, liveDeg: number): void {
  root.traverse(object => {
    if (!(object instanceof THREE.Mesh) || String(object.userData.assemblyRole ?? '') !== 'support-strut') return;
    const rest = object.userData.hoodSupportRest as HoodSupportRest | undefined;
    if (!rest) return;
    const position = object.geometry.getAttribute('position');
    const normal = object.geometry.getAttribute('normal');
    if (!position || !normal) return;
    const liveTops = {
      left: hoodSupportLiveTop(rest.tops.left, rest.restDeg, liveDeg),
      right: hoodSupportLiveTop(rest.tops.right, rest.restDeg, liveDeg),
    };
    for (let i = 0; i < position.count; i++) {
      const point: [number, number, number] = [rest.positions[i * 3] ?? 0, rest.positions[i * 3 + 1] ?? 0, rest.positions[i * 3 + 2] ?? 0];
      const side = sideOf(point[1]);
      const next = retargetHoodStrutPoint(point, side, side < 0 ? rest.tops.left : rest.tops.right, side < 0 ? liveTops.left : liveTops.right);
      position.setXYZ(i, next[0], next[1], next[2]);
      const n: [number, number, number] = [rest.normals[i * 3] ?? 0, rest.normals[i * 3 + 1] ?? 0, rest.normals[i * 3 + 2] ?? 0];
      const turned = retargetHoodStrutPoint(
        [hoodSupportAnchor(side)[0] + n[0], hoodSupportAnchor(side)[1] + n[1], hoodSupportAnchor(side)[2] + n[2]],
        side,
        side < 0 ? rest.tops.left : rest.tops.right,
        side < 0 ? liveTops.left : liveTops.right,
      );
      const anchor = hoodSupportAnchor(side);
      const nx = turned[0] - anchor[0], ny = turned[1] - anchor[1], nz = turned[2] - anchor[2];
      const length = Math.hypot(nx, ny, nz) || 1;
      normal.setXYZ(i, nx / length, ny / length, nz / length);
    }
    position.needsUpdate = true;
    normal.needsUpdate = true;
    object.geometry.computeBoundingSphere();
  });
}

/** Review shots use one threshold, so a camera inside the live band does not inherit the previous view. */
export function reviewDetailNear(distanceM: number): boolean {
  return Number.isFinite(distanceM) && distanceM <= 8.5;
}

export function captureDetailNear(shot: ReviewCamera): boolean {
  return reviewDetailNear(cameraDistance(shot.position, shot.target));
}

export type DetailSample = {readonly detail: '' | 'near'; readonly owner: string; readonly instance: string};

export function detailPartVisible(part: DetailSample, detailNear: boolean, hiddenOwners: readonly string[], hiddenWheels: readonly string[]): boolean {
  const ownerHidden = hiddenOwners.includes(part.owner);
  const wheelHidden = part.owner === 'wheels' && hiddenWheels.includes(part.instance);
  if (part.detail === 'near') return detailNear && !ownerHidden && !wheelHidden;
  return !ownerHidden && !wheelHidden;
}

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    table[n] = c >>> 0;
  }
  return table;
})();

function crc32(bytes: Uint8Array): number {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i += 1) c = (CRC_TABLE[(c ^ (bytes[i] ?? 0)) & 255] ?? 0) ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function adler32(bytes: Uint8Array): number {
  let a = 1, b = 0;
  for (let i = 0; i < bytes.length; i += 1) {
    a = (a + (bytes[i] ?? 0)) % 65521;
    b = (b + a) % 65521;
  }
  return ((b << 16) | a) >>> 0;
}

function pngChunk(type: string, data: Uint8Array): Uint8Array {
  const out = new Uint8Array(12 + data.length);
  const view = new DataView(out.buffer);
  view.setUint32(0, data.length);
  out[4] = type.charCodeAt(0);
  out[5] = type.charCodeAt(1);
  out[6] = type.charCodeAt(2);
  out[7] = type.charCodeAt(3);
  out.set(data, 8);
  view.setUint32(8 + data.length, crc32(out.subarray(4, 8 + data.length)));
  return out;
}

function zlibStore(data: Uint8Array): Uint8Array {
  const blocks: Uint8Array[] = [Uint8Array.of(0x78, 0x01)];
  let offset = 0;
  if (data.length === 0) blocks.push(Uint8Array.of(1, 0, 0, 0xff, 0xff));
  while (offset < data.length) {
    const size = Math.min(65535, data.length - offset);
    const block = new Uint8Array(5 + size);
    block[0] = offset + size >= data.length ? 1 : 0;
    block[1] = size & 255;
    block[2] = (size >> 8) & 255;
    const complement = size ^ 0xffff;
    block[3] = complement & 255;
    block[4] = (complement >> 8) & 255;
    block.set(data.subarray(offset, offset + size), 5);
    blocks.push(block);
    offset += size;
  }
  const tail = new Uint8Array(4);
  new DataView(tail.buffer).setUint32(0, adler32(data));
  blocks.push(tail);
  const length = blocks.reduce((sum, block) => sum + block.length, 0);
  const zlib = new Uint8Array(length);
  let cursor = 0;
  for (const block of blocks) { zlib.set(block, cursor); cursor += block.length; }
  return zlib;
}

/** PNG file bytes for an upright image. readPixels stays bottom-up; this flips rows into the file. */
export function encodeRgbaPng(rgba: Uint8Array, width: number, height: number): Uint8Array {
  if (width < 1 || height < 1 || rgba.length !== width * height * 4) throw new Error('RGBA 长度与画布不一致。');
  const rowBytes = width * 4;
  const raw = new Uint8Array(height * (1 + rowBytes));
  for (let y = 0; y < height; y += 1) {
    const src = (height - 1 - y) * rowBytes;
    const dest = y * (1 + rowBytes);
    raw[dest] = 0;
    raw.set(rgba.subarray(src, src + rowBytes), dest + 1);
  }
  const ihdr = new Uint8Array(13);
  const header = new DataView(ihdr.buffer);
  header.setUint32(0, width);
  header.setUint32(4, height);
  ihdr[8] = 8;
  ihdr[9] = 6;
  const signature = Uint8Array.of(137, 80, 78, 71, 13, 10, 26, 10);
  const parts = [signature, pngChunk('IHDR', ihdr), pngChunk('IDAT', zlibStore(raw)), pngChunk('IEND', new Uint8Array())];
  const png = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
  let cursor = 0;
  for (const part of parts) { png.set(part, cursor); cursor += part.length; }
  return png;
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

function contactShadowTexture(): THREE.DataTexture {
  const size = 64, data = new Uint8Array(size * size * 4), mid = (size - 1) / 2;
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const d = Math.hypot(x - mid, y - mid) / mid;
    const alpha = d >= 1 ? 0 : Math.round(255 * (1 - d) * (1 - d) * 0.62);
    const i = (y * size + x) * 4;
    data[i] = 0; data[i + 1] = 0; data[i + 2] = 0; data[i + 3] = alpha;
  }
  const texture = new THREE.DataTexture(data, size, size);
  texture.needsUpdate = true;
  texture.userData.contactShadow = true;
  return texture;
}

/** One shared disc and falloff map, created once. Later visibility changes do not allocate geometry or materials. */
export function createWheelContacts(existing: readonly THREE.Mesh[]): THREE.Mesh[] {
  if (existing.length) return [...existing];
  const geometry = new THREE.CircleGeometry(FASTBACK_STUDIO_ANCHORS.wheelRadiusM * 0.92, 32);
  const map = contactShadowTexture();
  return wheelInstances.map(instance => {
    const material = new THREE.MeshBasicMaterial({color: 0xffffff, map, transparent: true, opacity: 1, depthWrite: false});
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
  private lampsLit = false;
  private hoodDeg = 0;
  private wheelPose: WheelPose = {kind: 'unavailable', reason: '尚无轮角样本'};
  private readonly paintReview = new PaintReview();
  private inspection: 'off' | InspectionKind = 'off';
  private stripePosition: StripePosition = 0;
  private inspectionHold: InspectionHold | null = null;
  private readonly inspectionSaved: {object: THREE.Mesh; material: THREE.Material | THREE.Material[]}[] = [];
  private savedBackground: THREE.Color | null = null;
  private book: AdmissionBook = emptyAdmission();
  private detailNear = true;
  private readonly grid: THREE.GridHelper;
  private readonly axes: THREE.AxesHelper;
  private furnitureHidden = false;
  private environment: THREE.Texture | null = null;
  private environmentTarget: THREE.WebGLRenderTarget | null = null;
  private pmrem: THREE.PMREMGenerator;
  private readonly contact: THREE.Mesh[] = [];
  private contactsEnabled = false;
  private revealBay = false;
  private manageBay = false;
  private disposed = false;
  private fittedFor = '';
  private fittedMode: number | null = null;
  private autoFit = true;
  private fitBounds: StudioFitBounds | null = null;
  private fitPoints: Float64Array | null = null;
  private frame = 0;
  private sampling = false;
  private contextUnavailable = false;
  private contextEpoch = 0;
  private reviewCapturing = false;
  private detailDirty = true;
  private detailScanCalls = 0;
  private detailScanSkips = 0;
  private detailChildVisits = 0;
  private wheelPoseKey = '';
  private wheelApplyCalls = 0;
  private wheelChildWrites = 0;
  private wheelChildSkips = 0;
  private reducedMotion: MediaQueryList | null = null;
  private readonly onContextLost = (event: Event): void => {
    event.preventDefault();
    if (this.disposed || !this.renderer.getContext().isContextLost()) return;
    this.contextUnavailable = true;
    this.contextEpoch++;
    this.dom.dataset.webgl = 'lost';
    this.renderer.setAnimationLoop(null);
    // Inspection can hold the ordinary materials off the scene; contacts can be detached.
    releaseSceneBindings([this.scene, ...this.contact], this.inspectionSaved.flatMap(({material}) => material));
    (this.contact[0]?.material as THREE.MeshBasicMaterial | undefined)?.map?.dispose();
    this.releaseEnvironment();
    this.pmrem.dispose();
  };
  private readonly onContextRestored = (): void => {
    if (this.disposed || !this.contextUnavailable || this.renderer.getContext().isContextLost()) return;
    this.pmrem = new THREE.PMREMGenerator(this.renderer);
    this.installEnvironment();
    if (this.renderer.getContext().isContextLost()) return;
    this.contextUnavailable = false;
    delete this.dom.dataset.webgl;
    if (!this.sampling && !this.reviewCapturing) this.renderer.setAnimationLoop(() => this.frameOnce());
  };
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
    this.scene.add(new THREE.HemisphereLight(CALIBRATED_LIGHTS.hemisphere.sky, CALIBRATED_LIGHTS.hemisphere.ground, CALIBRATED_LIGHTS.hemisphere.intensity));
    const roof = new THREE.DirectionalLight(CALIBRATED_LIGHTS.roof.color, CALIBRATED_LIGHTS.roof.intensity);
    roof.position.set(CALIBRATED_LIGHTS.roof.position[0], CALIBRATED_LIGHTS.roof.position[1], CALIBRATED_LIGHTS.roof.position[2]);
    const side = new THREE.DirectionalLight(CALIBRATED_LIGHTS.side.color, CALIBRATED_LIGHTS.side.intensity);
    side.position.set(CALIBRATED_LIGHTS.side.position[0], CALIBRATED_LIGHTS.side.position[1], CALIBRATED_LIGHTS.side.position[2]);
    const rim = new THREE.DirectionalLight(CALIBRATED_LIGHTS.rim.color, CALIBRATED_LIGHTS.rim.intensity);
    rim.position.set(CALIBRATED_LIGHTS.rim.position[0], CALIBRATED_LIGHTS.rim.position[1], CALIBRATED_LIGHTS.rim.position[2]);
    this.scene.add(roof, side, rim);
    this.grid = new THREE.GridHelper(12, 24, 0x3d5366, 0x243240);
    this.grid.name = 'studio-grid';
    this.grid.rotation.x = Math.PI / 2;
    this.grid.position.z = 0;
    this.scene.add(this.grid);
    this.axes = new THREE.AxesHelper(1.2);
    this.axes.name = 'studio-axes';
    this.scene.add(this.axes);
    try {
      this.renderer = new THREE.WebGLRenderer({antialias: true, alpha: false, powerPreference: 'high-performance'});
    } catch (error) {
      throw new Error('WebGL 不可用：' + (error instanceof Error ? error.message : String(error)));
    }
    this.renderer.setPixelRatio(pixelRatioFor(window.devicePixelRatio || 1));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1;
    this.pmrem = new THREE.PMREMGenerator(this.renderer);
    this.installEnvironment();
    this.dom = this.renderer.domElement;
    this.dom.tabIndex = 0;
    this.dom.setAttribute('aria-label', '造型视图。拖动空白处旋转，滚轮缩放，点击尾唇或零件。版本条可用方向键。');
    host.append(this.dom);
    this.designRoot.name = 'studio-design';
    this.scene.add(this.designRoot);
    this.controls = new OrbitControls(this.camera, this.dom);
    this.reducedMotion = typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
    this.controls.enableDamping = navigationDamping(this.reducedMotion?.matches ?? false);
    this.controls.addEventListener('start', () => { this.autoFit = false; });
    this.reducedMotion?.addEventListener('change', this.onReducedMotion);
    this.controls.target.set(PRODUCT_VIEW_DEFAULTS.target[0], PRODUCT_VIEW_DEFAULTS.target[1], PRODUCT_VIEW_DEFAULTS.target[2]);
    this.camera.position.set(PRODUCT_VIEW_DEFAULTS.position[0], PRODUCT_VIEW_DEFAULTS.position[1], PRODUCT_VIEW_DEFAULTS.position[2]);
    this.controls.update();
    this.renderer.setAnimationLoop(() => this.frameOnce());
    this.renderer.domElement.addEventListener('webglcontextlost', this.onContextLost, {passive: false});
    this.renderer.domElement.addEventListener('webglcontextrestored', this.onContextRestored);
    this.resize();
  }

  resize(): void {
    if (this.disposed || this.reviewCapturing) return;
    const width = Math.max(1, this.dom.parentElement?.clientWidth ?? 1);
    const height = Math.max(1, this.dom.parentElement?.clientHeight ?? 1);
    const ratio = pixelRatioFor(window.devicePixelRatio || 1);
    // Reassigning canvas dimensions clears the buffer even when its size is unchanged.
    if (this.dom.width === Math.floor(width * ratio) && this.dom.height === Math.floor(height * ratio)
      && this.renderer.getPixelRatio() === ratio && this.camera.aspect === width / height) return;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    if (this.renderer.getPixelRatio() !== ratio) this.renderer.setPixelRatio(ratio);
    this.renderer.setSize(width, height, false);
    this.detailDirty = true;
    if (this.autoFit && this.fitBounds) this.applyFit(this.fitBounds, this.fitPoints);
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

  /** Mark the current picture unreadable until show() binds the next whole package. */
  beginPackageChange(): void {
    if (this.disposed) return;
    this.book = beginPackageChange(this.book);
  }

  /** Keep the previous whole-package identity when a load is cancelled or fails. */
  cancelPackageChange(): void {
    if (this.disposed) return;
    this.book = cancelPackageChange(this.book);
  }

  /** Record a hood support or moving part without replacing the whole-package identity. */
  notePart(part: PartBinding): void {
    if (this.disposed) return;
    this.book = notePartAdmission(this.book, part);
  }

  /** Identity of the package actually on screen. Null while a replacement is loading. */
  vehicleBinding(): VehicleBinding | null {
    return this.book.phase === 'shown' ? this.book.vehicle : null;
  }

  admission(): AdmissionBook {
    return this.book;
  }

  show(packet: NativeDisplayPacket, binding?: {requestId?: string}): void {
    if (this.disposed) return;
    this.releaseInspection();
    this.clearSelection();
    disposeAssembly(this.assembly);
    this.assembly = assembleStudio(packet);
    captureHoodSupportRest(this.assembly.root, packet.hoodDegrees);
    this.manageBay = packet.object === 'body';
    this.scene.add(this.assembly.root);
    const requestId = binding?.requestId || packet.identity.displayAssetHash;
    this.book = commitShownVehicle(this.book, {
      requestId, assetHash: packet.identity.displayAssetHash, object: packet.object,
    });
    this.contactsEnabled = packet.object === 'body';
    this.detailDirty = true;
    this.wheelPoseKey = '';
    this.applyVisibility();
    this.applyWireframe();
    this.applyLamps();
    this.warmupHidden();
    this.applyHood();
    this.applyWheels();
    this.applyReview();
    this.applyDetail();
    this.placeContacts(packet.object === 'body');
    const objectChanged = this.fittedFor !== packet.object;
    const engineModeChanged = packet.object === 'engine' && this.fittedMode !== packet.mode;
    if (objectChanged) this.restoreAutoFit();
    if (this.autoFit && (objectChanged || engineModeChanged)) this.fit(packet);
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

  wheelTransformCounts(): {calls: number; childWrites: number; childSkips: number} {
    return {calls: this.wheelApplyCalls, childWrites: this.wheelChildWrites, childSkips: this.wheelChildSkips};
  }

  detailScanCounts(): {calls: number; skips: number; childVisits: number} {
    return {calls: this.detailScanCalls, skips: this.detailScanSkips, childVisits: this.detailChildVisits};
  }

  /** Clay gray is a review of the same paint surfaces. It does not recolor glass, lamps or tyres. */
  setReviewSurface(mode: ReviewSurfaceMode): void {
    const selected = this.selected;
    // Clear the old highlight, apply the new surface, then highlight that look once.
    if (selected) this.restore(selected);
    this.selected = null;
    this.paintReview.setSurface(mode);
    this.applyReview();
    if (selected) this.highlight(selected);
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

  /** Move the hood about its hinge and keep the struts on their joints. */
  setHood(degrees: number, revealBay: boolean): void {
    const angleChanged = Math.min(65, Math.max(0, degrees)) !== Math.min(65, Math.max(0, this.hoodDeg));
    const visibilityChanged = revealBay !== this.revealBay || (revealBay && (degrees > 0.1) !== (this.hoodDeg > 0.1));
    this.hoodDeg = degrees;
    this.revealBay = revealBay;
    // Tire detail depends on camera and wheel visibility. The hood changes neither.
    if (angleChanged || visibilityChanged) this.applyHood(angleChanged, visibilityChanged);
  }

  /** Swap one producer component. Used for hood struts and the teaching engine, not a full car rebuild. */
  replaceComponents(packet: NativeDisplayPacket, names: readonly string[], supportDeg: number | null = null): void {
    if (!this.assembly || this.disposed || this.book.phase !== 'shown') return;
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
      captureHoodSupportRest(target, supportDeg ?? packet.hoodDegrees);
    }
    incoming.root.clear();
    this.assembly = {
      root: this.assembly.root,
      parts: [...this.assembly.parts.filter(part => !drop.has(part.component)), ...incoming.parts],
      geometries: [...this.assembly.geometries.filter(geometry => !removedGeom.has(geometry)), ...incoming.geometries],
      materials: [...this.assembly.materials.filter(material => !removedMat.has(material)), ...incoming.materials],
    };
    this.detailDirty = true;
    this.wheelPoseKey = '';
    this.applyVisibility();
    this.applyWireframe();
    this.applyHood();
    this.applyWheels();
    this.applyReview();
    this.applyDetail();
    if (inspection !== 'off') this.setInspection(inspection, stripe);
  }

  setHidden(owners: readonly string[], wheels: readonly string[]): void {
    this.hiddenOwners = new Set(owners);
    this.hiddenWheels = new Set(wheels);
    this.detailDirty = true;
    this.applyVisibility();
    this.applyDetail();
  }

  setWireframe(enabled: boolean): void {
    this.wireframe = enabled;
    this.applyWireframe();
  }

  /** Lit lamps are a display state. Geometry, pose hashes and powertrain stay unchanged. */
  setLampsLit(enabled: boolean): void {
    const selected = this.selected;
    // Clear the old highlight, apply the new lamp look, then highlight that look once.
    if (selected) this.restore(selected);
    this.selected = null;
    this.lampsLit = enabled;
    this.applyLamps();
    if (selected) this.highlight(selected);
  }

  lampsAreLit(): boolean {
    return this.lampsLit;
  }

  /** Design lens and guide batches that can take the display lamp state. */
  lampDisplayAvailable(): boolean {
    if (!this.assembly) return false;
    for (const owner of this.assembly.root.children) for (const child of owner.children) {
      if (lampDisplayPart(String(child.userData.materialPart ?? ''))) return true;
    }
    return false;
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
    this.restoreAutoFit();
    if (packet) this.fit(packet);
  }

  frameP50(): number | null {
    if (!this.samples.length) return null;
    const sorted = [...this.samples].sort((a, b) => a - b);
    return sorted[Math.floor((sorted.length - 1) / 2)] ?? null;
  }

  /** Sampler reads the live canvas and last production draw. It does not change the picture. */
  sampleCanvas(): {width: number; height: number; drawingBufferWidth: number; drawingBufferHeight: number; pixelRatio: number} {
    const gl = this.renderer.getContext();
    return {
      width: this.dom.clientWidth, height: this.dom.clientHeight,
      drawingBufferWidth: gl.drawingBufferWidth, drawingBufferHeight: gl.drawingBufferHeight,
      pixelRatio: this.renderer.getPixelRatio(),
    };
  }

  sampleFrame(): {calls: number; triangles: number; geometries: number; textures: number; programs: number} {
    return {
      calls: this.renderer.info.render.calls, triangles: this.renderer.info.render.triangles,
      geometries: this.renderer.info.memory.geometries, textures: this.renderer.info.memory.textures,
      programs: this.renderer.info.programs?.length ?? 0,
    };
  }

  /** Pause only this view's product loop so the sampler can submit one frameOnce per pose. */
  beginSampling(): void {
    if (this.disposed) return;
    this.sampling = true;
    this.renderer.setAnimationLoop(null);
  }

  endSampling(): void {
    this.sampling = false;
    if (!this.disposed && !this.contextUnavailable && !this.reviewCapturing) this.renderer.setAnimationLoop(() => this.frameOnce());
  }

  samplingActive(): boolean {
    return this.sampling && !this.disposed;
  }

  animationLoopActive(): boolean {
    return !this.disposed && !this.sampling && !this.contextUnavailable && !this.reviewCapturing;
  }

  /** One product frame, including LOD, then read ordinary-frame counts. */
  renderSampleFrame(): {calls: number; triangles: number; geometries: number; textures: number; programs: number; drawingBufferWidth: number; drawingBufferHeight: number; hoodDeg: number; revealBay: boolean; visibleSupports: number; supportDeg: number | null; camera: StudioCameraSnapshot; detailNear: boolean} {
    if (this.contextUnavailable) throw new Error('WebGL 上下文已丢失。');
    this.frameOnce();
    const canvas = this.sampleCanvas();
    return {
      ...this.sampleFrame(), drawingBufferWidth: canvas.drawingBufferWidth, drawingBufferHeight: canvas.drawingBufferHeight,
      ...this.sampleHood(), camera: this.cameraSnapshot(), detailNear: this.detailNear,
    };
  }

  /** Render the current picture with the product frame path, then read counts. */
  sampleRender(): {calls: number; triangles: number; geometries: number; textures: number; programs: number; drawingBufferWidth: number; drawingBufferHeight: number; hoodDeg: number; revealBay: boolean; visibleSupports: number; supportDeg: number | null; camera: StudioCameraSnapshot; detailNear: boolean} {
    return this.renderSampleFrame();
  }

  sampleHood(): {hoodDeg: number; revealBay: boolean; visibleSupports: number; supportDeg: number | null} {
    let visibleSupports = 0;
    let supportDeg: number | null = null;
    if (this.assembly) {
      for (const owner of this.assembly.root.children) for (const child of owner.children) {
        if (String(child.userData.component ?? '') !== 'hood-supports' || !child.visible) continue;
        visibleSupports += 1;
        const tagged = child.userData.supportDeg;
        if (typeof tagged === 'number') supportDeg = tagged;
      }
    }
    return {hoodDeg: this.hoodDeg, revealBay: this.revealBay, visibleSupports, supportDeg};
  }

  sampleGpu(): string {
    const gl = this.renderer.getContext();
    return gpuName(gl);
  }

  setSampleOrbit(angleRad: number, radiusM = 6.4): void {
    if (!Number.isFinite(angleRad) || !(radiusM > 0)) throw new Error('采样环绕角无效。');
    const target = this.controls.target;
    this.camera.position.set(target.x + Math.cos(angleRad) * radiusM, target.y + Math.sin(angleRad) * radiusM, target.z + 1.6);
    this.controls.update();
  }

  snapshot(): {parts: number; owners: {name: string; visible: boolean}[]; selected: StudioSelection | null; wireframe: boolean; frameP50Ms: number | null; disposed: boolean; hoodDeg: number; revealBay: boolean; designAttached: number; review: ReviewSurfaceMode; inspection: 'off' | InspectionKind; requestId: string | null} {
    const owners = this.assembly ? this.assembly.root.children.map(child => ({name: child.name, visible: child.visible})) : [];
    const data = this.selected?.userData as {owner?: string; component?: string; instance?: string} | undefined;
    return {
      parts: this.assembly?.parts.length ?? 0, owners, wireframe: this.wireframe, frameP50Ms: this.frameP50(), disposed: this.disposed, hoodDeg: this.hoodDeg, revealBay: this.revealBay,
      selected: data?.component && data.owner ? {owner: data.owner, component: data.component, instance: data.instance ?? ''} : null,
      designAttached: this.designRoot.children.length, review: this.paintReview.surface(), inspection: this.inspection, requestId: this.vehicleBinding()?.requestId ?? null,
    };
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.sampling = false;
    this.renderer.setAnimationLoop(null);
    this.releaseInspection();
    this.clearSelection();
    this.reducedMotion?.removeEventListener('change', this.onReducedMotion);
    this.designRoot.clear();
    this.scene.remove(this.designRoot);
    disposeAssembly(this.assembly);
    this.assembly = null;
    this.contact[0]?.geometry.dispose();
    const contactMap = this.contact[0] && (this.contact[0].material as THREE.MeshBasicMaterial).map;
    for (const shadow of this.contact) { (shadow.material as THREE.Material).dispose(); shadow.removeFromParent(); }
    contactMap?.dispose();
    this.contact.length = 0;
    this.scene.remove(this.grid);
    this.scene.remove(this.axes);
    this.grid.dispose();
    this.axes.dispose();
    this.releaseEnvironment();
    this.pmrem.dispose();
    this.controls.dispose();
    this.dom.removeEventListener('webglcontextlost', this.onContextLost);
    this.dom.removeEventListener('webglcontextrestored', this.onContextRestored);
    this.renderer.dispose();
    this.dom.remove();
  }

  private installEnvironment(): void {
    const room = new RoomEnvironment();
    try {
      this.environmentTarget = this.pmrem.fromScene(room, 0.04);
      this.environment = this.environmentTarget.texture;
      this.scene.environment = this.environment;
    } finally {
      room.dispose();
    }
  }

  private releaseEnvironment(): void {
    this.scene.environment = null;
    this.environmentTarget?.dispose();
    this.environmentTarget = null;
    this.environment = null;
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

  private applyHood(updateAngle = true, updateVisibility = true): void {
    if (!this.assembly) return;
    const degrees = Math.min(65, Math.max(0, this.hoodDeg));
    const matrix = updateAngle ? hoodMatrix(degrees) : null;
    const bay = new Set(['engine-bay', 'engine-moving', 'electric-bay', 'hood-inner']);
    for (const owner of this.assembly.root.children) for (const child of owner.children) {
      const component = String(child.userData.component ?? '');
      if (matrix && (component === 'hood' || component === 'hood-inner')) {
        child.matrix.fromArray(matrix);
        child.matrixWorldNeedsUpdate = true;
      }
      if (updateVisibility) {
        if (this.manageBay && bay.has(component)) child.visible = this.revealBay;
        if (component === 'hood-supports') child.visible = this.revealBay && this.hoodDeg > 0.1;
      }
    }
    if (updateAngle) retargetHoodSupports(this.assembly.root, degrees);
  }

  private applyWheels(): void {
    if (!this.assembly) return;
    this.wheelApplyCalls += 1;
    const pose = this.wheelPose;
    const poseKey = JSON.stringify(pose);
    const poseUnchanged = poseKey === this.wheelPoseKey;
    for (const owner of this.assembly.root.children) {
      if (owner.name !== 'wheels') continue;
      for (const child of owner.children) {
        const instance = String(child.userData.instance ?? '');
        if (!instance) continue;
        const data = child.userData as {baseMatrix?: number[]; motion?: string; appliedWheelKey?: string};
        if (!data.baseMatrix) data.baseMatrix = child.matrix.toArray();
        if (poseUnchanged && data.appliedWheelKey === poseKey) { this.wheelChildSkips += 1; continue; }
        const front = instance.startsWith('F');
        const spin = pose.kind === 'available' ? (front ? pose.frontAngleRad : pose.rearAngleRad) : 0;
        const steer = pose.kind === 'available' && front ? pose.steerAngleRad : 0;
        const base = data.baseMatrix;
        child.matrix.fromArray(wheelAboutCenter(wheelCenterFor(instance), steer, data.motion === 'knuckle' ? 0 : spin, base));
        child.matrixWorldNeedsUpdate = true;
        data.appliedWheelKey = poseKey;
        this.wheelChildWrites += 1;
      }
    }
    this.wheelPoseKey = poseKey;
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
  /** Move the user camera and apply live LOD hysteresis. Review capture then pins its own LOD. */
  setReviewUserDistance(distanceM: number): void {
    if (!(distanceM > 0) || !Number.isFinite(distanceM)) throw new Error('用户视距必须大于 0。');
    const target = this.controls.target;
    this.camera.position.set(target.x + distanceM, target.y, target.z);
    this.controls.update();
    this.updateDetail();
  }

  async captureReviewFrame(options: {
    cameraId: string;
    expectedRequestId: string;
    expectedAssetHash: string;
    gitSha: string;
    surface?: ReviewShotSurface;
    stripePosition?: StripePosition;
  }): Promise<{record: ReviewCaptureRecord; rgba: Uint8Array; png: Uint8Array} | ReviewCaptureDiagnostic> {
    const shot = reviewCameraById(options.cameraId);
    const surface = options.surface ?? 'product-paint';
    const stripePosition = options.stripePosition ?? 0;
    const diagnostic = (status: 'NOT_RUN' | 'missing', reason: string): ReviewCaptureDiagnostic => ({
      status, kind: 'diagnostic', camera: shot.id, reason, requestId: this.book.vehicle?.requestId ?? null,
      assetHash: this.book.vehicle?.assetHash ?? null, imageSha256: null,
    });
    const contextEpoch = this.contextEpoch;
    const contextLost = () => this.contextEpoch !== contextEpoch || this.dom.dataset.webgl === 'lost' || this.renderer.getContext().isContextLost();
    const shell = this.bodyShellState();
    const generation = this.book.generation;
    const boundId = this.book.vehicle?.requestId ?? null;
    const before = reviewReadDecision({
      ...this.readInput(shell, generation, options.expectedRequestId, options.expectedAssetHash, contextLost()),
      stage: 'scene', rendered: false, triangles: 0, pixelBytes: 0, subjectPixels: 0,
    });
    if (!before.read) return diagnostic(before.status, before.reason);
    if (this.reviewCapturing) return diagnostic('missing', '上一帧取证仍在结束。');
    if (!/^[0-9a-f]{40}$/.test(options.gitSha)) return diagnostic('missing', '没有完整提交标识。');
    const live = readLivePerspective(this.camera, this.controls.target);
    const savedReview = this.paintReview.surface();
    const savedHiddenOwners = [...this.hiddenOwners];
    const savedHiddenWheels = [...this.hiddenWheels];
    const savedHood = this.hoodDeg;
    const savedReveal = this.revealBay;
    const savedWireframe = this.wireframe;
    const savedDetail = this.detailNear;
    const savedSelection = this.selected;
    const controlsEnabled = this.controls.enabled;
    this.reviewCapturing = true;
    this.renderer.setAnimationLoop(null);
    try {
      this.releaseInspection();
      this.highlight(null);
      this.controls.enabled = false;
      this.wireframe = false;
      this.applyWireframe();
      this.detailNear = captureDetailNear(shot);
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
      this.setHidden(shot.hideWheels ? ['wheels'] : [], []);
      this.detailDirty = true;
      this.applyDetail();
      this.designRoot.visible = false;
      if (shot.hoodDeg !== this.hoodDeg) this.setHood(shot.hoodDeg, shot.hoodDeg > 0.1);
      if (surface === 'product-paint') this.setReviewSurface('paint');
      else if (surface === 'matte-clay') this.setInspection('matte-clay');
      else this.setInspection(surface, stripePosition);
      const hideFurniture = surface === 'silhouette';
      this.setFurnitureHidden(true);
      const subject = this.readFrame();
      if (!subject) return diagnostic('missing', contextLost() ? 'WebGL 上下文已丢失。' : '画布尺寸不是 1280×720。');
      const subjectPixels = subjectPixelCount(subject.pixels);
      const subjectInfo = this.renderer.info.render;
      let image = subject;
      if (!hideFurniture) {
        this.setFurnitureHidden(false);
        const drawn = this.readFrame();
        if (!drawn) return diagnostic('missing', contextLost() ? 'WebGL 上下文已丢失。' : '画布尺寸不是 1280×720。');
        image = drawn;
      }
      const info = this.renderer.info.render;
      const after = reviewReadDecision({
        ...this.readInput(shell, generation, options.expectedRequestId, options.expectedAssetHash, contextLost()),
        stage: 'frame', rendered: true, triangles: subjectInfo.triangles, pixelBytes: subject.pixels.byteLength, subjectPixels,
      });
      if (!after.read) return diagnostic(after.status, after.reason);
      const imageSha256 = await sha256Hex(image.pixels);
      const png = encodeRgbaPng(image.pixels, image.width, image.height);
      const pngSha256 = await sha256Hex(png);
      if (contextLost()) return diagnostic('missing', 'WebGL 上下文已丢失。');
      if (this.disposed) return diagnostic('missing', '视图已关闭。');
      if (this.book.generation !== generation || this.book.phase !== 'shown' || this.book.vehicle?.requestId !== boundId) {
        return diagnostic('missing', '失败残帧不能冒充新的请求。');
      }
      const record: ReviewCaptureRecord = {
        status: 'captured', kind: 'frame', gitSha: options.gitSha, assetHash: options.expectedAssetHash,
        requestId: options.expectedRequestId, camera: shot.id, lightMode: shot.lightMode, surface,
        stripePosition: surface === 'stripes' ? stripePosition : null, gpu: gpuName(image.gl),
        canvas: {width: REVIEW_CANVAS.width, height: REVIEW_CANVAS.height, devicePixelRatio: REVIEW_CANVAS.devicePixelRatio},
        drawCalls: info.calls, triangles: info.triangles, imageSha256, pngSha256,
        imageEncoding: 'rgba8', hashNote: REVIEW_HASH_NOTE,
      };
      return {record, rgba: image.pixels, png};
    } finally {
      this.reviewCapturing = false;
      if (!this.disposed) {
        this.releaseInspection();
        this.setFurnitureHidden(false);
        this.setReviewSurface(savedReview);
        this.wireframe = savedWireframe;
        this.applyWireframe();
        this.detailNear = savedDetail;
        this.detailDirty = true;
        this.setHidden(savedHiddenOwners, savedHiddenWheels);
        this.applyDetail();
        this.setHood(savedHood, savedReveal);
        this.highlight(savedSelection);
        this.active = this.camera;
        restoreLivePerspective(this.camera, this.controls.target, live);
        this.controls.enabled = controlsEnabled;
        this.controls.update();
        this.resize();
        if (!this.sampling && !this.contextUnavailable) this.renderer.setAnimationLoop(() => this.frameOnce());
      }
    }
  }

  private placeContacts(enabled: boolean): void {
    this.contactsEnabled = enabled;
    this.syncContacts();
  }

  private syncContacts(): void {
    if (!this.contact.length) this.contact.push(...createWheelContacts([]));
    if (this.furnitureHidden) {
      for (const shadow of this.contact) shadow.visible = false;
      return;
    }
    const wheels = this.assembly?.root.getObjectByName('wheels') ?? null;
    applyWheelContactVisibility(this.contact, this.scene, wheels, this.hiddenOwners, this.hiddenWheels, this.contactsEnabled);
  }

  private setFurnitureHidden(hidden: boolean): void {
    this.furnitureHidden = hidden;
    this.grid.visible = !hidden;
    this.axes.visible = !hidden;
    this.syncContacts();
  }

  private bodyShellState(): {visible: boolean; otherPartsOnly: boolean} {
    if (!this.assembly || this.book.phase !== 'shown' || this.book.vehicle?.object !== 'body') return {visible: false, otherPartsOnly: false};
    let visible = false;
    let other = false;
    for (const owner of this.assembly.root.children) {
      if (this.hiddenOwners.has(owner.name) || !owner.visible) continue;
      for (const child of owner.children) {
        if (!(child instanceof THREE.Mesh) || !child.visible) continue;
        const count = child.geometry.getAttribute('position')?.count ?? 0;
        if (count <= 0) continue;
        if (child.userData.component === 'body-shell') visible = true;
        else other = true;
      }
    }
    return {visible, otherPartsOnly: !visible && other};
  }

  private readInput(
    shell: {visible: boolean; otherPartsOnly: boolean},
    generation: number,
    expectedRequestId: string,
    expectedAssetHash: string,
    lost: boolean,
  ): Omit<ReviewReadInput, 'stage' | 'rendered' | 'triangles' | 'pixelBytes' | 'subjectPixels'> {
    const vehicle = this.book.vehicle;
    return {
      webglAvailable: true,
      packageLoaded: this.book.phase === 'shown' && !!this.assembly && !!vehicle,
      wholeVehicle: this.book.phase === 'shown' && vehicle?.object === 'body',
      bodyShellVisible: shell.visible,
      otherPartsOnly: shell.otherPartsOnly,
      loading: this.book.phase === 'loading',
      requestId: vehicle?.requestId ?? null,
      expectedRequestId,
      assetHash: vehicle?.assetHash ?? null,
      expectedAssetHash,
      contextLost: lost,
      frameGeneration: this.book.generation,
      readGeneration: generation,
    };
  }

  private readFrame(): {pixels: Uint8Array; width: number; height: number; gl: WebGLRenderingContext | WebGL2RenderingContext} | null {
    const gl = this.renderer.getContext();
    if (this.dom.dataset.webgl === 'lost' || gl.isContextLost()) return null;
    this.renderer.clear();
    this.renderer.render(this.scene, this.active);
    if (gl.isContextLost()) return null;
    const width = gl.drawingBufferWidth;
    const height = gl.drawingBufferHeight;
    if (width !== REVIEW_CANVAS.width || height !== REVIEW_CANVAS.height) return null;
    const pixels = new Uint8Array(width * height * 4);
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    return {pixels, width, height, gl};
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

  private applyLamps(): void {
    if (!this.assembly) return;
    for (const owner of this.assembly.root.children) for (const child of owner.children) {
      if (!(child instanceof THREE.Mesh) || Array.isArray(child.material)) continue;
      applyLampDisplay(child.material, String(child.userData.materialPart ?? ''), this.lampsLit);
    }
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
    if (!material || Array.isArray(material)) return;
    captureSelectionLook(material as THREE.Material);
    applySelectionHighlight(material as THREE.Material);
  }

  private restore(object: THREE.Object3D | null): void {
    const material = object && 'material' in object ? object.material : null;
    if (!material || Array.isArray(material)) return;
    restoreSelectionLook(material as THREE.Material);
  }

  private restoreAutoFit(): void {
    if (this.autoFit) return;
    // Consume pending OrbitControls movement before applying the fitted pose.
    const damping = this.controls.enableDamping;
    this.controls.enableDamping = false;
    this.controls.update();
    this.controls.enableDamping = damping;
    this.autoFit = true;
  }

  private fit(packet: NativeDisplayPacket): void {
    this.fittedFor = packet.object;
    this.fittedMode = packet.mode;
    this.fitBounds = packet.boundsM;
    this.fitPoints = studioVisibleFitPoints(packet);
    this.applyFit(this.fitBounds, this.fitPoints);
  }

  private applyFit(bounds: StudioFitBounds, points: Float64Array | null): void {
    const pose = studioFitPose(bounds, this.camera.aspect, this.camera.fov, points ?? undefined);
    this.controls.target.set(...pose.target);
    this.camera.position.set(...pose.position);
    this.camera.near = pose.near;
    this.camera.far = pose.far;
    this.camera.zoom = 1;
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
    this.detailScanCalls += 1;
    const distanceM = this.camera.position.distanceTo(this.controls.target);
    const nextNear = liveDetailNear(this.detailNear, projectedDetailDistance(distanceM, this.renderer.domElement.height, this.camera.fov, this.camera.zoom));
    if (!detailScanNeeded(this.detailDirty, this.detailNear, nextNear)) {
      this.detailScanSkips += 1;
      return;
    }
    this.detailNear = nextNear;
    this.applyDetail();
  }

  private applyDetail(): void {
    if (!this.assembly) return;
    for (const owner of this.assembly.root.children) for (const child of owner.children) {
      this.detailChildVisits += 1;
      if (child.userData.detail !== 'near') continue;
      const instance = String(child.userData.instance ?? '');
      const hiddenWheel = owner.name === 'wheels' && this.hiddenWheels.has(instance);
      child.visible = this.detailNear && !hiddenWheel && !this.hiddenOwners.has(owner.name);
    }
    this.detailDirty = false;
  }
}

export {STRIPE_POSITIONS};
export type {StripePosition, DisplayGroupId};
