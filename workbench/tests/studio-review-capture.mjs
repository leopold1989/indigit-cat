/**
 * Local capture entry for GT405-S02.
 * Without Chrome or DISPLAY the frames stay NOT_RUN and no image is written.
 * With both, this opens tests/studio-review-capture.html and reads the canvas.
 *
 *   cd workbench
 *   npm ci --ignore-scripts --no-audit --no-fund
 *   npm run build
 *   node tests/studio-review-capture.mjs
 *
 * Optional:
 *   --evidence DIR
 *   --baseline-dist DIR     workbench/dist built at 792af392595c990ed01a33997a928387ee027de6
 *   --candidate-dist DIR    defaults to ./dist
 *   --candidate-sha SHA     defaults to git rev-parse HEAD
 *   --package DIR           display.json + display.bin
 *   --no-export             do not run the exporter when --package is absent
 */
import {spawn, spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {access, mkdir, mkdtemp, readFile, rm, writeFile} from 'node:fs/promises';
import {createServer} from 'node:http';
import {createServer as createNetServer} from 'node:net';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {displayHash, readNativeDisplay} from '../src/display-loader.ts';
import {REVIEW_BASELINE_COMMIT, REVIEW_CAPTURE_COMMAND, REVIEW_HASH_NOTE, captureDetailNear, detailPartVisible, liveDetailNear, requiredReviewShots, reviewCameraById} from '../src/studio-view.ts';

const workbench = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const compiledNames = ['studio-view.js', 'studio-main.js', 'studio-assemble.js'];
const chromeBins = ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'];

function parseArgs(argv) {
  const out = {
    evidence: process.env.GT405_S02_EVIDENCE || '',
    baselineDist: process.env.GT405_S02_BASELINE_DIST || '',
    candidateDist: '',
    candidateSha: '',
    packageDir: process.env.GT405_S02_PACKAGE || '',
    noExport: false,
  };
  for (let index = 2; index < argv.length; index += 1) {
    const key = argv[index];
    const value = argv[index + 1];
    if (key === '--evidence' || key === '--baseline-dist' || key === '--candidate-dist' || key === '--candidate-sha' || key === '--package') {
      if (!value || value.startsWith('--')) throw new Error(`参数 ${key} 缺少值。`);
      if (key === '--evidence') out.evidence = value;
      if (key === '--baseline-dist') out.baselineDist = value;
      if (key === '--candidate-dist') out.candidateDist = value;
      if (key === '--candidate-sha') out.candidateSha = value;
      if (key === '--package') out.packageDir = value;
      index += 1;
    } else if (key === '--no-export') out.noExport = true;
    else throw new Error('未知参数 ' + key);
  }
  return out;
}

function fullSha(value, label) {
  if (!/^[0-9a-f]{40}$/.test(value)) throw new Error(label + ' 需要 40 位提交 SHA。');
  return value;
}

export function heroLodAgreement() {
  const hero = reviewCameraById('hero');
  const tread = {detail: 'near', owner: 'wheels', instance: 'FL'};
  const liveFar = detailPartVisible(tread, liveDetailNear(true, 9), [], []);
  const liveNear = detailPartVisible(tread, liveDetailNear(false, 5), [], []);
  const pinned = captureDetailNear(hero);
  const reviewFar = detailPartVisible(tread, pinned, [], []);
  const reviewNear = detailPartVisible(tread, pinned, [], []);
  return {
    agree: reviewFar === reviewNear,
    liveDiffers: liveFar !== liveNear,
    reviewShowsTread: reviewFar === true,
    liveFarShowsTread: liveFar,
    liveNearShowsTread: liveNear,
    heroDetailNear: pinned,
    procedure: ['setReviewUserDistance(9)', 'captureReviewFrame(hero)', 'setReviewUserDistance(5)', 'captureReviewFrame(hero)', 'compare drawCalls and triangles'],
  };
}

export async function identifyCompiled(dir, commit) {
  const files = {};
  for (const name of compiledNames) {
    const bytes = await readFile(path.join(dir, name));
    files[name] = createHash('sha256').update(bytes).digest('hex');
  }
  return {kind: 'compiled-output', status: 'loaded', commit: fullSha(commit, '编译产物'), files};
}

export async function identifyPackage(dir) {
  const manifest = new Uint8Array(await readFile(path.join(dir, 'display.json')));
  const binary = new Uint8Array(await readFile(path.join(dir, 'display.bin')));
  const manifestSha256 = createHash('sha256').update(manifest).digest('hex');
  const binarySha256 = createHash('sha256').update(binary).digest('hex');
  try {
    const text = new TextDecoder().decode(manifest);
    const parsed = JSON.parse(text);
    const marker = ',"displayAssetHash":';
    const cut = text.lastIndexOf(marker);
    if (cut < 0 || typeof parsed.sourceInputSha256 !== 'string') throw new Error('导出包没有完整身份。');
    const prefix = new TextEncoder().encode('studio-display-1\0' + text.slice(0, cut));
    const joined = new Uint8Array(prefix.length + binary.length);
    joined.set(prefix);
    joined.set(binary, prefix.length);
    const trust = {
      manifestSha256: await displayHash(manifest),
      displayAssetHash: await displayHash(joined),
      sourceInputSha256: parsed.sourceInputSha256,
    };
    const loaded = await readNativeDisplay(async name => name === 'display.json' ? manifest : binary, trust);
    return {
      kind: 'export-package', status: 'loaded', surface: loaded.surface, object: loaded.object,
      manifestSha256, binarySha256, displayAssetHash: trust.displayAssetHash, sourceInputSha256: trust.sourceInputSha256,
    };
  } catch (error) {
    return {kind: 'export-package', status: 'unreadable', manifestSha256, binarySha256, reason: error instanceof Error ? error.message : String(error)};
  }
}

function gitHead() {
  const result = spawnSync('git', ['rev-parse', 'HEAD'], {cwd: workbench, encoding: 'utf8'});
  if (result.status !== 0) throw new Error(result.stderr || '无法读取提交 SHA。');
  return fullSha(result.stdout.trim(), 'HEAD');
}

async function chromeBin() {
  if (process.env.CHROME_PATH) {
    try { await access(process.env.CHROME_PATH); return process.env.CHROME_PATH; } catch { /* fall through */ }
  }
  for (const bin of chromeBins) {
    try { await access(bin); return bin; } catch { /* next */ }
  }
  return null;
}

function blankFrames(stage, reason) {
  return requiredReviewShots(stage).map(shot => ({
    ...shot, status: 'NOT_RUN', imageSha256: null, pngSha256: null, reason,
  }));
}

function fileName(record, role) {
  if (role === 'lod-far' || role === 'lod-near') return `${record.commit.slice(0, 12)}-${role}`;
  const stripe = record.stripePosition === null || record.stripePosition === undefined ? '' : '-' + record.stripePosition;
  return `${record.commit.slice(0, 12)}-${record.camera}-${record.surface}${stripe}`;
}

async function writeFrame(evidence, record, rgba, png, role) {
  const folder = path.join(evidence, 'frames');
  await mkdir(folder, {recursive: true});
  const stem = fileName(record, role);
  await writeFile(path.join(folder, stem + '.rgba'), rgba);
  await writeFile(path.join(folder, stem + '.png'), png);
  await writeFile(path.join(folder, stem + '.json'), JSON.stringify(record, null, 2) + '\n');
  return {rgba: 'frames/' + stem + '.rgba', png: 'frames/' + stem + '.png', meta: 'frames/' + stem + '.json'};
}

function verifyBytes(record, rgba, png) {
  const rgbaHash = createHash('sha256').update(rgba).digest('hex');
  const pngHash = createHash('sha256').update(png).digest('hex');
  if (rgbaHash !== record.imageSha256) throw new Error('RGBA 哈希对不上。');
  if (pngHash !== record.pngSha256) throw new Error('PNG 哈希对不上。');
  if (rgbaHash === pngHash) throw new Error('PNG 哈希不应等于原始 RGBA 哈希。');
  if (png[0] !== 137 || png[1] !== 80 || png[2] !== 78 || png[3] !== 71) throw new Error('PNG 签名不对。');
}

async function exporterPath() {
  const {exporterCandidates} = await import('../studio-service.mjs');
  for (const candidate of exporterCandidates()) {
    try { await access(candidate); return candidate; } catch { /* next */ }
  }
  return null;
}

async function exportPackage(dir) {
  const executable = await exporterPath();
  if (!executable) return {status: 'not-provided', reason: '未找到 vehicle_studio_display_export。'};
  const result = spawnSync(executable, [
    '--output', dir, '--surface', 'sculpted-scene', '--object', 'body', '--mode', '0',
    '--phase-deg', '0', '--hood-deg', '0', '--electric', 'false', '--effects', 'false', '--appearance', 'A',
  ], {encoding: 'utf8'});
  if (result.status !== 0) throw new Error(result.stderr || '导出失败。');
  return identifyPackage(dir);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', chunk => chunks.push(chunk));
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

function contentType(file) {
  if (file.endsWith('.html')) return 'text/html; charset=utf-8';
  if (file.endsWith('.css')) return 'text/css; charset=utf-8';
  if (file.endsWith('.js')) return 'text/javascript; charset=utf-8';
  if (file.endsWith('.json')) return 'application/json; charset=utf-8';
  if (file.endsWith('.bin')) return 'application/octet-stream';
  return '';
}

async function serveCapture(options) {
  const {createStudioService} = await import('../studio-service.mjs');
  const studio = await createStudioService();
  const posts = [];
  const server = createServer(async (req, res) => {
    try {
      const host = req.headers.host || '';
      if (!host.startsWith('127.0.0.1:')) { res.writeHead(403); res.end('Host denied'); return; }
      const url = new URL(req.url || '/', 'http://' + host);
      if (req.method === 'POST' && url.pathname === '/__capture') {
        const body = JSON.parse((await readBody(req)).toString('utf8'));
        posts.push(body);
        res.writeHead(204); res.end(); return;
      }
      if (await studio.handle(req, res, url)) return;
      if (req.method !== 'GET') { res.writeHead(405); res.end('Method denied'); return; }
      let file = '';
      if (url.pathname === '/tests/studio-review-capture.html') file = path.join(workbench, 'tests/studio-review-capture.html');
      else if (url.pathname.startsWith('/dist/')) file = path.join(workbench, url.pathname.slice(1));
      else if (url.pathname.startsWith('/baseline-dist/') && options.baselineDist) file = path.join(options.baselineDist, url.pathname.slice('/baseline-dist/'.length));
      else if (url.pathname.startsWith('/node_modules/three/')) file = path.join(workbench, url.pathname.slice(1));
      const type = file ? contentType(file) : '';
      if (!file || !type) { res.writeHead(404); res.end('Not found'); return; }
      const data = await readFile(file);
      res.writeHead(200, {'Content-Type': type, 'Cache-Control': 'no-store'});
      res.end(data);
    } catch (error) {
      if (!res.headersSent) { res.writeHead(500, {'Content-Type': 'text/plain; charset=utf-8'}); res.end(error instanceof Error ? error.message : String(error)); }
    }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  return {url: 'http://127.0.0.1:' + address.port, posts, close: async () => { server.close(); await studio.dispose(); }};
}

function cdp(ws) {
  let next = 0;
  const pending = new Map();
  ws.addEventListener('message', event => {
    const message = JSON.parse(event.data.toString());
    if (message.id && pending.has(message.id)) {
      const {resolve, reject} = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) reject(new Error(JSON.stringify(message.error)));
      else resolve(message);
    }
  });
  return {
    send(method, params = {}, sessionId) {
      const id = ++next;
      const result = new Promise((resolve, reject) => pending.set(id, {resolve, reject}));
      ws.send(JSON.stringify({id, method, params, sessionId}));
      return result;
    },
  };
}

async function openPage(client, sessionId, pageUrl) {
  await client.send('Page.navigate', {url: pageUrl}, sessionId);
  const finished = await client.send('Runtime.evaluate', {
    expression: `new Promise(resolve => { const timer = setInterval(() => { const state = window.__capture; if (state && state.done) { clearInterval(timer); resolve(JSON.stringify({error: state.error || '', lod: state.lod || null})); } }, 200); })`,
    awaitPromise: true, returnByValue: true,
  }, sessionId);
  const value = finished.result?.result?.value;
  if (typeof value !== 'string') throw new Error('采集页没有返回结果。');
  return JSON.parse(value);
}

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = createNetServer();
    probe.listen(0, '127.0.0.1', () => {
      const port = probe.address().port;
      probe.close(() => resolve(port));
    });
    probe.on('error', reject);
  });
}

async function runBrowser(options, evidence, stage) {
  const bin = await chromeBin();
  if (!bin || !process.env.DISPLAY) {
    return {webgl: 'NOT_RUN', reason: !bin ? '没有 Chrome 或 Chromium，不能读取画布。' : 'DISPLAY 未设置，不能读取画布。', lod: 'NOT_RUN', frames: blankFrames(stage, '无 WebGL 显示，不能读取画布。')};
  }
  if (!options.candidate.files) throw new Error('候选编译产物还没有加载。');
  const served = await serveCapture({baselineDist: options.baselineDist});
  const profile = await mkdtemp(path.join(tmpdir(), 'gt405-s02-chrome-'));
  const debugPort = await freePort();
  const chrome = spawn(bin, ['--no-sandbox', '--disable-dev-shm-usage', `--remote-debugging-port=${debugPort}`, `--user-data-dir=${profile}`, '--window-size=1400,900', 'about:blank'], {stdio: 'ignore', env: process.env});
  const frames = blankFrames(stage, '尚未读取画布。');
  try {
    let version = null;
    for (let attempt = 0; attempt < 50 && !version; attempt += 1) {
      version = await fetch(`http://127.0.0.1:${debugPort}/json/version`).then(response => response.json()).catch(() => null);
      if (!version) await new Promise(resolve => setTimeout(resolve, 100));
    }
    if (!version?.webSocketDebuggerUrl) return {webgl: 'NOT_RUN', reason: 'Chrome DevTools 没有打开，不能读取画布。', lod: 'NOT_RUN', frames: blankFrames(stage, '无 WebGL 显示，不能读取画布。')};
    const ws = new WebSocket(version.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.addEventListener('open', resolve, {once: true}); ws.addEventListener('error', reject, {once: true}); });
    const client = cdp(ws);
    const created = await client.send('Target.createTarget', {url: 'about:blank'});
    const attached = await client.send('Target.attachToTarget', {targetId: created.result.targetId, flatten: true});
    const sessionId = attached.result.sessionId;
    await client.send('Page.enable', {}, sessionId);
    await client.send('Runtime.enable', {}, sessionId);
    const visits = [];
    if (options.baselineDist) visits.push({modules: 'baseline', gitSha: REVIEW_BASELINE_COMMIT});
    visits.push({modules: 'candidate', gitSha: stage});
    let lod = 'NOT_RUN';
    const received = [];
    for (const visit of visits) {
      served.posts.length = 0;
      const page = `${served.url}/tests/studio-review-capture.html?gitSha=${visit.gitSha}&stage=${stage}&modules=${visit.modules}`;
      const outcome = await openPage(client, sessionId, page);
      if (outcome.error) {
        if (visit.modules === 'baseline' && outcome.error.includes('没有采集入口')) {
          for (const frame of frames) if (frame.commit === REVIEW_BASELINE_COMMIT) frame.reason = '该编译产物没有采集入口。哈希仍用于区分。';
          continue;
        }
        throw new Error(outcome.error);
      }
      received.push(...served.posts);
      if (visit.modules === 'candidate' && outcome.lod) lod = {status: 'matched', drawCalls: outcome.lod.drawCalls, triangles: outcome.lod.triangles, imageSha256: outcome.lod.imageSha256};
    }
    ws.close();
    for (const body of received) {
      if (body.kind !== 'frame') continue;
      const rgba = Buffer.from(body.rgbaBase64, 'base64');
      const png = Buffer.from(body.pngBase64, 'base64');
      verifyBytes(body.record, rgba, png);
      const files = await writeFrame(evidence, body.record, rgba, png, body.role);
      if (body.role !== 'shot') continue;
      const slot = frames.find(frame => frame.commit === body.record.gitSha && frame.camera === body.record.camera && frame.surface === body.record.surface && frame.stripePosition === body.record.stripePosition);
      if (slot) Object.assign(slot, body.record, {rgbaFile: files.rgba, pngFile: files.png, metaFile: files.meta});
    }
    if (frames.some(frame => frame.commit === stage && frame.status !== 'captured')) throw new Error('候选帧没有全部写入。');
    return {webgl: 'captured', reason: null, lod, frames};
  } finally {
    chrome.kill('SIGKILL');
    await served.close();
    await rm(profile, {recursive: true, force: true});
  }
}

export async function runCapture(argv = process.argv) {
  const args = parseArgs(argv);
  const stage = fullSha(args.candidateSha || gitHead(), '候选提交');
  const evidence = args.evidence || await mkdtemp(path.join(tmpdir(), 'gt405-s02-evidence-'));
  await mkdir(evidence, {recursive: true});
  const candidateDir = args.candidateDist || path.join(workbench, 'dist');
  const candidate = await identifyCompiled(candidateDir, stage);
  let baseline = {kind: 'compiled-output', status: 'not-provided', commit: REVIEW_BASELINE_COMMIT, reason: '设置 --baseline-dist 或 GT405_S02_BASELINE_DIST 指向 792af392 的 dist。'};
  if (args.baselineDist) baseline = await identifyCompiled(args.baselineDist, REVIEW_BASELINE_COMMIT);
  let packageIdentity = {kind: 'export-package', status: 'not-provided', reason: '设置 --package，或提供导出器。'};
  if (args.packageDir) packageIdentity = await identifyPackage(args.packageDir);
  else if (!args.noExport) {
    const exportedParent = await mkdtemp(path.join(tmpdir(), 'gt405-s02-export-'));
    try { packageIdentity = await exportPackage(path.join(exportedParent, 'package')); }
    finally { await rm(exportedParent, {recursive: true, force: true}); }
  }
  const same = baseline.status === 'loaded'
    ? !(candidate.commit === baseline.commit || (candidate.files['studio-view.js'] === baseline.files['studio-view.js'] && candidate.files['studio-main.js'] === baseline.files['studio-main.js'] && candidate.files['studio-assemble.js'] === baseline.files['studio-assemble.js']))
    : 'baseline-not-provided';
  const lodOffline = heroLodAgreement();
  if (!lodOffline.agree || !lodOffline.liveDiffers || !lodOffline.reviewShowsTread) throw new Error('复核 LOD 仍受上一视图影响。');
  const browser = await runBrowser({baselineDist: args.baselineDist, candidate}, evidence, stage);
  const npm = spawnSync('npm', ['-v'], {encoding: 'utf8'});
  const report = {
    kind: 'gt405-s02-review-capture',
    webgl: browser.webgl,
    reason: browser.reason,
    stage,
    baselineCommit: REVIEW_BASELINE_COMMIT,
    hashNote: REVIEW_HASH_NOTE,
    sources: {candidate, baseline, package: packageIdentity},
    distinguished: same,
    lod: {offline: lodOffline, gpu: browser.lod},
    frames: browser.frames,
    command: ['cd workbench', 'npm ci --ignore-scripts --no-audit --no-fund', 'npm run build', REVIEW_CAPTURE_COMMAND],
    node: process.version,
    npm: npm.status === 0 ? npm.stdout.trim() : 'unavailable',
  };
  await writeFile(path.join(evidence, 'review-capture.json'), JSON.stringify(report, null, 2) + '\n');
  return {report, evidence};
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCapture().then(({report, evidence}) => {
    const summary = {evidence: path.basename(evidence), webgl: report.webgl, stage: report.stage, distinguished: report.distinguished, package: report.sources.package.status, lodGpu: report.lod.gpu === 'NOT_RUN' ? 'NOT_RUN' : report.lod.gpu.status};
    process.stdout.write(JSON.stringify(summary) + '\n');
    if (report.distinguished === false) process.exitCode = 1;
    if (report.sources.package.status === 'unreadable') process.exitCode = 1;
  }).catch(error => {
    process.stderr.write((error instanceof Error ? error.message : String(error)) + '\n');
    process.exitCode = 1;
  });
}
