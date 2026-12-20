import assert from 'node:assert/strict';
import {after, before, test} from 'node:test';
import {Matrix4, Group, PerspectiveCamera, Scene, Vector3} from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import type {NativeDisplayPacket} from '../src/display-loader.ts';
import {PaintReview} from '../src/studio-assemble.ts';
import {PRODUCT_VIEW_DEFAULTS, StudioView, emptyAdmission} from '../src/studio-view.ts';

const wide = [949, 474] as const;
const narrow = [375, 574] as const;
const hash = 'a'.repeat(64);
const identity = {
  manifestSha256: hash, displayAssetHash: hash, sourceInputSha256: hash,
  displayGeometryHash: hash, displayAssemblyHash: hash, displayAppearanceHash: hash,
};

function packet(object: NativeDisplayPacket['object'], mode: number, extent: number): NativeDisplayPacket {
  return {
    identity: {...identity, displayAssetHash: (object === 'body' ? 'b' : String(mode)).repeat(64)},
    surface: 'model-studio', object, mode, crankRadians: 0, hoodDegrees: 0,
    electric: false, awd: false, neutralTrack: true, showStructure: false, effects: false,
    appearance: 'A', engineeringBodyId: '', groups: [], wheelInstances: [],
    batches: [{
      component: object === 'engine' ? 'engine-static' : 'body-shell',
      owner: object, canonicalPart: object, nativeMaterial: null, instance: '', source: 'test',
      primitive: 'triangles', glPrimitive: 4, visible: true,
      vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3,
      matrix: new Matrix4().toArray(),
      rgba: [0.5, 0.5, 0.5, 1], specular: [0, 0, 0, 1], materialClass: 'native-fixed',
      shininess: 0, lighting: false, blend: false, lineWidth: 1, pointSize: 1,
      positions: [-extent, 0, 0, extent, 0, extent, 0, extent, 0],
      normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
    }],
    boundsM: {min: [-extent, 0, 0], max: [extent, extent, extent]},
    solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN',
    completeCollision: 'UNKNOWN', sweepStatus: 'UNKNOWN',
  };
}

const assembled = packet('engine', 0, 0.5);
const exploded = packet('engine', 3, 2);

before(() => {
  Object.defineProperty(globalThis, 'window', {configurable: true, value: {devicePixelRatio: 1}});
});
after(() => { Reflect.deleteProperty(globalThis, 'window'); });

function headlessView() {
  const {fovDeg, near, far, up} = PRODUCT_VIEW_DEFAULTS;
  const camera = new PerspectiveCamera(fovDeg, 1, near, far);
  camera.up.set(...up);
  const controls = new OrbitControls(camera);
  const size = {clientWidth: wide[0], clientHeight: wide[1]};
  // Skip WebGL/DOM construction and keep StudioView's package, fitting and resize methods real.
  const view = Object.create(StudioView.prototype) as StudioView;
  Object.assign(view, {
    camera, controls, scene: new Scene(), designRoot: new Group(),
    dom: {parentElement: size},
    renderer: {setPixelRatio() {}, setSize() {}, render() {}},
    book: emptyAdmission(), paintReview: new PaintReview(), inspectionSaved: [],
    hiddenOwners: new Set(), hiddenWheels: new Set(), contact: [],
    hoodDeg: 0, wheelPose: {kind: 'unavailable', reason: 'test'}, detailNear: true,
    detailChildVisits: 0, wheelApplyCalls: 0, autoFit: true,
  });

  function resize([clientWidth, clientHeight]: readonly [number, number]): void {
    Object.assign(size, {clientWidth, clientHeight});
    view.resize();
  }

  resize(wide);
  return {view, camera, controls, resize};
}

function assertFramed(camera: PerspectiveCamera, input: NativeDisplayPacket, step: string): void {
  camera.updateMatrixWorld();
  for (const batch of input.batches) {
    if (!batch.visible) continue;
    const matrix = new Matrix4().fromArray(batch.matrix);
    for (let index = 0; index < batch.vertexCount; index++) {
      const point = new Vector3().fromArray(batch.positions, index * 3).applyMatrix4(matrix).project(camera);
      assert.ok(Math.abs(point.x) <= 1 && Math.abs(point.y) <= 1 && Math.abs(point.z) <= 1,
        `${step}: vertex ${index} outside the viewport at [${point.toArray().join(', ')}]`);
    }
  }
}

test('automatic I4 framing follows assembly to exploded and back', () => {
  const {view, camera} = headlessView();
  view.show(assembled);
  assertFramed(camera, assembled, 'assembly');
  const assemblyPose = view.cameraSnapshot();

  view.show(exploded);
  assertFramed(camera, exploded, 'exploded');
  assert.notDeepEqual(view.cameraSnapshot(), assemblyPose);

  view.show(assembled);
  assert.deepEqual(view.cameraSnapshot(), assemblyPose);
});

test('resizing after I4 mode changes keeps the exploded package framed', () => {
  const {view, camera, resize} = headlessView();
  view.show(assembled);
  view.show(packet('engine', 1, 0.5));
  view.show(packet('engine', 2, 0.5));
  view.show(exploded);
  resize(narrow);

  assert.equal(camera.aspect, narrow[0] / narrow[1]);
  assertFramed(camera, exploded, 'resized exploded');
  const resized = view.cameraSnapshot();
  view.resetCamera(exploded);
  assert.deepEqual(view.cameraSnapshot(), resized);
});

test('I4 mode changes and resize preserve a manual pose until reset', () => {
  const {view, camera, controls, resize} = headlessView();
  view.show(assembled);
  // Enter the state set by OrbitControls' start handler after manual navigation.
  Object.assign(view, {autoFit: false});
  camera.position.copy(controls.target).add(new Vector3(0, -1.2, 0.5));
  controls.update();
  const manual = view.cameraSnapshot();

  view.show(exploded);
  assert.deepEqual(view.cameraSnapshot(), manual);
  resize(narrow);
  assert.deepEqual(view.cameraSnapshot(), manual);

  view.resetCamera(exploded);
  assert.notDeepEqual(view.cameraSnapshot(), manual);
  assertFramed(camera, exploded, 'exploded after reset');

  const resetPose = view.cameraSnapshot();
  resize(wide);
  assert.notDeepEqual(view.cameraSnapshot(), resetPose);
  assertFramed(camera, exploded, 'exploded resized after reset');
});

test('same-mode crank packets and ordinary body refreshes do not refit', () => {
  const {view, camera} = headlessView();
  view.show(assembled);
  const enginePose = view.cameraSnapshot();
  const replay = {...assembled, identity: {...identity, displayAssetHash: 'c'.repeat(64)}, crankRadians: 0.75};

  let boundsReads = 0;
  view.show({...replay, get boundsM() { boundsReads++; return replay.boundsM; }});
  assert.equal(boundsReads, 0, 'crank playback does not ask for fit bounds');
  assert.deepEqual(view.cameraSnapshot(), enginePose);

  const body = {...packet('body', 0, 2), presentation: 'native' as const};
  view.show(body);
  assertFramed(camera, body, 'body after engine');
  const bodyPose = view.cameraSnapshot();
  assert.notDeepEqual(bodyPose, enginePose);

  view.show({...body, identity: {...identity, displayAssetHash: 'd'.repeat(64)}, presentation: 'design', hoodDegrees: 10,
    get boundsM() { boundsReads++; return body.boundsM; },
  });
  assert.equal(boundsReads, 0, 'ordinary body refresh does not ask for fit bounds');
  assert.deepEqual(view.cameraSnapshot(), bodyPose);

  view.show(assembled);
  assert.deepEqual(view.cameraSnapshot(), enginePose);
});
