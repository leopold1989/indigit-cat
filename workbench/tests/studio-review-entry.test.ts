import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn, spawnSync} from 'node:child_process';
import {mkdtemp, mkdir, readdir, readFile, rm, writeFile} from 'node:fs/promises';
import {inflateSync} from 'node:zlib';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import * as THREE from 'three';
import {validateStudioPose} from '../studio-service.mjs';
import {displayHash, readNativeDisplay} from '../src/display-loader.ts';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {CLAY_COLOR, PaintReview, STRIPE_FRAGMENT, STRIPE_POSITIONS, STRIPE_VERTEX, applyReviewFinish, assembleStudio, createInspectionHold, disposeAssembly, reflectionStripeCoordinate} from '../src/studio-assemble.ts';
import {hoodMatrix} from '../src/studio-motion.ts';
import {beginPackageChange, cancelPackageChange, commitShownVehicle, emptyAdmission, encodeRgbaPng, notePartAdmission, PRODUCT_LIGHTS, PRODUCT_VIEW_DEFAULTS, REVIEW_BASELINE_COMMIT, REVIEW_CAMERAS, REVIEW_CANVAS, REVIEW_CAPTURE_COMMAND, REVIEW_CAPTURE_REQUEST, REVIEW_HASH_NOTE, REVIEW_LIGHT_MODES, REVIEW_PACKAGE_NAMES, REVIEW_REPLAY_COMMANDS, REVIEW_TARGET, captureDetailNear, liveDetailNear, readLivePerspective, requiredReviewShots, restoreLivePerspective, reviewCameraById, reviewReadDecision, subjectPixelCount, surfaceFromKey, writeReviewCamera} from '../src/studio-view.ts';
import {acceptPostedFrame, captureSession, heroLodAgreement, identifyCompiled, identifyPackage, matchExpectedFrame, readBackFrame, summarizeCaptureHandoff, verifiedFrameName} from './studio-review-capture.mjs';
import {BASELINE_CANVAS, BASELINE_LIGHTS, BASELINE_REQUEST, BASELINE_REVIEW_CAMERAS, assessBaselineModule, encodeReviewPng} from './studio-review-baseline-adapter.mjs';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

function batch(over: Partial<DisplayBatch> & Pick<DisplayBatch, 'materialClass' | 'rgba'>): DisplayBatch {
  return {
    nativeMaterial: over.nativeMaterial ?? null,
    component: over.component ?? 'trim',
    canonicalPart: over.canonicalPart ?? 'aeroTrim',
    owner: over.owner ?? 'aeroTrim',
    instance: over.instance ?? '',
    source: 'src/model_studio.cpp#trim',
    primitive: 'triangles',
    glPrimitive: 4,
    visible: true,
    vertexStart: 0,
    vertexCount: 3,
    indexStart: 0,
    indexCount: 3,
    matrix: identity,
    specular: [0.2, 0.2, 0.2, 1],
    shininess: 40,
    lighting: true,
    blend: false,
    lineWidth: 1,
    pointSize: 1,
    positions: [0, 0, 0, 1, 0, 0, 0, 1, 0],
    normals: [0, 0, 1, 0, 0, 1, 0, 0, 1],
    indices: [0, 1, 2],
    ...over,
  };
}

function packet(batches: DisplayBatch[], appearance: 'A' | 'B' = 'A'): NativeDisplayPacket {
  return {batches, appearance, presentation: 'design'} as unknown as NativeDisplayPacket;
}

test('product camera and lights stay off the review list', () => {
  assert.equal(PRODUCT_VIEW_DEFAULTS.fovDeg, 40);
  assert.deepEqual(PRODUCT_VIEW_DEFAULTS.position, [5.2, -3.4, 2.2]);
  assert.deepEqual(PRODUCT_VIEW_DEFAULTS.target, [0.4, 0, 0.7]);
  assert.equal(PRODUCT_VIEW_DEFAULTS.review, 'paint');
  assert.equal(PRODUCT_VIEW_DEFAULTS.inspection, 'off');
  assert.deepEqual(REVIEW_LIGHT_MODES, ['studio-default']);
  assert.equal(PRODUCT_LIGHTS.mode, 'studio-default');
  assert.deepEqual(PRODUCT_LIGHTS.roof.position, [0.4, -0.2, 8]);
  assert.equal(REVIEW_CANVAS.width, 1280);
  assert.equal(REVIEW_CANVAS.height, 720);
  assert.equal(REVIEW_CANVAS.devicePixelRatio, 1);
  assert.equal(REVIEW_CANVAS.fovDeg, 28);
  assert.deepEqual(REVIEW_TARGET, [0, 0, 0.71]);
  assert.notEqual(REVIEW_CAMERAS[0]?.fovDeg, PRODUCT_VIEW_DEFAULTS.fovDeg);
  const frozen = JSON.stringify(PRODUCT_VIEW_DEFAULTS);
  JSON.stringify(REVIEW_CAMERAS);
  assert.equal(JSON.stringify(PRODUCT_VIEW_DEFAULTS), frozen);
});

test('review cameras are machine-readable and keep the two projections apart', () => {
  const hero = reviewCameraById('hero');
  const wheel = reviewCameraById('wheel');
  const lamp = reviewCameraById('lamp');
  const roof = reviewCameraById('roof');
  const hidden = reviewCameraById('hidden');
  assert.deepEqual(hero.position, [4.95, -4.85, 2.32]);
  assert.deepEqual(hero.target, [0, 0, 0.71]);
  assert.deepEqual(reviewCameraById('side').position, [0, -7.2, 0.86]);
  assert.deepEqual(reviewCameraById('rear').position, [-4.95, 4.85, 2.32]);
  assert.deepEqual(reviewCameraById('front').position, [6, 0, 1.1]);
  assert.deepEqual(wheel.position, [1.68, -2.18, 0.54]);
  assert.deepEqual(wheel.target, [1.4, -0.85, 0.4]);
  assert.deepEqual(lamp.target, [2.32, -0.54, 0.73]);
  assert.deepEqual(roof.target, [-0.82, -0.6, 1.1]);
  assert.deepEqual(hidden.position, [3.2, -4.75, 1.95]);
  assert.equal(hidden.hideWheels, true);
  assert.equal(hero.hideWheels, false);
  const orbits = REVIEW_CAMERAS.filter(camera => camera.id.startsWith('orbit-'));
  assert.equal(orbits.length, 36);
  assert.equal(orbits[0]?.id, 'orbit-000');
  assert.equal(orbits[35]?.id, 'orbit-350');
  assert.ok(Math.abs((orbits[0]?.position[0] ?? 0) - 7.2) < 1e-12);
  assert.ok(Math.abs(orbits[9]?.position[0] ?? 1) < 1e-12);
  assert.ok(Math.abs((orbits[9]?.position[1] ?? 0) - 7.2) < 1e-12);
  assert.equal(orbits[9]?.position[2], 1.52);
  const ortho = REVIEW_CAMERAS.filter(camera => camera.group === 'orthographic');
  assert.deepEqual(ortho.map(camera => camera.id), ['ortho-front', 'ortho-rear', 'ortho-side', 'ortho-top', 'ortho-hood-0', 'ortho-hood-32', 'ortho-hood-65']);
  assert.deepEqual(ortho.map(camera => camera.hoodDeg), [0, 0, 0, 0, 0, 32, 65]);
  assert.ok(REVIEW_CAMERAS.filter(camera => camera.group === 'perspective').every(camera => camera.projection === 'perspective'));
  assert.ok(ortho.every(camera => camera.projection === 'orthographic' && camera.fovDeg === null));
  assert.equal(JSON.parse(JSON.stringify(REVIEW_CAMERAS)).some((camera: {geometryHash?: string}) => 'geometryHash' in camera), false);
  assert.throws(() => reviewCameraById('missing'), /未知复核镜头/);
  const perspective = new THREE.PerspectiveCamera();
  const orthographic = new THREE.OrthographicCamera(-1, 1, 1, -1);
  assert.throws(() => writeReviewCamera(orthographic, new THREE.Vector3(), hero, 1280 / 720), /透视镜头不能写进正交相机/);
  assert.throws(() => writeReviewCamera(perspective, new THREE.Vector3(), reviewCameraById('ortho-side'), 1280 / 720), /正交镜头不能写进透视相机/);
  writeReviewCamera(orthographic, new THREE.Vector3(), reviewCameraById('ortho-side'), 1280 / 720);
  assert.equal(orthographic.isOrthographicCamera, true);
  assert.equal(perspective.isPerspectiveCamera, true);
  assert.ok(orthographic.top > 1 && orthographic.right > orthographic.top);
});

test('a review hold gives the product camera back', () => {
  const camera = new THREE.PerspectiveCamera(40, 1.5, 0.05, 500);
  const target = new THREE.Vector3(0.4, 0, 0.7);
  camera.position.set(5.2, -3.4, 2.2);
  camera.lookAt(target);
  const live = readLivePerspective(camera, target);
  writeReviewCamera(camera, target, reviewCameraById('hero'), 1280 / 720);
  assert.equal(camera.fov, 28);
  assert.ok(Math.abs(camera.position.x - 4.95) < 1e-9);
  restoreLivePerspective(camera, target, live);
  assert.equal(camera.fov, 40);
  assert.ok(Math.abs(camera.position.x - 5.2) < 1e-9);
  assert.ok(Math.abs(target.x - 0.4) < 1e-9);
  assert.equal(PRODUCT_VIEW_DEFAULTS.fovDeg, 40);
});

test('paint and clay restore isolation across reload, appearance, hood and I4', () => {
  const paint = batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1]});
  const glass = batch({component: 'glass', canonicalPart: 'cabin', owner: 'body', materialClass: 'native-fixed', rgba: [0.09, 0.16, 0.21, 0.9], blend: true});
  const authored = packet([paint, glass], 'A');
  const review = new PaintReview();
  assert.equal(review.surface(), 'paint');
  const first = assembleStudio(authored);
  const paintMaterial = first.materials[0];
  const glassMaterial = first.materials[1];
  assert.ok(paintMaterial instanceof THREE.MeshPhysicalMaterial);
  assert.equal(paintMaterial.userData.appearance, 'A');
  const paintHex = paintMaterial.color.getHex();
  const glassHex = glassMaterial?.color.getHex();
  assert.notEqual(paintHex, CLAY_COLOR);
  paintMaterial.wireframe = true;
  paintMaterial.emissive.setHex(0x51d4d0);
  paintMaterial.emissiveIntensity = 0.55;
  review.setSurface('clay');
  review.apply(first.materials);
  assert.equal(paintMaterial.color.getHex(), CLAY_COLOR);
  assert.equal(paintMaterial.metalness, 0);
  assert.equal(paintMaterial.clearcoat, 0);
  assert.equal(paintMaterial.opacity, 1);
  assert.equal(paintMaterial.wireframe, true);
  assert.equal(paintMaterial.emissive.getHex(), 0x51d4d0);
  assert.equal(glassMaterial?.color.getHex(), glassHex);
  assert.equal(paint.rgba[0], 0.58);
  review.setSurface('paint');
  review.apply(first.materials);
  assert.equal(paintMaterial.color.getHex(), paintHex);
  assert.ok(paintMaterial.clearcoat > 0);
  assert.equal(paintMaterial.opacity, 1);
  assert.equal(paintMaterial.transparent, false);
  assert.equal(paintMaterial.wireframe, true);
  assert.equal(paintMaterial.emissive.getHex(), 0x51d4d0);
  assert.equal(review.surface(), 'paint');
  review.setSurface('clay');
  let disposed = 0;
  paintMaterial.addEventListener('dispose', () => { disposed += 1; });
  disposeAssembly(first);
  assert.equal(disposed, 1);
  const reloaded = assembleStudio(authored);
  const reloadedPaint = reloaded.materials[0];
  assert.ok(reloadedPaint instanceof THREE.MeshPhysicalMaterial);
  assert.equal(reloadedPaint.color.getHex(), paintHex);
  assert.notEqual(reloadedPaint.color.getHex(), CLAY_COLOR);
  review.apply(reloaded.materials);
  assert.equal(reloadedPaint.color.getHex(), CLAY_COLOR);
  assert.equal(paint.rgba[0], 0.58);
  review.setSurface('paint');
  review.apply(reloaded.materials);
  assert.equal(reloadedPaint.color.getHex(), paintHex);
  disposeAssembly(reloaded);

  const alternate = batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.22, 0.38, 0.58, 1]});
  const sideB = assembleStudio(packet([alternate], 'B'));
  const sideA = assembleStudio(authored);
  const colorA = (sideA.materials[0] as THREE.MeshPhysicalMaterial).color.getHex();
  const colorB = (sideB.materials[0] as THREE.MeshPhysicalMaterial).color.getHex();
  assert.notEqual(colorA, colorB);
  assert.equal(sideB.materials[0]?.userData.appearance, 'B');
  const both = new PaintReview();
  both.setSurface('clay');
  both.apply(sideA.materials);
  both.apply(sideB.materials);
  both.setSurface('paint');
  both.apply(sideA.materials);
  both.apply(sideB.materials);
  assert.equal((sideA.materials[0] as THREE.MeshPhysicalMaterial).color.getHex(), colorA);
  assert.equal((sideB.materials[0] as THREE.MeshPhysicalMaterial).color.getHex(), colorB);
  disposeAssembly(sideA);
  disposeAssembly(sideB);

  const hood = batch({component: 'hood', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1], matrix: hoodMatrix(32)});
  const opened = assembleStudio(packet([hood]));
  const hoodObject = opened.root.getObjectByName('hood');
  const before = hoodObject?.matrix.toArray();
  applyReviewFinish(opened.materials[0]!, 'clay');
  applyReviewFinish(opened.materials[0]!, 'paint');
  assert.deepEqual(hoodObject?.matrix.toArray(), before);
  disposeAssembly(opened);

  const engine = batch({component: 'engine-static', canonicalPart: 'engine', owner: 'engine', materialClass: 'native-fixed', rgba: [0.31, 0.33, 0.29, 1], source: 'src/model_studio.cpp#engine-static'});
  const i4 = assembleStudio(packet([engine]));
  const engineHex = i4.materials[0]?.color.getHex();
  const i4Review = new PaintReview();
  i4Review.setSurface('clay');
  i4Review.apply(i4.materials);
  assert.equal(i4.materials[0]?.color.getHex(), engineHex);
  assert.notEqual(engineHex, CLAY_COLOR);
  assert.equal(i4Review.surface(), 'clay');
  disposeAssembly(i4);
  assert.equal(surfaceFromKey('paint', 'ArrowRight'), 'clay');
  assert.equal(surfaceFromKey('clay', 'ArrowLeft'), 'paint');
  assert.equal(surfaceFromKey('paint', ' '), null);
  assert.throws(() => new PaintReview().setSurface('gloss' as 'paint'), /未知表面评审/);
});

test('inspection stripes share a reflection coordinate and release their materials', () => {
  const view = [0.2, -0.4, 0.8] as const;
  const bands = STRIPE_POSITIONS.map(position => reflectionStripeCoordinate([0, 0, 1], view, position));
  assert.equal(new Set(bands).size, 3);
  assert.equal(reflectionStripeCoordinate([0, 0, 1], view, 0), reflectionStripeCoordinate([0, 0, 1], view, 0));
  assert.notEqual(reflectionStripeCoordinate([0, 0, 1], [0, -1, 0.2], 0), reflectionStripeCoordinate([0, 0, 1], [1, 0, 0.2], 0));
  let broke = false;
  const base = reflectionStripeCoordinate([0, 0, 1], view, 0);
  for (let i = 1; i <= 12; i++) {
    const tilted = reflectionStripeCoordinate([i / 12, 0, 1], view, 0);
    if ((base >= 0.5) !== (tilted >= 0.5)) broke = true;
  }
  assert.equal(broke, true);
  assert.throws(() => reflectionStripeCoordinate([0, 0, 1], view, 4), /条纹位置/);
  assert.equal(STRIPE_VERTEX.includes('gl_FragCoord'), false);
  assert.equal(STRIPE_FRAGMENT.includes('gl_FragCoord'), false);
  assert.equal(STRIPE_VERTEX.includes('reflect(-viewDirection, worldNormal)'), true);
  assert.equal(STRIPE_FRAGMENT.includes('vReflect.x * 6.0 + stripePosition / 3.0'), true);

  const stripes = createInspectionHold('stripes');
  assert.equal(stripes.materials.length, 3);
  const disposed: string[] = [];
  for (const material of stripes.materials) material.addEventListener('dispose', () => disposed.push(String(material.userData.stripePosition)));
  assert.equal((stripes.materialFor(1) as THREE.ShaderMaterial).uniforms.stripePosition?.value, 1);
  stripes.release();
  stripes.release();
  assert.deepEqual(disposed, ['0', '1', '2']);
  assert.throws(() => stripes.materialFor(0), /已释放/);

  const silhouette = createInspectionHold('silhouette');
  const black = silhouette.materials[0];
  assert.ok(black instanceof THREE.MeshBasicMaterial);
  assert.equal(black.color.getHex(), 0x000000);
  let silhouetteDisposed = 0;
  black.addEventListener('dispose', () => { silhouetteDisposed += 1; });
  silhouette.release();
  assert.equal(silhouetteDisposed, 1);

  const clay = createInspectionHold('matte-clay');
  const matte = clay.materials[0];
  assert.ok(matte instanceof THREE.MeshStandardMaterial);
  assert.equal(matte.color.getHex(), CLAY_COLOR);
  assert.equal(matte.metalness, 0);
  assert.equal(matte.roughness, 1);
  const product = new THREE.MeshPhysicalMaterial({color: 0x112233});
  assert.notEqual(matte.uuid, product.uuid);
  let clayDisposed = 0;
  matte.addEventListener('dispose', () => { clayDisposed += 1; });
  clay.release();
  assert.equal(clayDisposed, 1);
  product.dispose();
});

test('a canvas read waits for a rendered whole vehicle from this request', () => {
  const ready = {
    webglAvailable: true, packageLoaded: true, wholeVehicle: true, bodyShellVisible: true, otherPartsOnly: false,
    loading: false, rendered: true, stage: 'frame' as const, triangles: 3,
    requestId: 'a'.repeat(64), expectedRequestId: 'a'.repeat(64),
    assetHash: 'b'.repeat(64), expectedAssetHash: 'b'.repeat(64),
    contextLost: false, pixelBytes: 16, subjectPixels: 4, frameGeneration: 2, readGeneration: 2,
  };
  assert.deepEqual(reviewReadDecision(ready), {read: true});
  assert.equal(reviewReadDecision({...ready, webglAvailable: false}).status, 'NOT_RUN');
  assert.equal(reviewReadDecision({...ready, packageLoaded: false}).reason.includes('显示包'), true);
  assert.equal(reviewReadDecision({...ready, bodyShellVisible: false, otherPartsOnly: false}).reason.includes('没有车身'), true);
  assert.equal(reviewReadDecision({...ready, bodyShellVisible: false, otherPartsOnly: true}).reason.includes('其他部件'), true);
  assert.equal(reviewReadDecision({...ready, wholeVehicle: false}).reason.includes('整车'), true);
  assert.equal(reviewReadDecision({...ready, loading: true}).reason.includes('载入'), true);
  assert.equal(reviewReadDecision({...ready, readGeneration: 1}).reason.includes('残帧'), true);
  assert.equal(reviewReadDecision({...ready, triangles: 0}).reason.includes('绘制'), true);
  assert.equal(reviewReadDecision({...ready, expectedRequestId: 'c'.repeat(64)}).reason.includes('这一次请求'), true);
  assert.equal(reviewReadDecision({...ready, expectedAssetHash: 'd'.repeat(64)}).reason.includes('这一次请求'), true);
  assert.equal(reviewReadDecision({...ready, contextLost: true}).reason.includes('上下文'), true);
  assert.equal(reviewReadDecision({...ready, rendered: false}).reason.includes('渲染'), true);
  assert.equal(reviewReadDecision({...ready, subjectPixels: 0}).reason.includes('为空'), true);
  assert.equal(reviewReadDecision({...ready, stage: 'scene', rendered: false, triangles: 0, subjectPixels: 0, pixelBytes: 0}).read, true);
  assert.equal(subjectPixelCount(new Uint8Array([1, 2, 3, 255, 1, 2, 3, 255])), 0);
  assert.equal(subjectPixelCount(new Uint8Array([1, 2, 3, 255, 9, 2, 3, 255])), 1);
  const background = [8, 12, 16, 255];
  const grid = [20, 40, 60, 255];
  const car = [200, 180, 160, 255];
  const image = new Uint8Array([...background, ...grid, ...car]);
  const furniture = new Uint8Array([...background, ...grid, ...background]);
  assert.equal(subjectPixelCount(image), 2);
  assert.equal(subjectPixelCount(image, furniture), 1);
  const shots = requiredReviewShots('HEAD');
  assert.equal(shots.length, 15);
  assert.equal(shots.filter(shot => shot.commit === REVIEW_BASELINE_COMMIT && shot.surface === 'product-paint').length, 4);
  assert.deepEqual(shots.filter(shot => shot.commit === 'HEAD' && shot.surface === 'matte-clay').map(shot => shot.camera), ['hero', 'wheel', 'roof', 'hidden']);
  assert.deepEqual(shots.filter(shot => shot.surface === 'stripes').map(shot => shot.stripePosition), [0, 1, 2]);
  assert.equal(shots.every(shot => shot.lightMode === 'studio-default'), true);
  assert.deepEqual(validateStudioPose({...REVIEW_CAPTURE_REQUEST}), {...REVIEW_CAPTURE_REQUEST});
  assert.deepEqual(REVIEW_REPLAY_COMMANDS.at(-1), 'node --test tests/studio-review-entry.test.ts');
  assert.equal(REVIEW_CAPTURE_COMMAND, 'node tests/studio-review-capture.mjs');
  assert.equal(REVIEW_REPLAY_COMMANDS.includes(REVIEW_CAPTURE_COMMAND), false);
  assert.match(REVIEW_HASH_NOTE, /imageSha256/);
  assert.match(REVIEW_HASH_NOTE, /pngSha256/);
});

test('hood, phase, reload, failure and I4 keep the whole-vehicle identity', () => {
  const bodyA = {requestId: 'a'.repeat(64), assetHash: 'b'.repeat(64), object: 'body' as const};
  const bodyC = {requestId: '1'.repeat(64), assetHash: '2'.repeat(64), object: 'body' as const};
  const engine = {requestId: 'e'.repeat(64), assetHash: 'f'.repeat(64), object: 'engine' as const};
  let book = commitShownVehicle(beginPackageChange(emptyAdmission()), engine);
  assert.equal(book.vehicle?.object, 'engine');
  assert.equal(book.phase, 'shown');
  book = beginPackageChange(book);
  assert.equal(book.phase, 'loading');
  const during = book.generation;
  book = commitShownVehicle(book, bodyA);
  assert.equal(book.vehicle?.object, 'body');
  assert.equal(book.vehicle?.requestId, bodyA.requestId);
  assert.notEqual(book.generation, during);
  assert.equal(book.parts.length, 0);
  const vehicleId = book.vehicle?.requestId;
  book = notePartAdmission(book, {requestId: 'c'.repeat(64), assetHash: 'd'.repeat(64), component: 'hood-supports'});
  book = notePartAdmission(book, {requestId: '9'.repeat(64), assetHash: '8'.repeat(64), component: 'engine-moving'});
  assert.equal(book.vehicle?.requestId, vehicleId);
  assert.deepEqual(book.parts.map(part => part.component), ['hood-supports', 'engine-moving']);
  assert.notEqual(book.parts[0]?.requestId, vehicleId);
  const savedId = book.vehicle?.requestId;
  const failed = cancelPackageChange(beginPackageChange(book));
  assert.equal(failed.phase, 'shown');
  assert.equal(failed.vehicle?.requestId, savedId);
  assert.notEqual(failed.generation, book.generation);
  const reloaded = commitShownVehicle(beginPackageChange(failed), bodyC);
  assert.equal(reloaded.vehicle?.requestId, bodyC.requestId);
  assert.equal(reloaded.parts.length, 0);
  assert.equal(notePartAdmission(beginPackageChange(reloaded), {requestId: '7'.repeat(64), assetHash: '6'.repeat(64), component: 'hood-supports'}).vehicle?.requestId, bodyC.requestId);
  assert.equal(notePartAdmission({...reloaded, phase: 'loading'}, {requestId: '7'.repeat(64), assetHash: '6'.repeat(64), component: 'hood-supports'}).parts.length, 0);
});

test('png bytes and raw rgba bytes do not share a hash', () => {
  const rgba = new Uint8Array([10, 20, 30, 255, 40, 50, 60, 255, 70, 80, 90, 255, 1, 2, 3, 255]);
  const png = encodeRgbaPng(rgba, 2, 2);
  assert.deepEqual([...png.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10]);
  const view = new DataView(png.buffer, png.byteOffset, png.byteLength);
  assert.equal(view.getUint32(16), 2);
  assert.equal(view.getUint32(20), 2);
  let offset = 8;
  const idat = [];
  while (offset + 12 <= png.length) {
    const length = view.getUint32(offset);
    const type = String.fromCharCode(png[offset + 4] ?? 0, png[offset + 5] ?? 0, png[offset + 6] ?? 0, png[offset + 7] ?? 0);
    const data = png.subarray(offset + 8, offset + 8 + length);
    if (type === 'IDAT') idat.push(data);
    offset += 12 + length;
    if (type === 'IEND') break;
  }
  const compressed = new Uint8Array(idat.reduce((sum, part) => sum + part.length, 0));
  let cursor = 0;
  for (const part of idat) { compressed.set(part, cursor); cursor += part.length; }
  const raw = inflateSync(compressed);
  assert.equal(raw[0], 0);
  assert.equal(raw[9], 0);
  assert.deepEqual([...raw.subarray(1, 9)], [...rgba.subarray(8, 16)]);
  assert.deepEqual([...raw.subarray(10, 18)], [...rgba.subarray(0, 8)]);
  const rgbaHash = createHash('sha256').update(rgba).digest('hex');
  const pngHash = createHash('sha256').update(png).digest('hex');
  assert.notEqual(rgbaHash, pngHash);
  assert.match(REVIEW_HASH_NOTE, /左下原点/);
});

test('the capture entry distinguishes builds and pins hero detail', async () => {
  const rootDir = await mkdtemp(path.join(tmpdir(), 'gt405-s02-entry-'));
  try {
    const baseline = path.join(rootDir, 'baseline');
    const candidate = path.join(rootDir, 'candidate');
    const evidence = path.join(rootDir, 'out');
    await mkdir(baseline);
    await mkdir(candidate);
    for (const name of ['studio-view.js', 'studio-main.js', 'studio-assemble.js']) {
      await writeFile(path.join(baseline, name), 'baseline ' + name);
      await writeFile(path.join(candidate, name), 'candidate ' + name);
    }
    const baselineSha = REVIEW_BASELINE_COMMIT;
    const candidateSha = 'a'.repeat(40);
    const loadedBaseline = await identifyCompiled(baseline, baselineSha);
    const loadedCandidate = await identifyCompiled(candidate, candidateSha);
    assert.equal(loadedBaseline.commit, baselineSha);
    assert.equal(loadedCandidate.commit.length, 40);
    assert.notEqual(loadedBaseline.files['studio-view.js'], loadedCandidate.files['studio-view.js']);
    const packageA = path.join(rootDir, 'package-a');
    const packageB = path.join(rootDir, 'package-b');
    await mkdir(packageA);
    await mkdir(packageB);
    await writeFile(path.join(packageA, 'display.json'), '{"sourceInputSha256":"aa"}');
    await writeFile(path.join(packageA, 'display.bin'), 'alpha');
    await writeFile(path.join(packageB, 'display.json'), '{"sourceInputSha256":"bb"}');
    await writeFile(path.join(packageB, 'display.bin'), 'beta');
    const first = await identifyPackage(packageA);
    const second = await identifyPackage(packageB);
    assert.equal(first.status, 'unreadable');
    assert.equal(second.status, 'unreadable');
    assert.notEqual(first.binarySha256, second.binarySha256);
    const lod = heroLodAgreement();
    assert.equal(lod.agree, true);
    assert.equal(lod.liveDiffers, true);
    assert.equal(lod.reviewShowsTread, true);
    assert.equal(lod.liveFarShowsTread, false);
    assert.equal(lod.liveNearShowsTread, true);
    assert.equal(captureDetailNear(reviewCameraById('hero')), true);
    assert.equal(liveDetailNear(true, 9), false);
    assert.equal(liveDetailNear(false, 5), true);
    const run = spawnSync(process.execPath, [
      'tests/studio-review-capture.mjs', '--evidence', evidence, '--no-export',
      '--baseline-dist', baseline, '--candidate-dist', candidate, '--candidate-sha', candidateSha,
    ], {cwd: path.join(repo, 'workbench'), encoding: 'utf8'});
    assert.equal(run.status, 0, run.stderr + run.stdout);
    const report = JSON.parse(await readFile(path.join(evidence, 'review-capture.json'), 'utf8')) as {
      distinguished: boolean; webgl: string; realCapture: boolean; hashNote: string; stage: string;
      sources: {
        candidate: {commit: string; files: Record<string, string>; servedDirectory: string; httpRoute: string};
        baseline: {commit: string; files: Record<string, string>; servedDirectory: string; httpRoute: string};
        package: {status: string; imageSource: boolean; loadedByPage: boolean};
        rendered: {status: string; imageSource: boolean};
      };
      lod: {offline: {agree: boolean; liveDiffers: boolean}; gpu: string};
      frames: {status: string; imageSha256: string | null; pngSha256: string | null}[];
    };
    assert.equal(report.distinguished, true);
    assert.equal(report.stage, candidateSha);
    assert.equal(report.sources.baseline.commit, baselineSha);
    assert.notEqual(report.sources.candidate.files['studio-view.js'], report.sources.baseline.files['studio-view.js']);
    assert.equal(report.sources.package.status, 'not-provided');
    assert.equal(report.sources.package.imageSource, false);
    assert.equal(report.sources.package.loadedByPage, false);
    assert.equal(report.sources.rendered.status, 'not-rendered');
    assert.equal(report.sources.rendered.imageSource, false);
    assert.equal(report.realCapture, false);
    assert.equal(report.sources.candidate.servedDirectory, 'candidate-dist');
    assert.equal(report.sources.candidate.httpRoute, '/dist/');
    assert.equal(report.sources.baseline.servedDirectory, 'baseline-dist');
    assert.equal(report.sources.baseline.httpRoute, '/baseline-dist/');
    assert.equal(report.lod.offline.agree, true);
    assert.equal(report.lod.offline.liveDiffers, true);
    assert.equal(report.lod.gpu, 'NOT_RUN');
    assert.equal(report.webgl, 'NOT_RUN');
    assert.equal(report.frames.every(frame => frame.status === 'NOT_RUN' && frame.imageSha256 === null && frame.pngSha256 === null), true);
    assert.equal((await readdir(evidence)).includes('frames'), false);
    assert.match(report.hashNote, /PNG/);
    assert.equal(JSON.stringify(report).includes(repo), false);
  } finally {
    await rm(rootDir, {recursive: true, force: true});
  }
});

test('real studio service loads the native package and the base body without reading a canvas', {timeout: 180000}, async () => {
  const git = spawnSync('git', ['rev-parse', 'HEAD'], {cwd: repo, encoding: 'utf8'});
  const stage = git.status === 0 ? git.stdout.trim() : 'HEAD';
  const npm = spawnSync('npm', ['-v'], {encoding: 'utf8'});
  const report: {
    kind: 'gt405-s02-review-entry';
    webgl: 'NOT_RUN' | 'captured';
    stage: string;
    frames: {status: string; imageSha256: string | null; pngSha256?: string | null; rgbaFile?: string; pngFile?: string}[];
    cameras: typeof REVIEW_CAMERAS;
    replay: readonly string[];
    capture: readonly string[];
    request: typeof REVIEW_CAPTURE_REQUEST;
    packages: {name: string; status: string; assetHash: string | null; surface: string | null; reason: string}[];
    cameraListSha256: string;
    node: string;
    npm: string;
  } = {
    kind: 'gt405-s02-review-entry',
    webgl: 'NOT_RUN',
    stage,
    frames: [],
    cameras: REVIEW_CAMERAS,
    replay: REVIEW_REPLAY_COMMANDS,
    capture: ['cd workbench', ...REVIEW_REPLAY_COMMANDS.slice(1, 3), REVIEW_CAPTURE_COMMAND],
    request: REVIEW_CAPTURE_REQUEST,
    packages: [
      {name: REVIEW_PACKAGE_NAMES.nativeDisplay, status: 'NOT_RUN', assetHash: null, surface: null, reason: '导出器不在标准相对路径。'},
      {name: REVIEW_PACKAGE_NAMES.baseBody, status: 'NOT_RUN', assetHash: null, surface: null, reason: '导出器不在标准相对路径。'},
    ],
    cameraListSha256: await displayHash(new TextEncoder().encode(JSON.stringify(REVIEW_CAMERAS))),
    node: process.version,
    npm: npm.status === 0 ? npm.stdout.trim() : 'unavailable',
  };
  assert.equal(reviewReadDecision({
    webglAvailable: false, packageLoaded: false, wholeVehicle: false, bodyShellVisible: false, otherPartsOnly: false,
    loading: false, rendered: false, stage: 'frame', triangles: 0,
    requestId: null, expectedRequestId: '1'.repeat(64), assetHash: null, expectedAssetHash: '2'.repeat(64),
    contextLost: false, pixelBytes: 0, subjectPixels: 0, frameGeneration: 0, readGeneration: 0,
  }).status, 'NOT_RUN');

  process.env.PORT = '0';
  const {startStudioServer} = await import('../studio-server.mjs');
  const started = await startStudioServer();
  const scratch = await mkdtemp(path.join(tmpdir(), 'gt405-s02-'));
  try {
    if (!started.studio.executable) {
      assert.equal(report.packages[0]?.status, 'NOT_RUN');
    } else {
      const display = await fetch(started.url + '/api/studio/display', {
        method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(REVIEW_CAPTURE_REQUEST),
      });
      assert.equal(display.status, 200);
      const admission = await display.json() as {id: string; baseUrl: string; trust: {manifestSha256: string; displayAssetHash: string; sourceInputSha256: string}; solverReady: boolean};
      assert.equal(admission.solverReady, false);
      assert.match(admission.id, /^[0-9a-f]{64}$/);
      const loaded = await (await import('../src/display-loader.ts')).loadNativeDisplay({
        baseUrl: new URL(admission.baseUrl, started.url).href,
        trust: admission.trust,
      });
      assert.equal(loaded.identity.displayAssetHash, admission.trust.displayAssetHash);
      assert.equal(loaded.surface, 'model-studio');
      assert.equal(loaded.appearance, 'A');
      const assembly = assembleStudio(loaded);
      const shell = assembly.parts.find(part => part.component === 'body-shell' && part.visible && part.vertexCount > 0);
      assert.ok(shell, 'native package has no visible body shell');
      const paintMaterial = assembly.materials.find(material => material.userData.materialClass === 'body-paint');
      assert.ok(paintMaterial instanceof THREE.MeshPhongMaterial);
      assert.equal(paintMaterial.shininess, loaded.batches.find(item => item.materialClass === 'body-paint')?.shininess);
      assert.notEqual(paintMaterial.color.getHex(), CLAY_COLOR);
      const authored = loaded.batches.find(item => item.materialClass === 'body-paint')?.rgba[0];
      assert.equal(typeof authored, 'number');
      disposeAssembly(assembly);
      report.packages[0] = {name: REVIEW_PACKAGE_NAMES.nativeDisplay, status: 'loaded', assetHash: admission.trust.displayAssetHash, surface: 'model-studio', reason: ''};

      const output = path.join(scratch, 'base');
      const exported = spawnSync(started.studio.executable, [
        '--output', output, '--surface', 'sculpted-scene', '--object', 'body', '--mode', '0',
        '--phase-deg', '0', '--hood-deg', '0', '--electric', 'false', '--effects', 'false', '--appearance', 'A',
      ], {encoding: 'utf8'});
      assert.equal(exported.status, 0, exported.stderr);
      const manifest = new Uint8Array(await readFile(path.join(output, 'display.json')));
      const binary = new Uint8Array(await readFile(path.join(output, 'display.bin')));
      const text = new TextDecoder().decode(manifest);
      const parsed = JSON.parse(text) as {sourceInputSha256: string; surface: string};
      const marker = ',"displayAssetHash":';
      const cut = text.lastIndexOf(marker);
      const prefix = new TextEncoder().encode('studio-display-1\0' + text.slice(0, cut));
      const joined = new Uint8Array(prefix.length + binary.length);
      joined.set(prefix);
      joined.set(binary, prefix.length);
      const trust = {
        manifestSha256: await displayHash(manifest),
        displayAssetHash: await displayHash(joined),
        sourceInputSha256: parsed.sourceInputSha256,
      };
      const base = await readNativeDisplay(async name => name === 'display.json' ? manifest : binary, trust);
      const baseAssembly = assembleStudio(base);
      assert.equal(base.surface, 'sculpted-scene');
      assert.ok(baseAssembly.parts.some(part => part.component === 'body-shell' && part.vertexCount > 0));
      disposeAssembly(baseAssembly);
      report.packages[1] = {name: REVIEW_PACKAGE_NAMES.baseBody, status: 'loaded', assetHash: trust.displayAssetHash, surface: parsed.surface, reason: ''};
      const identified = await identifyPackage(output);
      assert.equal(identified.status, 'loaded');
      if (identified.status === 'loaded') {
        assert.equal(identified.displayAssetHash, trust.displayAssetHash);
        assert.equal(identified.surface, 'sculpted-scene');
        assert.notEqual(identified.displayAssetHash, report.packages[0]?.assetHash);
      }
      const stale = reviewReadDecision({
        webglAvailable: true, packageLoaded: true, wholeVehicle: true, bodyShellVisible: true, otherPartsOnly: false,
        loading: false, rendered: true, stage: 'frame', triangles: 3,
        requestId: admission.id, expectedRequestId: '0'.repeat(64),
        assetHash: admission.trust.displayAssetHash, expectedAssetHash: admission.trust.displayAssetHash,
        contextLost: false, pixelBytes: 16, subjectPixels: 3, frameGeneration: 1, readGeneration: 1,
      });
      assert.equal(stale.read, false);
      if (!stale.read) assert.equal(stale.status, 'missing');
    }
    const captureDir = path.join(scratch, 'capture');
    const capture = spawnSync(process.execPath, ['tests/studio-review-capture.mjs', '--evidence', captureDir, '--no-export', '--candidate-sha', stage], {
      cwd: path.join(repo, 'workbench'), encoding: 'utf8',
    });
    assert.equal(capture.status, 0, capture.stderr + capture.stdout);
    const captured = JSON.parse(await readFile(path.join(captureDir, 'review-capture.json'), 'utf8')) as {
      webgl: 'NOT_RUN' | 'captured'; reason: string | null; stage: string; hashNote: string;
      frames: {status: string; imageSha256: string | null; pngSha256: string | null; rgbaFile?: string; pngFile?: string}[];
    };
    assert.equal(captured.stage, stage);
    assert.match(captured.hashNote, /pngSha256/);
    report.webgl = captured.webgl;
    report.frames = captured.frames;
    if (captured.webgl === 'NOT_RUN') {
      assert.match(captured.reason ?? '', /Chrome|DISPLAY|画布/);
      assert.equal(captured.frames.every(frame => frame.status === 'NOT_RUN' && frame.imageSha256 === null && frame.pngSha256 === null), true);
      assert.equal((await readdir(captureDir)).includes('frames'), false);
    } else {
      for (const frame of captured.frames) {
        if (frame.status !== 'captured' || !frame.rgbaFile || !frame.pngFile) continue;
        const rgba = await readFile(path.join(captureDir, frame.rgbaFile));
        const png = await readFile(path.join(captureDir, frame.pngFile));
        assert.equal(createHash('sha256').update(rgba).digest('hex'), frame.imageSha256);
        assert.equal(createHash('sha256').update(png).digest('hex'), frame.pngSha256);
        assert.notEqual(frame.imageSha256, frame.pngSha256);
      }
    }
  } finally {
    await new Promise(resolve => started.server.close(resolve));
    await started.studio.dispose();
    await rm(scratch, {recursive: true, force: true});
  }

  assert.equal(report.frames.length > 0, true);
  assert.equal(report.packages.every(item => item.name === 'native-display' || item.name === 'base-body'), true);
  assert.equal(JSON.stringify(report).includes(repo), false);
  const evidence = process.env.GT405_S02_EVIDENCE;
  if (evidence) {
    await mkdir(evidence, {recursive: true});
    await writeFile(path.join(evidence, 'review-entry.json'), JSON.stringify(report, null, 2) + '\n');
  }
});

test('baseline adapter keeps the original cameras and refuses this build', () => {
  const refused = assessBaselineModule(
    {StudioView: class StudioView { captureReviewFrame(): void {} }, captureDetailNear() {}, requiredReviewShots() {}},
    {loadNativeDisplay() {}},
  );
  assert.equal(refused.ok, false);
  assert.match(refused.reason, /792af392|本阶段/);
  const current = assessBaselineModule(
    {StudioView: class StudioView { captureReviewFrame(): void {} }},
    {loadNativeDisplay() {}},
  );
  assert.equal(current.ok, false);
  const older = assessBaselineModule({StudioView: class StudioView {}}, {loadNativeDisplay() {}});
  assert.equal(older.ok, true);
  const missing = assessBaselineModule({}, {loadNativeDisplay() {}});
  assert.equal(missing.ok, false);
  assert.match(missing.reason, /StudioView/);
  assert.deepEqual(BASELINE_REVIEW_CAMERAS.map(item => item.id), ['hero', 'wheel', 'roof', 'hidden']);
  assert.deepEqual(BASELINE_REQUEST, {...REVIEW_CAPTURE_REQUEST});
  assert.equal(BASELINE_CANVAS.width, REVIEW_CANVAS.width);
  assert.equal(BASELINE_CANVAS.height, REVIEW_CANVAS.height);
  assert.equal(BASELINE_CANVAS.devicePixelRatio, REVIEW_CANVAS.devicePixelRatio);
  assert.equal(BASELINE_CANVAS.fovDeg, REVIEW_CANVAS.fovDeg);
  assert.equal(BASELINE_LIGHTS.hemisphere.intensity, PRODUCT_LIGHTS.hemisphere.intensity);
  assert.deepEqual(BASELINE_LIGHTS.roof.position, [...PRODUCT_LIGHTS.roof.position]);
  assert.deepEqual(BASELINE_LIGHTS.side.position, [...PRODUCT_LIGHTS.side.position]);
  assert.deepEqual(BASELINE_LIGHTS.rim.position, [...PRODUCT_LIGHTS.rim.position]);
  for (const spec of BASELINE_REVIEW_CAMERAS) {
    const camera = reviewCameraById(spec.id);
    assert.deepEqual([...spec.position], [...camera.position]);
    assert.deepEqual([...spec.target], [...camera.target]);
    assert.equal(spec.hideWheels, camera.hideWheels);
    assert.equal(camera.projection, 'perspective');
    assert.equal(camera.fovDeg, 28);
    assert.equal(camera.lightMode, 'studio-default');
  }
  const rgba = new Uint8Array([1, 2, 3, 255, 4, 5, 6, 255, 7, 8, 9, 255, 10, 11, 12, 255]);
  assert.deepEqual([...encodeReviewPng(rgba, 2, 2)], [...encodeRgbaPng(rgba, 2, 2)]);
});

test('capture handoff stores a real record shape without calling it a canvas capture', {timeout: 30000}, async () => {
  const stage = 'a'.repeat(40);
  const assetHash = 'b'.repeat(64);
  const requestId = 'c'.repeat(64);
  const rgba = new Uint8Array(REVIEW_CANVAS.width * REVIEW_CANVAS.height * 4);
  rgba[0] = 8;
  rgba[1] = 12;
  rgba[2] = 16;
  rgba[3] = 255;
  rgba[4] = 200;
  const png = encodeRgbaPng(rgba, REVIEW_CANVAS.width, REVIEW_CANVAS.height);
  const imageSha256 = createHash('sha256').update(rgba).digest('hex');
  const pngSha256 = createHash('sha256').update(png).digest('hex');
  const record = {
    status: 'captured' as const, kind: 'frame' as const, gitSha: stage, assetHash, requestId,
    camera: 'hero', lightMode: 'studio-default' as const, surface: 'product-paint' as const, stripePosition: null,
    gpu: 'unit-fixture', canvas: {width: REVIEW_CANVAS.width, height: REVIEW_CANVAS.height, devicePixelRatio: 1 as const},
    drawCalls: 3, triangles: 9, imageSha256, pngSha256, imageEncoding: 'rgba8' as const, hashNote: REVIEW_HASH_NOTE,
  };
  assert.equal('commit' in record, false);
  const verified = matchExpectedFrame(stage, 'lod-far', record);
  assert.equal(verifiedFrameName(verified), `${stage.slice(0, 12)}-lod-far`);
  const evidence = await mkdtemp(path.join(tmpdir(), 'gt405-s02-handoff-'));
  try {
    const state = captureSession(stage);
    const rendered = {surface: 'model-studio', object: 'body', displayAssetHash: assetHash, sourceInputSha256: 'd'.repeat(64), requestId};
    const bodyFor = (role: 'lod-far' | 'lod-near' | 'shot', shot = record) => ({
      kind: 'frame', role, record: shot, rgbaBase64: Buffer.from(rgba).toString('base64'), pngBase64: Buffer.from(png).toString('base64'), rendered,
    });
    await acceptPostedFrame(state, bodyFor('lod-far'), evidence, {fixture: true});
    await acceptPostedFrame(state, bodyFor('lod-near'), evidence, {fixture: true});
    await acceptPostedFrame(state, bodyFor('shot'), evidence, {fixture: true});
    await assert.rejects(() => acceptPostedFrame(state, bodyFor('lod-far'), evidence, {fixture: true}), /重复帧/);
    const unexpected = {...record, camera: 'lamp'};
    await assert.rejects(() => acceptPostedFrame(state, bodyFor('shot', unexpected), evidence, {fixture: true}), /意外帧/);
    const unnamed = {...record};
    delete (unnamed as {gitSha?: string}).gitSha;
    (unnamed as {commit?: string}).commit = stage;
    await assert.rejects(async () => matchExpectedFrame(stage, 'lod-far', unnamed), /没有完整提交标识/);
    const summary = await summarizeCaptureHandoff(state, evidence, {fixture: true});
    assert.equal(summary.kind, 'gt405-s02-capture-handoff-fixture');
    assert.equal(summary.realCapture, false);
    assert.equal(summary.webgl, 'NOT_RUN');
    assert.equal(summary.fixture, 'unit-fixture');
    assert.match(summary.note ?? '', /夹具/);
    assert.equal(summary.readBack, 3);
    assert.equal(summary.rendered.imageSource, false);
    assert.equal(summary.rendered.realCapture, false);
    assert.equal(summary.rendered.surface, 'model-studio');
    assert.notEqual(summary.rendered.displayAssetHash, 'e'.repeat(64));
    const folder = path.join(evidence, 'frames');
    const names = await readdir(folder);
    assert.equal(names.includes(`${stage.slice(0, 12)}-lod-far.rgba`), true);
    assert.equal(names.includes(`${stage.slice(0, 12)}-lod-near.png`), true);
    assert.equal(names.includes(`${stage.slice(0, 12)}-hero-product-paint.json`), true);
    for (const file of summary.files) {
      assert.equal(file.realCapture, false);
      const back = await readBackFrame(evidence, {rgba: file.rgba, png: file.png, meta: file.rgba.replace(/\.rgba$/, '.json'), gitSha: file.metaGitSha});
      assert.equal(back.imageSha256, file.imageSha256);
      assert.equal(back.meta.gitSha, stage);
      assert.equal('commit' in back.meta, false);
    }
    const written = JSON.parse(await readFile(path.join(evidence, 'handoff-summary.json'), 'utf8')) as {realCapture: boolean; webgl: string; kind: string};
    assert.equal(written.realCapture, false);
    assert.equal(written.webgl, 'NOT_RUN');
    assert.equal(written.kind, 'gt405-s02-capture-handoff-fixture');
    assert.equal(JSON.stringify(written).includes('"webgl": "captured"'), false);
  } finally {
    await rm(evidence, {recursive: true, force: true});
  }
});

test('serve mode prints a loopback URL and serves the selected dist', {timeout: 30000}, async () => {
  const rootDir = await mkdtemp(path.join(tmpdir(), 'gt405-s02-serve-'));
  const candidate = path.join(rootDir, 'candidate');
  const baseline = path.join(rootDir, 'baseline');
  const evidence = path.join(rootDir, 'out');
  await mkdir(candidate);
  await mkdir(baseline);
  await writeFile(path.join(candidate, 'studio-view.js'), 'candidate-studio-view');
  await writeFile(path.join(candidate, 'studio-main.js'), 'candidate-studio-main');
  await writeFile(path.join(candidate, 'studio-assemble.js'), 'candidate-studio-assemble');
  await writeFile(path.join(baseline, 'studio-view.js'), 'baseline-studio-view');
  await writeFile(path.join(baseline, 'studio-main.js'), 'baseline-studio-main');
  await writeFile(path.join(baseline, 'studio-assemble.js'), 'baseline-studio-assemble');
  const stage = 'b'.repeat(40);
  const child = spawn(process.execPath, [
    'tests/studio-review-capture.mjs', '--serve', '--no-export',
    '--evidence', evidence, '--baseline-dist', baseline, '--candidate-dist', candidate, '--candidate-sha', stage,
  ], {
    cwd: path.join(repo, 'workbench'),
    env: {...process.env, DISPLAY: '', CHROME_PATH: '', GT405_S02_EVIDENCE: '', GT405_S02_BASELINE_DIST: '', GT405_S02_PACKAGE: '', WORKBENCH_STUDIO_EXPORT: ''},
  });
  let stdout = '';
  let stderr = '';
  child.stdout.setEncoding('utf8');
  child.stderr.setEncoding('utf8');
  child.stdout.on('data', chunk => { stdout += chunk; });
  child.stderr.on('data', chunk => { stderr += chunk; });
  try {
    const pageUrl = await new Promise<string>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('serve did not print a URL\n' + stdout + stderr)), 15000);
      const look = () => {
        const line = stdout.split('\n').map(item => item.trim()).find(item => item.startsWith('http://127.0.0.1:'));
        if (!line) return;
        clearTimeout(timer);
        resolve(line);
      };
      child.stdout.on('data', look);
      child.on('exit', code => {
        clearTimeout(timer);
        reject(new Error('serve exited ' + code + '\n' + stdout + stderr));
      });
    });
    const origin = new URL(pageUrl).origin;
    assert.equal(pageUrl.startsWith('http://127.0.0.1:'), true);
    assert.equal(new URL(pageUrl).searchParams.get('stage'), stage);
    assert.equal(new URL(pageUrl).searchParams.get('baseline'), '1');
    assert.equal(new URL(pageUrl).searchParams.get('baselineSha'), REVIEW_BASELINE_COMMIT);
    if (!stderr.includes('Vessel')) {
      await new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('stderr: ' + stderr)), 3000);
        child.stderr.on('data', () => {
          if (!stderr.includes('Vessel')) return;
          clearTimeout(timer);
          resolve(undefined);
        });
      });
    }
    assert.match(stderr, /Vessel/);
    assert.equal(stderr.includes('--no-sandbox'), false);
    const session = new URL(pageUrl).searchParams.get('session') || '';
    const candidateBody = await fetch(origin + '/dist/studio-view.js').then(response => response.text());
    const baselineBody = await fetch(origin + '/baseline-dist/studio-view.js').then(response => response.text());
    assert.equal(candidateBody, 'candidate-studio-view');
    assert.equal(baselineBody, 'baseline-studio-view');
    const escaped = await fetch(origin + '/dist/../package.json');
    assert.equal(escaped.status, 404);
    const denied = await fetch(origin + '/__capture', {method: 'POST', headers: {'content-type': 'application/json'}, body: '{}'});
    assert.equal(denied.status, 403);
    const missingBytes = await fetch(origin + '/__capture', {
      method: 'POST',
      headers: {'content-type': 'application/json', origin, 'x-capture-session': session},
      body: JSON.stringify({
        kind: 'frame', role: 'lod-far', session,
        record: {status: 'captured', kind: 'frame', gitSha: stage, camera: 'hero', surface: 'product-paint', stripePosition: null, lightMode: 'studio-default', imageEncoding: 'rgba8', canvas: {width: 1280, height: 720, devicePixelRatio: 1}},
      }),
    });
    const missingText = await missingBytes.text();
    assert.equal(missingBytes.status, 400);
    assert.equal(missingText.includes('slice'), false);
    assert.equal(missingText.includes('Cannot read properties'), false);
    assert.equal((await readdir(evidence).catch(() => [])).includes('frames'), false);
  } finally {
    child.kill('SIGKILL');
    await new Promise(resolve => child.once('exit', resolve));
    await rm(rootDir, {recursive: true, force: true});
  }
});

const HISTORICAL_MANIFEST_KEYS = [
  'schema', 'surface', 'object', 'mode', 'crankRadians', 'hoodDegrees', 'electric', 'awd', 'neutralTrack', 'showStructure', 'effects', 'appearance', 'sourceInputSha256', 'engineeringBodyId', 'scientificStatus', 'completeCollision', 'sweepStatus', 'solverReady', 'mapEligible', 'classification', 'units', 'frame', 'normalTransform', 'groups', 'wheelInstances', 'buffer', 'batches', 'displayGeometryHash', 'displayAssemblyHash', 'displayAppearanceHash', 'displayAssetHash',
];

test('baseline request stays historical and each capture role keeps its own hash', {timeout: 180000}, async () => {
  const {createStudioService} = await import('../studio-service.mjs');
  const service = await createStudioService();
  assert.equal(typeof service.executable, 'string');
  try {
    const baseline = await service.exportPose(BASELINE_REQUEST);
    const baselineManifest = JSON.parse(baseline.manifest.toString('utf8')) as Record<string, unknown>;
    for (const key of ['presentation', 'presentationLabel', 'designSurfaceId', 'designCurve']) {
      assert.equal(Object.hasOwn(baselineManifest, key), false, key);
    }
    for (const key of Object.keys(baselineManifest)) assert.equal(HISTORICAL_MANIFEST_KEYS.includes(key), true, key);
    const design = await service.exportPose({...BASELINE_REQUEST, presentation: 'design'});
    const designManifest = JSON.parse(design.manifest.toString('utf8')) as Record<string, unknown>;
    assert.equal(designManifest.presentation, 'design');
    assert.equal(designManifest.presentationLabel, '造型展示');
    assert.equal(designManifest.designCurve, 'A');
    assert.equal(typeof designManifest.designSurfaceId, 'string');
    assert.notEqual(baseline.trust.displayAssetHash, design.trust.displayAssetHash);
    const stage = 'c'.repeat(40);
    const rgba = new Uint8Array(REVIEW_CANVAS.width * REVIEW_CANVAS.height * 4);
    rgba[0] = 9;
    rgba[3] = 255;
    const png = encodeRgbaPng(rgba, REVIEW_CANVAS.width, REVIEW_CANVAS.height);
    const imageSha256 = createHash('sha256').update(rgba).digest('hex');
    const pngSha256 = createHash('sha256').update(png).digest('hex');
    const evidence = await mkdtemp(path.join(tmpdir(), 'gt405-s03-roles-'));
    const frame = (gitSha: string, assetHash: string, camera: string, role: 'shot' | 'lod-far') => ({
      kind: 'frame', role,
      record: {
        status: 'captured' as const, kind: 'frame' as const, gitSha, assetHash, requestId: 'd'.repeat(64),
        camera, lightMode: 'studio-default' as const, surface: 'product-paint' as const, stripePosition: null,
        gpu: 'unit-fixture', canvas: {width: REVIEW_CANVAS.width, height: REVIEW_CANVAS.height, devicePixelRatio: 1 as const},
        drawCalls: 4, triangles: 12, imageSha256, pngSha256, imageEncoding: 'rgba8' as const,
      },
      rgbaBase64: Buffer.from(rgba).toString('base64'),
      pngBase64: Buffer.from(png).toString('base64'),
      rendered: {surface: 'model-studio', object: 'body', displayAssetHash: assetHash, sourceInputSha256: 'e'.repeat(64), requestId: 'd'.repeat(64)},
    });
    try {
      const state = captureSession(stage);
      await acceptPostedFrame(state, frame(REVIEW_BASELINE_COMMIT, baseline.trust.displayAssetHash, 'hero', 'shot'), evidence, {fixture: true});
      await acceptPostedFrame(state, frame(stage, design.trust.displayAssetHash, 'hero', 'lod-far'), evidence, {fixture: true});
      const roles = state.rendered.roles as {baseline: {gitSha: string; page: string; displayAssetHash: string}; candidate: {gitSha: string; page: string; displayAssetHash: string}};
      assert.equal(roles.baseline.page, 'baseline-page');
      assert.equal(roles.baseline.gitSha, REVIEW_BASELINE_COMMIT);
      assert.equal(roles.baseline.displayAssetHash, baseline.trust.displayAssetHash);
      assert.equal(roles.candidate.page, 'candidate-page');
      assert.equal(roles.candidate.gitSha, stage);
      assert.equal(roles.candidate.displayAssetHash, design.trust.displayAssetHash);
      assert.notEqual(roles.baseline.displayAssetHash, roles.candidate.displayAssetHash);
      await assert.rejects(
        () => acceptPostedFrame(state, frame(REVIEW_BASELINE_COMMIT, design.trust.displayAssetHash, 'wheel', 'shot'), evidence, {fixture: true}),
        /画面来源与已接收的包不一致/,
      );
      await assert.rejects(
        () => acceptPostedFrame(state, frame(REVIEW_BASELINE_COMMIT, baseline.trust.displayAssetHash, 'hero', 'shot'), evidence, {fixture: true}),
        /重复帧/,
      );
      const mismatched = frame(stage, design.trust.displayAssetHash, 'wheel', 'shot');
      mismatched.rendered = {...mismatched.rendered, displayAssetHash: 'f'.repeat(64)};
      await assert.rejects(() => acceptPostedFrame(state, mismatched, evidence, {fixture: true}), /画面来源与帧哈希不一致/);
    } finally {
      await rm(evidence, {recursive: true, force: true});
    }
  } finally {
    await service.dispose();
  }
});

test('rejects a mismatched request id before any evidence is written', async () => {
  const stage = 'c'.repeat(40);
  const baselineId = 'a'.repeat(64);
  const candidateId = 'c'.repeat(64);
  const baselineHash = '1'.repeat(64);
  const candidateHash = '2'.repeat(64);
  const rgba = new Uint8Array(REVIEW_CANVAS.width * REVIEW_CANVAS.height * 4);
  rgba[0] = 11;
  rgba[3] = 255;
  const png = encodeRgbaPng(rgba, REVIEW_CANVAS.width, REVIEW_CANVAS.height);
  const imageSha256 = createHash('sha256').update(rgba).digest('hex');
  const pngSha256 = createHash('sha256').update(png).digest('hex');
  const frame = (gitSha: string, assetHash: string, camera: string, recordRequestId: string, renderedRequestId: string) => ({
    kind: 'frame', role: 'shot' as const,
    record: {
      status: 'captured' as const, kind: 'frame' as const, gitSha, assetHash, requestId: recordRequestId,
      camera, lightMode: 'studio-default' as const, surface: 'product-paint' as const, stripePosition: null,
      gpu: 'unit-fixture',
      canvas: {width: REVIEW_CANVAS.width, height: REVIEW_CANVAS.height, devicePixelRatio: REVIEW_CANVAS.devicePixelRatio},
      drawCalls: 4, triangles: 12, imageSha256, pngSha256, imageEncoding: 'rgba8' as const,
    },
    rgbaBase64: Buffer.from(rgba).toString('base64'),
    pngBase64: Buffer.from(png).toString('base64'),
    rendered: {
      surface: 'model-studio', object: 'body', displayAssetHash: assetHash,
      sourceInputSha256: 'e'.repeat(64), requestId: renderedRequestId,
    },
  });
  const listed = async (dir: string) => (await readdir(path.join(dir, 'frames')).catch(() => [] as string[])).sort();
  const slotOf = (state: ReturnType<typeof captureSession>, gitSha: string, camera: string) => state.frames.find(item => item.commit === gitSha && item.camera === camera && item.surface === 'product-paint' && item.stripePosition === null);
  const evidence = await mkdtemp(path.join(tmpdir(), 'gt405-s03-request-'));
  const freshDir = await mkdtemp(path.join(tmpdir(), 'gt405-s03-request-role-'));
  try {
    const state = captureSession(stage);
    await acceptPostedFrame(state, frame(REVIEW_BASELINE_COMMIT, baselineHash, 'hero', baselineId, baselineId), evidence, {fixture: true});
    const seen = [...state.seen];
    const files = await listed(evidence);
    const baselineRole = {...state.rendered.roles.baseline};
    assert.equal(slotOf(state, stage, 'hero')?.status, 'NOT_RUN');
    await assert.rejects(
      () => acceptPostedFrame(state, frame(stage, candidateHash, 'hero', candidateId, baselineId), evidence, {fixture: true}),
      /画面请求与帧不一致/,
    );
    assert.deepEqual([...state.seen], seen);
    assert.deepEqual(await listed(evidence), files);
    assert.equal(slotOf(state, stage, 'hero')?.status, 'NOT_RUN');
    assert.equal(state.rendered.roles.candidate ?? null, null);
    assert.deepEqual(state.rendered.roles.baseline, baselineRole);
    assert.equal(slotOf(state, REVIEW_BASELINE_COMMIT, 'hero')?.status, 'captured');
    await acceptPostedFrame(state, frame(stage, candidateHash, 'hero', candidateId, candidateId), evidence, {fixture: true});
    assert.equal(slotOf(state, stage, 'hero')?.status, 'captured');
    assert.equal(state.rendered.roles.candidate?.requestId, candidateId);
    assert.equal(state.rendered.roles.baseline?.requestId, baselineId);

    const fresh = captureSession(stage);
    await acceptPostedFrame(fresh, frame(stage, candidateHash, 'hero', candidateId, candidateId), freshDir, {fixture: true});
    const seenWheel = [...fresh.seen];
    const wheelFiles = await listed(freshDir);
    const candidateRole = {...fresh.rendered.roles.candidate};
    assert.equal(fresh.rendered.roles.baseline ?? null, null);
    await assert.rejects(
      () => acceptPostedFrame(fresh, frame(stage, candidateHash, 'wheel', baselineId, baselineId), freshDir, {fixture: true}),
      /画面请求与已接收的包不一致/,
    );
    assert.deepEqual([...fresh.seen], seenWheel);
    assert.deepEqual(await listed(freshDir), wheelFiles);
    assert.equal(slotOf(fresh, stage, 'wheel')?.status, 'NOT_RUN');
    assert.equal(slotOf(fresh, stage, 'hero')?.status, 'captured');
    assert.equal(fresh.rendered.roles.baseline ?? null, null);
    assert.deepEqual(fresh.rendered.roles.candidate, candidateRole);
    await acceptPostedFrame(fresh, frame(stage, candidateHash, 'wheel', candidateId, candidateId), freshDir, {fixture: true});
    assert.equal(slotOf(fresh, stage, 'wheel')?.status, 'captured');
    assert.equal(fresh.seen.size, 2);
    assert.equal(fresh.rendered.roles.candidate?.requestId, candidateId);
    assert.equal(fresh.rendered.roles.candidate?.displayAssetHash, candidateHash);
  } finally {
    await rm(evidence, {recursive: true, force: true});
    await rm(freshDir, {recursive: true, force: true});
  }
});
