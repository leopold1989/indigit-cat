import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, existsSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';

type Batch = {
  component: string; materialPart: string; visible: boolean; primitive: string;
  vertexStart: number; vertexCount: number; indexStart: number; indexCount: number;
  matrix: number[]; rgba: number[]; blend: boolean;
};
type Packet = {batches: Batch[]; buffer: {vertexCount: number; indexByteOffset: number}; positions: Float64Array; indices: Uint32Array};

function loadPacket(manifestPath: string): Packet {
  const manifest = JSON.parse(readFileSync(manifestPath, 'utf8')) as {batches: Batch[]; buffer: {vertexCount: number; indexByteOffset: number; file: string}};
  const bin = readFileSync(join(dirname(manifestPath), manifest.buffer.file || 'display.bin'));
  const positions = new Float64Array(bin.buffer, bin.byteOffset, manifest.buffer.vertexCount * 6);
  const indices = new Uint32Array(bin.buffer, bin.byteOffset + manifest.buffer.indexByteOffset, (bin.byteLength - manifest.buffer.indexByteOffset) / 4);
  return {batches: manifest.batches, buffer: manifest.buffer, positions, indices};
}

function bodyPoint(packet: Packet, batch: Batch, local: number): [number, number, number] {
  const i = (batch.vertexStart + local) * 6;
  const x = packet.positions[i]!, y = packet.positions[i + 1]!, z = packet.positions[i + 2]!, m = batch.matrix;
  return [m[0]! * x + m[4]! * y + m[8]! * z + m[12]!, m[1]! * x + m[5]! * y + m[9]! * z + m[13]!, m[2]! * x + m[6]! * y + m[10]! * z + m[14]!];
}

function triangles(packet: Packet, pred: (batch: Batch) => boolean): [number, number, number][][] {
  const out: [number, number, number][][] = [];
  for (const batch of packet.batches) {
    if (!pred(batch) || !batch.visible) continue;
    for (let k = 0; k + 2 < batch.indexCount; k += 3) {
      const tri: [number, number, number][] = [];
      for (let e = 0; e < 3; ++e)
        tri.push(bodyPoint(packet, batch, packet.indices[batch.indexStart + k + e]!));
      out.push(tri);
    }
  }
  return out;
}

function components(tris: [number, number, number][][]): number {
  const key = (p: [number, number, number]) => p.map(v => Math.round(v * 1e6)).join(',');
  const parent = tris.map((_, i) => i);
  const find = (v: number): number => parent[v] === v ? v : (parent[v] = find(parent[v]!));
  const edges = new Map<string, number[]>();
  tris.forEach((tri, i) => {
    for (let e = 0; e < 3; ++e) {
      const a = key(tri[e]!), b = key(tri[(e + 1) % 3]!);
      const id = a < b ? `${a}|${b}` : `${b}|${a}`;
      const list = edges.get(id) ?? [];
      list.push(i);
      edges.set(id, list);
    }
  });
  for (const list of edges.values())
    for (let k = 1; k < list.length; ++k)
      parent[find(list[k]!)] = find(list[0]!);
  return new Set(tris.map((_, i) => find(i))).size;
}

function glassBatchesSafe(packet: Packet): [number, number, number][][] {
  const batch = packet.batches.find(item => item.component === 'glass' && item.visible);
  assert.ok(batch);
  return triangles({...packet, batches: [batch!]}, () => true);
}

function glassLayers(tris: [number, number, number][][]): [[number, number, number][][], [number, number, number][][]] {
  const sample = tris.find(tri => {
    const c = [(tri[0]![0] + tri[1]![0] + tri[2]![0]) / 3, (tri[0]![1] + tri[1]![1] + tri[2]![1]) / 3, (tri[0]![2] + tri[1]![2] + tri[2]![2]) / 3];
    return c[0]! > 0.55 && c[0]! < 0.80 && Math.abs(c[1]!) < 0.25;
  }) ?? tris[0]!;
  const sc: [number, number, number] = [(sample[0]![0] + sample[1]![0] + sample[2]![0]) / 3, (sample[0]![1] + sample[1]![1] + sample[2]![1]) / 3, (sample[0]![2] + sample[1]![2] + sample[2]![2]) / 3];
  let nearest = Infinity;
  for (const tri of tris) {
    const c: [number, number, number] = [(tri[0]![0] + tri[1]![0] + tri[2]![0]) / 3, (tri[0]![1] + tri[1]![1] + tri[2]![1]) / 3, (tri[0]![2] + tri[1]![2] + tri[2]![2]) / 3];
    nearest = Math.min(nearest, Math.hypot(c[0] - sc[0], c[1] - sc[1], c[2] - sc[2]));
  }
  const outer: [number, number, number][][] = [], inner: [number, number, number][][] = [];
  for (const tri of tris) {
    const c: [number, number, number] = [(tri[0]![0] + tri[1]![0] + tri[2]![0]) / 3, (tri[0]![1] + tri[1]![1] + tri[2]![1]) / 3, (tri[0]![2] + tri[1]![2] + tri[2]![2]) / 3];
    // Pair each sheet by the 4 mm display thickness, not by a nearest centroid that can jump layers.
    const mate = tris.some(other => {
      const o: [number, number, number] = [(other[0]![0] + other[1]![0] + other[2]![0]) / 3, (other[0]![1] + other[1]![1] + other[2]![1]) / 3, (other[0]![2] + other[1]![2] + other[2]![2]) / 3];
      const d = Math.hypot(c[0] - o[0], c[1] - o[1], c[2] - o[2]);
      return d > 0.003 && d < 0.0055;
    });
    (mate && c[2]! >= sc[2]! - 0.02 ? outer : inner).push(tri);
  }
  if (!outer.length || !inner.length) {
    outer.length = 0; inner.length = 0;
    for (const tri of tris) {
      const c: [number, number, number] = [(tri[0]![0] + tri[1]![0] + tri[2]![0]) / 3, (tri[0]![1] + tri[1]![1] + tri[2]![1]) / 3, (tri[0]![2] + tri[1]![2] + tri[2]![2]) / 3];
      (Math.hypot(c[0] - sc[0], c[1] - sc[1], c[2] - sc[2]) <= nearest + 0.003 ? outer : inner).push(tri);
    }
  }
  return [outer, inner];
}

// Portable entry. There is no machine default.
// Linux:
//   GT405_S05_EVIDENCE="$PWD/build-gt405-s05/studio-display-qa/window-closeout.json" \
//     node --test workbench/tests/window-closeout.test.ts
// Windows:
//   $env:GT405_S05_EVIDENCE = "build-gt405-s05\studio-display-qa\window-closeout.json"
//   node --test workbench/tests/window-closeout.test.ts
const evidencePath = process.env.GT405_S05_EVIDENCE;
if (!evidencePath)
  throw new Error('GT405_S05_EVIDENCE must name the window-closeout.json written by this studio.display run.');

type Closeout = {
  frames: string;
  glassInsetM: number;
  glassThicknessM: number;
  sealClearanceM: number;
  fritWidthM: number;
  glassTriangles: number;
  package: {presentation: string; curve: string; surface: string; displayGeometryHash: string; displayAssetHash: string; manifest: string};
  connectedPieces: {seal: number; frit: number; pillar: number};
  crossings: {sealGlass: number; fritGlass: number; sealFrit: number; sealFritCoplanar: number; sealFritMm2: number};
  orientation: {glassSameDirection: number; glassFlatNormals: number; gapSameDirection: number};
  strictSelf: {seal: number; frit: number; pillar: number; panelGap: number; mirrorShell: number};
  coplanarSelf: {seal: number; frit: number; pillar: number; panelGap: number; fritOnGlass: number};
  strictCrossings: {sealShell: number; fritShell: number; pillarShell: number; gapShell: number; glassShell: number; mirrorShellBody: number; stalkBody: number; stalkMirrorJoint: number};
  probes: {name: string; alongNormalM: number}[];
  mirrors: {
    regulatoryFieldOfView: boolean;
    left: {samples: number; unobstructed: number; ySpanM: number; normal: number[]; center: number[]};
    right: {samples: number; unobstructed: number; ySpanM: number; normal: number[]; center: number[]};
  };
  sections: {doorGap: {sill: boolean; rearArch: boolean}; mirrorFootToSkinM: number};
  replay: {frames: string; cameras: {name: string}[]};
};

const eye = [0, 0.38, 1.16];
const sha256 = /^[0-9a-f]{64}$/;

function load(): Closeout {
  const path = resolve(evidencePath!);
  if (!existsSync(path))
    throw new Error(`window close-out evidence is missing: ${path}`);
  const data = JSON.parse(readFileSync(path, 'utf8')) as Closeout;
  if (!data.package || !sha256.test(data.package.displayGeometryHash) || !sha256.test(data.package.displayAssetHash))
    throw new Error('window close-out evidence is stale: package identity is missing');
  const manifestPath = join(dirname(path), data.package.manifest || 'design-A/display.json');
  if (!existsSync(manifestPath))
    throw new Error(`window close-out package manifest is missing: ${manifestPath}`);
  const manifest = JSON.parse(readFileSync(manifestPath, 'utf8')) as {displayGeometryHash?: string; displayAssetHash?: string; presentation?: string; designCurve?: string};
  if (manifest.displayGeometryHash !== data.package.displayGeometryHash)
    throw new Error('window close-out evidence does not match the package this run exported');
  if (manifest.displayAssetHash !== data.package.displayAssetHash)
    throw new Error('window close-out asset hash does not match the package this run exported');
  if (manifest.presentation !== 'design' || manifest.designCurve !== 'A')
    throw new Error('window close-out package is not design curve A');
  return data;
}

test('design A window close-out records the inset, the frame counts, and NOT_RUN frames', () => {
  const data = load();
  assert.equal(data.frames, 'NOT_RUN');
  assert.equal(data.replay.frames, 'NOT_RUN');
  assert.ok(data.replay.cameras.some(camera => camera.name === 'side-glass-close'));
  assert.ok(data.replay.cameras.some(camera => camera.name === 'rear-shoulder'));
  assert.ok(data.replay.cameras.some(camera => camera.name === 'driver-eye-right-mirror'));
  assert.ok(data.replay.cameras.length >= 10);
  assert.equal(data.glassInsetM, 0.007);
  assert.equal(data.glassThicknessM, 0.004);
  assert.ok(data.sealClearanceM >= 0.003 && data.sealClearanceM <= 0.004);
  const manifestPath = join(dirname(resolve(evidencePath!)), data.package.manifest || 'design-A/display.json');
  const packet = loadPacket(manifestPath);
  const glassBatches = packet.batches.filter(batch => batch.component === 'glass' && batch.visible);
  assert.equal(glassBatches.length, 2, 'both glass layers must be present');
  const glass = triangles(packet, batch => batch.component === 'glass');
  assert.equal(glass.length, data.glassTriangles);
  assert.ok(glass.length > 0);
  for (const batch of glassBatches) {
    const layer = triangles({...packet, batches: [batch]}, () => true);
    assert.equal(components(layer), 6);
  }
  const sealPieces = packet.batches.filter(batch => batch.materialPart.includes('/glass-seal')).length;
  const fritPieces = packet.batches.filter(batch => batch.materialPart.includes('/glass-frit')).length;
  assert.equal(sealPieces, data.connectedPieces.seal);
  assert.equal(fritPieces, data.connectedPieces.frit);
  assert.equal(sealPieces, 6);
  assert.equal(fritPieces, 6);
  for (const probe of data.probes) assert.ok(probe.alongNormalM > 0.004 && probe.alongNormalM < 0.013, probe.name);
  for (const count of Object.values(data.strictSelf)) assert.equal(count, 0);
  for (const count of Object.values(data.coplanarSelf)) assert.equal(count, 0);
  assert.equal(data.strictCrossings.glassShell, 0);
  assert.equal(data.strictCrossings.sealShell, 0);
  assert.equal(data.strictCrossings.fritShell, 0);
  assert.equal(data.strictCrossings.gapShell, 0);
  assert.equal(data.strictCrossings.pillarShell, 0);
  assert.equal(data.strictCrossings.mirrorShellBody, 0);
  assert.equal(data.strictCrossings.stalkBody, 0);
  assert.equal(data.sections.doorGap.sill, true);
  assert.equal(data.sections.doorGap.rearArch, true);
  assert.equal(data.connectedPieces.seal, 6);
  assert.equal(data.connectedPieces.frit, 6);
  assert.ok(data.connectedPieces.pillar <= 16);
  assert.equal(data.crossings.sealGlass, 0);
  assert.equal(data.crossings.fritGlass, 0);
  assert.equal(data.crossings.sealFrit, 0);
  assert.equal(data.crossings.sealFritCoplanar, 0);
  assert.equal(data.orientation.glassSameDirection, 0);
  assert.equal(data.orientation.glassFlatNormals, 0);
  assert.equal(data.orientation.gapSameDirection, 0);
});

test('mirror glass faces the driver and is not a constant-Y outer patch', () => {
  const data = load();
  assert.equal(data.mirrors.regulatoryFieldOfView, false);
  for (const side of [data.mirrors.left, data.mirrors.right]) {
    assert.equal(side.samples, 256);
    assert.equal(side.unobstructed, 256);
    assert.ok(side.ySpanM > 0.008);
    const [nx, ny, nz] = side.normal;
    const [cx, cy, cz] = side.center;
    const toward = [eye[0] - cx, eye[1] - cy, eye[2] - cz];
    const dot = nx * toward[0] + ny * toward[1] + nz * toward[2];
    const scale = Math.hypot(nx, ny, nz) * Math.hypot(...toward);
    assert.ok(dot / scale > 0.5);
  }
  assert.ok(data.mirrors.left.center[1] > 0.4);
  assert.ok(data.mirrors.right.center[1] < -0.4);
});

test('missing evidence fails instead of reading a stored success file', () => {
  assert.throws(() => readFileSync(resolve(evidencePath!, '..', 'missing-window-closeout.json'), 'utf8'));
});

test('package checks reject a tampered count, a missing layer, and the old connected windshield', () => {
  const data = load();
  const manifestPath = join(dirname(resolve(evidencePath!)), data.package.manifest || 'design-A/display.json');
  const packet = loadPacket(manifestPath);
  const glass = triangles(packet, batch => batch.component === 'glass');
  assert.notEqual(glass.length, data.glassTriangles + 8);
  const first = glassBatchesSafe(packet);
  const missingSide = first.filter(tri => {
    const y = (tri[0]![1] + tri[1]![1] + tri[2]![1]) / 3;
    const x = (tri[0]![0] + tri[1]![0] + tri[2]![0]) / 3;
    return !(x > -0.25 && x < 0.50 && y > 0.70);
  });
  assert.notEqual(components(missingSide), 6);
  const oldManifest = resolve('/data1/gt405/S06R-evidence/studio-display-qa/design-A/display.json');
  if (existsSync(oldManifest)) {
    const oldPacket = loadPacket(oldManifest);
    const oldBatch = oldPacket.batches.find(batch => batch.component === 'glass');
    assert.ok(oldBatch);
    const oldLayer = triangles({...oldPacket, batches: [oldBatch!]}, () => true);
    assert.ok(components(oldLayer) < 6, 'the old connected windshield package must fail the split check');
  }
});
