import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, existsSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';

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
  assert.equal(data.glassTriangles, 1648);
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
  assert.ok(data.connectedPieces.seal <= 4);
  assert.ok(data.connectedPieces.frit <= 4);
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
