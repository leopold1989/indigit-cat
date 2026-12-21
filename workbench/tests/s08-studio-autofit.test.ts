import assert from 'node:assert/strict';
import {after, before, test} from 'node:test';
import {Matrix4, Group, PerspectiveCamera, Scene, Vector3} from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import type {NativeDisplayPacket} from '../src/display-loader.ts';
import {PaintReview} from '../src/studio-assemble.ts';
import {navigationDamping} from '../src/studio-design/editor-contract.ts';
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

function headlessView(reducedMotion = false) {
  const {fovDeg, near, far, up} = PRODUCT_VIEW_DEFAULTS;
  const camera = new PerspectiveCamera(fovDeg, 1, near, far);
  camera.up.set(...up);
  const size = {clientWidth: wide[0], clientHeight: wide[1]};
  const eventRoot = new EventTarget();
  const dom = Object.assign(new EventTarget(), {
    parentElement: size,
    clientHeight: size.clientHeight,
    width: 0, height: 0,
    style: {},
    getRootNode: () => eventRoot,
    setPointerCapture() {},
    releasePointerCapture() {},
  });
  const controls = new OrbitControls(camera, dom as unknown as HTMLElement);
  controls.enableDamping = navigationDamping(reducedMotion);
  // Skip WebGL construction and wire the canvas navigation start as the constructor does.
  const view = Object.create(StudioView.prototype) as StudioView;
  let pixelRatio = 1;
  let sizeWrites = 0;
  controls.addEventListener('start', () => { Object.assign(view, {autoFit: false}); });
  Object.assign(view, {
    camera, controls, scene: new Scene(), designRoot: new Group(),
    dom,
    renderer: {
      getPixelRatio: () => pixelRatio,
      setPixelRatio(value: number) { pixelRatio = value; },
      setSize(width: number, height: number) {
        sizeWrites++;
        dom.width = Math.floor(width * pixelRatio);
        dom.height = Math.floor(height * pixelRatio);
      },
      render() {},
    },
    book: emptyAdmission(), paintReview: new PaintReview(), inspectionSaved: [],
    hiddenOwners: new Set(), hiddenWheels: new Set(), contact: [],
    hoodDeg: 0, wheelPose: {kind: 'unavailable', reason: 'test'}, detailNear: true,
    detailChildVisits: 0, wheelApplyCalls: 0, autoFit: true,
  });

  function resize([clientWidth, clientHeight]: readonly [number, number]): void {
    Object.assign(size, {clientWidth, clientHeight});
    dom.clientHeight = clientHeight;
    view.resize();
  }

  function drag(button: 0 | 2): void {
    camera.updateMatrixWorld();
    for (const [type, clientX, clientY] of [
      ['pointerdown', 90, 90], ['pointermove', 200, 132], ['pointerup', 200, 132],
    ] as const) {
      dom.dispatchEvent(Object.assign(new Event(type), {pointerId: 1, pointerType: 'mouse', button, clientX, clientY}));
    }
  }

  resize(wide);
  return {view, camera, controls, resize, drag, dom, sizeWrites: () => sizeWrites};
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

test('a wrapped status row resizes the buffer once even when activation and the observer follow', () => {
  const {view, camera, resize, dom, sizeWrites} = headlessView();
  resize([626, 446]);
  view.show(assembled);
  const before = sizeWrites();
  resize([626, 420]);
  const settled = view.cameraSnapshot();
  view.resize();
  view.resize();
  assert.equal(sizeWrites(), before + 1);
  assert.deepEqual([dom.width, dom.height], [626, 420]);
  assert.equal(camera.aspect, 626 / 420);
  assert.deepEqual(view.cameraSnapshot(), settled);
  assertFramed(camera, assembled, 'after status wrap');

  // A review capture can change the buffer even when the host has not moved.
  dom.width = 1280;
  dom.height = 720;
  view.resize();
  assert.deepEqual([dom.width, dom.height], [626, 420]);
  assert.equal(sizeWrites(), before + 2);
});

test('sizing tracks fractional pixel density even at a fixed aspect ratio', () => {
  const {view, camera, resize, dom, sizeWrites} = headlessView();
  try {
    Object.assign(window, {devicePixelRatio: 1.25});
    resize([501, 334]);
    const before = sizeWrites();
    view.resize();
    assert.equal(sizeWrites(), before);
    assert.deepEqual([dom.width, dom.height], [626, 417]);
    Object.assign(window, {devicePixelRatio: 2});
    view.resize();
    assert.equal(camera.aspect, 501 / 334);
    assert.deepEqual([dom.width, dom.height], [1002, 668]);
  } finally {
    Object.assign(window, {devicePixelRatio: 1});
  }
});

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
  const {view, camera, resize, drag} = headlessView(true);
  view.show(assembled);
  drag(0);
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

function poseDifference(actual: ReturnType<StudioView['cameraSnapshot']>, expected: typeof actual): number {
  return Math.max(
    Math.hypot(actual.x - expected.x, actual.y - expected.y, actual.z - expected.z),
    Math.hypot(actual.targetX - expected.targetX, actual.targetY - expected.targetY, actual.targetZ - expected.targetZ),
  );
}

for (const {name, button, changeObject} of [
  {name: 'reset after pan', button: 2, changeObject: false},
  {name: 'reset after rotation', button: 0, changeObject: false},
  {name: 'switch to body after pan', button: 2, changeObject: true},
] as const) {
  test(`${name} frames immediately and stays steady as controls update`, () => {
    const input = changeObject ? packet('body', 0, 3) : exploded;
    const reference = headlessView();
    reference.view.show(input);
    const expected = reference.view.cameraSnapshot();

    const {view, camera, controls, drag} = headlessView();
    view.show(exploded);
    const beforeDrag = view.cameraSnapshot();
    drag(button);
    assert.ok(poseDifference(view.cameraSnapshot(), beforeDrag) > 1e-6, 'the real drag moves the camera');

    if (changeObject) view.show(input);
    else view.resetCamera(input);

    const immediate = poseDifference(view.cameraSnapshot(), expected);
    let maxDrift = 0;
    for (let i = 0; i < 360; i++) {
      controls.update();
      maxDrift = Math.max(maxDrift, poseDifference(view.cameraSnapshot(), expected));
    }
    assert.ok(immediate < 1e-9 && maxDrift < 1e-9,
      `camera differs from a clean fit by ${immediate} m immediately and up to ${maxDrift} m during 360 updates`);
    assertFramed(camera, input, name);
    assert.equal(controls.enableDamping, true, 'automatic framing preserves normal damping');

    drag(button);
    const nextDrag = view.cameraSnapshot();
    controls.update();
    assert.ok(poseDifference(view.cameraSnapshot(), nextDrag) > 1e-6, 'the next drag still has inertia');
  });
}

test('reset preserves reduced-motion navigation without inertia', () => {
  const {view, controls, drag} = headlessView(true);
  view.show(exploded);
  const expected = view.cameraSnapshot();
  drag(2);
  assert.ok(poseDifference(view.cameraSnapshot(), expected) > 1e-6);

  view.resetCamera(exploded);
  assert.equal(controls.enableDamping, false);
  assert.ok(poseDifference(view.cameraSnapshot(), expected) < 1e-9);
  drag(2);
  const manual = view.cameraSnapshot();
  assert.ok(poseDifference(manual, expected) > 1e-6);
  controls.update();
  assert.ok(poseDifference(view.cameraSnapshot(), manual) < 1e-9);
});
