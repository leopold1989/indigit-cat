import assert from 'node:assert/strict';
import {test, type TestContext} from 'node:test';
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {PaintReview} from '../src/studio-assemble.ts';
import {hoodSupportAnchor, hoodSupportLiveTop} from '../src/studio-motion.ts';
import {REVIEW_CAMERAS, StudioView, emptyAdmission} from '../src/studio-view.ts';

const strutBottom = hoodSupportAnchor(-1);
const strutTop = [1.63, -0.58, 0.86] as const;

function batch(component: DisplayBatch['component'], overrides: Partial<DisplayBatch> = {}): DisplayBatch {
  return {
    component, owner: 'body', canonicalPart: 'body', instance: '', source: 's08-refresh-fixture',
    nativeMaterial: null, primitive: 'triangles', glPrimitive: 4, visible: true,
    vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3,
    matrix: new THREE.Matrix4().toArray(),
    rgba: [0.5, 0.5, 0.5, 1], specular: [0, 0, 0, 1], materialClass: 'native-fixed',
    shininess: 0, lighting: false, blend: false, lineWidth: 1, pointSize: 1,
    positions: [0, 0, 0, 1, 0, 0, 0, 1, 0], normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
    ...overrides,
  };
}

function materialRole(assemblyRole: string): NonNullable<DisplayBatch['nativeMaterial']> {
  return {assemblyRole, materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''};
}

function packet(electric = false): NativeDisplayPacket {
  const hash = 'a'.repeat(64);
  return {
    identity: {
      manifestSha256: hash, sourceInputSha256: hash, displayAssetHash: (electric ? 'b' : 'a').repeat(64),
      displayGeometryHash: hash, displayAssemblyHash: hash, displayAppearanceHash: hash,
    },
    object: 'body', surface: 'model-studio', mode: 0, crankRadians: 0, hoodDegrees: 0,
    electric, awd: false, neutralTrack: true, showStructure: false, effects: false, appearance: 'A',
    engineeringBodyId: '', groups: [], wheelInstances: ['FL'],
    boundsM: {min: [-2, -1, 0], max: [2, 1, 1.4]},
    solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN', completeCollision: 'UNKNOWN', sweepStatus: 'UNKNOWN',
    batches: [
      batch('body-shell'), batch('hood'), batch('hood-inner', {visible: false}),
      batch(electric ? 'electric-bay' : 'engine-bay', {owner: 'engine', visible: false}),
      batch('hood-supports', {
        nativeMaterial: materialRole('support-strut'), visible: false,
        positions: [...strutBottom, ...strutTop, strutBottom[0], strutBottom[1] - 0.02, strutBottom[2]],
      }),
      batch('wheel', {owner: 'wheels', canonicalPart: 'wheels', instance: 'FL', nativeMaterial: materialRole('wheel-tread')}),
    ],
  };
}

function setup(t: TestContext) {
  // Use the production scene methods, OrbitControls and mesh assembly with the WebGL boundary stubbed.
  const camera = new THREE.PerspectiveCamera(28, 16 / 9, 0.1, 100);
  camera.up.set(0, 0, 1);
  const dom = Object.assign(new EventTarget(), {
    height: 720, dataset: {}, style: {}, getRootNode: () => new EventTarget(), remove() {},
    parentElement: {clientWidth: 1280, clientHeight: 720},
  });
  const controls = new OrbitControls(camera, dom as unknown as HTMLElement);
  const scene = new THREE.Scene();
  const gl = {
    drawingBufferWidth: 1280, drawingBufferHeight: 720, isContextLost: () => false,
    RGBA: 0x1908, UNSIGNED_BYTE: 0x1401, RENDERER: 0x1f01,
    getExtension: () => null, getParameter: () => 's08-headless-fixture',
    readPixels(_x: number, _y: number, _width: number, _height: number, _format: number, _type: number, pixels: Uint8Array) {
      pixels.set([180, 90, 30, 255], 4);
    },
  };
  const view = Object.create(StudioView.prototype) as StudioView;
  Object.assign(view, {
    scene, camera, active: camera, controls, dom, designRoot: new THREE.Group(),
    renderer: {
      domElement: dom, render() { scene.updateMatrixWorld(); }, setAnimationLoop() {}, dispose() {},
      clear() {}, setPixelRatio() {}, setSize() {},
      info: {render: {calls: 1, triangles: 1}, memory: {}, programs: []},
      getContext: () => gl, getPixelRatio: () => 1,
    },
    pmrem: {dispose() {}}, grid: new THREE.GridHelper(), axes: new THREE.AxesHelper(),
    clock: {getDelta: () => 0}, samples: [], frame: 0, disposed: false, autoFit: true,
    book: emptyAdmission(), paintReview: new PaintReview(), inspectionSaved: [],
    hiddenOwners: new Set(), hiddenWheels: new Set(), contact: [],
    hoodDeg: 0, revealBay: false, wheelPose: {kind: 'unavailable', reason: 's08-refresh-fixture'},
    detailNear: true, detailScanCalls: 0, detailScanSkips: 0, detailChildVisits: 0, wheelApplyCalls: 0,
  });
  t.after(() => view.dispose());
  view.show(packet());
  view.setReviewUserDistance(5.5);
  function mesh(name: string): THREE.Mesh {
    const node = scene.getObjectByName(name);
    assert.ok(node instanceof THREE.Mesh, name);
    return node;
  }
  return {view, scene, mesh, gl};
}

function strutPosition(mesh: THREE.Mesh): THREE.BufferAttribute {
  const attr = mesh.geometry.getAttribute('position');
  assert.ok(attr instanceof THREE.BufferAttribute);
  return attr;
}

function assertStrut(attr: THREE.BufferAttribute, angle: number): void {
  const lower = new THREE.Vector3().fromBufferAttribute(attr, 0);
  const upper = new THREE.Vector3().fromBufferAttribute(attr, 1);
  assert.ok(lower.distanceTo(new THREE.Vector3(...strutBottom)) < 1e-6, 'lower joint stays attached');
  assert.ok(upper.distanceTo(new THREE.Vector3(...hoodSupportLiveTop(strutTop, 0, angle))) < 1e-6,
    'upper joint follows the hood synchronously');
}

test('Studio moves the hood and strut once while repeated controls leave buffers and tread untouched', t => {
  const {view, mesh} = setup(t);
  const hood = mesh('hood');
  const attr = strutPosition(mesh('hood-supports'));
  assert.equal(mesh('hood-supports').visible, false);
  view.setHood(18, true);
  view.renderSampleFrame();
  const firstAngle = hood.matrix.clone();
  const visits = view.detailScanCounts().childVisits;
  view.setHood(32, true);
  assert.ok(!hood.matrix.equals(firstAngle));
  assert.ok(mesh('hood-inner').matrix.equals(hood.matrix));
  assert.equal(mesh('hood-supports').visible, true);
  assertStrut(attr, 32);
  view.renderSampleFrame();
  const angleVisits = view.detailScanCounts().childVisits - visits;
  const version = attr.version;
  const open = hood.matrix.clone();
  for (let index = 0; index < 3; index++) {
    view.setHood(32, true);
    view.renderSampleFrame();
  }
  assert.ok(hood.matrix.equals(open));
  assert.equal(mesh('wheel:FL').visible, true);
  const observed = {
    changedAngleTreadVisits: angleVisits,
    repeatedTreadVisits: view.detailScanCounts().childVisits - visits - angleVisits,
    repeatedStrutWrites: attr.version - version,
  };
  t.diagnostic(JSON.stringify(observed));
  assert.deepEqual(observed, {changedAngleTreadVisits: 0, repeatedTreadVisits: 0, repeatedStrutWrites: 0});
});

test('Studio toggles inner lid, bay and strut at the same angle without rewriting geometry', t => {
  const {view, mesh} = setup(t);
  view.setHood(25, true);
  view.renderSampleFrame();
  const inner = mesh('hood-inner'), bay = mesh('engine-bay'), strut = mesh('hood-supports');
  const attr = strutPosition(strut), open = inner.matrix.clone();
  const version = attr.version, visits = view.detailScanCounts().childVisits;
  for (const reveal of [false, true]) {
    view.setHood(25, reveal);
    assert.equal(inner.visible, reveal);
    assert.equal(bay.visible, reveal);
    assert.equal(strut.visible, reveal);
    assert.ok(inner.matrix.equals(open));
    view.renderSampleFrame();
  }
  assertStrut(attr, 25);
  const observed = {strutWrites: attr.version - version, treadVisits: view.detailScanCounts().childVisits - visits};
  t.diagnostic(JSON.stringify(observed));
  assert.deepEqual(observed, {strutWrites: 0, treadVisits: 0});
});

test('Studio camera hysteresis and wheel visibility survive hood motion, component replacement and package remount', t => {
  const {view, scene, mesh} = setup(t);
  const tread = mesh('wheel:FL');
  for (const [distance, visible] of [[7.5, true], [9.5, false], [7.5, false], [5.5, true]] as const) {
    view.setReviewUserDistance(distance);
    assert.equal(tread.visible, visible, `camera distance ${distance}`);
  }
  view.setHidden([], ['FL']);
  view.setHood(30, true);
  view.renderSampleFrame();
  assert.equal(tread.visible, false);
  view.setHidden([], []);
  assert.equal(tread.visible, true);

  const original = mesh('hood-supports');
  view.replaceComponents(packet(), ['hood-supports'], 0);
  assert.equal(original.parent, null);
  assert.notEqual(mesh('hood-supports'), original);
  assertStrut(strutPosition(mesh('hood-supports')), 30);
  assert.equal(mesh('hood-supports').visible, true);

  view.setReviewUserDistance(9.5);
  const previous = scene.getObjectByName('model-studio');
  const ev = packet(true);
  view.show(ev);
  assert.equal(previous?.parent, null);
  assert.equal(view.vehicleBinding()?.assetHash, ev.identity.displayAssetHash);
  assert.equal(mesh('electric-bay').visible, true);
  assert.equal(scene.getObjectByName('engine-bay'), undefined);
  assertStrut(strutPosition(mesh('hood-supports')), 30);
  assert.equal(mesh('wheel:FL').visible, false);
  view.resetCamera(ev);
  view.setReviewUserDistance(5.5);
  assert.equal(mesh('wheel:FL').visible, true);
  view.setHood(30, false);
  assert.equal(mesh('electric-bay').visible, false);
  assert.equal(mesh('hood-supports').visible, false);
});

test('Studio discards a review image when GL is lost during export and admits a fresh read after recovery', async t => {
  const {view, gl} = setup(t);
  Object.defineProperty(globalThis, 'window', {configurable: true, value: {devicePixelRatio: 1}});
  t.after(() => { Reflect.deleteProperty(globalThis, 'window'); });
  const binding = view.vehicleBinding();
  assert.ok(binding);
  const options = {
    cameraId: REVIEW_CAMERAS[0]!.id, expectedRequestId: binding.requestId, expectedAssetHash: binding.assetHash,
    gitSha: 'a'.repeat(40),
  };
  let lost = false;
  gl.isContextLost = () => lost;
  const read = t.mock.method(gl, 'readPixels');

  const interrupted = view.captureReviewFrame(options);
  assert.ok(read.mock.callCount() > 0, 'export has read pixels and is awaiting hashes');
  lost = true;
  const first = await interrupted;
  const beforeBlocked = read.mock.callCount();
  const blocked = await view.captureReviewFrame(options);
  assert.equal(read.mock.callCount(), beforeBlocked, 'a new export does not read pixels while lost');
  lost = false;
  const fresh = await view.captureReviewFrame(options);

  assert.ok(!('record' in blocked) && blocked.status === 'missing' && blocked.imageSha256 === null);
  assert.ok(read.mock.callCount() > beforeBlocked);
  assert.ok('record' in fresh && fresh.record.requestId === options.expectedRequestId && fresh.png.length > 0);
  t.diagnostic(JSON.stringify({interrupted: 'record' in first ? first.record.status : first.status,
    whileLost: blocked.status, fresh: fresh.record.status}));
  assert.ok(!('record' in first) && first.status === 'missing' && first.imageSha256 === null);
});
