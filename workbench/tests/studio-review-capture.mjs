/**
 * Local capture entry for GT405-S02.
 *
 * Offline, no canvas:
 *   node tests/studio-review-capture.mjs --evidence <dir> --baseline-dist <792af392 dist> --candidate-dist ./dist
 * Without Chrome or DISPLAY the 15 shots stay NOT_RUN and no image is written.
 *
 * Vessel, no second browser:
 *   node tests/studio-review-capture.mjs --serve --baseline-dist <792af392 dist> --candidate-dist ./dist --evidence <dir>
 * Prints one loopback URL. The page captures itself. Node checks, writes, then exits.
 * This mode does not launch Chrome, open a debug port, or disable the sandbox.
 *
 * Optional: --candidate-sha SHA, --package DIR, --no-export
 */
import {spawn, spawnSync} from 'node:child_process';
import {createHash, randomBytes, timingSafeEqual} from 'node:crypto';
import {access, mkdir, mkdtemp, readFile, rm, writeFile} from 'node:fs/promises';
import {createServer} from 'node:http';
import {createServer as createNetServer} from 'node:net';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {displayHash, readNativeDisplay} from '../src/display-loader.ts';
import {REVIEW_BASELINE_COMMIT, REVIEW_CANVAS, REVIEW_CAPTURE_COMMAND, REVIEW_CAPTURE_ROLES, REVIEW_HASH_NOTE, captureDetailNear, detailPartVisible, liveDetailNear, requiredReviewShots, reviewCameraById} from '../src/studio-view.ts';

const workbench = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const compiledNames = ['studio-view.js', 'studio-main.js', 'studio-assemble.js'];
const chromeBins = ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
const roles = new Set(REVIEW_CAPTURE_ROLES);

export const MAX_CAPTURE_POST_BYTES = 16 * 1024 * 1024;
export const MAX_CAPTURE_FRAMES = 17;

function parseArgs(argv) {
  const out = {
    evidence: process.env.GT405_S02_EVIDENCE || '',
    baselineDist: process.env.GT405_S02_BASELINE_DIST || '',
    candidateDist: '',
    candidateSha: '',
    packageDir: process.env.GT405_S02_PACKAGE || '',
    noExport: false,
    serve: false,
  };
  for (let index = 2; index < argv.length; index += 1) {
    const key = argv[index];
    if (key === '--serve') { out.serve = true; continue; }
    if (key === '--no-export') { out.noExport = true; continue; }
    const value = argv[index + 1];
    if (key === '--evidence' || key === '--baseline-dist' || key === '--candidate-dist' || key === '--candidate-sha' || key === '--package') {
      if (!value || value.startsWith('--')) throw new Error(`参数 ${key} 缺少值。`);
      if (key === '--evidence') out.evidence = value;
      if (key === '--baseline-dist') out.baselineDist = value;
      if (key === '--candidate-dist') out.candidateDist = value;
      if (key === '--candidate-sha') out.candidateSha = value;
      if (key === '--package') out.packageDir = value;
      index += 1;
    } else throw new Error('未知参数 ' + key);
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

function blankFrames(stage, reason, baselineReason = reason) {
  return requiredReviewShots(stage).map(shot => ({
    ...shot,
    status: 'NOT_RUN',
    imageSha256: null,
    pngSha256: null,
    reason: shot.commit === REVIEW_BASELINE_COMMIT ? baselineReason : reason,
  }));
}

function emptyRoles() {
  return {baseline: null, candidate: null};
}

function notRendered() {
  return {
    kind: 'rendered-package', status: 'not-rendered', surface: null, object: null,
    displayAssetHash: null, sourceInputSha256: null, requestId: null,
    imageSource: false, realCapture: false,
    note: '页面尚未渲染。单独识别的导出包不是画面来源。',
    roles: emptyRoles(),
  };
}

function pageRole(gitSha) {
  return gitSha === REVIEW_BASELINE_COMMIT ? 'baseline' : 'candidate';
}

export function captureSession(stage, reason = '尚未读取画布。', baselineReason = reason) {
  return {
    stage,
    frames: blankFrames(stage, reason, baselineReason),
    lodFrames: {far: null, near: null},
    seen: new Set(),
    rendered: notRendered(),
    error: '',
    notes: [],
  };
}

/** Name a frame from the shot the server already matched. The browser does not choose the file name. */
export function verifiedFrameName(verified) {
  if (!roles.has(verified.role)) throw new Error('意外的采集角色。');
  if (typeof verified.version !== 'string' || !/^[0-9a-f]{40}$/.test(verified.version)) throw new Error('没有完整提交标识。');
  if (verified.role === 'lod-far' || verified.role === 'lod-near') {
    if (verified.camera !== 'hero' || verified.surface !== 'product-paint' || verified.stripePosition !== null) throw new Error('意外帧。');
    return `${verified.version.slice(0, 12)}-${verified.role}`;
  }
  if (!verified.camera || !verified.surface) throw new Error('意外帧。');
  const stripe = verified.stripePosition === null || verified.stripePosition === undefined ? '' : '-' + verified.stripePosition;
  return `${verified.version.slice(0, 12)}-${verified.camera}-${verified.surface}${stripe}`;
}

export function matchExpectedFrame(stage, role, record) {
  if (!record || typeof record !== 'object' || Array.isArray(record)) throw new Error('意外帧。');
  if (record.kind !== 'frame' || record.status !== 'captured') throw new Error('意外帧。');
  if (!roles.has(role)) throw new Error('意外的采集角色。');
  if (typeof record.gitSha !== 'string' || !/^[0-9a-f]{40}$/.test(record.gitSha)) throw new Error('没有完整提交标识。');
  if ('commit' in record && record.commit !== record.gitSha) throw new Error('提交字段不一致。');
  if (record.lightMode !== 'studio-default' || record.imageEncoding !== 'rgba8') throw new Error('意外帧。');
  const canvas = record.canvas;
  if (!canvas || canvas.width !== REVIEW_CANVAS.width || canvas.height !== REVIEW_CANVAS.height || canvas.devicePixelRatio !== REVIEW_CANVAS.devicePixelRatio) {
    throw new Error('画布尺寸不是 1280×720。');
  }
  if (role === 'lod-far' || role === 'lod-near') {
    if (record.gitSha !== stage || record.camera !== 'hero' || record.surface !== 'product-paint' || record.stripePosition !== null) throw new Error('意外帧。');
    return {version: stage, role, camera: 'hero', surface: 'product-paint', stripePosition: null};
  }
  const stripePosition = record.stripePosition ?? null;
  const found = requiredReviewShots(stage).find(shot => shot.commit === record.gitSha && shot.camera === record.camera && shot.surface === record.surface && shot.stripePosition === stripePosition);
  if (!found) throw new Error('意外帧。');
  return {version: found.commit, role: 'shot', camera: found.camera, surface: found.surface, stripePosition: found.stripePosition};
}

function frameKey(verified) {
  return [verified.role, verified.version, verified.camera, verified.surface, String(verified.stripePosition)].join('|');
}

function verifyBytes(record, rgba, png) {
  if (!(rgba instanceof Uint8Array) || rgba.length !== REVIEW_CANVAS.width * REVIEW_CANVAS.height * 4) throw new Error('RGBA 长度与画布不一致。');
  if (!(png instanceof Uint8Array) || png.length < 8) throw new Error('PNG 签名不对。');
  const rgbaHash = createHash('sha256').update(rgba).digest('hex');
  const pngHash = createHash('sha256').update(png).digest('hex');
  if (rgbaHash !== record.imageSha256) throw new Error('RGBA 哈希对不上。');
  if (pngHash !== record.pngSha256) throw new Error('PNG 哈希对不上。');
  if (rgbaHash === pngHash) throw new Error('PNG 哈希不应等于原始 RGBA 哈希。');
  if (png[0] !== 137 || png[1] !== 80 || png[2] !== 78 || png[3] !== 71) throw new Error('PNG 签名不对。');
}

function readRendered(body, record) {
  const rendered = body.rendered;
  if (!rendered || typeof rendered !== 'object') throw new Error('画面来源缺失。');
  if (typeof rendered.surface !== 'string' || !rendered.surface.trim()) throw new Error('画面来源缺失。');
  if (typeof rendered.displayAssetHash !== 'string' || !/^[0-9a-f]{64}$/.test(rendered.displayAssetHash)) throw new Error('画面来源缺失。');
  if (rendered.displayAssetHash !== record.assetHash) throw new Error('画面来源与帧哈希不一致。');
  const requestId = typeof rendered.requestId === 'string' ? rendered.requestId : '';
  const frameRequestId = typeof record.requestId === 'string' ? record.requestId : '';
  if (!requestId || !frameRequestId || requestId !== frameRequestId) throw new Error('画面请求与帧不一致。');
  return {
    surface: rendered.surface,
    object: typeof rendered.object === 'string' ? rendered.object : null,
    displayAssetHash: rendered.displayAssetHash,
    sourceInputSha256: typeof rendered.sourceInputSha256 === 'string' ? rendered.sourceInputSha256 : null,
    requestId,
  };
}

async function writeFrame(evidence, record, rgba, png, verified) {
  const folder = path.join(evidence, 'frames');
  await mkdir(folder, {recursive: true});
  const stem = verifiedFrameName(verified);
  const stored = {
    status: 'captured', kind: 'frame', gitSha: verified.version, assetHash: record.assetHash,
    requestId: record.requestId, camera: verified.camera, lightMode: 'studio-default', surface: verified.surface,
    stripePosition: verified.stripePosition, gpu: record.gpu,
    canvas: {width: REVIEW_CANVAS.width, height: REVIEW_CANVAS.height, devicePixelRatio: REVIEW_CANVAS.devicePixelRatio},
    drawCalls: record.drawCalls, triangles: record.triangles, imageSha256: record.imageSha256, pngSha256: record.pngSha256,
    imageEncoding: 'rgba8', hashNote: REVIEW_HASH_NOTE,
  };
  await writeFile(path.join(folder, stem + '.rgba'), rgba);
  await writeFile(path.join(folder, stem + '.png'), png);
  await writeFile(path.join(folder, stem + '.json'), JSON.stringify(stored, null, 2) + '\n');
  return {stem, rgba: 'frames/' + stem + '.rgba', png: 'frames/' + stem + '.png', meta: 'frames/' + stem + '.json', stored};
}

export async function readBackFrame(evidence, relative) {
  const rgba = await readFile(path.join(evidence, relative.rgba));
  const png = await readFile(path.join(evidence, relative.png));
  const meta = JSON.parse(await readFile(path.join(evidence, relative.meta), 'utf8'));
  const imageSha256 = createHash('sha256').update(rgba).digest('hex');
  const pngSha256 = createHash('sha256').update(png).digest('hex');
  if (imageSha256 !== meta.imageSha256) throw new Error('读回 RGBA 哈希对不上。');
  if (pngSha256 !== meta.pngSha256) throw new Error('读回 PNG 哈希对不上。');
  if (meta.gitSha !== relative.gitSha) throw new Error('读回提交标识对不上。');
  if ('commit' in meta) throw new Error('落盘记录仍使用 commit。');
  return {rgba: relative.rgba, png: relative.png, meta, imageSha256, pngSha256};
}

/**
 * Receive one posted frame using the real record shape (gitSha, not commit).
 * A unit fixture writes the three files but must be summarized with realCapture false.
 */
export async function acceptPostedFrame(state, body, evidence, options = {}) {
  if (!body || typeof body !== 'object') throw new Error('意外帧。');
  if (body.kind === 'diagnostic') {
    const gitSha = body.gitSha;
    const stripePosition = body.stripePosition ?? null;
    const slot = state.frames.find(frame => frame.commit === gitSha && frame.camera === body.camera && frame.surface === body.surface && frame.stripePosition === stripePosition);
    if (!slot) throw new Error('意外帧。');
    if (slot.status === 'captured') throw new Error('重复帧。');
    slot.status = 'missing';
    slot.reason = typeof body.reason === 'string' && body.reason.trim() ? body.reason : '未完成。';
    slot.imageSha256 = null;
    slot.pngSha256 = null;
    return {stored: false};
  }
  if (body.kind !== 'frame') throw new Error('意外帧。');
  const verified = matchExpectedFrame(state.stage, body.role, body.record);
  const key = frameKey(verified);
  if (state.seen.has(key)) throw new Error('重复帧。');
  if (state.seen.size >= MAX_CAPTURE_FRAMES) throw new Error('帧数超过本次会话上限。');
  if (typeof body.rgbaBase64 !== 'string' || typeof body.pngBase64 !== 'string') throw new Error('帧字节缺失。');
  const rgba = Buffer.from(body.rgbaBase64, 'base64');
  const png = Buffer.from(body.pngBase64, 'base64');
  verifyBytes(body.record, rgba, png);
  const rendered = readRendered(body, body.record);
  const role = pageRole(body.record.gitSha);
  const roles = state.rendered.roles ?? emptyRoles();
  const known = roles[role];
  if (known && known.displayAssetHash !== rendered.displayAssetHash) throw new Error('画面来源与已接收的包不一致。');
  if (known && known.requestId !== rendered.requestId) throw new Error('画面请求与已接收的包不一致。');
  const files = await writeFrame(evidence, body.record, rgba, png, verified);
  state.seen.add(key);
  const saved = {...files.stored, rgbaFile: files.rgba, pngFile: files.png, metaFile: files.meta};
  if (verified.role === 'shot') {
    const slot = state.frames.find(frame => frame.commit === verified.version && frame.camera === verified.camera && frame.surface === verified.surface && frame.stripePosition === verified.stripePosition);
    if (!slot) throw new Error('意外帧。');
    Object.assign(slot, saved, {status: 'captured', reason: ''});
  } else if (verified.role === 'lod-far') state.lodFrames.far = saved;
  else state.lodFrames.near = saved;
  const fixture = options.fixture === true;
  if (!known) {
    roles[role] = {
      gitSha: body.record.gitSha,
      page: role === 'baseline' ? 'baseline-page' : 'candidate-page',
      surface: rendered.surface,
      object: rendered.object,
      displayAssetHash: rendered.displayAssetHash,
      sourceInputSha256: rendered.sourceInputSha256,
      requestId: rendered.requestId,
      imageSource: fixture ? false : true,
      realCapture: fixture ? false : true,
    };
  }
  const primary = roles.candidate ?? roles.baseline;
  state.rendered = {
    kind: 'rendered-package', status: 'rendered',
    surface: primary.surface, object: primary.object,
    displayAssetHash: primary.displayAssetHash, sourceInputSha256: primary.sourceInputSha256, requestId: primary.requestId,
    imageSource: fixture ? false : primary.imageSource,
    realCapture: fixture ? false : primary.realCapture,
    note: fixture ? '单元夹具，不是画布实拍。' : '页面实际渲染并读像素的包。单独识别的导出包不是画面来源。',
    roles,
  };
  return {stored: true, files};
}

export async function summarizeCaptureHandoff(state, evidence, {fixture}) {
  const relatives = [];
  const remember = (item) => {
    if (item?.rgbaFile && item.gitSha) relatives.push({rgba: item.rgbaFile, png: item.pngFile, meta: item.metaFile, gitSha: item.gitSha});
  };
  for (const frame of state.frames) if (frame.status === 'captured') remember(frame);
  remember(state.lodFrames.far);
  remember(state.lodFrames.near);
  const readBack = [];
  for (const item of relatives) readBack.push(await readBackFrame(evidence, item));
  const summary = {
    kind: fixture ? 'gt405-s02-capture-handoff-fixture' : 'gt405-s02-review-capture',
    realCapture: fixture ? false : state.rendered.realCapture === true,
    webgl: fixture ? 'NOT_RUN' : (readBack.length ? 'captured' : 'NOT_RUN'),
    fixture: fixture ? 'unit-fixture' : null,
    note: fixture ? '单元夹具，不是画布实拍。' : null,
    stage: state.stage,
    readBack: readBack.length,
    rendered: fixture ? {...state.rendered, imageSource: false, realCapture: false, note: '夹具里的 assetHash 不是实拍画面来源。'} : state.rendered,
    files: readBack.map(item => ({
      rgba: item.rgba, png: item.png, metaGitSha: item.meta.gitSha, camera: item.meta.camera,
      surface: item.meta.surface, imageSha256: item.imageSha256, pngSha256: item.pngSha256, realCapture: false,
    })),
  };
  if (!fixture) {
    for (const file of summary.files) file.realCapture = true;
  }
  await writeFile(path.join(evidence, fixture ? 'handoff-summary.json' : 'review-capture.json'), JSON.stringify(summary, null, 2) + '\n');
  return summary;
}

function gitHeadSync() {
  return gitHead();
}

function exportIdentity(identity) {
  return {
    ...identity,
    imageSource: false,
    loadedByPage: false,
    role: 'identified-export',
    note: '单独识别的导出包。页面没有加载它，它不是画面来源。',
  };
}

function compiledIdentity(identity, route, label) {
  return {...identity, httpRoute: route, servedDirectory: label, imageSource: false};
}

function lodReport(state) {
  const far = state.lodFrames.far;
  const near = state.lodFrames.near;
  if (!far || !near) return 'NOT_RUN';
  const matched = far.drawCalls === near.drawCalls && far.triangles === near.triangles;
  return {
    status: matched ? 'matched' : 'diverged',
    drawCalls: far.drawCalls,
    triangles: far.triangles,
    imageSha256: [far.imageSha256, near.imageSha256],
    files: {far: far.rgbaFile, near: near.rgbaFile},
  };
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

function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', chunk => {
      size += chunk.length;
      if (size > limit) {
        reject(Object.assign(new Error('POST 超过大小限制。'), {statusCode: 413}));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

function contentType(file) {
  if (file.endsWith('.html')) return 'text/html; charset=utf-8';
  if (file.endsWith('.css')) return 'text/css; charset=utf-8';
  if (file.endsWith('.js') || file.endsWith('.mjs')) return 'text/javascript; charset=utf-8';
  if (file.endsWith('.json')) return 'application/json; charset=utf-8';
  if (file.endsWith('.bin')) return 'application/octet-stream';
  return '';
}

function fileInside(root, relative) {
  if (!root || typeof relative !== 'string' || relative.includes('\0')) return '';
  const base = path.resolve(root);
  const file = path.resolve(base, relative);
  if (file !== base && !file.startsWith(base + path.sep)) return '';
  return file;
}

function sameToken(left, right) {
  if (typeof left !== 'string' || typeof right !== 'string' || left.length === 0 || left.length !== right.length) return false;
  return timingSafeEqual(Buffer.from(left), Buffer.from(right));
}

function capturePageUrl(origin, session, stage, baselineDist) {
  const query = new URLSearchParams({
    session, stage, baseline: baselineDist ? '1' : '0', baselineSha: REVIEW_BASELINE_COMMIT,
  });
  return origin + '/tests/studio-review-capture.html?' + query.toString();
}

async function serveCapture(options) {
  const {createStudioService} = await import('../studio-service.mjs');
  const studio = await createStudioService();
  const sessionToken = randomBytes(16).toString('hex');
  let settle = () => {};
  const done = new Promise(resolve => { settle = resolve; });
  const server = createServer(async (req, res) => {
    try {
      const address = server.address();
      const port = address && typeof address === 'object' ? address.port : 0;
      const origin = 'http://127.0.0.1:' + port;
      const host = req.headers.host || '';
      if (host !== '127.0.0.1:' + port) { res.writeHead(403); res.end('Host denied'); return; }
      const url = new URL(req.url || '/', origin);
      if (req.method === 'POST' && url.pathname === '/__capture') {
        const postedOrigin = req.headers.origin || '';
        if (postedOrigin !== origin) { res.writeHead(403); res.end('Origin denied'); return; }
        const site = req.headers['sec-fetch-site'];
        if (site && site !== 'same-origin') { res.writeHead(403); res.end('Origin denied'); return; }
        const headerToken = req.headers['x-capture-session'];
        if (!sameToken(typeof headerToken === 'string' ? headerToken : '', sessionToken)) { res.writeHead(403); res.end('Session denied'); return; }
        const raw = await readBody(req, MAX_CAPTURE_POST_BYTES);
        const body = JSON.parse(raw.toString('utf8'));
        if (body.session !== undefined && !sameToken(String(body.session), sessionToken)) { res.writeHead(403); res.end('Session denied'); return; }
        if (body.kind === 'complete') {
          options.state.error = typeof body.error === 'string' ? body.error : '';
          if (Array.isArray(body.notes)) options.state.notes.push(...body.notes.filter(note => typeof note === 'string'));
          res.writeHead(204); res.end();
          setImmediate(settle);
          return;
        }
        await acceptPostedFrame(options.state, body, options.evidence);
        res.writeHead(204); res.end();
        return;
      }
      if (await studio.handle(req, res, url)) return;
      if (req.method !== 'GET') { res.writeHead(405); res.end('Method denied'); return; }
      let file = '';
      if (url.pathname === '/tests/studio-review-capture.html') file = path.join(workbench, 'tests/studio-review-capture.html');
      else if (url.pathname === '/tests/studio-review-baseline-adapter.mjs') file = path.join(workbench, 'tests/studio-review-baseline-adapter.mjs');
      else if (url.pathname.startsWith('/dist/')) file = fileInside(options.candidateDist, decodeURIComponent(url.pathname.slice('/dist/'.length)));
      else if (url.pathname.startsWith('/baseline-dist/') && options.baselineDist) file = fileInside(options.baselineDist, decodeURIComponent(url.pathname.slice('/baseline-dist/'.length)));
      else if (url.pathname.startsWith('/node_modules/three/')) file = fileInside(path.join(workbench, 'node_modules/three'), decodeURIComponent(url.pathname.slice('/node_modules/three/'.length)));
      const type = file ? contentType(file) : '';
      if (!file || !type) { res.writeHead(404); res.end('Not found'); return; }
      const data = await readFile(file);
      res.writeHead(200, {'Content-Type': type, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'});
      res.end(data);
    } catch (error) {
      const statusCode = error && typeof error === 'object' && 'statusCode' in error ? Number(error.statusCode) : 400;
      if (!res.headersSent) { res.writeHead(statusCode, {'Content-Type': 'text/plain; charset=utf-8'}); res.end(error instanceof Error ? error.message : String(error)); }
    }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  const origin = 'http://127.0.0.1:' + address.port;
  const pageUrl = capturePageUrl(origin, sessionToken, options.stage, options.baselineDist);
  return {
    origin, pageUrl, sessionToken, done,
    close: async () => { server.close(); await studio.dispose(); },
  };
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

function browserResult(state, webgl, reason) {
  return {webgl, reason, lod: webgl === 'captured' ? lodReport(state) : 'NOT_RUN', frames: state.frames, rendered: state.rendered, notes: state.notes, error: state.error};
}

async function runBrowser(options, evidence, stage) {
  const state = options.state;
  const bin = await chromeBin();
  if (!bin || !process.env.DISPLAY) {
    return browserResult(state, 'NOT_RUN', !bin ? '没有 Chrome 或 Chromium，不能读取画布。' : 'DISPLAY 未设置，不能读取画布。');
  }
  if (!options.candidate.files) throw new Error('候选编译产物还没有加载。');
  const served = await serveCapture({...options, evidence, stage});
  const profile = await mkdtemp(path.join(tmpdir(), 'gt405-s02-chrome-'));
  const debugPort = await freePort();
  const chrome = spawn(bin, ['--no-sandbox', '--disable-dev-shm-usage', `--remote-debugging-port=${debugPort}`, `--user-data-dir=${profile}`, '--window-size=1400,900', 'about:blank'], {stdio: 'ignore', env: process.env});
  try {
    let version = null;
    for (let attempt = 0; attempt < 50 && !version; attempt += 1) {
      version = await fetch(`http://127.0.0.1:${debugPort}/json/version`).then(response => response.json()).catch(() => null);
      if (!version) await new Promise(resolve => setTimeout(resolve, 100));
    }
    if (!version?.webSocketDebuggerUrl) return browserResult(state, 'NOT_RUN', 'Chrome DevTools 没有打开，不能读取画布。');
    const ws = new WebSocket(version.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.addEventListener('open', resolve, {once: true}); ws.addEventListener('error', reject, {once: true}); });
    const client = cdp(ws);
    const created = await client.send('Target.createTarget', {url: 'about:blank'});
    const attached = await client.send('Target.attachToTarget', {targetId: created.result.targetId, flatten: true});
    const sessionId = attached.result.sessionId;
    await client.send('Page.enable', {}, sessionId);
    await client.send('Runtime.enable', {}, sessionId);
    const outcome = await openPage(client, sessionId, served.pageUrl);
    ws.close();
    if (outcome.error && state.frames.some(frame => frame.commit === stage && frame.status !== 'captured')) throw new Error(outcome.error);
    if (options.baselineDist && state.frames.some(frame => frame.commit === REVIEW_BASELINE_COMMIT && frame.status !== 'captured')) {
      const missing = state.frames.find(frame => frame.commit === REVIEW_BASELINE_COMMIT && frame.status !== 'captured');
      throw new Error(missing?.reason || '原始 4 帧未完成。');
    }
    if (state.frames.some(frame => frame.commit === stage && frame.status !== 'captured')) throw new Error(state.error || '候选帧没有全部写入。');
    const lod = lodReport(state);
    if (lod === 'NOT_RUN' || lod.status !== 'matched') throw new Error(state.error || 'hero 远近帧没有写齐。');
    return {webgl: 'captured', reason: null, lod, frames: state.frames, rendered: state.rendered, notes: state.notes, error: ''};
  } finally {
    chrome.kill('SIGKILL');
    await served.close();
    await rm(profile, {recursive: true, force: true});
  }
}

async function runServe(options, evidence, stage) {
  const served = await serveCapture({...options, evidence, stage});
  process.stderr.write('用 Vessel 打开下面的环回地址。页面采集完成后本进程退出。\n');
  process.stdout.write(served.pageUrl + '\n');
  await served.done;
  await served.close();
  const lod = lodReport(options.state);
  const captured = options.state.frames.some(frame => frame.status === 'captured') || lod !== 'NOT_RUN';
  return {
    webgl: captured ? 'captured' : 'NOT_RUN',
    reason: options.state.error || (captured ? null : '页面没有写入画布。'),
    lod, frames: options.state.frames, rendered: options.state.rendered, notes: options.state.notes, error: options.state.error,
  };
}

function captureGaps(browser, baselineDist) {
  const shots = browser.frames.filter(frame => {
    if (frame.commit === REVIEW_BASELINE_COMMIT && !baselineDist) return false;
    return frame.status !== 'captured';
  });
  const lodMissing = browser.lod === 'NOT_RUN' || browser.lod.status !== 'matched';
  return {shots, lodMissing};
}

export async function runCapture(argv = process.argv) {
  const args = parseArgs(argv);
  const stage = fullSha(args.candidateSha || gitHeadSync(), '候选提交');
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
  const baselineReason = args.baselineDist ? '等待页面读取原始四帧。' : '未提供 792af392 的 dist。';
  const state = captureSession(stage, args.serve ? '等待页面读取画布。' : '无 WebGL 显示，不能读取画布。', args.serve ? baselineReason : (args.baselineDist ? '无 WebGL 显示，不能读取画布。' : '未提供 792af392 的 dist。'));
  const shared = {baselineDist: args.baselineDist, candidateDist: candidateDir, candidate, state, stage};
  const browser = args.serve ? await runServe(shared, evidence, stage) : await runBrowser(shared, evidence, stage);
  const npm = spawnSync('npm', ['-v'], {encoding: 'utf8'});
  const report = {
    kind: 'gt405-s02-review-capture',
    webgl: browser.webgl,
    reason: browser.reason,
    realCapture: browser.webgl === 'captured',
    stage,
    baselineCommit: REVIEW_BASELINE_COMMIT,
    hashNote: REVIEW_HASH_NOTE,
    sources: {
      candidate: compiledIdentity(candidate, '/dist/', 'candidate-dist'),
      baseline: compiledIdentity(baseline, '/baseline-dist/', args.baselineDist ? 'baseline-dist' : null),
      package: exportIdentity(packageIdentity),
      rendered: browser.rendered,
    },
    distinguished: same,
    lod: {offline: lodOffline, gpu: browser.lod},
    frames: browser.frames,
    notes: browser.notes,
    serve: args.serve ? 'loopback' : 'offline',
    command: [
      'cd workbench',
      'npm ci --ignore-scripts --no-audit --no-fund',
      'npm run build',
      REVIEW_CAPTURE_COMMAND + ' --serve --baseline-dist <792af392-worktree>/workbench/dist --candidate-dist ./dist --evidence <evidence-dir>',
    ],
    node: process.version,
    npm: npm.status === 0 ? npm.stdout.trim() : 'unavailable',
  };
  await writeFile(path.join(evidence, 'review-capture.json'), JSON.stringify(report, null, 2) + '\n');
  if (args.serve || browser.webgl === 'captured') {
    const gap = captureGaps(browser, args.baselineDist);
    report.complete = gap.shots.length === 0 && !gap.lodMissing;
    await writeFile(path.join(evidence, 'review-capture.json'), JSON.stringify(report, null, 2) + '\n');
  }
  return {report, evidence, serve: args.serve};
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCapture().then(({report, evidence}) => {
    const captured = report.frames.filter(frame => frame.status === 'captured').length;
    const summary = {
      evidence: path.basename(evidence), webgl: report.webgl, realCapture: report.realCapture,
      stage: report.stage, distinguished: report.distinguished, package: report.sources.package.status,
      rendered: report.sources.rendered.status, renderedSurface: report.sources.rendered.surface,
      imageSource: report.sources.rendered.imageSource === true ? report.sources.rendered.surface : null,
      identifiedExport: report.sources.package.surface ?? null,
      lodGpu: report.lod.gpu === 'NOT_RUN' ? 'NOT_RUN' : report.lod.gpu.status,
      captured, serve: report.serve,
    };
    process.stdout.write(JSON.stringify(summary) + '\n');
    if (report.distinguished === false) process.exitCode = 1;
    if (report.sources.package.status === 'unreadable') process.exitCode = 1;
    if ((report.serve === 'loopback' || report.realCapture === true) && report.complete === false) process.exitCode = 1;
  }).catch(error => {
    process.stderr.write((error instanceof Error ? error.message : String(error)) + '\n');
    process.exitCode = 1;
  });
}
