/** Real sculpted-scene package. Not collected by tests/run-tests.mjs.
 *  This file does not skip. A missing variable, a missing file, a tampered
 *  payload, or a wrong baseline fails the process.
 *
 *  Package integrity and measurement source, for any real package:
 *    GT405_S01_PACKAGE — a directory that contains canonical/ and sculpt/.
 *    The geometry loader checks package, source, scientific, vertex, and
 *    triangle bytes. The display loader checks display identity. Legal
 *    measurements cite that loaded scientific identity. Refusals and the
 *    foreign display identity stay asserted. No platform hash is required.
 *
 *  Exact baseline, only when the expected hash is supplied from outside the package:
 *    GT405_S01_EXPECT_SCIENTIFIC — 64 lowercase hex, compared strictly.
 *      linux selects the reviewed Linux receipt
 *      34cc9a436abbb4f6d3f68d6dcb89a38b94093163603381102adeff641aba165a.
 *    GT405_S01_BASELINE — a file outside the package. Its text is 64 lowercase
 *      hex, or JSON whose scientificGeometryHash is that hex.
 *    The package under test is not read to invent the expected hash.
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile, realpath} from 'node:fs/promises';
import {isAbsolute, join, relative, resolve, sep} from 'node:path';
import * as THREE from 'three';
import {displayBodyPoint} from '../src/display-loader.ts';
import type {DisplayBatch} from '../src/display-loader.ts';
import {GeometryError, readCanonicalBody} from '../src/geometry-loader.ts';
import {NativeDisplaySlot} from '../src/native-display.ts';
import {DISPLAY_FURNITURE_MEASUREMENT, INCOMPLETE_NATIVE_ANCHOR, nativeInspectionComponent, SceneTools} from '../src/scene-tools.ts';
import type {SurfaceAnchor as Anchor} from '../src/scene-tools.ts';
import {FASTBACK_STUDIO_ANCHORS} from '../src/studio-motion.ts';
import {NATIVE_SURFACE_MISS, measurementPickMessage} from '../src/ui/native-scene-panel.ts';

const packageRoot = process.env.GT405_S01_PACKAGE;
assert.ok(packageRoot, 'GT405_S01_PACKAGE must name a directory containing canonical/ and sculpt/. This integration does not skip.');
const inputRoot = resolve(packageRoot);
const visualId = FASTBACK_STUDIO_ANCHORS.visualSurfaceId;
const LINUX_REVIEWED_SCIENTIFIC_GEOMETRY_HASH = '34cc9a436abbb4f6d3f68d6dcb89a38b94093163603381102adeff641aba165a';
const SHA256_HEX = /^[0-9a-f]{64}$/;

function insidePackage(root: string, file: string): boolean {
  const rel = relative(root, file);
  if (rel === '') return true;
  if (isAbsolute(rel)) return false;
  return rel !== '..' && !rel.startsWith(`..${sep}`);
}

function hashFromText(text: string, label: string): string {
  const trimmed = text.trim();
  if (SHA256_HEX.test(trimmed)) return trimmed;
  let parsed: unknown;
  try { parsed = JSON.parse(trimmed); }
  catch { throw new Error(`${label} must be 64 lowercase hex or JSON with scientificGeometryHash. This integration does not skip.`); }
  const value = parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? (parsed as {scientificGeometryHash?: unknown}).scientificGeometryHash : undefined;
  if (typeof value === 'string' && SHA256_HEX.test(value)) return value;
  throw new Error(`${label} must be 64 lowercase hex or JSON with scientificGeometryHash. This integration does not skip.`);
}

function explicitScientific(raw: string): string {
  const text = raw.trim();
  if (text === '') throw new Error('GT405_S01_EXPECT_SCIENTIFIC is empty. This integration does not skip.');
  const value = text === 'linux' ? LINUX_REVIEWED_SCIENTIFIC_GEOMETRY_HASH : text;
  if (!SHA256_HEX.test(value)) throw new Error(`GT405_S01_EXPECT_SCIENTIFIC must be 64 lowercase hex, or linux for the reviewed Linux receipt ${LINUX_REVIEWED_SCIENTIFIC_GEOMETRY_HASH}. This integration does not skip.`);
  return value;
}

async function externalScientificGeometryHash(packageDir: string): Promise<string | undefined> {
  const explicit = process.env.GT405_S01_EXPECT_SCIENTIFIC;
  const baseline = process.env.GT405_S01_BASELINE;
  if (explicit === undefined && baseline === undefined) return undefined;
  if (baseline !== undefined && baseline.trim() === '') throw new Error('GT405_S01_BASELINE is empty. This integration does not skip.');
  const fromExplicit = explicit === undefined ? undefined : explicitScientific(explicit);
  if (baseline === undefined) return fromExplicit;
  const lexicalRoot = resolve(packageDir);
  const lexicalFile = resolve(baseline);
  if (insidePackage(lexicalRoot, lexicalFile)) throw new Error('GT405_S01_BASELINE is inside GT405_S01_PACKAGE. The package under test cannot sign its own expected hash.');
  const file = await realpath(lexicalFile);
  const root = await realpath(lexicalRoot);
  if (insidePackage(root, file)) throw new Error('GT405_S01_BASELINE is inside GT405_S01_PACKAGE. The package under test cannot sign its own expected hash.');
  for (const name of ['canonical/manifest.json', 'canonical/package.canonical.json', 'canonical/scientific.canonical.json']) {
    if (file === await realpath(join(packageDir, name))) throw new Error('GT405_S01_BASELINE is a file of the package under test. The package under test cannot sign its own expected hash.');
  }
  const fromFile = hashFromText(await readFile(file, 'utf8'), 'GT405_S01_BASELINE');
  if (fromExplicit !== undefined && fromExplicit !== fromFile) throw new Error('GT405_S01_EXPECT_SCIENTIFIC and GT405_S01_BASELINE disagree.');
  return fromFile;
}

function readDir(dir: string) {
  return async (name: string) => Uint8Array.from(await readFile(join(inputRoot, dir, name)));
}

function furniture(part: string): boolean {
  return part.startsWith(visualId);
}

function verifiedEngineeringMesh(batch: DisplayBatch): boolean {
  const material = batch.nativeMaterial;
  if (!material || furniture(material.materialPart) || material.materialPart !== '' || material.materialSolid !== 0 || batch.primitive !== 'triangles') return false;
  if (material.assemblyRole === 'wheel-tyre') return batch.component === 'wheel' && batch.instance !== '';
  return material.assemblyRole === '' && (batch.component === 'body-shell' || batch.component === 'glass' || batch.component === 'hood');
}

function hypot(a: readonly number[], b: readonly number[]): number {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

function refusal(field: string) {
  return (error: unknown) => error instanceof GeometryError && error.code === 'Component' && error.field === field;
}

function aim(tools: SceneTools, position: readonly [number, number, number], target: readonly [number, number, number]) {
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 30);
  camera.up.set(0, 0, 1);
  camera.position.set(position[0], position[1], position[2]);
  camera.lookAt(target[0], target[1], target[2]);
  return tools.pick([0, 0], camera);
}

test('exported sculpted scene refuses unmarked trim and still measures the engineering mesh', async () => {
  const manifestBytes = await readDir('canonical')('manifest.json');
  const manifest = JSON.parse(new TextDecoder().decode(manifestBytes));
  const body = await readCanonicalBody(readDir('canonical'), {packageHash: manifest.packageHash, scientificGeometryHash: manifest.scientificGeometryHash, sourceInputSha256: manifest.source.inputSha256});
  const before = JSON.stringify(body);
  const raw = await readFile(join(inputRoot, 'sculpt', 'display.json'));
  const meta = JSON.parse(new TextDecoder().decode(raw));
  console.log(JSON.stringify({
    event: 'gt405-s01-input',
    packageRoot: inputRoot,
    packageHash: manifest.packageHash,
    scientificGeometryHash: manifest.scientificGeometryHash,
    sourceInputSha256: manifest.source.inputSha256,
    geometryId: manifest.geometryId,
    displayAssetHash: meta.displayAssetHash,
    displayJsonSha256: createHash('sha256').update(raw).digest('hex'),
  }));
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
    assert.match(body.identity.scientificGeometryHash, SHA256_HEX);
    const expectedScientific = await externalScientificGeometryHash(inputRoot);
    if (expectedScientific !== undefined) {
      console.log(JSON.stringify({event: 'gt405-s01-baseline', expectedScientificGeometryHash: expectedScientific}));
      assert.equal(body.identity.scientificGeometryHash, expectedScientific);
    }
    assert.deepEqual(manifest.excludedFromEngineeringBoundary, ['decorative trim, mirrors, exhaust, rims and calipers', 'cabin, inner skins, hinges and powertrain solids']);
    const asset = display.packet.identity.displayAssetHash;
    const admitted: string[] = [];
    let trimEmpty = 0;
    const markedCornerLiners: number[] = [];
    const legacyCornerLiners: number[] = [];
    for (const [index, batch] of display.packet.batches.entries()) {
      const anchor: Anchor = {componentId: nativeInspectionComponent(batch), nativeBatch: index, displayAssetHash: asset, localM: [0, 0, 0]};
      const verified = verifiedEngineeringMesh(batch);
      assert.equal(tools.measurementAdmission(anchor), verified ? 'engineering' : 'display-furniture', `${batch.component}:${index}`);
      if (verified) admitted.push(batch.instance ? `tyre-${batch.instance}` : batch.component);
      const part = batch.nativeMaterial?.materialPart ?? '';
      if (batch.component === 'trim' && part === '') {
        trimEmpty += 1;
        assert.equal(tools.measurementAdmission(anchor), 'display-furniture', `unmarked trim ${index}`);
        if (batch.indexCount === 1152) legacyCornerLiners.push(index);
      }
      if (part.endsWith('/arch-liner')) markedCornerLiners.push(index);
    }
    assert.deepEqual(admitted.slice().sort(), ['body-shell', 'glass', 'hood', 'tyre-FL', 'tyre-FR', 'tyre-RL', 'tyre-RR']);
    const cornerLiners = markedCornerLiners.length > 0 ? markedCornerLiners : legacyCornerLiners;
    assert.equal(cornerLiners.length, 4, 'four corner liners: marked arch-liner batches, or the previous unmarked 1152-index liners');
    for (const index of cornerLiners) {
      const batch = display.packet.batches[index];
      assert.ok(batch);
      const anchor: Anchor = {componentId: nativeInspectionComponent(batch), nativeBatch: index, displayAssetHash: asset, localM: [0, 0, 0]};
      assert.equal(tools.measurementAdmission(anchor), 'display-furniture', `corner liner ${index}`);
    }
    // Reviewed coverage is 127 unmarked trim batches. Marking the four corner liners
    // removes them from that count; the sum still has to cover both packages.
    assert.equal(trimEmpty + markedCornerLiners.length, 127, `unmarked trim ${trimEmpty}, marked corner liners ${markedCornerLiners.length}`);
    for (const hotspot of tools.hotspots()) {
      const batch = display.packet.batches[hotspot.anchor.nativeBatch ?? -1];
      assert.ok(batch);
      assert.equal(tools.measurementAdmission(hotspot.anchor), 'engineering');
      assert.notEqual(batch.component, 'trim');
      assert.equal(verifiedEngineeringMesh(batch), true);
    }
    const rimAt = (y: number) => aim(tools, [1.4, y, 0.585], [1.4, 0, 0.585]);
    const left = rimAt(-5), right = rimAt(5);
    assert.ok(left && right && left.nativeBatch !== undefined && right.nativeBatch !== undefined);
    const partOf = (hit: Anchor) => display.packet.batches[hit.nativeBatch ?? -1]?.nativeMaterial?.materialPart ?? '';
    assert.equal(furniture(partOf(left)), true);
    assert.equal(furniture(partOf(right)), true);
    assert.equal(tools.measurementAdmission(left), 'display-furniture');
    assert.equal(measurementPickMessage(left, 'display-furniture'), DISPLAY_FURNITURE_MEASUREMENT);
    const missed = aim(tools, [40, -5, 8], [40, 0, 8]);
    assert.equal(missed, null);
    assert.equal(measurementPickMessage(missed, 'engineering'), NATIVE_SURFACE_MISS);
    assert.throws(() => tools.measure(left, right), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.equal(tools.state().measurement, null);
    const directLeft: Anchor = {componentId: left.componentId, nativeBatch: left.nativeBatch, displayAssetHash: left.displayAssetHash, localM: [...left.localM]};
    const directRight: Anchor = {componentId: right.componentId, nativeBatch: right.nativeBatch, displayAssetHash: right.displayAssetHash, localM: [...right.localM]};
    assert.throws(() => tools.measure(directLeft, directRight), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.equal(tools.state().measurement, null);
    const mirrorAt = (s: number) => aim(tools, [5, 1.04 * s, 1.04], [0, 1.04 * s, 1.04]);
    const exhaustAt = (s: number) => aim(tools, [-5, 0.65 * s, 0.31], [0, 0.65 * s, 0.31]);
    const mirrors = [mirrorAt(-1), mirrorAt(1)];
    const exhausts = [exhaustAt(-1), exhaustAt(1)];
    for (const hit of [...mirrors, ...exhausts]) {
      assert.ok(hit && hit.nativeBatch !== undefined);
      const batch = display.packet.batches[hit.nativeBatch];
      assert.ok(batch);
      assert.equal(batch.component, 'trim');
      assert.equal(batch.nativeMaterial?.materialPart, '');
      assert.equal(tools.measurementAdmission(hit), 'display-furniture');
      assert.equal(tools.hotspots().some(item => item.anchor.nativeBatch === hit.nativeBatch), false);
    }
    const mirrorA = mirrors[0], mirrorB = mirrors[1], exhaustA = exhausts[0], exhaustB = exhausts[1];
    assert.ok(mirrorA && mirrorB && exhaustA && exhaustB);
    assert.throws(() => tools.measure(mirrorA, mirrorB), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(exhaustA, exhaustB), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.equal(tools.state().measurement, null);
    const fl = body.components.find(item => item.id === 'tyre_FL');
    const fr = body.components.find(item => item.id === 'tyre_FR');
    const rl = body.components.find(item => item.id === 'tyre_RL');
    assert.ok(fl && fr && rl);
    const front = tools.measure({componentId: 'tyre_FL', localM: [0, 0, 0]}, {componentId: 'tyre_FR', localM: [0, 0, 0]});
    assert.equal(front.distanceM, hypot(fl.translationM, fr.translationM));
    assert.equal(front.distanceM, 1.72);
    assert.equal(front.authority, 'canonical-binary64');
    assert.equal(front.geometryHash, body.identity.scientificGeometryHash);
    const centres = tools.measure({componentId: 'tyre_FL', localM: [0, 0, 0]}, {componentId: 'tyre_RL', localM: [0, 0, 0]});
    assert.equal(centres.distanceM, hypot(fl.translationM, rl.translationM));
    assert.equal(centres.authority, 'canonical-binary64');
    assert.equal(centres.geometryHash, body.identity.scientificGeometryHash);
    const meshAt = (match: (batch: DisplayBatch) => boolean) => display.packet.batches.findIndex(match);
    const shellIndex = meshAt(item => item.component === 'body-shell' && verifiedEngineeringMesh(item));
    const glassIndex = meshAt(item => item.component === 'glass' && verifiedEngineeringMesh(item));
    const tyreAt = (instance: 'FL' | 'FR' | 'RL') => meshAt(item => item.nativeMaterial?.assemblyRole === 'wheel-tyre' && item.instance === instance && verifiedEngineeringMesh(item));
    const flIndex = tyreAt('FL'), frIndex = tyreAt('FR'), rlIndex = tyreAt('RL');
    assert.ok(shellIndex >= 0 && glassIndex >= 0 && flIndex >= 0 && frIndex >= 0 && rlIndex >= 0);
    const shellBatch = display.packet.batches[shellIndex], glassBatch = display.packet.batches[glassIndex];
    const flBatch = display.packet.batches[flIndex], rlBatch = display.packet.batches[rlIndex];
    assert.ok(shellBatch && glassBatch && flBatch && rlBatch);
    const point = (batch: DisplayBatch, index: number): Anchor['localM'] => [batch.positions[index * 3] ?? 0, batch.positions[index * 3 + 1] ?? 0, batch.positions[index * 3 + 2] ?? 0];
    const shell: Anchor = {componentId: 'closed_body', nativeBatch: shellIndex, displayAssetHash: asset, localM: point(shellBatch, 0)};
    const glass: Anchor = {componentId: 'closed_body', nativeBatch: glassIndex, displayAssetHash: asset, localM: point(glassBatch, 0)};
    const shellMeasure = tools.measure(shell, glass);
    assert.equal(shellMeasure.distanceM, hypot(displayBodyPoint(shellBatch, 0), displayBodyPoint(glassBatch, 0)));
    assert.equal(shellMeasure.authority, 'native-display-binary64');
    assert.equal(shellMeasure.geometryHash, body.identity.scientificGeometryHash);
    assert.equal(shellMeasure.frame, 'body');
    const native = tools.measure(
      {componentId: 'tyre_FL', nativeBatch: flIndex, displayAssetHash: asset, localM: point(flBatch, 0)},
      {componentId: 'tyre_RL', nativeBatch: rlIndex, displayAssetHash: asset, localM: point(rlBatch, 0)},
    );
    assert.equal(native.distanceM, hypot(displayBodyPoint(flBatch, 0), displayBodyPoint(rlBatch, 0)));
    assert.equal(native.authority, 'native-display-binary64');
    assert.equal(native.geometryHash, body.identity.scientificGeometryHash);
    assert.equal(native.frame, 'body');
    const mixed = tools.measure(shell, {componentId: 'tyre_FL', localM: [0, 0, 0]});
    assert.equal(mixed.authority, 'mixed-binary64');
    assert.equal(mixed.geometryHash, body.identity.scientificGeometryHash);
    const legal = tools.measure(
      {componentId: 'tyre_FL', nativeBatch: flIndex, displayAssetHash: asset, localM: point(flBatch, 0)},
      {componentId: 'tyre_RL', nativeBatch: rlIndex, displayAssetHash: asset, localM: point(rlBatch, 0)},
    );
    assert.throws(() => tools.measure(mirrorA, legal.a), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    assert.throws(() => tools.measure(exhaustA, {componentId: 'tyre_FL', localM: [0, 0, 0]}), refusal(DISPLAY_FURNITURE_MEASUREMENT));
    const rightRim = [left, right].find(hit => hit && display.packet.batches[hit.nativeBatch ?? -1]?.instance === 'FR');
    assert.ok(rightRim && rightRim.nativeBatch !== undefined && rightRim.displayAssetHash === asset);
    const {nativeBatch, ...partial} = rightRim;
    assert.equal(typeof nativeBatch, 'number');
    assert.throws(() => tools.measure(partial, {componentId: 'tyre_FL', localM: [0, 0, 0]}), refusal(INCOMPLETE_NATIVE_ANCHOR));
    assert.equal(tools.state().measurement?.distanceM, legal.distanceM);
    assert.equal(tools.state().measurement?.authority, 'native-display-binary64');
    assert.equal(tools.state().measurement?.geometryHash, legal.geometryHash);
    const {displayAssetHash, ...batchOnly} = rightRim;
    assert.equal(displayAssetHash, asset);
    assert.throws(() => tools.measure(batchOnly, {componentId: 'tyre_FL', localM: [0, 0, 0]}), refusal(INCOMPLETE_NATIVE_ANCHOR));
    assert.throws(() => tools.measure({...rightRim, displayAssetHash: 'b'.repeat(64)}, legal.b), refusal('stale native surface anchor'));
    assert.equal(tools.state().measurement?.distanceM, legal.distanceM);
    assert.equal(tools.state().measurement?.authority, 'native-display-binary64');
    assert.equal(tools.state().measurement?.geometryHash, body.identity.scientificGeometryHash);
    assert.equal(JSON.stringify(body), before);
    assert.equal(body.identity.geometryId, 'original-sculpted-fastback-engineering-v2');
    assert.equal(body.solverReady, false);
    assert.equal(body.mapEligible, false);
  } finally {
    tools.dispose();
    paint.dispose();
  }
});
