import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {GeometryError} from '../src/geometry-loader.ts';
import type {CanonicalBody, ComponentId, PointM} from '../src/geometry-loader.ts';
import {NativeDisplay, NativeDisplaySlot} from '../src/native-display.ts';
import {DISPLAY_FURNITURE_MEASUREMENT, INCOMPLETE_NATIVE_ANCHOR, SceneTools} from '../src/scene-tools.ts';
import type {SurfaceAnchor as Anchor} from '../src/scene-tools.ts';
import {FASTBACK_STUDIO_ANCHORS} from '../src/studio-motion.ts';
import {NATIVE_SURFACE_MISS, measurementPickMessage} from '../src/ui/native-scene-panel.ts';

const visualId = FASTBACK_STUDIO_ANCHORS.visualSurfaceId;
const identityMatrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
const hash = 'a'.repeat(64);
const other = 'b'.repeat(64);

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

function material(role: string, part = '', solid = 0) {
  return {assemblyRole: role, materialPart: part, materialSolid: solid, constructionInstance: '', constructionCell: ''};
}

function batch(over: Partial<DisplayBatch> & Pick<DisplayBatch, 'component' | 'canonicalPart' | 'owner' | 'instance'>): DisplayBatch {
  return {
    nativeMaterial: material(''), source: 'src/model_studio.cpp#' + over.component, primitive: 'triangles', glPrimitive: 4, visible: true,
    vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3, matrix: identityMatrix, rgba: [0.2, 0.2, 0.2, 1], specular: [0, 0, 0, 1],
    materialClass: 'native-fixed', shininess: 8, lighting: true, blend: false, lineWidth: 1, pointSize: 1,
    positions: [0, 0, 0, 1, 0, 0, 0, 1, 0], normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2], ...over,
  };
}

function packet(body: CanonicalBody, asset: string, batches: readonly DisplayBatch[]): NativeDisplayPacket {
  return {
    identity: {manifestSha256: asset, displayAssetHash: asset, sourceInputSha256: asset, displayGeometryHash: asset, displayAssemblyHash: asset, displayAppearanceHash: asset},
    surface: 'sculpted-scene', object: 'body', mode: 0, crankRadians: 0, hoodDegrees: 0, electric: false, awd: false, neutralTrack: true,
    showStructure: false, effects: false, appearance: 'A', engineeringBodyId: body.identity.geometryId,
    groups: [
      {id: 'body', owner: 'body', status: 'separable', reason: 'fixture'},
      {id: 'cabin', owner: 'body', status: 'merged', reason: 'fixture'},
      {id: 'wheels', owner: 'wheels', status: 'separable', reason: 'fixture'},
      {id: 'engine', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'drivetrain', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'suspension', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'aeroTrim', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'interior', owner: '', status: 'unavailable', reason: 'fixture'},
    ],
    wheelInstances: ['FL', 'FR', 'RL', 'RR'], batches, boundsM: {min: [0, 0, 0], max: [1, 1, 1]},
    solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN', completeCollision: 'UNKNOWN', sweepStatus: 'UNKNOWN',
  };
}

function slotFor(packetBody: NativeDisplayPacket): NativeDisplaySlot {
  const display = new NativeDisplay(packetBody);
  const root = new THREE.Group();
  root.add(display.root);
  return {display, root, dispose() { display.dispose(); }} as unknown as NativeDisplaySlot;
}

function aim(tools: SceneTools, position: readonly [number, number, number], target: readonly [number, number, number]) {
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 30);
  camera.up.set(0, 0, 1);
  camera.position.set(position[0], position[1], position[2]);
  camera.lookAt(target[0], target[1], target[2]);
  return tools.pick([0, 0], camera);
}

function refusal(field: string) {
  return (error: unknown) => error instanceof GeometryError && error.code === 'Component' && error.field === field;
}

test('a miss and a display-furniture refusal are different outcomes', () => {
  assert.equal(measurementPickMessage(null, 'engineering'), NATIVE_SURFACE_MISS);
  assert.equal(measurementPickMessage({componentId: 'tyre_FL', localM: [0, 0, 0]}, 'display-furniture'), DISPLAY_FURNITURE_MEASUREMENT);
  assert.equal(measurementPickMessage({componentId: 'tyre_FL', localM: [0, 0, 0]}, 'engineering'), null);
  assert.notEqual(NATIVE_SURFACE_MISS, DISPLAY_FURNITURE_MEASUREMENT);
  assert.notEqual(NATIVE_SURFACE_MISS, INCOMPLETE_NATIVE_ANCHOR);
});

test('only the shared engineering mesh is measurable; unmarked trim stays selectable', () => {
  const body = syntheticBody();
  const before = JSON.stringify(body);
  const batches = [
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', instance: '', positions: [0, 0, 0, 0.4, 0, 0, 0, 0, 0.4], nativeMaterial: material('')}),
    batch({component: 'glass', canonicalPart: 'cabin', owner: 'body', instance: '', positions: [0, 0, 1.2, 0.2, 0, 1.2, 0, 0.2, 1.2], nativeMaterial: material('')}),
    batch({component: 'hood', canonicalPart: 'body', owner: 'body', instance: '', positions: [0, 0, 1.6, 0.2, 0, 1.6, 0, 0.2, 1.6], nativeMaterial: material('')}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', rgba: [1, 0, 0, 1], nativeMaterial: material('wheel-tyre', visualId + '/rim'), positions: [0, -0.98, 0, 3, -0.98, 0, 1.4, -0.98, 2]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', rgba: [0, 0, 0, 1], nativeMaterial: material('wheel-rotor', 'service/rim-carrier', 1), positions: [0, 0, 0, 0.1, 0, 0, 0, 0.1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: material('wheel-tyre'), positions: [0, 0, 0.9, 0.1, 0, 0.9, 0, 0.1, 0.9]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: material('wheel-tyre'), positions: [2, 0, 0, 2.1, 0, 0, 2, 0.1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: material('wheel-tyre'), positions: [3, 0, 0, 3.1, 0, 0, 3, 0.1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: material('wheel-tyre'), positions: [4, 0, 0, 4.1, 0, 0, 4, 0.1, 0]}),
    batch({component: 'trim', canonicalPart: 'aeroTrim', owner: 'body', instance: '', nativeMaterial: material(''), positions: [10, 0, 0, 12, 0, 0, 10, 0, 2]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: material('wheel-tyre', '', 1), positions: [0, 0, 0.2, 0.05, 0, 0.2, 0, 0.05, 0.2]}),
  ];
  const paint = new THREE.MeshPhysicalMaterial();
  const tools = new SceneTools(body, paint);
  const slot = slotFor(packet(body, hash, batches));
  try {
    tools.attachNativeDisplay(slot);
    assert.equal(tools.state().nativeDisplay?.solverReady, false);
    assert.equal(tools.state().nativeDisplay?.mapEligible, false);
    const display = slot.display;
    assert.ok(display);
    const hotspotIndexes = new Set(tools.hotspots().map(item => item.anchor.nativeBatch));
    assert.equal(hotspotIndexes.has(0), true);
    assert.equal(hotspotIndexes.has(1), true);
    assert.equal(hotspotIndexes.has(3), false);
    assert.equal(hotspotIndexes.has(4), false);
    assert.equal(hotspotIndexes.has(9), false);
    assert.equal(hotspotIndexes.has(10), false);
    const flHotspot = tools.hotspots().find(item => item.id === 'tyre_FL');
    assert.equal(flHotspot?.anchor.nativeBatch, 5);
    assert.equal(display.packet.batches[flHotspot?.anchor.nativeBatch ?? -1]?.nativeMaterial?.materialPart, '');
    assert.equal(display.packet.batches[flHotspot?.anchor.nativeBatch ?? -1]?.nativeMaterial?.assemblyRole, 'wheel-tyre');
    const picked = aim(tools, [1.4, -5, 0.585], [1.4, 0, 0.585]);
    assert.ok(picked);
    assert.equal(picked.nativeBatch, 3);
    assert.equal(tools.measurementAdmission(picked), 'display-furniture');
    assert.equal(measurementPickMessage(picked, 'display-furniture'), DISPLAY_FURNITURE_MEASUREMENT);
    const trimHit = aim(tools, [11, -5, 0.4], [11, 0, 0.4]);
    assert.ok(trimHit);
    assert.equal(trimHit.nativeBatch, 9);
    assert.equal(display.packet.batches[9]?.component, 'trim');
    assert.equal(display.packet.batches[9]?.nativeMaterial?.materialPart, '');
    assert.equal(tools.measurementAdmission(trimHit), 'display-furniture');
    const shellHit = aim(tools, [0.1, 5, 0.1], [0.1, 0, 0.1]);
    assert.ok(shellHit);
    assert.equal(shellHit.nativeBatch, 0);
    assert.equal(tools.measurementAdmission(shellHit), 'engineering');
    const missed = aim(tools, [40, -5, 8], [40, 0, 8]);
    assert.equal(missed, null);
    assert.equal(measurementPickMessage(missed, 'engineering'), NATIVE_SURFACE_MISS);
    const shell: Anchor = {componentId: 'closed_body', nativeBatch: 0, displayAssetHash: hash, localM: [0, 0, 0]};
    const glass: Anchor = {componentId: 'closed_body', nativeBatch: 1, displayAssetHash: hash, localM: [0, 0, 1.2]};
    const tyre: Anchor = {componentId: 'tyre_FR', nativeBatch: 6, displayAssetHash: hash, localM: [2, 0, 0]};
    const carrier: Anchor = {componentId: 'tyre_FL', nativeBatch: 4, displayAssetHash: hash, localM: [0, 0, 0]};
    const sidewall: Anchor = {componentId: 'tyre_FL', nativeBatch: 10, displayAssetHash: hash, localM: [0, 0, 0.2]};
    const kept = tools.measure(shell, tyre);
    assert.equal(kept.distanceM, 2);
    assert.equal(kept.authority, 'native-display-binary64');
    assert.equal(kept.geometryHash, body.identity.scientificGeometryHash);
    const glassMeasure = tools.measure(glass, shell);
    assert.equal(glassMeasure.authority, 'native-display-binary64');
    assert.equal(glassMeasure.distanceM, 1.2);
    const centres = tools.measure({componentId: 'tyre_FL', localM: [0, 0, 0]}, {componentId: 'tyre_FR', localM: [0, 0, 0]});
    assert.equal(centres.authority, 'canonical-binary64');
    assert.equal(centres.distanceM, 1.72);
    assert.equal(centres.geometryHash, body.identity.scientificGeometryHash);
    const mixed = tools.measure(tyre, {componentId: 'tyre_FL', localM: [0, 0, 0]});
    assert.equal(mixed.authority, 'mixed-binary64');
    const legal = tools.measure(shell, tyre);
    assert.throws(() => tools.measure(picked, picked), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(picked, shell), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(shell, picked), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(trimHit, trimHit), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(trimHit, tyre), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(trimHit, {componentId: 'tyre_FL', localM: [0, 0, 0]}), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(carrier, tyre), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(sidewall, tyre), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.equal(tools.state().measurement?.distanceM, legal.distanceM);
    assert.equal(tools.state().measurement?.authority, 'native-display-binary64');
    assert.equal(tools.state().measurement?.geometryHash, legal.geometryHash);
    assert.equal(JSON.stringify(body), before);
    assert.equal(body.solverReady, false);
    assert.equal(body.mapEligible, false);
  } finally {
    tools.dispose();
    paint.dispose();
  }
});

test('a native batch and its display identity are refused unless they arrive as a pair', () => {
  const body = syntheticBody();
  const batches = [
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', instance: '', nativeMaterial: material('')}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', rgba: [1, 0, 0, 1], nativeMaterial: material('wheel-tyre', visualId + '/rim'), positions: [0, -0.98, 0, 3, -0.98, 0, 1.4, -0.98, 2]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', nativeMaterial: material('wheel-tyre'), positions: [0, 0, 0.9, 0.1, 0, 0.9, 0, 0.1, 0.9]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: material('wheel-tyre'), positions: [2, 0, 0, 2.1, 0, 0, 2, 0.1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: material('wheel-tyre')}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: material('wheel-tyre')}),
  ];
  const paint = new THREE.MeshPhysicalMaterial();
  const tools = new SceneTools(body, paint);
  const slot = slotFor(packet(body, hash, batches));
  try {
    tools.attachNativeDisplay(slot);
    const rim = aim(tools, [1.4, -5, 0.585], [1.4, 0, 0.585]);
    assert.ok(rim && rim.nativeBatch === 1 && rim.displayAssetHash === hash);
    const tyre: Anchor = {componentId: 'tyre_FR', nativeBatch: 3, displayAssetHash: hash, localM: [2, 0, 0]};
    const shell: Anchor = {componentId: 'closed_body', nativeBatch: 0, displayAssetHash: hash, localM: [0, 0, 0]};
    const kept = tools.measure(shell, tyre);
    assert.equal(kept.authority, 'native-display-binary64');
    const {nativeBatch, ...rimPartial} = rim;
    assert.equal(nativeBatch, 1);
    assert.throws(() => tools.measure(rimPartial, {componentId: 'tyre_FL', localM: [0, 0, 0]}), refusal(INCOMPLETE_NATIVE_ANCHOR));
    assert.equal(tools.state().measurement?.authority, kept.authority);
    assert.equal(tools.state().measurement?.distanceM, kept.distanceM);
    const {displayAssetHash, ...rimBatchOnly} = rim;
    assert.equal(displayAssetHash, hash);
    assert.throws(() => tools.measure(rimBatchOnly, {componentId: 'tyre_FL', localM: [0, 0, 0]}), refusal(INCOMPLETE_NATIVE_ANCHOR));
    const {nativeBatch: tyreBatch, ...tyrePartial} = tyre;
    assert.equal(tyreBatch, 3);
    assert.throws(() => tools.measure(tyrePartial, {componentId: 'tyre_FL', localM: [0, 0, 0]}), refusal(INCOMPLETE_NATIVE_ANCHOR));
    const {displayAssetHash: tyreHash, ...tyreBatchOnly} = tyre;
    assert.equal(tyreHash, hash);
    assert.throws(() => tools.measure(tyreBatchOnly, shell), refusal(INCOMPLETE_NATIVE_ANCHOR));
    assert.throws(() => tools.measure({...tyre, displayAssetHash: other}, shell), refusal('stale native surface anchor'));
    assert.throws(() => tools.measure({...tyre, nativeBatch: batches.length + 3}, shell), refusal('stale native surface anchor'));
    assert.equal(tools.state().measurement?.distanceM, kept.distanceM);
    assert.equal(tools.state().measurement?.authority, 'native-display-binary64');
    assert.equal(tools.state().measurement?.geometryHash, kept.geometryHash);
    const replacement = slotFor(packet(body, other, batches));
    tools.attachNativeDisplay(replacement);
    assert.equal(tools.state().measurement, null);
    assert.throws(() => tools.measure(shell, tyre), refusal('stale native surface anchor'));
    assert.throws(() => tools.measure(rimPartial, {componentId: 'tyre_FL', localM: [0, 0, 0]}), refusal(INCOMPLETE_NATIVE_ANCHOR));
    assert.throws(() => tools.measure({...tyre, displayAssetHash: hash}, shell), refusal('stale native surface anchor'));
    assert.equal(tools.state().measurement, null);
    const moved = tools.measure(
      {componentId: 'closed_body', nativeBatch: 0, displayAssetHash: other, localM: [0, 0, 0]},
      {componentId: 'tyre_FR', nativeBatch: 3, displayAssetHash: other, localM: [2, 0, 0]},
    );
    assert.equal(moved.distanceM, kept.distanceM);
    assert.equal(moved.authority, 'native-display-binary64');
    assert.equal(moved.geometryHash, body.identity.scientificGeometryHash);
    const canonical = tools.measure({componentId: 'tyre_FL', localM: [0, 0, 0]}, {componentId: 'tyre_FR', localM: [0, 0, 0]});
    assert.equal(canonical.authority, 'canonical-binary64');
    assert.equal(canonical.distanceM, 1.72);
    replacement.dispose();
  } finally {
    tools.dispose();
    paint.dispose();
  }
});
