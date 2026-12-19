/** Real-package projection check for Studio fit. Default unit tests do not load these packages. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import * as THREE from 'three';
import {displayHash, readNativeDisplay} from '../src/display-loader.ts';
import type {NativeDisplayPacket} from '../src/display-loader.ts';
import {studioFitPose} from '../src/studio-view.ts';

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
  const pose = studioFitPose(packet.boundsM, aspect);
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
  return {minX, maxX, minY, maxY, count, object: packet.object};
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
  }
});
