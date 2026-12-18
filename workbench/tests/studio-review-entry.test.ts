import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtemp, mkdir, readFile, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import * as THREE from 'three';
import {validateStudioPose} from '../studio-service.mjs';
import {displayHash, readNativeDisplay} from '../src/display-loader.ts';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {CLAY_COLOR, PaintReview, STRIPE_FRAGMENT, STRIPE_POSITIONS, STRIPE_VERTEX, applyReviewFinish, assembleStudio, createInspectionHold, disposeAssembly, reflectionStripeCoordinate} from '../src/studio-assemble.ts';
import {hoodMatrix} from '../src/studio-motion.ts';
import {PRODUCT_LIGHTS, PRODUCT_VIEW_DEFAULTS, REVIEW_BASELINE_COMMIT, REVIEW_CAMERAS, REVIEW_CANVAS, REVIEW_CAPTURE_REQUEST, REVIEW_LIGHT_MODES, REVIEW_PACKAGE_NAMES, REVIEW_REPLAY_COMMANDS, REVIEW_TARGET, readLivePerspective, requiredReviewShots, restoreLivePerspective, reviewCameraById, reviewReadDecision, subjectPixelCount, surfaceFromKey, writeReviewCamera} from '../src/studio-view.ts';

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
  return {batches, appearance} as unknown as NativeDisplayPacket;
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

test('a canvas read waits for a rendered car from this request', () => {
  const ready = {
    webglAvailable: true, packageLoaded: true, carPresent: true, rendered: true,
    requestId: 'a'.repeat(64), expectedRequestId: 'a'.repeat(64),
    assetHash: 'b'.repeat(64), expectedAssetHash: 'b'.repeat(64),
    contextLost: false, pixelBytes: 16, subjectPixels: 4,
  };
  assert.deepEqual(reviewReadDecision(ready), {read: true});
  assert.equal(reviewReadDecision({...ready, webglAvailable: false}).status, 'NOT_RUN');
  assert.equal(reviewReadDecision({...ready, packageLoaded: false}).reason.includes('显示包'), true);
  assert.equal(reviewReadDecision({...ready, carPresent: false}).reason.includes('没有车身'), true);
  assert.equal(reviewReadDecision({...ready, expectedRequestId: 'c'.repeat(64)}).reason.includes('这一次请求'), true);
  assert.equal(reviewReadDecision({...ready, expectedAssetHash: 'd'.repeat(64)}).reason.includes('这一次请求'), true);
  assert.equal(reviewReadDecision({...ready, contextLost: true}).reason.includes('上下文'), true);
  assert.equal(reviewReadDecision({...ready, rendered: false}).reason.includes('渲染'), true);
  assert.equal(reviewReadDecision({...ready, subjectPixels: 0}).reason.includes('为空'), true);
  assert.equal(subjectPixelCount(new Uint8Array([1, 2, 3, 255, 1, 2, 3, 255])), 0);
  assert.equal(subjectPixelCount(new Uint8Array([1, 2, 3, 255, 9, 2, 3, 255])), 1);
  const shots = requiredReviewShots('HEAD');
  assert.equal(shots.length, 15);
  assert.equal(shots.filter(shot => shot.commit === REVIEW_BASELINE_COMMIT && shot.surface === 'product-paint').length, 4);
  assert.deepEqual(shots.filter(shot => shot.commit === 'HEAD' && shot.surface === 'matte-clay').map(shot => shot.camera), ['hero', 'wheel', 'roof', 'hidden']);
  assert.deepEqual(shots.filter(shot => shot.surface === 'stripes').map(shot => shot.stripePosition), [0, 1, 2]);
  assert.equal(shots.every(shot => shot.lightMode === 'studio-default'), true);
  assert.deepEqual(validateStudioPose({...REVIEW_CAPTURE_REQUEST}), {...REVIEW_CAPTURE_REQUEST});
  assert.deepEqual(REVIEW_REPLAY_COMMANDS.at(-1), 'node --test tests/studio-review-entry.test.ts');
});

test('real studio service loads the native package and the base body without reading a canvas', {timeout: 180000}, async () => {
  const git = spawnSync('git', ['rev-parse', 'HEAD'], {cwd: repo, encoding: 'utf8'});
  const stage = git.status === 0 ? git.stdout.trim() : 'HEAD';
  const npm = spawnSync('npm', ['-v'], {encoding: 'utf8'});
  const shots = requiredReviewShots(stage);
  const frames = shots.map(shot => ({...shot, status: 'NOT_RUN' as const, imageSha256: null, reason: '无 WebGL 显示，不能读取画布。'}));
  const report: {
    kind: 'gt405-s02-review-entry';
    webgl: 'NOT_RUN';
    stage: string;
    frames: typeof frames;
    cameras: typeof REVIEW_CAMERAS;
    replay: readonly string[];
    request: typeof REVIEW_CAPTURE_REQUEST;
    packages: {name: string; status: string; assetHash: string | null; surface: string | null; reason: string}[];
    cameraListSha256: string;
    node: string;
    npm: string;
  } = {
    kind: 'gt405-s02-review-entry',
    webgl: 'NOT_RUN',
    stage,
    frames,
    cameras: REVIEW_CAMERAS,
    replay: REVIEW_REPLAY_COMMANDS,
    request: REVIEW_CAPTURE_REQUEST,
    packages: [
      {name: REVIEW_PACKAGE_NAMES.nativeDisplay, status: 'NOT_RUN', assetHash: null, surface: null, reason: '导出器不在标准相对路径。'},
      {name: REVIEW_PACKAGE_NAMES.baseBody, status: 'NOT_RUN', assetHash: null, surface: null, reason: '导出器不在标准相对路径。'},
    ],
    cameraListSha256: await displayHash(new TextEncoder().encode(JSON.stringify(REVIEW_CAMERAS))),
    node: process.version,
    npm: npm.status === 0 ? npm.stdout.trim() : 'unavailable',
  };
  assert.equal(typeof document, 'undefined');
  assert.equal(reviewReadDecision({
    webglAvailable: false, packageLoaded: false, carPresent: false, rendered: false,
    requestId: null, expectedRequestId: '1'.repeat(64), assetHash: null, expectedAssetHash: '2'.repeat(64),
    contextLost: false, pixelBytes: 0, subjectPixels: 0,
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
      assert.ok(paintMaterial instanceof THREE.MeshPhysicalMaterial);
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
      const stale = reviewReadDecision({
        webglAvailable: true, packageLoaded: true, carPresent: true, rendered: true,
        requestId: admission.id, expectedRequestId: '0'.repeat(64),
        assetHash: admission.trust.displayAssetHash, expectedAssetHash: admission.trust.displayAssetHash,
        contextLost: false, pixelBytes: 16, subjectPixels: 3,
      });
      assert.equal(stale.read, false);
      if (!stale.read) assert.equal(stale.status, 'missing');
    }
  } finally {
    await new Promise(resolve => started.server.close(resolve));
    await started.studio.dispose();
    await rm(scratch, {recursive: true, force: true});
  }

  assert.equal(report.frames.every(frame => frame.status === 'NOT_RUN' && frame.imageSha256 === null), true);
  assert.equal(report.packages.every(item => item.name === 'native-display' || item.name === 'base-body'), true);
  assert.equal(JSON.stringify(report).includes(repo), false);
  const evidence = process.env.GT405_S02_EVIDENCE;
  if (evidence) {
    await mkdir(evidence, {recursive: true});
    await writeFile(path.join(evidence, 'review-entry.json'), JSON.stringify(report, null, 2) + '\n');
  }
});
