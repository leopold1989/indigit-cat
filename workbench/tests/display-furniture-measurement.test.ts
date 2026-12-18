import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import * as THREE from 'three';
import {displayBodyPoint} from '../src/display-loader.ts';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {GeometryError, readCanonicalBody} from '../src/geometry-loader.ts';
import type {CanonicalBody} from '../src/geometry-loader.ts';
import {NativeDisplay, NativeDisplaySlot} from '../src/native-display.ts';
import {DISPLAY_FURNITURE_MEASUREMENT, SceneTools} from '../src/scene-tools.ts';
import type {SurfaceAnchor as Anchor} from '../src/scene-tools.ts';
import {FASTBACK_STUDIO_ANCHORS} from '../src/studio-motion.ts';
import {NATIVE_SURFACE_MISS, measurementPickMessage} from '../src/ui/native-scene-panel.ts';

const inputRoot = fileURLToPath(new URL('../../build-gt405-s01/', import.meta.url));
const visualId = FASTBACK_STUDIO_ANCHORS.visualSurfaceId;
const identityMatrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

function readDir(dir: string) {
  return async (name: string) => Uint8Array.from(await readFile(join(inputRoot, dir, name)));
}

function furniture(part: string): boolean {
  return part.startsWith(visualId);
}

function hypot(a: readonly number[], b: readonly number[]): number {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

function slotFor(packet: NativeDisplayPacket): NativeDisplaySlot {
  const display = new NativeDisplay(packet);
  const root = new THREE.Group();
  root.add(display.root);
  return {display, root, dispose() { display.dispose(); }} as unknown as NativeDisplaySlot;
}

function batch(over: Partial<DisplayBatch> & Pick<DisplayBatch, 'component' | 'canonicalPart' | 'owner' | 'instance'>): DisplayBatch {
  return {
    nativeMaterial: null, source: 'src/model_studio.cpp#' + over.component, primitive: 'triangles', glPrimitive: 4, visible: true,
    vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3, matrix: identityMatrix, rgba: [0.2, 0.2, 0.2, 1], specular: [0, 0, 0, 1],
    materialClass: 'native-fixed', shininess: 8, lighting: true, blend: false, lineWidth: 1, pointSize: 1,
    positions: [0, 0, 0, 1, 0, 0, 0, 1, 0], normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2], ...over,
  };
}

function packet(body: CanonicalBody, hash: string, batches: readonly DisplayBatch[]): NativeDisplayPacket {
  return {
    identity: {manifestSha256: hash, displayAssetHash: hash, sourceInputSha256: hash, displayGeometryHash: hash, displayAssemblyHash: hash, displayAppearanceHash: hash},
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

function anchor(hash: string, index: number, instance: 'FL' | 'FR' | 'RL' | 'RR', local: readonly [number, number, number]): Anchor {
  return {componentId: 'tyre_' + instance, nativeBatch: index, displayAssetHash: hash, localM: local};
}

test('a miss and a display-furniture refusal are different outcomes', () => {
  assert.equal(measurementPickMessage(null, 'engineering'), NATIVE_SURFACE_MISS);
  assert.equal(measurementPickMessage({componentId: 'tyre_FL', localM: [0, 0, 0]}, 'display-furniture'), DISPLAY_FURNITURE_MEASUREMENT);
  assert.equal(measurementPickMessage({componentId: 'tyre_FL', localM: [0, 0, 0]}, 'engineering'), null);
  assert.notEqual(NATIVE_SURFACE_MISS, DISPLAY_FURNITURE_MEASUREMENT);
});

test('authority is the visual-surface material part, not a rim substring, role, or color', async () => {
  const manifest = JSON.parse(await readDir('canonical')('manifest.json').then(bytes => new TextDecoder().decode(bytes)));
  const body = await readCanonicalBody(readDir('canonical'), {packageHash: manifest.packageHash, scientificGeometryHash: manifest.scientificGeometryHash, sourceInputSha256: manifest.source.inputSha256});
  const before = JSON.stringify(body);
  const hash = 'a'.repeat(64), other = 'b'.repeat(64);
  const rim: [number, number, number] = [1.4, -0.98, 0.585];
  const batches = [
    batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', instance: '', positions: [0, 0, 0, 0.2, 0, 0, 0, 0.2, 0], nativeMaterial: {assemblyRole: 'body', materialPart: 'closed-shell', materialSolid: 1, constructionInstance: '', constructionCell: ''}}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', rgba: [1, 0, 0, 1], nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: visualId + '/rim', materialSolid: 1, constructionInstance: '', constructionCell: ''}, positions: [0, -0.98, 0, 3, -0.98, 0, 1.4, -0.98, 2]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', rgba: [0, 0, 0, 1], nativeMaterial: {assemblyRole: 'wheel-rotor', materialPart: 'service/rim-carrier', materialSolid: 1, constructionInstance: '', constructionCell: ''}, positions: [0, 0, 0, 0.1, 0, 0, 0, 0.1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: 'engineering-tyre', materialSolid: 1, constructionInstance: '', constructionCell: ''}, positions: [2, 0, 0, 2.1, 0, 0, 2, 0.1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RL', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 1, constructionInstance: '', constructionCell: ''}, positions: [3, 0, 0, 3.1, 0, 0, 3, 0.1, 0]}),
    batch({component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'RR', nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 1, constructionInstance: '', constructionCell: ''}, positions: [4, 0, 0, 4.1, 0, 0, 4, 0.1, 0]}),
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
    const hotspot = tools.hotspots().find(item => item.id === 'tyre_FL');
    assert.ok(hotspot);
    assert.equal(display.packet.batches[hotspot.anchor.nativeBatch ?? -1]?.nativeMaterial?.materialPart, 'service/rim-carrier');
    const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 30);
    camera.up.set(0, 0, 1);
    camera.position.set(1.4, -5, 0.585);
    camera.lookAt(1.4, 0, 0.585);
    const picked = tools.pick([0, 0], camera);
    assert.ok(picked);
    assert.equal(tools.measurementAdmission(picked), 'display-furniture');
    assert.equal(measurementPickMessage(picked, 'display-furniture'), DISPLAY_FURNITURE_MEASUREMENT);
    const missed = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 30);
    missed.up.set(0, 0, 1);
    missed.position.set(40, -5, 8);
    missed.lookAt(40, 0, 8);
    assert.equal(tools.pick([0, 0], missed), null);
    const carrier = anchor(hash, 2, 'FL', [0, 0, 0]);
    const tyre = anchor(hash, 3, 'FR', [2, 0, 0]);
    const kept = tools.measure(carrier, tyre);
    const expected = hypot(displayBodyPoint(batches[2], 0), displayBodyPoint(batches[3], 0));
    assert.equal(kept.distanceM, expected);
    assert.equal(kept.authority, 'native-display-binary64');
    assert.equal(kept.geometryHash, body.identity.scientificGeometryHash);
    const visual = anchor(hash, 1, 'FL', [rim[0], rim[1], rim[2]]);
    assert.throws(() => tools.measure(visual, visual), (error: unknown) => error instanceof GeometryError && error.field === DISPLAY_FURNITURE_MEASUREMENT);
    assert.throws(() => tools.measure(visual, carrier), (error: unknown) => error instanceof GeometryError && error.field === DISPLAY_FURNITURE_MEASUREMENT);
    assert.throws(() => tools.measure(carrier, visual), (error: unknown) => error instanceof GeometryError && error.field === DISPLAY_FURNITURE_MEASUREMENT);
    assert.equal(tools.state().measurement?.distanceM, kept.distanceM);
    assert.equal(tools.state().measurement?.geometryHash, kept.geometryHash);
    assert.throws(() => tools.measure({...carrier, displayAssetHash: other}, tyre), (error: unknown) => error instanceof GeometryError && error.field === 'stale native surface anchor');
    assert.throws(() => tools.measure({...carrier, nativeBatch: batches.length + 3}, tyre), (error: unknown) => error instanceof GeometryError && error.field === 'stale native surface anchor');
    assert.equal(tools.state().measurement?.distanceM, kept.distanceM);
    const replacement = slotFor(packet(body, other, batches));
    tools.attachNativeDisplay(replacement);
    assert.equal(tools.state().measurement, null);
    assert.throws(() => tools.measure(carrier, tyre), (error: unknown) => error instanceof GeometryError && error.field === 'stale native surface anchor');
    assert.equal(tools.state().measurement, null);
    const moved = tools.measure(anchor(other, 2, 'FL', [0, 0, 0]), anchor(other, 3, 'FR', [2, 0, 0]));
    assert.equal(moved.distanceM, expected);
    assert.equal(moved.geometryHash, body.identity.scientificGeometryHash);
    assert.equal(JSON.stringify(body), before);
    assert.equal(body.solverReady, false);
    assert.equal(body.mapEligible, false);
    replacement.dispose();
  } finally {
    tools.dispose();
    paint.dispose();
  }
});

test('exported sculpted scene refuses rim picks and still measures engineering sources', async () => {
  const manifestBytes = await readDir('canonical')('manifest.json');
  const manifest = JSON.parse(new TextDecoder().decode(manifestBytes));
  const body = await readCanonicalBody(readDir('canonical'), {packageHash: manifest.packageHash, scientificGeometryHash: manifest.scientificGeometryHash, sourceInputSha256: manifest.source.inputSha256});
  const before = JSON.stringify(body);
  const raw = await readFile(join(inputRoot, 'sculpt', 'display.json'));
  const meta = JSON.parse(new TextDecoder().decode(raw));
  const paint = new THREE.MeshPhysicalMaterial();
  const tools = new SceneTools(body, paint);
  const slot = new NativeDisplaySlot();
  try {
    await slot.read(readDir('sculpt'), {manifestSha256: createHash('sha256').update(raw).digest('hex'), displayAssetHash: meta.displayAssetHash, sourceInputSha256: meta.sourceInputSha256});
    tools.attachNativeDisplay(slot);
    const display = slot.display;
    assert.ok(display);
    assert.equal(display.packet.solverReady, false);
    assert.equal(display.packet.mapEligible, false);
    assert.equal(display.state().solverReady, false);
    assert.equal(display.state().mapEligible, false);
    const aim = (y: number) => {
      const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 30);
      camera.up.set(0, 0, 1);
      camera.position.set(1.4, y, 0.585);
      camera.lookAt(1.4, 0, 0.585);
      return tools.pick([0, 0], camera);
    };
    const left = aim(-5), right = aim(5);
    assert.ok(left && right && left.nativeBatch !== undefined && right.nativeBatch !== undefined);
    const partOf = (hit: Anchor) => display.packet.batches[hit.nativeBatch ?? -1]?.nativeMaterial?.materialPart ?? '';
    assert.equal(furniture(partOf(left)), true);
    assert.equal(furniture(partOf(right)), true);
    assert.equal(tools.measurementAdmission(left), 'display-furniture');
    assert.equal(measurementPickMessage(left, 'display-furniture'), DISPLAY_FURNITURE_MEASUREMENT);
    const empty = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 30);
    empty.up.set(0, 0, 1);
    empty.position.set(40, -5, 8);
    empty.lookAt(40, 0, 8);
    const missed = tools.pick([0, 0], empty);
    assert.equal(missed, null);
    assert.equal(measurementPickMessage(missed, 'engineering'), NATIVE_SURFACE_MISS);
    assert.throws(() => tools.measure(left, right), (error: unknown) => error instanceof GeometryError && error.code === 'Component' && error.field === DISPLAY_FURNITURE_MEASUREMENT);
    assert.equal(tools.state().measurement, null);
    const directLeft: Anchor = {componentId: left.componentId, nativeBatch: left.nativeBatch, displayAssetHash: left.displayAssetHash, localM: [...left.localM]};
    const directRight: Anchor = {componentId: right.componentId, nativeBatch: right.nativeBatch, displayAssetHash: right.displayAssetHash, localM: [...right.localM]};
    assert.throws(() => tools.measure(directLeft, directRight), (error: unknown) => error instanceof GeometryError && error.field === DISPLAY_FURNITURE_MEASUREMENT);
    assert.equal(tools.state().measurement, null);
    const fl = body.components.find(item => item.id === 'tyre_FL');
    const rl = body.components.find(item => item.id === 'tyre_RL');
    assert.ok(fl && rl);
    const centres = tools.measure({componentId: 'tyre_FL', localM: [0, 0, 0]}, {componentId: 'tyre_RL', localM: [0, 0, 0]});
    assert.equal(centres.distanceM, hypot(fl.translationM, rl.translationM));
    assert.equal(centres.authority, 'canonical-binary64');
    assert.equal(centres.geometryHash, body.identity.scientificGeometryHash);
    const tyreAt = (instance: 'FL' | 'RL') => display.packet.batches.findIndex(item => item.nativeMaterial?.assemblyRole === 'wheel-tyre' && item.instance === instance && !furniture(item.nativeMaterial.materialPart));
    const flIndex = tyreAt('FL'), rlIndex = tyreAt('RL');
    assert.ok(flIndex >= 0 && rlIndex >= 0);
    const flBatch = display.packet.batches[flIndex], rlBatch = display.packet.batches[rlIndex];
    assert.ok(flBatch && rlBatch);
    const native = tools.measure(
      {componentId: 'tyre_FL', nativeBatch: flIndex, displayAssetHash: display.packet.identity.displayAssetHash, localM: [flBatch.positions[0] ?? 0, flBatch.positions[1] ?? 0, flBatch.positions[2] ?? 0]},
      {componentId: 'tyre_RL', nativeBatch: rlIndex, displayAssetHash: display.packet.identity.displayAssetHash, localM: [rlBatch.positions[0] ?? 0, rlBatch.positions[1] ?? 0, rlBatch.positions[2] ?? 0]},
    );
    assert.equal(native.distanceM, hypot(displayBodyPoint(flBatch, 0), displayBodyPoint(rlBatch, 0)));
    assert.equal(native.authority, 'native-display-binary64');
    assert.equal(native.geometryHash, body.identity.scientificGeometryHash);
    assert.equal(native.frame, 'body');
    assert.equal(JSON.stringify(body), before);
    assert.equal(body.identity.geometryId, 'original-sculpted-fastback-engineering-v2');
  } finally {
    tools.dispose();
    paint.dispose();
  }
});
