import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import type {CanonicalBody, ComponentId, PointM} from '../src/geometry-loader.ts';
import {NativeDisplay, NativeDisplaySlot} from '../src/native-display.ts';
import {SceneTools} from '../src/scene-tools.ts';
import {assembleStudio, displayBatchMergeKey, disposeAssembly} from '../src/studio-assemble.ts';
import {detailPartVisible, detailScanNeeded, liveDetailNear, projectedDetailDistance, studioBoundsNdc, studioFitPose, studioVisibleFitPoints} from '../src/studio-view.ts';

const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
const hash = 'a'.repeat(64);

function component(id: ComponentId, index: number, translationM: PointM) {
  return {id, index, role: id === 'closed_body' ? 'external-packaging-boundary' : 'external-tyre-surface', translationM, quaternionWxyz: [1, 0, 0, 0] as const};
}

function syntheticBody(): CanonicalBody {
  const digest = 'cd'.repeat(32);
  return {
    identity: {packageHash: 'ab'.repeat(32), scientificGeometryHash: digest, sourceInputSha256: 'ef'.repeat(32), geometryId: 'original-sculpted-fastback-engineering-v2', assemblyHash: '11'.repeat(32), appearanceHash: '22'.repeat(32)},
    components: [
      component('closed_body', 0, [0, 0, 0]),
      component('tyre_FL', 1, [1.4, 0.86, 0.35]),
      component('tyre_FR', 2, [1.4, -0.86, 0.35]),
      component('tyre_RL', 3, [-1.4, 0.86, 0.35]),
      component('tyre_RR', 4, [-1.4, -0.86, 0.35]),
    ],
    vertices: [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
    triangles: [{vertices: [0, 1, 2], component: 0, patch: 0}],
    solverReady: false, mapEligible: false,
  };
}

function batch(over: Partial<DisplayBatch> & Pick<DisplayBatch, 'component' | 'canonicalPart' | 'owner'>): DisplayBatch {
  return {
    nativeMaterial: over.nativeMaterial ?? {assemblyRole: '', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''},
    instance: over.instance ?? '',
    source: 'src/model_studio.cpp#' + over.component,
    primitive: 'triangles', glPrimitive: 4, visible: true,
    vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3, matrix: identity,
    rgba: over.rgba ?? [0.2, 0.2, 0.2, 1], specular: [0.1, 0.1, 0.1, 1], materialClass: 'native-fixed',
    shininess: 8, lighting: true, blend: false, lineWidth: 1, pointSize: 1,
    positions: over.positions ?? [0, 0, 0, 1, 0, 0, 0, 1, 0],
    normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
    ...over,
  };
}

function packet(batches: readonly DisplayBatch[], surface: NativeDisplayPacket['surface'] = 'sculpted-scene'): NativeDisplayPacket {
  return {
    identity: {manifestSha256: hash, displayAssetHash: hash, sourceInputSha256: hash, displayGeometryHash: hash, displayAssemblyHash: hash, displayAppearanceHash: hash},
    surface, object: 'body', mode: 0, crankRadians: 0, hoodDegrees: 0, electric: false, awd: false, neutralTrack: true,
    showStructure: false, effects: false, appearance: 'A', engineeringBodyId: 'original-sculpted-fastback-engineering-v2',
    groups: [
      {id: 'body', owner: 'body', status: 'separable', reason: 'fixture'},
      {id: 'cabin', owner: 'body', status: 'merged', reason: 'fixture'},
      {id: 'wheels', owner: 'wheels', status: 'separable', reason: 'fixture'},
      {id: 'engine', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'drivetrain', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'suspension', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'aeroTrim', owner: 'body', status: 'merged', reason: 'fixture'},
      {id: 'interior', owner: '', status: 'unavailable', reason: 'fixture'},
    ],
    wheelInstances: ['FL', 'FR', 'RL', 'RR'], batches, boundsM: {min: [0, 0, 0], max: [2, 2, 2]},
    solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN', completeCollision: 'UNKNOWN', sweepStatus: 'UNKNOWN',
  };
}

function slotFor(packetBody: NativeDisplayPacket): NativeDisplaySlot {
  const display = new NativeDisplay(packetBody);
  const root = new THREE.Group();
  root.add(display.root);
  return {display, root, dispose() { display.dispose(); }} as unknown as NativeDisplaySlot;
}

test('native display merges shared batches and keeps batch slots for picking', () => {
  const batches = [
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', positions: [0, 0, 0, 1, 0, 0, 0, 1, 0]}),
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', positions: [2, 0, 0, 3, 0, 0, 2, 1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}, positions: [0, 0, 0.9, 0.1, 0, 0.9, 0, 0.1, 0.9]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-rotor', materialPart: 'rim', materialSolid: 1, constructionInstance: '', constructionCell: ''}, rgba: [0.5, 0.5, 0.5, 1]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-caliper', materialPart: 'caliper', materialSolid: 1, constructionInstance: '', constructionCell: ''}, rgba: [0.1, 0.4, 0.5, 1]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body'}),
  ];
  const display = new NativeDisplay(packet(batches));
  try {
    assert.equal(display.objects.length, batches.length);
    assert.equal(display.draws.length, batches.length - 1);
    assert.notEqual(display.objects[0], display.objects[1]);
    assert.equal(display.objects[0]?.geometry.getAttribute('position').count, 3);
    assert.equal(display.objects[1]?.geometry.getAttribute('position').count, 3);
    assert.deepEqual(display.objects[0]?.userData, {component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', instance: '', source: 'src/model_studio.cpp#trim', primitive: 'triangles', glPrimitive: 4, materialClass: 'native-fixed', assemblyRole: '', motion: ''});
    assert.notEqual(display.objects[2], display.objects[3]);
    assert.notEqual(display.objects[3], display.objects[4]);
    assert.equal(display.objects[4]?.userData.motion, 'knuckle');
    const merged = display.draws.find(object => object.userData.component === 'trim');
    assert.ok(merged);
    const slot = display.batchSlot(1);
    assert.equal(slot.vertexStart, 3);
    assert.equal(display.batchIndexAt(merged, 3), 1);
    assert.equal(display.packet.identity.displayGeometryHash, hash);
  } finally {
    display.dispose();
  }
});

test('omitted wheel roles do not weld caliper, rotor and tyre', () => {
  const shared = {rgba: [0.4, 0.4, 0.4, 1] as const};
  const omitted = [
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', ...shared, nativeMaterial: {assemblyRole: '', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', ...shared, nativeMaterial: {assemblyRole: '', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', ...shared, nativeMaterial: {assemblyRole: 'wheel-caliper', materialPart: 'caliper', materialSolid: 1, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', ...shared, nativeMaterial: {assemblyRole: 'wheel-rotor', materialPart: 'rim', materialSolid: 1, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', ...shared, nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
  ];
  const keys = omitted.map((item, index) => displayBatchMergeKey(item, index, false));
  assert.equal(new Set(keys).size, 5);
  const studio = assembleStudio(packet(omitted, 'model-studio'));
  const native = new NativeDisplay(packet(omitted));
  try {
    const studioRoles = studio.root.getObjectByName('wheels')?.children.map(child => String(child.userData.assemblyRole || 'omitted')) ?? [];
    assert.equal(studioRoles.length, 5);
    assert.equal(native.draws.length, 5);
    assert.equal(native.objects.length, 5);
    assert.equal(new Set(native.objects).size, 5);
  } finally {
    disposeAssembly(studio);
    native.dispose();
  }
});

test('pick after a legal merge still returns the producer batch id', () => {
  const body = syntheticBody();
  const batches = [
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', nativeMaterial: {assemblyRole: '', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}, positions: [0, 0, 0, 0.4, 0, 0, 0, 0, 0.4]}),
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', positions: [10, 0, 0, 12, 0, 0, 10, 0, 2]}),
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', positions: [10, 0, 2, 12, 0, 2, 10, 0, 4]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
  ];
  const paint = new THREE.MeshPhysicalMaterial();
  const tools = new SceneTools(body, paint);
  const slot = slotFor(packet(batches));
  try {
    tools.attachNativeDisplay(slot);
    const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 30);
    camera.up.set(0, 0, 1);
    camera.position.set(11, -5, 3);
    camera.lookAt(11, 0, 3);
    const hit = tools.pick([0, 0], camera);
    assert.ok(hit);
    assert.equal(hit.nativeBatch, 2);
    assert.equal(slot.display?.draws.length, 6);
  } finally {
    tools.dispose();
    paint.dispose();
  }
});

test('repeated wheel pose skips static child matrix writes and still updates steer, reverse and explode', () => {
  const body = syntheticBody();
  const batches = [
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body'}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-rotor', materialPart: 'rim', materialSolid: 1, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-caliper', materialPart: 'caliper', materialSolid: 1, constructionInstance: '', constructionCell: ''}, rgba: [0.1, 0.3, 0.5, 1]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
  ];
  const paint = new THREE.MeshPhysicalMaterial();
  const tools = new SceneTools(body, paint);
  const slot = slotFor(packet(batches));
  try {
    tools.attachNativeDisplay(slot);
    const first = tools.wheelTransformCounts();
    assert.ok(first.childWrites > 0);
    const rotor = slot.display?.objects[1];
    const caliper = slot.display?.objects[2];
    assert.ok(rotor && caliper);
    tools.root.updateWorldMatrix(true, true);
    const restRotor = rotor.matrixWorld.clone();
    tools.setWheelMotion({kind: 'available', model: 'legacy', frontAngleRad: 0, rearAngleRad: 0, steerAngleRad: 0, sourceIdentity: 's08'});
    const afterZero = tools.wheelTransformCounts();
    tools.setWheelMotion({kind: 'available', model: 'legacy', frontAngleRad: 0, rearAngleRad: 0, steerAngleRad: 0, sourceIdentity: 's08'});
    const skipped = tools.wheelTransformCounts();
    assert.equal(skipped.childWrites, afterZero.childWrites);
    assert.ok(skipped.childSkips > afterZero.childSkips);
    const restRotorLocal = rotor.matrix.clone();
    const drawRotor = slot.display?.draws.find(object => object.userData.assemblyRole === 'wheel-rotor');
    assert.ok(drawRotor);
    tools.setWheelMotion({kind: 'available', model: 'legacy', frontAngleRad: 1.2, rearAngleRad: -0.4, steerAngleRad: 0.25, sourceIdentity: 's08'});
    tools.root.updateWorldMatrix(true, true);
    assert.ok(rotor.matrix.elements.every((value, index) => Math.abs(value - restRotorLocal.elements[index]!) < 1e-12));
    assert.ok(rotor.matrixWorld.elements.some((value, index) => Math.abs(value - restRotor.elements[index]!) > 1e-9));
    assert.ok(drawRotor.matrixWorld.elements.every((value, index) => Math.abs(value - rotor.matrixWorld.elements[index]!) < 1e-9));
    tools.root.updateWorldMatrix(true, true);
    const spunCaliper = caliper.matrixWorld.clone();
    tools.setWheelMotion({kind: 'available', model: 'legacy', frontAngleRad: 2.0, rearAngleRad: -0.4, steerAngleRad: 0.25, sourceIdentity: 's08'});
    tools.root.updateWorldMatrix(true, true);
    assert.ok(caliper.matrixWorld.elements.every((value, index) => Math.abs(value - spunCaliper.elements[index]!) < 1e-8));
    tools.setExplode(0.5);
    tools.setVisibility('wheels', false);
    tools.setVisibility('wheels', true);
    tools.setWheelMotion({kind: 'unavailable', reason: '尚无已提交原生样本'});
    tools.setExplode(0);
    tools.root.updateWorldMatrix(true, true);
    assert.ok(rotor.matrixWorld.elements.every((value, index) => Math.abs(value - restRotor.elements[index]!) < 1e-6));
    const replacement = slotFor(packet(batches));
    tools.attachNativeDisplay(replacement);
    assert.ok(tools.wheelTransformCounts().childWrites > skipped.childWrites);
    replacement.dispose();
  } finally {
    tools.dispose();
    paint.dispose();
  }
});

test('detail scan skips unchanged distance and restores near tread after hide, hood flag and hysteresis', () => {
  assert.equal(detailScanNeeded(false, true, true), false);
  assert.equal(detailScanNeeded(true, true, true), true);
  assert.equal(liveDetailNear(true, 9), false);
  assert.equal(liveDetailNear(false, 5), true);
  assert.equal(liveDetailNear(true, 7.2), true);
  const tread = {detail: 'near' as const, owner: 'wheels', instance: 'FL'};
  assert.equal(detailPartVisible(tread, true, [], []), true);
  assert.equal(detailPartVisible(tread, false, [], []), false);
  assert.equal(detailPartVisible(tread, true, [], ['FL']), false);
  assert.equal(detailPartVisible(tread, true, ['wheels'], []), false);
  assert.ok(Math.abs(projectedDetailDistance(7.4, 1080, 28) - 7.4 * 720 / 1080) < 1e-12);
  assert.ok(Math.abs(projectedDetailDistance(7.4, 720, 15) - 3.91) < 0.01);
  assert.equal(liveDetailNear(false, projectedDetailDistance(7.4, 720, 28)), false);
  assert.equal(liveDetailNear(false, projectedDetailDistance(7.4, 1080, 28)), true);
  assert.equal(liveDetailNear(false, projectedDetailDistance(7.4, 720, 15)), true);
  assert.ok(Math.abs(projectedDetailDistance(7.4, 720, 28, 1.8) - 7.4 / 1.8) < 1e-12);
  assert.equal(liveDetailNear(false, projectedDetailDistance(7.4, 720, 28, 1.8)), true);
  assert.equal(liveDetailNear(true, 7.4), true);
});

test('point size and line width stay in the merge key of submitted draws', () => {
  const point = (pointSize: number, x: number): DisplayBatch => batch({
    component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', primitive: 'points', glPrimitive: 0,
    pointSize, positions: [x, 0, 0, x + 0.2, 0, 0, x, 0.2, 0],
  });
  const line = (lineWidth: number, x: number): DisplayBatch => batch({
    component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', primitive: 'lines', glPrimitive: 1,
    lineWidth, vertexCount: 2, indexCount: 2, positions: [x, 0, 0, x + 1, 0, 0], normals: [0, 0, 1, 0, 0, 1], indices: [0, 1],
  });
  const pointsDiff = new NativeDisplay(packet([point(1, 0), point(6, 2)]));
  const pointsSame = new NativeDisplay(packet([point(6, 0), point(6, 2)]));
  const linesDiff = new NativeDisplay(packet([line(1, 0), line(6, 3)]));
  const linesSame = new NativeDisplay(packet([line(6, 0), line(6, 3)]));
  try {
    const pointSizes = pointsDiff.draws.map(object => object.material instanceof THREE.PointsMaterial ? object.material.size : NaN);
    assert.deepEqual(pointSizes, [1, 6]);
    assert.equal(pointsSame.draws.length, 1);
    assert.equal(pointsSame.draws[0]?.material instanceof THREE.PointsMaterial && pointsSame.draws[0].material.size, 6);
    assert.equal(pointsSame.batchIndexAt(pointsSame.draws[0]!, 3), 1);
    const lineWidths = linesDiff.draws.map(object => object.material instanceof THREE.LineBasicMaterial ? object.material.linewidth : NaN);
    assert.deepEqual(lineWidths, [1, 6]);
    assert.equal(linesSame.draws.length, 1);
    assert.equal(linesSame.draws[0]?.material instanceof THREE.LineBasicMaterial && linesSame.draws[0].material.linewidth, 6);
    assert.equal(linesSame.batchIndexAt(linesSame.draws[0]!, undefined, 2), 1);
  } finally {
    pointsDiff.dispose(); pointsSame.dispose(); linesDiff.dispose(); linesSame.dispose();
  }
});

test('identity views share merged position and normal buffers and keep producer indices', () => {
  const batches = [
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', positions: [0, 0, 0, 1, 0, 0, 0, 1, 0]}),
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', positions: [2, 0, 0, 3, 0, 0, 2, 1, 0]}),
  ];
  const display = new NativeDisplay(packet(batches));
  try {
    assert.equal(display.objects.length, 2);
    assert.equal(display.draws.length, 1);
    const draw = display.draws[0]!;
    assert.equal(display.objects[0]?.geometry.getAttribute('position').array.buffer, draw.geometry.getAttribute('position').array.buffer);
    assert.equal(display.objects[1]?.geometry.getAttribute('normal').array.buffer, draw.geometry.getAttribute('normal').array.buffer);
    assert.deepEqual([...display.objects[0]!.geometry.index!.array], [0, 1, 2]);
    assert.deepEqual([...display.objects[1]!.geometry.index!.array], [0, 1, 2]);
    assert.equal(display.objects[1]?.geometry.getAttribute('position').array[0], Math.fround(2));
    const report = display.allocationReport();
    assert.equal(report.drawGeometries, 1);
    assert.equal(report.identityGeometries, 2);
    assert.ok(report.identityIndexBytes > 0);
    assert.ok(report.drawIndexBytes > 0);
  } finally {
    display.dispose();
  }
});

test('draw objects and anchors stay aligned through steer, reverse, explode, hide and package swap', () => {
  const body = syntheticBody();
  const batches = [
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', nativeMaterial: {assemblyRole: '', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}, positions: [0, 0, 0, 0.4, 0, 0, 0, 0, 0.4]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-rotor', materialPart: 'rim', materialSolid: 1, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-caliper', materialPart: 'caliper', materialSolid: 1, constructionInstance: '', constructionCell: ''}, rgba: [0.1, 0.3, 0.5, 1]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
  ];
  const paint = new THREE.MeshPhysicalMaterial();
  const tools = new SceneTools(body, paint);
  const slot = slotFor(packet(batches));
  const check = () => {
    const display = slot.display!;
    tools.root.updateWorldMatrix(true, true);
    for (let i = 0; i < display.objects.length; i++) {
      const identity = display.objects[i]!;
      const draw = display.draws.find(object => (object.userData.batchSlots as {batchIndex: number}[]).some(item => item.batchIndex === i));
      assert.ok(draw);
      assert.equal(identity.visible, display.packet.batches[i]?.visible);
    }
    const rotor = display.objects[1]!;
    const drawRotor = display.draws.find(object => object.userData.assemblyRole === 'wheel-rotor')!;
    assert.ok(rotor.matrixWorld.elements.every((value, index) => Math.abs(value - drawRotor.matrixWorld.elements[index]!) < 1e-9));
    const anchor = tools.hotspots().find(item => item.id === 'body' || item.anchor.nativeBatch === 0);
    assert.ok(anchor);
    assert.equal(anchor.anchor.nativeBatch, 0);
  };
  try {
    tools.attachNativeDisplay(slot);
    tools.setHotspots(true);
    check();
    tools.setWheelMotion({kind: 'available', model: 'legacy', frontAngleRad: 0.8, rearAngleRad: -0.3, steerAngleRad: 0.2, sourceIdentity: 's08'});
    check();
    tools.setWheelMotion({kind: 'available', model: 'legacy', frontAngleRad: -0.8, rearAngleRad: 0.3, steerAngleRad: -0.2, sourceIdentity: 's08'});
    check();
    tools.setWheelMotion({kind: 'unavailable', reason: '尚无已提交原生样本'});
    check();
    tools.setExplode(0.4);
    check();
    tools.setVisibility('wheels', false);
    tools.setVisibility('wheels', true);
    check();
    tools.setSection({axis: 2, offsetM: 0.1, retainPositive: true});
    const drawPaint = slot.display!.draws.find(object => object.userData.component === 'body-shell');
    assert.ok(drawPaint);
    const material = drawPaint.material;
    assert.ok(!Array.isArray(material) && (material.clippingPlanes?.length ?? 0) > 0);
    tools.setStructure(true);
    assert.ok(!Array.isArray(material) && 'wireframe' in material && material.wireframe === true);
    tools.setStructure(false);
    tools.setSection(null);
    tools.setExplode(0);
    const replacement = slotFor(packet(batches));
    tools.attachNativeDisplay(replacement);
    replacement.display!.root.updateWorldMatrix(true, true);
    assert.equal(replacement.display!.objects.length, batches.length);
    replacement.dispose();
  } finally {
    tools.dispose();
    paint.dispose();
  }
});

test('twenty load and dispose rounds release native and studio resources', () => {
  const batches = [
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1]}),
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body'}),
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', positions: [2, 0, 0, 3, 0, 0, 2, 1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
  ];
  const input = packet(batches);
  let disposedGeometry = 0;
  for (let round = 0; round < 20; round++) {
    const display = new NativeDisplay(input);
    const assembly = assembleStudio(input);
    const draws = display.draws.length;
    assert.ok(draws < display.objects.length);
    const owned = new Set([...display.objects, ...display.draws].map(object => object.geometry));
    for (const geometry of owned) geometry.addEventListener('dispose', () => { disposedGeometry += 1; });
    display.dispose();
    disposeAssembly(assembly);
    assert.equal(display.root.children.length, 0);
    assert.equal(assembly.root.children.length, 0);
  }
  const probe = new NativeDisplay(input);
  const geometryCount = new Set([...probe.objects, ...probe.draws].map(object => object.geometry)).size;
  probe.dispose();
  assert.equal(disposedGeometry, 20 * geometryCount);
});

test('failed native replacement keeps the previous valid display', async () => {
  const slot = new NativeDisplaySlot();
  const reader = async () => {
    throw new Error('controlled load failure');
  };
  try {
    await assert.rejects(() => slot.read(reader, {manifestSha256: hash, displayAssetHash: hash, sourceInputSha256: hash}));
    assert.equal(slot.display, null);
    const first = packet([
      batch({component: 'body-shell', canonicalPart: 'body', owner: 'body'}),
      batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
      batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
      batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
      batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0, constructionInstance: '', constructionCell: ''}}),
    ]);
    const live = new NativeDisplay(first);
    slot.root.add(live.root);
    assert.equal(slot.display, null);
    live.dispose();
  } finally {
    slot.dispose();
  }
});

test('narrow studio aspect pulls the fit camera back until the bounds stay inside NDC', () => {
  const bounds = {min: [-2.35, -0.95, 0] as const, max: [2.35, 0.95, 1.45] as const};
  const wide = studioFitPose(bounds, 949 / 474);
  const narrow = studioFitPose(bounds, 375 / 574);
  const wideNdc = studioBoundsNdc(bounds, wide, 949 / 474);
  const narrowNdc = studioBoundsNdc(bounds, narrow, 375 / 574);
  const oldNarrow = studioBoundsNdc(bounds, wide, 375 / 574);
  assert.ok(wideNdc.minX >= -1 && wideNdc.maxX <= 1 && wideNdc.minY >= -1 && wideNdc.maxY <= 1);
  assert.ok(oldNarrow.minX < -1 || oldNarrow.maxX > 1);
  assert.ok(narrowNdc.minX >= -0.95 && narrowNdc.maxX <= 0.95 && narrowNdc.minY >= -0.95 && narrowNdc.maxY <= 0.95);
  const wideDistance = Math.hypot(wide.position[0] - wide.target[0], wide.position[1] - wide.target[1], wide.position[2] - wide.target[2]);
  const narrowDistance = Math.hypot(narrow.position[0] - narrow.target[0], narrow.position[1] - narrow.target[1], narrow.position[2] - narrow.target[2]);
  assert.ok(narrowDistance > wideDistance);
  const span = Math.max(bounds.max[0] - bounds.min[0], bounds.max[1] - bounds.min[1], bounds.max[2] - bounds.min[2], 0.5);
  const previous = Math.hypot(span * 0.95, span * 0.72, span * 0.42);
  const previousWide = studioBoundsNdc(bounds, {
    target: wide.target,
    position: [wide.target[0] + span * 0.95, wide.target[1] - span * 0.72, wide.target[2] + span * 0.42],
    near: wide.near, far: wide.far,
  }, 949 / 474);
  if (previousWide.minX >= -1 && previousWide.maxX <= 1 && previousWide.minY >= -1 && previousWide.maxY <= 1)
    assert.ok(Math.abs(wideDistance - previous) < 1e-9);
});

test('empty AABB corners do not push a wide camera away when visible geometry already fits', () => {
  const bounds = {min: [-2.35, -1.15, 0] as const, max: [2.35, 1.15, 1.45] as const};
  const visible = new Float64Array([
    -2.1, -0.7, 0.2, 2.1, -0.7, 0.2, -2.1, 0.7, 0.2, 2.1, 0.7, 0.2,
    -2.1, -0.7, 1.2, 2.1, -0.7, 1.2, -2.1, 0.7, 1.2, 2.1, 0.7, 1.2,
  ]);
  const span = Math.max(bounds.max[0] - bounds.min[0], bounds.max[1] - bounds.min[1], bounds.max[2] - bounds.min[2], 0.5);
  const previous = Math.hypot(span * 0.95, span * 0.72, span * 0.42);
  const aabbWide = studioFitPose(bounds, 949 / 474);
  const visibleWide = studioFitPose(bounds, 949 / 474, 40, visible);
  const aabbDistance = Math.hypot(aabbWide.position[0] - aabbWide.target[0], aabbWide.position[1] - aabbWide.target[1], aabbWide.position[2] - aabbWide.target[2]);
  const visibleDistance = Math.hypot(visibleWide.position[0] - visibleWide.target[0], visibleWide.position[1] - visibleWide.target[1], visibleWide.position[2] - visibleWide.target[2]);
  assert.ok(Math.abs(visibleDistance - previous) < 1e-9);
  assert.ok(aabbDistance > visibleDistance);
  const visibleNarrow = studioFitPose(bounds, 375 / 574, 40, visible);
  const narrowDistance = Math.hypot(visibleNarrow.position[0] - visibleNarrow.target[0], visibleNarrow.position[1] - visibleNarrow.target[1], visibleNarrow.position[2] - visibleNarrow.target[2]);
  assert.ok(narrowDistance > visibleDistance);
  const bodyPacket = packet([
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', visible: true, positions: [-2.1, -0.7, 0.2, 2.1, 0.7, 1.2, 0, 0, 0.7]}),
    batch({component: 'hood-supports', canonicalPart: 'body', owner: 'body', visible: false, positions: [-9, -9, -9, 9, 9, 9, 0, 0, 0]}),
  ]);
  const points = studioVisibleFitPoints({...bodyPacket, boundsM: bounds});
  assert.equal(points.length, 9);
});
