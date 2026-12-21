import assert from 'node:assert/strict';
import {test, type TestContext} from 'node:test';
import * as THREE from 'three';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import type {CanonicalBody, PointM} from '../src/geometry-loader.ts';
import type {NativeRun, NativeSample} from '../src/native-client.ts';
import type {VehicleScene as VehicleSceneType} from '../src/renderer.ts';
import type {BodyPose, NativeWheelMotion, SceneTools as SceneToolsType} from '../src/scene-tools.ts';
import {NativeDisplay, NativeDisplaySlot} from '../dist/native-display.js';
import {nativeDisplayOffsetM, nativeForceOverlay} from '../dist/native-force-overlay.js';
// The renderer uses a TypeScript parameter property, so use the normal workbench build output.
import {VehicleScene} from '../dist/renderer.js';
import {SceneTools} from '../dist/scene-tools.js';

const sides = ['A', 'B'] as const;
const instances = ['FL', 'FR', 'RL', 'RR'] as const;
const bodyTriangle = [[0, 0, 0], [1, 0, 0], [0, 1, 0]] as const;
const wheelCenters = {FL: [1.4, 0.9, 0.35], FR: [1.4, -0.9, 0.35], RL: [-1.4, 0.9, 0.35], RR: [-1.4, -0.9, 0.35]} as const;
const digest = 'a'.repeat(64);
const body: CanonicalBody = {
  identity: {geometryId: 's08-refresh-fixture', packageHash: digest, scientificGeometryHash: digest,
    sourceInputSha256: digest, assemblyHash: digest, appearanceHash: digest},
  components: [
    {id: 'closed_body', index: 0, role: 'body', translationM: [0, 0, 0], quaternionWxyz: [1, 0, 0, 0]},
    ...instances.map((instance, index) => ({id: `tyre_${instance}` as const, index: index + 1,
      role: 'external-tyre-surface', translationM: wheelCenters[instance], quaternionWxyz: [1, 0, 0, 0] as const})),
  ],
  vertices: bodyTriangle, triangles: [{vertices: [0, 1, 2], component: 0, patch: 0}],
  solverReady: false, mapEligible: false,
};

function batch(instance: DisplayBatch['instance'], assemblyRole: string, positions: readonly number[]): DisplayBatch {
  const owner = instance ? 'wheels' : 'body';
  return {
    component: instance ? 'wheel' : 'body-shell', owner, canonicalPart: owner, instance, source: 's08-refresh-fixture',
    nativeMaterial: {assemblyRole, materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''},
    primitive: 'triangles', glPrimitive: 4, visible: true, matrix: new THREE.Matrix4().toArray(),
    vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3,
    rgba: [0.5, 0.5, 0.5, 1], specular: [0, 0, 0, 1], materialClass: 'native-fixed',
    shininess: 0, lighting: false, blend: false, lineWidth: 1, pointSize: 1,
    positions, normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
  };
}

function packet(appearance: typeof sides[number]): NativeDisplayPacket {
  const wheelBatches = instances.map(id => {
    const [x, y, z] = wheelCenters[id];
    return batch(id, 'wheel-tyre', [x + 0.1, y, z, x + 0.2, y, z, x + 0.1, y + 0.1, z]);
  });
  return {
    identity: {manifestSha256: digest, sourceInputSha256: digest, displayAssetHash: appearance.toLowerCase().repeat(64),
      displayGeometryHash: digest, displayAssemblyHash: digest, displayAppearanceHash: digest},
    appearance, surface: 'sculpted-scene', object: 'body', mode: 0, crankRadians: 0, hoodDegrees: 0,
    electric: appearance === 'B', awd: false, neutralTrack: true, showStructure: false, effects: false,
    engineeringBodyId: body.identity.geometryId, wheelInstances: instances,
    groups: [
      {id: 'body', owner: 'body', status: 'separable', reason: 'fixture'},
      {id: 'wheels', owner: 'wheels', status: 'separable', reason: 'fixture'},
    ],
    batches: [batch('', '', bodyTriangle.flat()), ...wheelBatches, batch('FL', 'wheel-caliper', wheelBatches[0]!.positions)],
    boundsM: {min: [-2, -1, 0], max: [2, 1, 1]},
    solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN', completeCollision: 'UNKNOWN', sweepStatus: 'UNKNOWN',
  };
}

function slotFor(display: NativeDisplay): NativeDisplaySlot {
  const slot = new NativeDisplaySlot();
  Object.assign(slot, {current: display});
  slot.root.add(display.root);
  return slot;
}

function setup(t: TestContext) {
  // Exercise both actual SceneTools instances and VehicleScene methods without constructing WebGL.
  const scene = new THREE.Scene();
  const parent = new THREE.Group();
  parent.position.set(1, -1, 0.25);
  parent.rotation.y = 0.2;
  scene.add(parent);
  function makeCar(id: typeof sides[number]) {
    const root = new THREE.Group(), paint = new THREE.MeshPhysicalMaterial();
    const tools: SceneToolsType = new SceneTools(body, paint);
    const display = new NativeDisplay(packet(id));
    tools.attachNativeDisplay(slotFor(display));
    root.add(tools.root);
    parent.add(root);
    t.after(() => { tools.dispose(); paint.dispose(); });
    return {root, tools, display, drag: {visible: true}, down: []};
  }
  const cars = {A: makeCar('A'), B: makeCar('B')};
  const camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.1, 30);
  const view = Object.create(VehicleScene.prototype) as VehicleSceneType;
  const gl = {drawingBufferWidth: 1280, drawingBufferHeight: 720, isContextLost: () => false};
  const renderer = {
    domElement: {clientWidth: 1280, clientHeight: 720, getBoundingClientRect: () => ({left: 0, top: 0, width: 1280, height: 720})},
    render() { scene.updateMatrixWorld(); },
    getContext: () => gl,
    getPixelRatio: () => 1,
    info: {render: {calls: 0, triangles: 0}, memory: {geometries: 0, textures: 0}, programs: []},
  };
  Object.assign(view, {camera, cars, scene, renderer, body, illustration: new THREE.Group(), assetStatus: {hidden: true}});
  return {view, cars, camera, renderer, gl};
}

function pose(x: number, y: number, yaw: number): BodyPose {
  return {positionM: [x, y, 0.35], quaternionWxyz: [Math.cos(yaw / 2), 0, 0, Math.sin(yaw / 2)]};
}
function motion(angle: number, steer = 0.22): NativeWheelMotion {
  return {kind: 'available', model: 'legacy', frontAngleRad: angle, rearAngleRad: -angle,
    steerAngleRad: steer, sourceIdentity: 's08-refresh-fixture/g1'};
}
function point(actual: THREE.Vector3, expected: PointM | THREE.Vector3, label: string): void {
  const target = expected instanceof THREE.Vector3 ? expected : new THREE.Vector3(...expected);
  assert.ok(actual.distanceTo(target) < 1e-7, `${label}: ${actual.toArray().join(', ')} versus ${target.toArray().join(', ')}`);
}

test('A/B pose, wheels and draw skip hidden hotspots and an unchanged visible draw skips recomputation', t => {
  const {view, cars} = setup(t);
  const hotspotsA = t.mock.method(cars.A.tools, 'hotspots');
  const hotspotsB = t.mock.method(cars.B.tools, 'hotspots');
  const count = () => hotspotsA.mock.callCount() + hotspotsB.mock.callCount();
  const initial = count();
  for (const [id, yaw] of [['A', 0.3], ['B', -0.6]] as const) view.setBodyPose(id, pose(4, id === 'A' ? 2.2 : -2.2, yaw));
  const hiddenPoseScans = count() - initial;
  for (const id of sides) cars[id].tools.setWheelMotion(motion(id === 'A' ? 0.5 : -0.8));
  const hiddenWheelScans = count() - initial - hiddenPoseScans;
  const beforeDraw = count();
  view.renderSampleFrame();
  const hiddenDrawScans = count() - beforeDraw;
  for (const id of sides) cars[id].tools.setHotspots(true);
  const beforeVisibleDraw = count();
  view.renderSampleFrame();
  const observed = {hiddenPoseScans, hiddenWheelScans, hiddenDrawScans, unchangedVisibleDrawScans: count() - beforeVisibleDraw};
  t.diagnostic(JSON.stringify(observed));
  assert.deepEqual(observed, {hiddenPoseScans: 0, hiddenWheelScans: 0, hiddenDrawScans: 0, unchangedVisibleDrawScans: 0});
});

test('hidden native hotspot world matrices remain aligned through assembly and pose changes', t => {
  const {view, cars} = setup(t);
  const {tools, display} = cars.A;
  const ids = ['body', 'tyre_FL'] as const;
  const mismatches: {stage: string; id: string; renderedM: number[]; expectedM: number[]}[] = [];
  const markerFor = (id: typeof ids[number]) => {
    const marker = tools.root.getObjectByName(`${id} native hotspot`);
    assert.ok(marker instanceof THREE.Mesh, id);
    return marker;
  };
  const checkDraw = (stage: string, visible: boolean) => {
    view.renderSampleFrame();
    // Snapshot the draw matrices before the public query can update world matrices itself.
    const positions = ids.map(id => {
      const marker = markerFor(id);
      assert.equal(marker.visible, visible, `${stage}: ${id} visibility`);
      return new THREE.Vector3().setFromMatrixPosition(marker.matrixWorld);
    });
    const hotspots = tools.hotspots();
    for (const [index, id] of ids.entries()) {
      const hotspot = hotspots.find(entry => entry.id === id);
      assert.ok(hotspot, id);
      const expected = new THREE.Vector3(...hotspot.displayM).applyMatrix4(tools.root.matrixWorld);
      const actual = positions[index]!;
      if (actual.distanceTo(expected) < 1e-7) continue;
      mismatches.push({stage, id, renderedM: actual.toArray(), expectedM: expected.toArray()});
    }
  };

  checkDraw('initial attachment', false);
  view.setBodyPose('A', pose(4, 2.2, 0.5));
  tools.setWheelMotion(motion(0.7, 0.2));
  checkDraw('new body pose and wheel angles', false);
  tools.setExplode(0.6);
  checkDraw('exploded', false);
  const original = packet('A');
  const replacement = new NativeDisplay({...original,
    identity: {...original.identity, displayAssetHash: 'c'.repeat(64)},
    batches: [batch('', '', [0.2, 0.1, 0, 1, 0, 0, 0, 1, 0]), ...original.batches.slice(1)],
  });
  tools.attachNativeDisplay(slotFor(replacement));
  assert.equal(display.root.parent, null);
  checkDraw('replacement', false);
  tools.setHotspots(true);
  for (const id of ids) {
    const marker = markerFor(id);
    assert.equal(marker.visible, true);
    const hotspot = tools.hotspots().find(entry => entry.id === id);
    assert.ok(hotspot, id);
    point(marker.position, hotspot.displayM, `${id} immediate after reveal`);
  }
  checkDraw('visible after reveal', true);
  assert.deepEqual(mismatches, []);
});

test('A/B pose and rotating wheel draws preserve anchors, ruler, visibility, section and picking in the same frame', t => {
  const {view, cars, camera} = setup(t);
  for (const [id, sign] of [['A', 1], ['B', -1]] as const) {
    const {tools, root, display} = cars[id];
    const appliedPose = pose(4 + sign, sign * 2.2, sign * Math.PI / 2);
    view.setBodyPose(id, appliedPose);
    const bodyAnchor = tools.hotspots().find(h => h.id === 'body')!;
    const tireAnchor = tools.hotspots().find(h => h.id === 'tyre_FL')!;
    const measurement = tools.measure(bodyAnchor.anchor, tireAnchor.anchor);
    const ruler = tools.root.getObjectsByProperty('type', 'Line').find(node => node instanceof THREE.Line);
    assert.ok(ruler instanceof THREE.Line && ruler.visible);
    const rotor = display.draws.find(node => node.userData.instance === 'FL' && node.userData.assemblyRole === 'wheel-tyre')!;
    const caliper = display.draws.find(node => node.userData.instance === 'FL' && node.userData.assemblyRole === 'wheel-caliper')!;
    const firstVertex = new THREE.Vector3(...tireAnchor.anchor.localM);
    const spin = sign * 0.6, steer = sign * 0.25;
    const turn = new THREE.Vector3(0, 0, 1), axle = new THREE.Vector3(0, 1, 0);
    const pivot = new THREE.Vector3(...wheelCenters.FL);
    const del = firstVertex.clone().sub(pivot);
    const spunM = del.clone().applyAxisAngle(axle, spin).applyAxisAngle(turn, steer).add(pivot);
    const steeredM = del.clone().applyAxisAngle(turn, steer).add(pivot);
    tools.setWheelMotion(motion(spin, steer));
    point(new THREE.Vector3().fromBufferAttribute(ruler.geometry.getAttribute('position'), 1), spunM, `${id} ruler follows the spinning anchor`);
    view.renderSampleFrame();
    point(new THREE.Vector3().applyMatrix4(root.matrixWorld), appliedPose.positionM, `${id} world pose`);
    point(firstVertex.clone().applyMatrix4(rotor.matrixWorld), root.localToWorld(spunM.clone()), `${id} rotor draw`);
    point(firstVertex.clone().applyMatrix4(display.objects[tireAnchor.anchor.nativeBatch!]!.matrixWorld),
      root.localToWorld(spunM.clone()), `${id} rotor identity`);
    point(firstVertex.clone().applyMatrix4(caliper.matrixWorld), root.localToWorld(steeredM), `${id} caliper steers without spin`);
    assert.equal(tools.state().measurement?.distanceM, measurement.distanceM);
    assert.equal(measurement.authority, 'native-display-binary64');

    tools.setSection({axis: 0, offsetM: 0.5, retainPositive: true});
    tools.setVisibility('tyre_FL', false);
    tools.setHotspots(true);
    const marker = tools.root.getObjectByName('tyre_FL native hotspot')!;
    assert.equal(marker.visible, false);
    tools.setVisibility('tyre_FL', true);
    assert.equal(marker.visible, true);
    point(marker.position, spunM, `${id} visible marker uses latest wheel anchor`);
    tools.setHotspots(false);
    tools.setWheelMotion(motion(-spin, steer));
    assert.equal(marker.visible, false);
    tools.setHotspots(true);
    assert.equal(marker.visible, true);
    point(marker.position, del.clone().applyAxisAngle(axle, -spin).applyAxisAngle(turn, steer).add(pivot),
      `${id} reopened hotspot follows the changed wheel angle`);
    assert.equal(tools.root.getObjectByName('body native hotspot')?.visible, false);
    const segments = tools.sectionSegments();
    assert.equal(segments.length, 1);
    assert.ok(segments[0]!.every(p => Math.abs(p[0] - 0.5) < 1e-12));
    const shell = display.draws.find(node => node.userData.component === 'body-shell')!;
    assert.ok(!Array.isArray(shell.material));
    const clip = shell.material.clippingPlanes?.[0];
    assert.ok(clip);
    assert.ok(Math.abs(clip.distanceToPoint(root.localToWorld(new THREE.Vector3(0.5, 0.2, 0)))) < 1e-12);

    const aim = (x: number) => {
      const target = root.localToWorld(new THREE.Vector3(x, 0.2, 0));
      camera.position.copy(target).add(new THREE.Vector3(0, 0, 4));
      camera.lookAt(target);
      return view.pickBody(id, [640, 360]);
    };
    const hit = aim(0.65);
    assert.ok(hit);
    assert.equal(hit.nativeBatch, 0);
    point(new THREE.Vector3(...hit.localM), [0.65, 0.2, 0], `${id} clipped shell pick`);
    assert.equal(aim(0.2), null);
    tools.setVisibility('body', false);
    assert.equal(aim(0.65), null);
    tools.setVisibility('body', true);
    tools.setSection(null);
    assert.equal(aim(0.2)?.nativeBatch, 0);
    assert.equal(tools.root.getObjectByName('body native hotspot')?.visible, true);

    tools.setSection({axis: 0, offsetM: 0.5, retainPositive: true});
    view.setBodyPose(id, pose(6 + sign, sign * 2.2, sign * 0.4));
    const movedClip = shell.material.clippingPlanes?.[0];
    assert.ok(movedClip);
    assert.ok(Math.abs(movedClip.distanceToPoint(root.localToWorld(new THREE.Vector3(0.5, 0.2, 0)))) < 1e-12);
    assert.equal(aim(0.65)?.nativeBatch, 0);
  }
});

const gravityName = 'gravityWorldZForceN';
const aeroName = 'aeroLongitudinalForceN';

function sample(acceptedStep: number): NativeSample {
  return {
    generation: 1, acceptedStep, status: 'paused', model: 'legacy', modelVersion: 'fixture',
    integrator: 'fixture', units: 'SI', coordinates: 'RH_X_FORWARD_Y_LEFT_Z_UP', scientificStatus: 'unvalidated', durable: false,
    sides: sides.map((id, index) => {
      const pointM: PointM = [4 + acceptedStep, index, 1];
      const forces = [
        {name: gravityName, pointM, vectorN: [0, 0, -10000] as const},
        {name: aeroName, pointM, vectorN: [-10 * acceptedStep, 3 * index, -2] as const},
      ].filter(force => !(acceptedStep === 2 && id === 'B' && force.name === gravityName));
      return {id, powertrain: id === 'A' ? 'combustion' : 'electric', motion: {}, extended: null,
        spatial: {...pose(4 + acceptedStep, index, 0.3 * acceptedStep), forces},
        quantities: forces.map(force => ({name: force.name, value: force.name === gravityName ? -10000 : -10 * acceptedStep,
          frame: force.name === gravityName ? 'world Z' : 'body +X', unit: 'N', point: 'lumped CG',
          pointUnavailableReason: '', unavailableReason: '', meaning: 's08-refresh-fixture'})),
      };
    }),
  };
}

test('A/B #429 forces track changed committed frames and world pose while preserving per-car visibility', t => {
  const {view, cars} = setup(t);
  const samples = [sample(1), sample(2)];
  const run: NativeRun = {samples, job: {runId: 's08-refresh-fixture', state: 'paused', artifacts: [],
    error: null, process: null, status: null}, artifacts: []};
  for (const current of samples) {
    const forces = nativeForceOverlay(run, current);
    for (const native of current.sides) {
      const {id, spatial} = native;
      assert.ok(spatial);
      const {tools} = cars[id];
      const sidePose = spatial.positionM.map((n, i) => n + nativeDisplayOffsetM(id)[i]!) as [number, number, number];
      view.setBodyPose(id, {...spatial, positionM: sidePose});
      view.setNativeForces(id, forces[id]);
      if (current.acceptedStep === 1 && id === 'A') tools.setNativeForceVisible(aeroName, false);
      // A pose update with the same force data must keep the arrow at its recorded world point.
      view.setBodyPose(id, pose(sidePose[0] + 0.5, sidePose[1], -0.4));
      const arrows: THREE.ArrowHelper[] = [];
      tools.root.traverse(node => { if (node instanceof THREE.ArrowHelper) arrows.push(node); });
      assert.deepEqual(arrows.map(arrow => arrow.name), spatial.forces.map(force => force.name));
      for (const nativeForce of spatial.forces) {
        const arrow = arrows.find(item => item.name === nativeForce.name)!;
        const expectedBase = new THREE.Vector3(...nativeForce.pointM).add(new THREE.Vector3(0, id === 'A' ? 2.2 : -2.2, 0));
        const expectedTip = expectedBase.clone().addScaledVector(new THREE.Vector3(...nativeForce.vectorN),
          nativeForce.name === gravityName ? 0.00005 : 0.01);
        assert.equal(arrow.visible, id !== 'A' || nativeForce.name !== aeroName);
        point(arrow.getWorldPosition(new THREE.Vector3()), expectedBase, `${id} ${nativeForce.name} base`);
        point(arrow.cone.getWorldPosition(new THREE.Vector3()), expectedTip, `${id} ${nativeForce.name} tip`);
      }
      assert.ok(tools.state().nativeForces.every(force => force.sourceIdentity === `s08-refresh-fixture/g1/step${current.acceptedStep}`));
    }
    view.renderSampleFrame();
  }
  cars.A.tools.setNativeForceVisible(aeroName, true);
  assert.equal(cars.A.tools.root.getObjectByName(aeroName)?.visible, true);
});

test('A/B PNG export discards the canvas blob if GL is lost before encoding returns', async t => {
  const {view, gl, renderer} = setup(t);
  const pendingEncodes: BlobCallback[] = [];
  Object.assign(renderer.domElement, {
    toBlob(callback: BlobCallback) { pendingEncodes.push(callback); },
  });
  const deliver = (blob: Blob) => {
    const finishEncoding = pendingEncodes.shift();
    assert.ok(finishEncoding, 'capture has entered the canvas encoder');
    finishEncoding(blob);
  };
  let lost = false;
  gl.isContextLost = () => lost;
  const interruptedBlob = new Blob(['interrupted canvas'], {type: 'image/png'});
  const freshBlob = new Blob(['fresh canvas'], {type: 'image/png'});
  const interrupted = view.capturePng();
  lost = true;
  deliver(interruptedBlob);
  const first = (await Promise.allSettled([interrupted]))[0]!;
  lost = false;

  const fresh = view.capturePng();
  deliver(freshBlob);
  const result = await fresh;
  assert.equal(result.png, freshBlob);
  assert.equal(result.metadata.geometryHash, body.identity.scientificGeometryHash);
  t.diagnostic(JSON.stringify({interrupted: first.status, fresh: 'fulfilled'}));
  assert.equal(first.status, 'rejected');
  if (first.status === 'rejected') assert.equal(first.reason.name, 'GeometryError');
});
