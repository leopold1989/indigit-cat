import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtemp, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createStudioService, validateStudioPose} from '../studio-service.mjs';
import {readNativeDisplay} from '../src/display-loader.ts';
import {assembleStudio, disposeAssembly, packetInventory} from '../src/studio-assemble.ts';
import {hoodMatrix, matricesMatch} from '../src/studio-motion.ts';
import {displaySourceFingerprint} from './studio-source.ts';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const exporter = process.env.WORKBENCH_STUDIO_EXPORT || path.join(repo, 'build-linux', 'vehicle_studio_display_export');
const body = {object: 'body', mode: 0, phaseDeg: 30, hoodDeg: 0, electric: false, effects: false};

async function withService<T>(run: (service: Awaited<ReturnType<typeof createStudioService>>) => Promise<T>): Promise<T> {
  const cacheDir = await mkdtemp(path.join(tmpdir(), 'studio-it-'));
  const service = await createStudioService({executable: exporter, cacheDir});
  try { return await run(service); }
  finally { await service.dispose(); await rm(cacheDir, {recursive: true, force: true}); }
}

test('pose gate rejects producer-invalid combinations before export', async () => {
  assert.equal(validateStudioPose(body).hoodDeg, 0);
  await assert.rejects(async () => validateStudioPose({...body, mode: 2}), /独立 I4/);
  await assert.rejects(async () => validateStudioPose({...body, object: 'engine', hoodDeg: 32}), /机盖/);
  await assert.rejects(async () => validateStudioPose({...body, hoodDeg: 66}), /0–65/);
  await assert.rejects(async () => validateStudioPose({...body, effects: true}), /effects=false/);
  await assert.rejects(async () => validateStudioPose({...body, phaseDeg: Number.NaN}), /有限/);
});

test('native exporter rejects hood 66 and body cutaway with an explicit diagnostic', () => {
  const rejected = spawnSync(exporter, ['--output', path.join(tmpdir(), 'studio-should-not-exist'), '--surface', 'model-studio', '--object', 'body', '--mode', '2', '--phase-deg', '0', '--hood-deg', '66', '--electric', 'false', '--effects', 'false'], {encoding: 'utf8'});
  assert.equal(rejected.status, 2);
  assert.match(rejected.stderr, /display export rejected/);
});

test('model-studio packets expose the existing body, cabin, bay and I4 motions', async () => {
  await withService(async service => {
    const closed = await service.exportPose(body);
    const open = await service.exportPose({...body, hoodDeg: 32});
    const again = await service.exportPose(body);
    const engine = await service.exportPose({object: 'engine', mode: 2, phaseDeg: 90, hoodDeg: 0, electric: false, effects: true});
    const electric = await service.exportPose({...body, hoodDeg: 32, electric: true});
    const source = await displaySourceFingerprint(repo);
    for (const entry of [closed, open, again, engine, electric]) assert.equal(entry.trust.sourceInputSha256, source);
    assert.equal(again.cache, 'hit');
    assert.equal(again.trust.displayAssetHash, closed.trust.displayAssetHash);
    const read = async (entry: typeof closed) => readNativeDisplay(async name => new Uint8Array(name === 'display.json' ? entry.manifest : entry.binary), entry.trust);
    const closedPacket = await read(closed), openPacket = await read(open), enginePacket = await read(engine), electricPacket = await read(electric);
    for (const packet of [closedPacket, openPacket, enginePacket, electricPacket]) {
      assert.equal(packet.solverReady, false);
      assert.equal(packet.mapEligible, false);
      assert.equal(packet.scientificStatus, 'UNKNOWN');
      assert.equal(packet.engineeringBodyId, 'original-sculpted-fastback-engineering-v2');
      assert.equal(packet.surface, 'model-studio');
    }
    const closedParts = packetInventory(closedPacket).components;
    const openParts = packetInventory(openPacket).components;
    assert.ok((closedParts.hood?.visibleBatches ?? 0) > 0);
    assert.ok((closedParts.interior?.visibleBatches ?? 0) > 0);
    assert.ok((closedParts.glass?.visibleBatches ?? 0) > 0);
    assert.ok((closedParts.wheel?.visibleBatches ?? 0) > 0);
    assert.equal(closedParts['engine-bay']?.visibleBatches, 0);
    assert.equal(closedParts['engine-moving']?.visibleBatches, 0);
    assert.ok((openParts['engine-bay']?.visibleBatches ?? 0) > 0);
    assert.ok((openParts['engine-moving']?.visibleBatches ?? 0) > 0);
    assert.ok((openParts['hood-supports']?.visibleBatches ?? 0) > 0);
    assert.ok((openParts['hood-inner']?.visibleBatches ?? 0) > 0);
    assert.equal(closedParts.door, undefined);
    const suspension = openPacket.groups.find(group => group.id === 'suspension');
    assert.equal(suspension?.status, 'unavailable');
    assert.deepEqual(Object.keys(packetInventory(enginePacket).components).sort(), ['engine-moving', 'engine-static']);
    assert.equal(enginePacket.mode, 2);
    assert.ok(packetInventory(electricPacket).components['electric-bay']);
    assert.equal(packetInventory(electricPacket).components['engine-bay'], undefined);
    const closedDraw = assembleStudio(closedPacket);
    const closedHood = closedDraw.parts.find(part => part.component === 'hood');
    disposeAssembly(closedDraw);
    const openDraw = assembleStudio(openPacket);
    const openHood = openDraw.parts.find(part => part.component === 'hood');
    assert.ok(closedHood && openHood);
    assert.ok(closedHood.vertexCount > 100 && openHood.vertexCount > 100);
    assert.ok(matricesMatch(openHood.matrix, hoodMatrix(32)));
    assert.ok(openDraw.parts.some(part => part.component === 'engine-moving' && part.visible && part.vertexCount > 0));
    disposeAssembly(openDraw);
    const hidden = assembleStudio(closedPacket);
    const hiddenMoving = hidden.parts.find(part => part.component === 'engine-moving');
    assert.equal(hiddenMoving?.visible, false);
    assert.ok((hiddenMoving?.vertexCount ?? 0) > 0);
    disposeAssembly(hidden);
    const supports = await service.exportPart({pose: {...body, hoodDeg: 32}, component: 'hood-supports'});
    const moving = await service.exportPart({pose: {object: 'engine', mode: 2, phaseDeg: 90, hoodDeg: 0, electric: false, effects: true}, component: 'engine-moving'});
    assert.ok(supports.elapsedMs < 200, 'hood supports export regressed: ' + supports.elapsedMs);
    assert.ok(moving.elapsedMs < 200, 'engine-moving export regressed: ' + moving.elapsedMs);
    assert.ok(supports.binary.length < 100000, 'supports packet grew: ' + supports.binary.length);
    assert.ok(moving.binary.length < 8000000, 'moving packet grew past a component export: ' + moving.binary.length);
  });
});

test('cancel does not leave the exporter running, and a later pose still loads', async () => {
  await withService(async service => {
    const controller = new AbortController();
    const pending = service.exportPose({...body, hoodDeg: 65}, controller.signal);
    setTimeout(() => controller.abort(), 30);
    await assert.rejects(pending, /取消/);
    await new Promise(resolve => setTimeout(resolve, 200));
    const image = path.basename(exporter);
    const live = process.platform === 'win32'
      ? spawnSync('tasklist.exe', ['/FI', `IMAGENAME eq ${image}`, '/FO', 'CSV', '/NH'], {encoding: 'utf8', windowsHide: true})
      : spawnSync('ps', ['-eo', 'args='], {encoding: 'utf8'});
    assert.equal(live.status, 0, live.error?.message ?? live.stderr);
    assert.equal(live.stdout.toLowerCase().includes(image.toLowerCase()), false);
    const loaded = await service.exportPose({...body, hoodDeg: 5});
    assert.equal(loaded.solverReady, false);
    assert.equal(loaded.pose.hoodDeg, 5);
  });
});

test('studio HTTP entry serves the page and an admitted engine packet', async () => {
  process.env.PORT = '0';
  const {startStudioServer} = await import('../studio-server.mjs');
  const started = await startStudioServer();
  try {
    const page = await fetch(started.url + '/studio');
    assert.equal(page.status, 200);
    assert.match(await page.text(), /科学验收 EXCLUDED/);
    const status = await fetch(started.url + '/api/studio/status');
    const health = await status.json() as {exporter: string; scientificValidation: string; solverReady: boolean};
    assert.equal(health.exporter, 'ready');
    assert.equal(health.scientificValidation, 'excluded');
    assert.equal(health.solverReady, false);
    const display = await fetch(started.url + '/api/studio/display', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({object: 'engine', mode: 1, phaseDeg: 180, hoodDeg: 0, electric: false, effects: false})});
    assert.equal(display.status, 200);
    const admission = await display.json() as {solverReady: boolean; baseUrl: string; trust: {displayAssetHash: string}; mode: number};
    assert.equal(admission.solverReady, false);
    assert.equal(admission.mode, 1);
    const binary = await fetch(started.url + admission.baseUrl + 'display.bin');
    assert.equal(binary.status, 200);
    assert.ok((await binary.arrayBuffer()).byteLength > 1000);
    const missing = await fetch(started.url + '/api/studio/packets/' + 'ab'.repeat(32) + '/display.json');
    assert.equal(missing.status, 404);
  } finally {
    await new Promise(resolve => started.server.close(resolve));
    await started.studio.dispose();
  }
});
