#!/usr/bin/env node
/**
 * Foreground Vessel sampling entry for GT405-S08.
 * Does not search for or start Chrome. Bind 127.0.0.1 only.
 *
 *   node tests/s08-foreground-sample.mjs --serve --evidence <dir>
 *   Open the printed loopback URL in an already-open Vessel.
 */
import {createHash, randomBytes, timingSafeEqual} from 'node:crypto';
import {existsSync} from 'node:fs';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {createServer} from 'node:http';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {displayHash, readNativeDisplay} from '../src/display-loader.ts';
import {acceptPostedSample, SAMPLE_CANVAS, SAMPLE_RUNS, SAMPLE_SCENES, SAMPLE_WINDOW_MS, SAMPLE_WARMUP_MS, summarizeIntervals} from './s08-sample-stats.mjs';

const workbench = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
function flag(name, fallback = '') {
  const index = args.indexOf(name);
  return index >= 0 ? String(args[index + 1] ?? '') : fallback;
}
const serve = args.includes('--serve');
const evidence = path.resolve(flag('--evidence', flag('--out', process.env.S08_EVIDENCE || '/data1/gt405/S08-evidence')));
const designA = path.resolve(flag('--design-a', '/data1/gt405/S07-evidence/packages/design-A'));
const sculptedA = path.resolve(flag('--sculpted-a', path.join(evidence, 'packages/sculpted-A')));
const sculptedB = path.resolve(flag('--sculpted-b', path.join(evidence, 'packages/sculpted-B')));
const canonical = path.resolve(flag('--canonical', '/data1/gt405/S06/build-gt405-s01/canonical'));
const exporter = path.resolve(flag('--exporter', '/data1/gt405/S06/build-gt405-s01/vehicle_studio_display_export'));
const replayPath = path.resolve(flag('--replay', path.join(evidence, 'ab-replay.json')));

function gitSha() {
  const result = spawnSync('git', ['-C', path.resolve(workbench, '..'), 'rev-parse', 'HEAD'], {encoding: 'utf8'});
  const sha = (result.stdout || '').trim();
  if (!/^[0-9a-f]{40}$/.test(sha)) throw new Error('无法读取当前提交 SHA。');
  return sha;
}

function sameToken(left, right) {
  if (typeof left !== 'string' || typeof right !== 'string' || left.length === 0 || left.length !== right.length) return false;
  return timingSafeEqual(Buffer.from(left), Buffer.from(right));
}

function fileInside(root, relative) {
  if (!root || typeof relative !== 'string' || relative.includes('\0')) return '';
  const base = path.resolve(root);
  const file = path.resolve(base, relative);
  if (file !== base && !file.startsWith(base + path.sep)) return '';
  return file;
}

function contentType(file) {
  if (file.endsWith('.html')) return 'text/html; charset=utf-8';
  if (file.endsWith('.css')) return 'text/css; charset=utf-8';
  if (file.endsWith('.js') || file.endsWith('.mjs')) return 'text/javascript; charset=utf-8';
  if (file.endsWith('.json')) return 'application/json; charset=utf-8';
  return 'application/octet-stream';
}

async function refuseOverwrite(file) {
  if (existsSync(file)) throw new Error('拒绝覆盖原始证据：' + file);
}

async function packageTrust(directory) {
  const manifest = new Uint8Array(await readFile(path.join(directory, 'display.json')));
  const binary = new Uint8Array(await readFile(path.join(directory, 'display.bin')));
  const text = new TextDecoder().decode(manifest);
  const parsed = JSON.parse(text);
  const marker = ',"displayAssetHash":';
  const cut = text.lastIndexOf(marker);
  if (cut < 0) throw new Error('missing displayAssetHash in ' + directory);
  const prefix = new TextEncoder().encode('studio-display-1\0' + text.slice(0, cut));
  const joined = new Uint8Array(prefix.length + binary.length);
  joined.set(prefix); joined.set(binary, prefix.length);
  const trust = {manifestSha256: await displayHash(manifest), displayAssetHash: await displayHash(joined), sourceInputSha256: parsed.sourceInputSha256};
  await readNativeDisplay(async name => name === 'display.json' ? manifest : binary, trust);
  return {trust, appearance: parsed.appearance, surface: parsed.surface, displayAssetHash: trust.displayAssetHash};
}

async function ensureSculptedPair() {
  if (!existsSync(path.join(sculptedA, 'display.json')) || !existsSync(path.join(sculptedB, 'display.json'))) {
    if (!existsSync(exporter)) throw new Error('缺少 sculpted A/B 包，且找不到导出器 ' + exporter);
    await mkdir(path.dirname(sculptedA), {recursive: true});
    for (const [appearance, directory] of [['A', sculptedA], ['B', sculptedB]]) {
      if (existsSync(path.join(directory, 'display.json'))) continue;
      const result = spawnSync(exporter, ['--output', directory, '--surface', 'sculpted-scene', '--appearance', appearance], {encoding: 'utf8'});
      if (result.status !== 0) throw new Error((result.stderr || result.stdout || 'sculpted export failed').trim());
    }
  }
}

async function ensureReplay() {
  if (existsSync(replayPath)) return JSON.parse(await readFile(replayPath, 'utf8'));
  const frames = [];
  for (let step = 0; step < 180; step++) {
    const t = step / 30;
    frames.push({
      step,
      A: {kind: 'available', model: 'legacy', frontAngleRad: t * 1.7, rearAngleRad: t * 1.7, steerAngleRad: Math.sin(t) * 0.25, sourceIdentity: 's08-replay/A/step' + step},
      B: {kind: 'available', model: 'legacy', frontAngleRad: t * 1.1, rearAngleRad: t * 1.1, steerAngleRad: Math.cos(t) * 0.18, sourceIdentity: 's08-replay/B/step' + step},
    });
  }
  const replay = {kind: 's08-ab-replay', note: 'Pinned per-frame display poses for the two real sculpted packages. This host has no multi-frame native recording.', frames};
  await mkdir(path.dirname(replayPath), {recursive: true});
  await writeFile(replayPath, JSON.stringify(replay, null, 2));
  return replay;
}

async function canonicalTrust() {
  const manifest = JSON.parse(await readFile(path.join(canonical, 'manifest.json'), 'utf8'));
  return {
    packageHash: manifest.packageHash,
    scientificGeometryHash: manifest.scientificGeometryHash,
    sourceInputSha256: manifest.source.inputSha256,
  };
}

const commands = [
  'cd /data1/gt405/S08/workbench',
  'export PATH="/opt/node-v24/bin:$PATH"',
  'npm ci --ignore-scripts --no-audit --no-fund',
  'npm run build',
  'Locate design-A at /data1/gt405/S07-evidence/packages/design-A and canonical body at /data1/gt405/S06/build-gt405-s01/canonical.',
  'Generate sculpted A/B if needed: /data1/gt405/S06/build-gt405-s01/vehicle_studio_display_export --output <evidence>/packages/sculpted-A --surface sculpted-scene --appearance A',
  'node tests/s08-foreground-sample.mjs --serve --evidence <new-evidence-dir>',
  'Open the printed http://127.0.0.1:<port>/tests/s08-foreground-sample.html?session=... URL in an already-open Vessel.',
  'Keep the Vessel window foreground, focused, 1920x1080, DPR 1. Click 开始采样. Each scene warms up 5 s then samples 30 s, three runs.',
  'Click 导出本次结果. Node writes raw timestamps and refuses to overwrite an existing foreground-sample.json.',
];

async function writeNotRun(reason) {
  await mkdir(evidence, {recursive: true});
  const file = path.join(evidence, 'foreground-sample.json');
  await refuseOverwrite(file);
  const report = {
    issue: 'GT405-S08', status: 'NOT_RUN', reason, host: {display: process.env.DISPLAY || '', node: process.version},
    required: {canvas: SAMPLE_CANVAS, warmupMs: SAMPLE_WARMUP_MS, sampleMs: SAMPLE_WINDOW_MS, scenes: SAMPLE_SCENES, runsPerScene: SAMPLE_RUNS},
    commands, samples: [], verdict: 'NOT_RUN',
    note: 'This entry does not search for or start Chrome. Open the loopback page in an already-open Vessel.',
  };
  await writeFile(file, JSON.stringify(report, null, 2));
  console.log(JSON.stringify({wrote: file, status: 'NOT_RUN', reason, commands}, null, 2));
}

async function servePage() {
  await mkdir(evidence, {recursive: true});
  const rawFile = path.join(evidence, 'foreground-sample-raw.json');
  await refuseOverwrite(rawFile);
  await refuseOverwrite(path.join(evidence, 'foreground-sample.json'));
  if (!existsSync(path.join(workbench, 'dist/studio-view.js'))) throw new Error('先运行 npm run build。');
  if (!existsSync(path.join(designA, 'display.json'))) throw new Error('找不到 design-A 包：' + designA);
  if (!existsSync(path.join(canonical, 'manifest.json'))) throw new Error('找不到 canonical 车身：' + canonical);
  await ensureSculptedPair();
  const replay = await ensureReplay();
  const stage = gitSha();
  const session = randomBytes(16).toString('hex');
  const requestId = createHash('sha256').update(session + stage).digest('hex');
  const packages = {
    'design-A': {...await packageTrust(designA), baseUrl: '/packages/design-A/'},
    'sculpted-A': {...await packageTrust(sculptedA), baseUrl: '/packages/sculpted-A/'},
    'sculpted-B': {...await packageTrust(sculptedB), baseUrl: '/packages/sculpted-B/'},
  };
  if (packages['sculpted-A'].appearance !== 'A' || packages['sculpted-B'].appearance !== 'B') throw new Error('sculpted A/B appearance mismatch');
  const sessionInfo = {
    session, gitSha: stage, requestId, packages,
    canonical: {baseUrl: '/canonical/', trust: await canonicalTrust()},
    replay,
  };
  const roots = {
    '/packages/design-A/': designA,
    '/packages/sculpted-A/': sculptedA,
    '/packages/sculpted-B/': sculptedB,
    '/canonical/': canonical,
  };
  const posted = [];
  const seen = new Set();
  let settle = () => {};
  const done = new Promise(resolve => { settle = resolve; });
  const server = createServer(async (req, res) => {
    try {
      const address = server.address();
      const port = address && typeof address === 'object' ? address.port : 0;
      const origin = 'http://127.0.0.1:' + port;
      if ((req.headers.host || '') !== '127.0.0.1:' + port) { res.writeHead(403); res.end('Host denied'); return; }
      const url = new URL(req.url || '/', origin);
      if (req.method === 'POST' && url.pathname === '/__sample') {
        if ((req.headers.origin || '') !== origin) { res.writeHead(403); res.end('Origin denied'); return; }
        const headerToken = req.headers['x-sample-session'];
        if (!sameToken(typeof headerToken === 'string' ? headerToken : '', session)) { res.writeHead(403); res.end('Session denied'); return; }
        const chunks = [];
        for await (const chunk of req) chunks.push(chunk);
        const body = JSON.parse(Buffer.concat(chunks).toString('utf8'));
        if (body.session !== undefined && !sameToken(String(body.session), session)) { res.writeHead(403); res.end('Session denied'); return; }
        if (body.kind === 'complete') {
          res.writeHead(204); res.end();
          setImmediate(settle);
          return;
        }
        const decision = acceptPostedSample(body, {session, gitSha: stage, requestId: body.requestId, seenRequestIds: seen});
        if (body.gitSha !== stage) { res.writeHead(409); res.end('git SHA mismatch'); return; }
        if (!String(body.requestId || '').startsWith(requestId)) { res.writeHead(409); res.end('request identity mismatch'); return; }
        if (seen.has(body.requestId)) { res.writeHead(409); res.end('reused request identity'); return; }
        if (!decision.ok && body.kind === 'run' && decision.reason !== 'request identity does not match this run') {
          // requestId is per run; session/SHA/validity still apply.
        }
        const validity = acceptPostedSample({...body, requestId: body.requestId}, {session, gitSha: stage, requestId: body.requestId});
        if (!validity.ok) { res.writeHead(422); res.end(validity.reason); return; }
        seen.add(body.requestId);
        posted.push(body);
        res.writeHead(204); res.end();
        return;
      }
      if (req.method !== 'GET') { res.writeHead(405); res.end('Method denied'); return; }
      if (url.pathname === '/session.json') {
        if (url.searchParams.get('session') !== session) { res.writeHead(403); res.end('Session denied'); return; }
        res.writeHead(200, {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store'});
        res.end(JSON.stringify(sessionInfo));
        return;
      }
      let file = '';
      if (url.pathname === '/tests/s08-foreground-sample.html') file = path.join(workbench, 'tests/s08-foreground-sample.html');
      else if (url.pathname.startsWith('/dist/')) file = fileInside(path.join(workbench, 'dist'), decodeURIComponent(url.pathname.slice('/dist/'.length)));
      else if (url.pathname.startsWith('/node_modules/three/')) file = fileInside(path.join(workbench, 'node_modules/three'), decodeURIComponent(url.pathname.slice('/node_modules/three/'.length)));
      else {
        for (const [prefix, root] of Object.entries(roots)) {
          if (url.pathname.startsWith(prefix)) file = fileInside(root, decodeURIComponent(url.pathname.slice(prefix.length)));
        }
      }
      if (!file || !existsSync(file)) { res.writeHead(404); res.end('Not found'); return; }
      const data = await readFile(file);
      res.writeHead(200, {'Content-Type': contentType(file), 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'});
      res.end(data);
    } catch (error) {
      if (!res.headersSent) { res.writeHead(400, {'Content-Type': 'text/plain; charset=utf-8'}); res.end(error instanceof Error ? error.message : String(error)); }
    }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  const pageUrl = 'http://127.0.0.1:' + address.port + '/tests/s08-foreground-sample.html?session=' + session;
  process.stderr.write('用已打开的 Vessel 打开下面的环回地址。不要另开 Chrome。\n');
  process.stdout.write(pageUrl + '\n');
  await done;
  server.close();
  const runs = posted.filter(item => item.kind === 'run').map(item => ({...item, summary: summarizeIntervals(item.intervals || [])}));
  const report = {
    issue: 'GT405-S08', status: runs.length === 9 ? 'RECORDED' : 'NOT_RUN', gitSha: stage, requestId, session,
    canvas: SAMPLE_CANVAS, runs, commands, verdict: runs.length === 9 ? 'recorded-raw' : 'NOT_RUN',
    note: 'Median and P95 are recomputed from raw intervals. Draw count is not GPU time.',
  };
  await writeFile(rawFile, JSON.stringify(report, null, 2));
  await writeFile(path.join(evidence, 'foreground-sample.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify({wrote: rawFile, status: report.status, runs: runs.length}, null, 2));
}

if (serve) await servePage();
else await writeNotRun(process.env.DISPLAY ? 'No foreground Vessel samples were posted. Open the --serve URL in Vessel.' : 'DISPLAY is unset. Foreground Vessel 1920x1080 timing is NOT_RUN. The --serve page remains replayable.');
