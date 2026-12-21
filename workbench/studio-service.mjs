import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdtemp, mkdir, open, readdir, rm, stat, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const repo = path.resolve(fileURLToPath(new URL('.', import.meta.url)), '..');
const encoder = new TextEncoder();

export function exporterCandidates() {
  const named = process.env.WORKBENCH_STUDIO_EXPORT;
  return [named, path.join(repo, 'build-linux', 'vehicle_studio_display_export'), path.join(repo, 'build', 'vehicle_studio_display_export.exe'), path.join(repo, 'build', 'vehicle_studio_display_export')].filter(value => typeof value === 'string' && value.length > 0);
}

async function firstExecutable() {
  for (const candidate of exporterCandidates()) {
    const info = await stat(candidate).catch(() => null);
    if (info?.isFile()) return candidate;
  }
  return null;
}

function fail(code, message) {
  const error = new Error(message);
  error.code = code;
  return error;
}

function finiteNumber(value, code, message) {
  if (typeof value !== 'number' || !Number.isFinite(value)) throw fail(code, message);
  return value;
}

function argNumber(value) {
  const text = JSON.stringify(value);
  if (!/^-?(?:\d+(?:\.\d+)?|\.\d+)$/.test(text)) throw fail('number-format', '姿态数字不能用科学计数法提交给导出器。');
  return text;
}

/** Server-side gate. Matches the model-studio producer: hood belongs to the body, the four modes belong to the standalone I4. */
export function validateStudioPose(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) throw fail('format', '姿态必须是对象。');
  const allowed = ['object', 'mode', 'phaseDeg', 'hoodDeg', 'electric', 'effects', 'presentation'];
  for (const key of Object.keys(input)) if (!allowed.includes(key)) throw fail('format', '不接受的姿态字段：' + key);
  if (input.object !== 'body' && input.object !== 'engine') throw fail('object', '视图只接受整车 body 或独立 I4 engine。');
  if (input.mode !== 0 && input.mode !== 1 && input.mode !== 2 && input.mode !== 3) throw fail('mode', '显示模式只接受 0、1、2、3。');
  const phaseDeg = finiteNumber(input.phaseDeg, 'phase', '曲轴相位必须是有限角度。');
  const hoodDeg = finiteNumber(input.hoodDeg, 'hood-domain', '机盖角度必须是有限值。');
  if (hoodDeg < 0 || hoodDeg > 65) throw fail('hood-domain', '机盖角度必须在 0–65°。');
  if (typeof input.electric !== 'boolean' || typeof input.effects !== 'boolean') throw fail('format', 'electric 和 effects 必须是布尔值。');
  if (input.object === 'body' && input.mode !== 0) throw fail('mode-on-body', '检视、剖切和爆炸只属于独立 I4，整车视图保持装配。');
  if (input.object === 'engine' && hoodDeg !== 0) throw fail('hood-on-engine', '机盖角度只属于整车视图；独立 I4 的机盖必须为 0。');
  if (input.object === 'body' && input.effects) throw fail('effects-on-body', '整车机舱运动件由生产者以 effects=false 绘制；教学流程提示请使用独立 I4。');
  if (input.object === 'engine' && input.electric) throw fail('electric-on-engine', '电机舱示意只属于整车视图，不改变独立 I4。');
  const pose = {object: input.object, mode: input.mode, phaseDeg, hoodDeg, electric: input.electric, effects: input.effects};
  if (Object.prototype.hasOwnProperty.call(input, 'presentation')) {
    if (input.presentation !== 'native' && input.presentation !== 'design') throw fail('presentation', '展示只接受 native 或 design。');
    pose.presentation = input.presentation;
  }
  return pose;
}

/** Explicit design stays curve A. An omitted presentation is the historical engineering packet. */
export function resolvedPresentation(pose) {
  return pose.presentation === 'design' ? 'design' : 'native';
}

export function poseId(pose, component = '') {
  const presentation = resolvedPresentation(pose);
  const canonical = JSON.stringify({component, presentation, effects: pose.effects, electric: pose.electric, hoodDeg: pose.hoodDeg, mode: pose.mode, object: pose.object, phaseDeg: pose.phaseDeg});
  return createHash('sha256').update(canonical).digest('hex');
}

const partNames = new Set(['hood-supports', 'engine-moving']);
export function validateStudioPart(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) throw fail('format', '零件请求必须是对象。');
  const pose = validateStudioPose(input.pose);
  if (!partNames.has(input.component)) throw fail('component', '只接受已有的 hood-supports 或 engine-moving，不新造零件。');
  if (input.component === 'hood-supports' && pose.object !== 'body') throw fail('component', '机盖撑杆只属于整车视图。');
  if (input.component === 'engine-moving' && pose.object === 'engine' && pose.hoodDeg !== 0) throw fail('hood-on-engine', '独立 I4 的机盖必须为 0。');
  return {pose, component: input.component};
}

function sha256(bytes) {
  return createHash('sha256').update(bytes).digest('hex');
}

function displayAssetHash(manifest, binary) {
  const text = manifest.toString('utf8');
  const marker = ',"displayAssetHash":';
  const cut = text.lastIndexOf(marker);
  if (cut < 0) throw fail('format', '导出清单缺少 displayAssetHash。');
  const prefix = Buffer.from(encoder.encode('studio-display-1\0' + text.slice(0, cut)));
  return sha256(Buffer.concat([prefix, binary]));
}

async function readExact(file) {
  const handle = await open(file, 'r');
  try {
    const info = await handle.stat();
    if (!info.isFile() || info.size <= 0 || info.size > 32 * 1024 * 1024) throw fail('export', '导出文件缺失或超过 32MB。');
    const raw = Buffer.alloc(info.size);
    let offset = 0;
    while (offset < raw.length) {
      const result = await handle.read(raw, offset, raw.length - offset, offset);
      if (!result.bytesRead) break;
      offset += result.bytesRead;
    }
    if (offset !== raw.length) throw fail('export', '导出文件读取不完整。');
    return raw;
  } finally { await handle.close(); }
}

export async function createStudioService(options = {}) {
  const executable = options.executable === undefined ? await firstExecutable() : options.executable;
  const cacheDir = options.cacheDir ?? path.join(tmpdir(), 'indigit-studio-cache');
  const maxEntries = options.maxEntries ?? 16;
  const maxBytes = options.maxBytes ?? 400 * 1024 * 1024;
  await mkdir(cacheDir, {recursive: true});
  const memory = new Map();
  const inflight = new Map();
  let chain = Promise.resolve();
  let disposed = false;

  function remember(id, entry) {
    if (memory.has(id)) memory.delete(id);
    memory.set(id, entry);
    while (memory.size > maxEntries) {
      const oldest = memory.keys().next().value;
      if (oldest === undefined || oldest === id) break;
      const dropped = memory.get(oldest);
      memory.delete(oldest);
      if (dropped) void rm(dropped.directory, {recursive: true, force: true});
    }
  }

  async function cacheBytes() {
    let total = 0;
    for (const entry of memory.values()) total += entry.manifest.length + entry.binary.length;
    return total;
  }

  async function evictBytes() {
    while (await cacheBytes() > maxBytes && memory.size > 1) {
      const oldest = memory.keys().next().value;
      if (oldest === undefined) break;
      const dropped = memory.get(oldest);
      memory.delete(oldest);
      if (dropped) await rm(dropped.directory, {recursive: true, force: true});
    }
  }

  function schedule(task) {
    const run = chain.then(task, task);
    chain = run.then(() => undefined, () => undefined);
    return run;
  }

  async function runExport(pose, signal, component = '') {
    if (disposed) throw fail('disposed', '造型服务已关闭。');
    if (!executable || !(await stat(executable).catch(() => null))?.isFile()) throw fail('unavailable', '未找到 vehicle_studio_display_export。请先构建该目标，或设置 WORKBENCH_STUDIO_EXPORT。');
    if (signal?.aborted) throw fail('cancelled', '导出已取消。');
    const id = poseId(pose, component);
    const cached = memory.get(id);
    if (cached) return {...cached, cache: 'hit'};
    const parent = await mkdtemp(path.join(tmpdir(), 'indigit-studio-'));
    const output = path.join(parent, 'out');
    const presentation = resolvedPresentation(pose);
    const args = ['--output', output, '--surface', 'model-studio', '--object', pose.object, '--mode', String(pose.mode), '--phase-deg', argNumber(pose.phaseDeg), '--hood-deg', argNumber(pose.hoodDeg), '--electric', String(pose.electric), '--awd', 'false', '--neutral-track', 'true', '--structure', 'false', '--effects', String(pose.effects), '--appearance', 'A', '--presentation', presentation, ...(presentation === 'design' ? ['--curve', 'A'] : []), ...(component ? ['--component', component] : [])];
    const started = Date.now();
    let stdout = '', stderr = '';
    const child = spawn(executable, args, {stdio: ['ignore', 'pipe', 'pipe']});
    const killer = () => child.kill('SIGKILL');
    signal?.addEventListener('abort', killer, {once: true});
    const timer = setTimeout(killer, 30000);
    child.stdout.on('data', chunk => { stdout += chunk; if (stdout.length > 65536) killer(); });
    child.stderr.on('data', chunk => { stderr += chunk; if (stderr.length > 65536) killer(); });
    const exitCode = await new Promise(resolve => {
      child.once('error', () => resolve(127));
      child.once('close', code => resolve(code ?? 127));
    });
    clearTimeout(timer);
    signal?.removeEventListener('abort', killer);
    if (signal?.aborted) { await rm(parent, {recursive: true, force: true}); throw fail('cancelled', '导出已取消。'); }
    if (exitCode !== 0 || !stdout.includes('PASS native display export')) {
      await rm(parent, {recursive: true, force: true});
      throw fail('export', (stderr || stdout || '显示导出失败').trim().slice(0, 500));
    }
    const manifest = await readExact(path.join(output, 'display.json'));
    const binary = await readExact(path.join(output, 'display.bin'));
    const manifestSha256 = sha256(manifest);
    const assetHash = displayAssetHash(manifest, binary);
    const parsed = JSON.parse(manifest.toString('utf8'));
    if (parsed.schema !== 'native-studio-display-1' || parsed.solverReady !== false || parsed.mapEligible !== false || parsed.scientificStatus !== 'UNKNOWN') {
      await rm(parent, {recursive: true, force: true});
      throw fail('export', '导出清单违反显示合同（solverReady / mapEligible / scientificStatus）。');
    }
    if (parsed.displayAssetHash !== assetHash) {
      await rm(parent, {recursive: true, force: true});
      throw fail('export', '导出清单的 displayAssetHash 与字节不一致。');
    }
    const directory = path.join(cacheDir, id);
    await mkdir(directory, {recursive: true});
    await writeFile(path.join(directory, 'display.json'), manifest);
    await writeFile(path.join(directory, 'display.bin'), binary);
    await rm(parent, {recursive: true, force: true});
    const entry = {
      id, directory, manifest, binary, cache: 'miss', elapsedMs: Date.now() - started, pose,
      trust: {manifestSha256, displayAssetHash: assetHash, sourceInputSha256: parsed.sourceInputSha256},
      surface: parsed.surface, object: parsed.object, mode: parsed.mode, hoodDegrees: parsed.hoodDegrees, crankRadians: parsed.crankRadians,
      engineeringBodyId: parsed.engineeringBodyId, solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN',
    };
    remember(id, entry);
    await evictBytes();
    return entry;
  }

  function exportPose(pose, signal) {
    const validated = validateStudioPose(pose);
    return startExport(validated, signal, '');
  }

  function exportPart(part, signal) {
    const validated = validateStudioPart(part);
    return startExport(validated.pose, signal, validated.component);
  }

  function startExport(pose, signal, component) {
    const id = poseId(pose, component);
    const existing = inflight.get(id);
    if (existing) return existing;
    const pending = schedule(async () => runExport(pose, signal, component)).finally(() => inflight.delete(id));
    inflight.set(id, pending);
    return pending;
  }

  async function handle(req, res, url) {
    if (disposed) { json(res, 503, errorBody('disposed', '造型服务已关闭。')); return true; }
    if (req.method === 'GET' && url.pathname === '/api/studio/status') {
      json(res, 200, {schema: 'workbench-studio-status-1', exporter: executable ? 'ready' : 'unavailable', executableBase: executable ? path.basename(executable) : null, scientificValidation: 'excluded', solverReady: false, mapEligible: false, cacheEntries: memory.size});
      return true;
    }
    const packet = /^\/api\/studio\/packets\/([0-9a-f]{64})\/(display\.json|display\.bin)$/.exec(url.pathname);
    if (req.method === 'GET' && packet) {
      const entry = memory.get(packet[1]);
      const name = packet[2];
      if (!entry || !name) { json(res, 404, errorBody('missing', '该姿态不在当前缓存中。请重新请求显示。')); return true; }
      const body = name === 'display.json' ? entry.manifest : entry.binary;
      res.writeHead(200, {'Content-Type': name.endsWith('.json') ? 'application/json; charset=utf-8' : 'application/octet-stream', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Content-Length': String(body.length)});
      res.end(body);
      return true;
    }
    if (url.pathname !== '/api/studio/display' && url.pathname !== '/api/studio/part') return false;
    if (req.method !== 'POST') { json(res, 405, errorBody('method', '显示请求只接受 POST。')); return true; }
    try {
      const chunks = [];
      let bytes = 0;
      for await (const chunk of req) {
        bytes += chunk.length;
        if (bytes > 4096) { json(res, 413, errorBody('size', '姿态请求超过 4KB。')); return true; }
        chunks.push(chunk);
      }
      const pose = JSON.parse(Buffer.concat(chunks).toString('utf8'));
      const controller = new AbortController();
      res.once('close', () => { if (!res.writableFinished) controller.abort(); });
      const entry = url.pathname === '/api/studio/part' ? await exportPart(pose, controller.signal) : await exportPose(pose, controller.signal);
      json(res, 200, {
        schema: 'workbench-studio-display-1', scientificValidation: 'excluded', solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN',
        id: entry.id, cache: entry.cache, elapsedMs: entry.elapsedMs, baseUrl: '/api/studio/packets/' + entry.id + '/', trust: entry.trust,
        pose: entry.pose, engineeringBodyId: entry.engineeringBodyId, surface: entry.surface, object: entry.object, mode: entry.mode,
        hoodDegrees: entry.hoodDegrees, crankRadians: entry.crankRadians,
      });
    } catch (error) {
      const code = error && typeof error === 'object' && 'code' in error ? String(error.code) : 'export';
      const status = code === 'cancelled' ? 499 : code === 'unavailable' ? 503 : code === 'format' || code.endsWith('domain') || code.startsWith('mode') || code.startsWith('hood') || code.startsWith('electric') || code.startsWith('effects') || code === 'object' || code === 'phase' ? 400 : 502;
      if (!res.headersSent) json(res, status, errorBody(code, error instanceof Error ? error.message : String(error)));
    }
    return true;
  }

  async function dispose() {
    disposed = true;
    memory.clear();
    await rm(cacheDir, {recursive: true, force: true}).catch(() => undefined);
  }

  return {exportPose, exportPart, handle, dispose, executable, cacheDir, validateStudioPose, validateStudioPart};
}

function errorBody(code, message) {
  return {schema: 'workbench-studio-error-1', code, error: message, scientificValidation: 'excluded', solverReady: false, mapEligible: false};
}

function json(res, status, value) {
  const body = Buffer.from(JSON.stringify(value));
  res.writeHead(status, {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Content-Length': String(body.length)});
  res.end(body);
}

export async function purgeStudioTemps() {
  const entries = await readdir(tmpdir());
  await Promise.all(entries.filter(name => name.startsWith('indigit-studio-')).map(name => rm(path.join(tmpdir(), name), {recursive: true, force: true})));
}
