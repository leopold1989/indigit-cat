#!/usr/bin/env node
/**
 * Foreground Vessel sampling entry for GT405-S08.
 * Does not search for or start Chrome. Bind 127.0.0.1 only.
 *
 *   node tests/s08-foreground-sample.mjs --serve --evidence <dir> \
 *     --design-a <pkg> --canonical <dir> --sculpted-a <pkg> --sculpted-b <pkg> \
 *     --exporter <vehicle_studio_display_export> \
 *     [--wheel-run <TASK16_WHEEL_RUN> --wheel-run-sha256 <hex> --wheel-batch <TASK16_WHEEL_BATCH> --wheel-batch-sha256 <hex>]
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
import {acceptPostedSample, completeSceneRuns, expectedRequestId, DUAL_DISPLAY_TRANSFORM_EVIDENCE, SAMPLE_CANVAS, SAMPLE_RUNS, SAMPLE_SCENES, SAMPLE_WINDOW_MS, SAMPLE_WARMUP_MS, summarizeIntervals} from './s08-sample-stats.mjs';
import {loadPinnedReplay} from './s08-replay.mjs';

const workbench = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
function flag(name, fallback = '') {
  const index = args.indexOf(name);
  return index >= 0 ? String(args[index + 1] ?? '') : fallback;
}
const serve = args.includes('--serve');
function resolvedFlag(name, envName, fallbackEnv = '') {
  const raw = flag(name, process.env[envName] || (fallbackEnv ? process.env[fallbackEnv] : '') || '');
  return raw ? path.resolve(raw) : '';
}
const evidence = resolvedFlag('--evidence', 'S08_EVIDENCE') || (flag('--out') ? path.resolve(flag('--out')) : '');
const designA = resolvedFlag('--design-a', 'S08_PACKAGE_DESIGN_A');
const sculptedA = resolvedFlag('--sculpted-a', 'S08_PACKAGE_SCULPTED_A');
const sculptedB = resolvedFlag('--sculpted-b', 'S08_PACKAGE_SCULPTED_B');
const canonical = resolvedFlag('--canonical', 'S08_CANONICAL');
const exporter = resolvedFlag('--exporter', 'S08_STUDIO_EXPORT', 'WORKBENCH_STUDIO_EXPORT');
const wheelRun = flag('--wheel-run', process.env.TASK16_WHEEL_RUN || '');
const wheelRunSha = flag('--wheel-run-sha256', process.env.TASK16_WHEEL_RUN_SHA256 || '');
const wheelBatch = flag('--wheel-batch', process.env.TASK16_WHEEL_BATCH || '');
const wheelBatchSha = flag('--wheel-batch-sha256', process.env.TASK16_WHEEL_BATCH_SHA256 || '');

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

function requirePath(value, label) {
  if (!value || value === path.resolve('')) throw new Error('必须显式传入 ' + label);
  return value;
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
  return {trust, appearance: parsed.appearance, surface: parsed.surface, displayAssetHash: trust.displayAssetHash, sourceInputSha256: parsed.sourceInputSha256, presentation: parsed.presentation ?? null};
}

async function ensureSculptedPair() {
  if (existsSync(path.join(sculptedA, 'display.json')) && existsSync(path.join(sculptedB, 'display.json'))) return;
  throw new Error('缺少 sculpted A/B 包。请显式传入 --sculpted-a 与 --sculpted-b，或先用导出器生成后再传入路径。');
}

function hoodSupportDir(degrees) {
  return path.join(evidence, 'packages', 'hood-supports-' + degrees);
}

async function ensureHoodSupports(sourceInputSha256) {
  if (!exporter || !existsSync(exporter)) throw new Error('必须显式传入与 design-A 同源的 --exporter');
  const packs = {};
  const directory = hoodSupportDir(0);
  if (!existsSync(path.join(directory, 'display.json'))) {
    await mkdir(path.dirname(directory), {recursive: true});
    const result = spawnSync(exporter, [
      '--output', directory, '--surface', 'model-studio', '--object', 'body', '--mode', '0', '--phase-deg', '0',
      '--hood-deg', '0', '--electric', 'false', '--awd', 'false', '--neutral-track', 'true',
      '--structure', 'false', '--effects', 'false', '--appearance', 'A',
      '--component', 'hood-supports',
    ], {encoding: 'utf8'});
    if (result.status !== 0) throw new Error((result.stderr || result.stdout || 'hood-supports export failed').trim());
  }
  const pack = await packageTrust(directory);
  if (pack.sourceInputSha256 !== sourceInputSha256) throw new Error('hood-supports sourceInputSha256 与 design-A 不一致');
  packs['0'] = {...pack, baseUrl: '/packages/hood-supports-0/'};
  return packs;
}

async function attachReplay() {
  const search = {
    TASK16_WHEEL_RUN: wheelRun || null,
    TASK16_WHEEL_BATCH: wheelBatch || null,
    foundRun: Boolean(wheelRun && existsSync(wheelRun)),
    foundBatch: Boolean(wheelBatch && existsSync(wheelBatch)),
  };
  if (!search.foundRun || !search.foundBatch) {
    return {
      available: false,
      reason: 'No pinned TASK16_WHEEL_RUN / TASK16_WHEEL_BATCH recording was attached. Dual-car sampling stays NOT_RUN. Do not invent a recording.',
      search,
      replay: null,
    };
  }
  const replay = await loadPinnedReplay(wheelRun, wheelRunSha, wheelBatch, wheelBatchSha);
  return {available: true, reason: '', search, replay};
}

async function canonicalTrust() {
  const manifest = JSON.parse(await readFile(path.join(canonical, 'manifest.json'), 'utf8'));
  return {
    packageHash: manifest.packageHash,
    scientificGeometryHash: manifest.scientificGeometryHash,
    sourceInputSha256: manifest.source.inputSha256,
  };
}

function commandsFor() {
  return [
    'cd <workbench>',
    'export PATH="/opt/node-v24/bin:$PATH"',
    'npm ci --ignore-scripts --no-audit --no-fund',
    'npm run build',
    'Pass explicit packages: --design-a <design-A> --canonical <canonical> --sculpted-a <sculpted-A> --sculpted-b <sculpted-B> --exporter <vehicle_studio_display_export matching design-A sourceInputSha256>',
    'Prepare a real dual-car recording as TASK16_WHEEL_RUN (native run JSON with job.runId) and TASK16_WHEEL_BATCH (committed samples array). Pin both SHA-256 values.',
    'Capture or recapture that recording from an authorized native session; do not start an unauthorized service from this sampler.',
    'node tests/s08-foreground-sample.mjs --serve --evidence <new-evidence-dir> --design-a <design-A> --canonical <canonical> --sculpted-a <sculpted-A> --sculpted-b <sculpted-B> --exporter <exporter> [--wheel-run <run.json> --wheel-run-sha256 <hex> --wheel-batch <batch.json> --wheel-batch-sha256 <hex>]',
    'Open the printed http://127.0.0.1:<port>/tests/s08-foreground-sample.html?session=... URL in an already-open Vessel.',
    'Keep the Vessel window foreground, focused, 1920x1080, DPR 1. Click 开始采样. Orbit and hood run independently. Dual-car runs only when a real replay is attached.',
    'Each executed scene warms up 5 s then samples 30 s, three runs. Click 导出本次结果.',
  ];
}

async function writeNotRun(reason, extra = {}) {
  if (!evidence) throw new Error('必须显式传入 --evidence');
  await mkdir(evidence, {recursive: true});
  const file = path.join(evidence, 'foreground-sample.json');
  await refuseOverwrite(file);
  const report = {
    issue: 'GT405-S08', status: 'NOT_RUN', reason, host: {display: process.env.DISPLAY || '', node: process.version},
    required: {canvas: SAMPLE_CANVAS, warmupMs: SAMPLE_WARMUP_MS, sampleMs: SAMPLE_WINDOW_MS, scenes: SAMPLE_SCENES, runsPerScene: SAMPLE_RUNS},
    commands: commandsFor(), samples: [], verdict: 'NOT_RUN',
    dualCar: extra.dualCar ?? {status: 'NOT_RUN', reason: extra.dualReason || 'Foreground dual-car replay was not executed on this host.'},
    items: {
      'single-car-orbit': {status: 'NOT_RUN', reason},
      'ab-dual-replay': extra.dualCar ?? {status: 'NOT_RUN', reason: extra.dualReason || reason},
      'studio-hood': {status: 'NOT_RUN', reason},
    },
    note: 'This entry does not search for or start Chrome. Open the loopback page in an already-open Vessel.',
  };
  await writeFile(file, JSON.stringify(report, null, 2));
  console.log(JSON.stringify({wrote: file, status: 'NOT_RUN', reason, commands: report.commands}, null, 2));
}

async function servePage() {
  requirePath(evidence, '--evidence');
  requirePath(designA, '--design-a');
  requirePath(canonical, '--canonical');
  requirePath(sculptedA, '--sculpted-a');
  requirePath(sculptedB, '--sculpted-b');
  requirePath(exporter, '--exporter');
  await mkdir(evidence, {recursive: true});
  const rawFile = path.join(evidence, 'foreground-sample-raw.json');
  await refuseOverwrite(rawFile);
  await refuseOverwrite(path.join(evidence, 'foreground-sample.json'));
  if (!existsSync(path.join(workbench, 'dist/studio-view.js'))) throw new Error('先运行 npm run build。');
  if (!existsSync(path.join(designA, 'display.json'))) throw new Error('找不到 design-A 包：' + designA);
  if (!existsSync(path.join(canonical, 'manifest.json'))) throw new Error('找不到 canonical 车身：' + canonical);
  await ensureSculptedPair();
  const attached = await attachReplay();
  const stage = gitSha();
  const session = randomBytes(16).toString('hex');
  const baseRequestId = createHash('sha256').update(session + stage).digest('hex');
  const packages = {
    'design-A': {...await packageTrust(designA), baseUrl: '/packages/design-A/'},
    'sculpted-A': {...await packageTrust(sculptedA), baseUrl: '/packages/sculpted-A/'},
    'sculpted-B': {...await packageTrust(sculptedB), baseUrl: '/packages/sculpted-B/'},
  };
  if (packages['sculpted-A'].appearance !== 'A' || packages['sculpted-B'].appearance !== 'B') throw new Error('sculpted A/B appearance mismatch');
  const hoodSupports = await ensureHoodSupports(packages['design-A'].sourceInputSha256);
  const canonicalInfo = {baseUrl: '/canonical/', trust: await canonicalTrust()};
  const sessionInfo = {
    session, gitSha: stage, requestId: baseRequestId, packages, canonical: canonicalInfo,
    replay: attached.replay, dualCar: {available: attached.available, reason: attached.reason, search: attached.search},
    hoodSupports,
  };
  const roots = {
    '/packages/design-A/': designA,
    '/packages/sculpted-A/': sculptedA,
    '/packages/sculpted-B/': sculptedB,
    '/canonical/': canonical,
  };
  for (const degrees of Object.keys(hoodSupports)) roots['/packages/hood-supports-' + degrees + '/'] = hoodSupportDir(Number(degrees));
  const posted = [];
  const notRun = [];
  const seenKeys = new Set();
  let settle = () => {};
  const done = new Promise(resolve => { settle = resolve; });
  const expectedBase = {
    session, gitSha: stage, baseRequestId, completeRequestId: baseRequestId + '/complete',
    dualAvailable: attached.available, replaySha256: attached.replay?.replaySha256 ?? null,
    dualMotionEvidence: DUAL_DISPLAY_TRANSFORM_EVIDENCE,
    assets: {
      designAssetHash: packages['design-A'].displayAssetHash,
      sculptedAHash: packages['sculpted-A'].displayAssetHash,
      sculptedBHash: packages['sculpted-B'].displayAssetHash,
      canonicalPackageHash: canonicalInfo.trust.packageHash,
    },
  };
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
          const decision = acceptPostedSample(body, expectedBase);
          if (!decision.ok) { res.writeHead(422); res.end(decision.reason); return; }
          const runs = posted.filter(item => item.kind === 'run');
          const complete = completeSceneRuns(runs, attached.available);
          if (!complete.ok) { res.writeHead(422); res.end(complete.reason); return; }
          if (!attached.available && !notRun.some(item => item.scene === 'ab-dual-replay')) {
            res.writeHead(422); res.end('dual-car NOT_RUN reason was not posted'); return;
          }
          res.writeHead(204); res.end();
          setImmediate(settle);
          return;
        }
        const decision = acceptPostedSample(body, {...expectedBase, seenKeys});
        if (!decision.ok) { res.writeHead(422); res.end(decision.reason); return; }
        if (body.kind === 'not-run') notRun.push(body);
        else {
          seenKeys.add(body.scene + '/' + body.runIndex);
          posted.push(body);
        }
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
      else if (url.pathname === '/tests/s08-lifecycle.html') file = path.join(workbench, 'tests/s08-lifecycle.html');
      else if (url.pathname === '/tests/s08-sample-loop.mjs') file = path.join(workbench, 'tests/s08-sample-loop.mjs');
      else if (url.pathname === '/tests/s08-sample-stats.mjs') file = path.join(workbench, 'tests/s08-sample-stats.mjs');
      else if (url.pathname === '/tests/s08-hood-motion.mjs') file = path.join(workbench, 'tests/s08-hood-motion.mjs');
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
  if (!attached.available) process.stderr.write('双车回放 NOT_RUN：' + attached.reason + '\n');
  process.stdout.write(pageUrl + '\n');
  await done;
  server.close();
  const runs = posted.filter(item => item.kind === 'run').map(item => ({...item, summary: summarizeIntervals(item.intervals || [])}));
  const complete = completeSceneRuns(runs, attached.available);
  const report = {
    issue: 'GT405-S08', status: complete.ok ? 'RECORDED' : 'NOT_RUN', gitSha: stage, requestId: baseRequestId, session,
    canvas: SAMPLE_CANVAS, runs, commands: commandsFor(), verdict: complete.ok ? 'recorded-raw' : 'NOT_RUN',
    dualCar: attached.available ? {status: 'RECORDED', replaySha256: attached.replay.replaySha256, runId: attached.replay.runId, frames: attached.replay.frameCount} : {status: 'NOT_RUN', reason: attached.reason, search: attached.search},
    items: {
      'single-car-orbit': runs.filter(item => item.scene === 'single-car-orbit').length === 3 ? {status: 'RECORDED'} : {status: 'NOT_RUN', reason: 'orbit runs incomplete'},
      'ab-dual-replay': attached.available ? (runs.filter(item => item.scene === 'ab-dual-replay').length === 3 ? {status: 'RECORDED'} : {status: 'NOT_RUN', reason: 'dual-car runs incomplete'}) : {status: 'NOT_RUN', reason: attached.reason},
      'studio-hood': runs.filter(item => item.scene === 'studio-hood').length === 3 ? {status: 'RECORDED'} : {status: 'NOT_RUN', reason: 'hood runs incomplete'},
    },
    browser: runs[0]?.browser ?? null,
    refresh: runs[0]?.refresh ?? {hz: null, source: 'not exposed by the page'},
    note: 'Median and P95 are recomputed from raw intervals. Slow frames are kept. Draw count is not GPU time.',
  };
  await writeFile(rawFile, JSON.stringify(report, null, 2));
  await writeFile(path.join(evidence, 'foreground-sample.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify({wrote: rawFile, status: report.status, runs: runs.length, dualCar: report.dualCar.status}, null, 2));
}

if (serve) await servePage();
else {
  let dualReason = 'DISPLAY is unset or no Vessel samples were posted.';
  try {
    const attached = await attachReplay();
    dualReason = attached.available ? 'Foreground dual-car replay was not executed on this host.' : attached.reason;
    await writeNotRun(process.env.DISPLAY ? 'No foreground Vessel samples were posted. Open the --serve URL in Vessel.' : 'DISPLAY is unset. Foreground Vessel 1920x1080 timing is NOT_RUN. The --serve page remains replayable.', {dualReason, dualCar: {status: 'NOT_RUN', reason: dualReason, search: attached.search}});
  } catch (error) {
    await writeNotRun(error instanceof Error ? error.message : String(error), {dualReason});
  }
}
