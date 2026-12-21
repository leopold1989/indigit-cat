/** Real-package projection check for Studio fit. Default unit tests do not load these packages. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import * as THREE from 'three';
import {displayHash, readNativeDisplay} from '../src/display-loader.ts';
import type {NativeDisplayPacket} from '../src/display-loader.ts';
import {studioFitPose, studioVisibleFitPoints} from '../src/studio-view.ts';

function required(name: string): string {
  const value = process.env[name];
  assert.ok(value, `${name} must name a real display package`);
  return resolve(value);
}

async function load(directory: string): Promise<NativeDisplayPacket> {
  const manifest = new Uint8Array(await readFile(join(directory, 'display.json')));
  const binary = new Uint8Array(await readFile(join(directory, 'display.bin')));
  const text = new TextDecoder().decode(manifest);
  const parsed = JSON.parse(text) as {sourceInputSha256: string};
  const marker = ',"displayAssetHash":';
  const cut = text.lastIndexOf(marker);
  assert.ok(cut >= 0);
  const prefix = new TextEncoder().encode('studio-display-1\0' + text.slice(0, cut));
  const joined = new Uint8Array(prefix.length + binary.length);
  joined.set(prefix);
  joined.set(binary, prefix.length);
  return readNativeDisplay(async name => name === 'display.json' ? manifest : binary, {
    manifestSha256: await displayHash(manifest),
    displayAssetHash: await displayHash(joined),
    sourceInputSha256: parsed.sourceInputSha256,
  });
}

function vertexNdc(packet: NativeDisplayPacket, aspect: number) {
  const pose = studioFitPose(packet.boundsM, aspect, 40, studioVisibleFitPoints(packet));
  const camera = new THREE.PerspectiveCamera(40, aspect, pose.near, pose.far);
  camera.up.set(0, 0, 1);
  camera.position.set(...pose.position);
  camera.lookAt(new THREE.Vector3(...pose.target));
  camera.updateMatrixWorld();
  camera.updateProjectionMatrix();
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity, count = 0;
  for (const batch of packet.batches) {
    if (!batch.visible) continue;
    const matrix = new THREE.Matrix4().fromArray(batch.matrix);
    for (let i = 0; i < batch.vertexCount; i++) {
      const point = new THREE.Vector3(batch.positions[i * 3], batch.positions[i * 3 + 1], batch.positions[i * 3 + 2]).applyMatrix4(matrix).project(camera);
      minX = Math.min(minX, point.x); maxX = Math.max(maxX, point.x);
      minY = Math.min(minY, point.y); maxY = Math.max(maxY, point.y);
      count += 1;
    }
  }
  return {minX, maxX, minY, maxY, count, object: packet.object, width: (maxX - minX) / 2, pose};
}

function originalDistance(packet: NativeDisplayPacket): number {
  const {min, max} = packet.boundsM;
  const span = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2], 0.5);
  return Math.hypot(span * 0.95, span * 0.72, span * 0.42);
}

test('real ICE and I4 packages stay inside the live canvas after studio fit', async () => {
  const ice = await load(required('S08_FIT_DESIGN_A'));
  const i4 = await load(required('S08_FIT_I4'));
  for (const packet of [ice, i4]) {
    for (const aspect of [375 / 574, 949 / 474, 1280 / 720]) {
      const ndc = vertexNdc(packet, aspect);
      assert.ok(ndc.count > 0, packet.object + ' has projected vertices');
      assert.ok(ndc.minX >= -1 && ndc.maxX <= 1, packet.object + ' x ' + aspect + ' ' + ndc.minX + '..' + ndc.maxX);
      assert.ok(ndc.minY >= -1 && ndc.maxY <= 1, packet.object + ' y ' + aspect + ' ' + ndc.minY + '..' + ndc.maxY);
    }
    const wide = vertexNdc(packet, 949 / 474);
    const distance = Math.hypot(wide.pose.position[0] - wide.pose.target[0], wide.pose.position[1] - wide.pose.target[1], wide.pose.position[2] - wide.pose.target[2]);
    assert.ok(Math.abs(distance - originalDistance(packet)) < 1e-9, packet.object + ' wide camera stayed at the previously complete distance');
  }
  const iceWide = vertexNdc(ice, 949 / 474);
  const i4Wide = vertexNdc(i4, 949 / 474);
  assert.ok(iceWide.width > 0.46 && iceWide.width < 0.49, 'ICE 949x474 width occupancy ' + iceWide.width);
  assert.ok(i4Wide.width > 0.63 && i4Wide.width < 0.66, 'I4 949x474 width occupancy ' + i4Wide.width);
});
