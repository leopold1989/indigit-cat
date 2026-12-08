/** Repeatable timings for the studio pose path. Not a vehicle-validation benchmark. */
import {spawnSync} from 'node:child_process';
import {mkdtemp, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {performance} from 'node:perf_hooks';
import {fileURLToPath} from 'node:url';
import {createStudioService} from './studio-service.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const exporter = process.env.WORKBENCH_STUDIO_EXPORT ?? path.join(root, 'build-linux', 'vehicle_studio_display_export');
const body = {object: 'body', mode: 0, phaseDeg: 30, hoodDeg: 0, electric: false, effects: false};

function cold(name, extra) {
  const dir = path.join(tmpdir(), `studio-bench-${name}-${Date.now()}`);
  const start = performance.now();
  const result = spawnSync(exporter, ['--output', dir, '--surface', 'model-studio', ...extra], {encoding: 'utf8'});
  return {name, ms: Math.round((performance.now() - start) * 10) / 10, status: result.status};
}

const cacheDir = await mkdtemp(path.join(tmpdir(), 'studio-bench-cache-'));
const service = await createStudioService({executable: exporter, cacheDir});
async function once(label, run) {
  const start = performance.now();
  const entry = await run();
  return {label, ms: Math.round((performance.now() - start) * 10) / 10, cache: entry.cache, bytes: entry.binary.length};
}
const rows = [
  cold('body0', ['--object', 'body', '--mode', '0', '--phase-deg', '30', '--hood-deg', '0', '--electric', 'false', '--effects', 'false']),
  cold('supports65', ['--object', 'body', '--mode', '0', '--phase-deg', '30', '--hood-deg', '65', '--electric', 'false', '--effects', 'false', '--component', 'hood-supports']),
  cold('moving90', ['--object', 'body', '--mode', '0', '--phase-deg', '90', '--hood-deg', '0', '--electric', 'false', '--effects', 'false', '--component', 'engine-moving']),
  await once('service-body-cold', () => service.exportPose(body)),
  await once('service-body-warm', () => service.exportPose(body)),
  await once('service-supports-cold', () => service.exportPart({pose: {...body, hoodDeg: 65}, component: 'hood-supports'})),
  await once('service-supports-warm', () => service.exportPart({pose: {...body, hoodDeg: 65}, component: 'hood-supports'})),
];
await service.dispose();
await rm(cacheDir, {recursive: true, force: true});
console.log(JSON.stringify({node: process.version, exporter, rows}, null, 2));
