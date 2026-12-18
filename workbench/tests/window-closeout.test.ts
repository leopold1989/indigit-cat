import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const evidencePath = process.env.GT405_S05_EVIDENCE ?? '/data1/gt405/S05-evidence/window-closeout.json';

type Closeout = {
  frames: string;
  glassInsetM: number;
  glassThicknessM: number;
  sealClearanceM: number;
  fritWidthM: number;
  glassTriangles: number;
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

function load(): Closeout {
  return JSON.parse(readFileSync(evidencePath, 'utf8')) as Closeout;
}

test('design A window close-out records the inset, the frame counts, and NOT_RUN frames', () => {
  const data = load();
  assert.equal(data.frames, 'NOT_RUN');
  assert.equal(data.replay.frames, 'NOT_RUN');
  assert.ok(data.replay.cameras.length >= 9);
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
  assert.ok(data.sections.mirrorFootToSkinM < 0.02);
});

test('mirror glass faces the driver and is not a constant-Y outer patch', () => {
  const data = load();
  assert.equal(data.mirrors.regulatoryFieldOfView, false);
  for (const side of [data.mirrors.left, data.mirrors.right]) {
    assert.equal(side.samples, 256);
    assert.ok(side.unobstructed >= 200);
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
