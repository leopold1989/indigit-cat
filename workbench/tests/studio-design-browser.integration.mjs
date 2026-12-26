/**
 * Real /studio entry for the first design candidate.
 * A missing browser, display, or native exporter is NOT_RUN or BLOCKED in the evidence file.
 * Those gaps do not replace the offline integration test, and a headless page is not scientific acceptance.
 */
import {spawn} from 'node:child_process';
import {access, mkdir, mkdtemp, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import test from 'node:test';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
import {studioEvidenceDir} from './studio-evidence-dir.mjs';

const evidenceDir = studioEvidenceDir('G11');
const chromeBins = ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'];

function cdp(ws) {
  let next = 0;
  const pending = new Map();
  const listeners = new Set();
  ws.addEventListener('message', event => {
    const message = JSON.parse(event.data.toString());
    if (message.id && pending.has(message.id)) {
      const {resolve, reject} = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) reject(new Error(JSON.stringify(message.error)));
      else resolve(message);
    }
    for (const listener of listeners) listener(message);
  });
  return {
    send(method, params = {}, sessionId) {
      const id = ++next;
      const result = new Promise((resolve, reject) => pending.set(id, {resolve, reject}));
      ws.send(JSON.stringify({id, method, params, sessionId}));
      return result;
    },
    listen(listener) { listeners.add(listener); },
  };
}

async function chromeBin() {
  for (const bin of chromeBins) {
    try { await access(bin); return bin; } catch { /* try the next installed browser */ }
  }
  return null;
}

async function nativeExporter() {
  const names = [
    process.env.WORKBENCH_STUDIO_EXPORT,
    path.resolve(root, '../build-linux/vehicle_studio_display_export'),
    path.resolve(root, '../build/vehicle_studio_display_export'),
    path.resolve(root, '../build/vehicle_studio_display_export.exe'),
  ].filter(Boolean);
  for (const name of names) {
    try { await access(name); return name; } catch { /* absent */ }
  }
  return null;
}

test('the studio page exposes the design candidate and records missing display separately', async () => {
  const report = {
    entry: '/studio',
    browser: 'NOT_RUN',
    screenshot: process.env.DISPLAY ? 'PENDING' : 'NOT_RUN',
    screenshotReason: process.env.DISPLAY ? null : 'DISPLAY is unset. A headless DOM check is not a visual acceptance screenshot.',
    nativeDisplay: 'NOT_RUN',
    humanTrial: 'NOT_RUN',
    realDualModel: 'NOT_RUN',
    scientificValidation: 'unvalidated',
    reproduction: [
      'cd workbench',
      'npm run build',
      'npm run studio',
      'Open http://127.0.0.1:4173/studio',
      'Click 运行首版集成 in the requirements rail',
      'Open the 比较 tab to see original, A, and B at one view',
    ],
  };
  await mkdir(evidenceDir, {recursive: true});
  const bin = await chromeBin();
  const exporter = await nativeExporter();
  report.nativeExporter = exporter ? 'present' : 'absent';
  if (!exporter) report.nativeDisplay = 'BLOCKED';
  if (!bin) {
    report.browser = 'NOT_RUN';
    report.browserReason = 'No Chrome or Chromium binary was found. The offline integration test remains the engineering check.';
    await writeFile(path.join(evidenceDir, 'browser-report.json'), JSON.stringify(report, null, 2));
    return;
  }

  process.env.PORT = '0';
  const {startStudioServer} = await import('../studio-server.mjs');
  const started = await startStudioServer();
  const profile = await mkdtemp(path.join(tmpdir(), 'studio-g11-chrome-'));
  const chrome = spawn(bin, [
    '--headless=new', '--no-sandbox', '--disable-gpu', '--use-angle=swiftshader',
    '--remote-debugging-port=9341', `--user-data-dir=${profile}`, '--window-size=1280,900',
  ], {stdio: 'ignore'});
  const exceptions = [];
  try {
    let version;
    for (let attempt = 0; attempt < 40 && !version; attempt += 1) {
      version = await fetch('http://127.0.0.1:9341/json/version').then(response => response.json()).catch(() => null);
      if (!version) await new Promise(resolve => setTimeout(resolve, 100));
    }
    if (!version?.webSocketDebuggerUrl) {
      report.browser = 'NOT_RUN';
      report.browserReason = 'Chrome DevTools did not open. The offline integration test remains the engineering check.';
      await writeFile(path.join(evidenceDir, 'browser-report.json'), JSON.stringify(report, null, 2));
      return;
    }
    const ws = new WebSocket(version.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => {
      ws.addEventListener('open', resolve, {once: true});
      ws.addEventListener('error', reject, {once: true});
    });
    const client = cdp(ws);
    client.listen(message => {
      if (message.method === 'Runtime.exceptionThrown') {
        exceptions.push(message.params?.exceptionDetails?.text + ' ' + (message.params?.exceptionDetails?.exception?.description ?? ''));
      }
    });
    const created = await client.send('Target.createTarget', {url: 'about:blank'});
    const attached = await client.send('Target.attachToTarget', {targetId: created.result.targetId, flatten: true});
    const sessionId = attached.result.sessionId;
    await client.send('Page.enable', {}, sessionId);
    await client.send('Runtime.enable', {}, sessionId);
    await client.send('Page.navigate', {url: `${started.url}/studio`}, sessionId);
    const ready = await client.send('Runtime.evaluate', {
      expression: `new Promise(resolve => { const start = Date.now(); const timer = setInterval(() => { const button = document.querySelector('#studio-integration-run'); const snap = globalThis.studioQa && studioQa.snapshot(); const settled = snap && (snap.packet || (snap.error && String(snap.error).length > 0)); if (button && (settled || Date.now() - start > 20000)) { clearInterval(timer); resolve(JSON.stringify({button: Boolean(button), settled: Boolean(settled), status: snap ? snap.status : '', request: document.querySelector('#studio-mount-requirements')?.textContent || ''})); } }, 100); })`,
      awaitPromise: true,
      returnByValue: true,
    }, sessionId);
    const loaded = JSON.parse(ready.result.result.value);
    if (!loaded.button) throw new Error('studio page did not expose 运行首版集成');
    if (!loaded.request.includes('比较两款尾唇')) throw new Error('the requirements mount does not show the candidate request');
    await client.send('Runtime.evaluate', {expression: `document.querySelector('#studio-integration-run').click(); 'ok'`, returnByValue: true}, sessionId);
    const ran = await client.send('Runtime.evaluate', {
      expression: `new Promise(resolve => { const start = Date.now(); const timer = setInterval(() => { const status = document.querySelector('#studio-integration-status'); const outcome = status && status.dataset.outcome; if (outcome === 'pass' || outcome === 'fail' || Date.now() - start > 20000) { clearInterval(timer); resolve(JSON.stringify({outcome, dataset: status ? {...status.dataset} : null, text: status ? status.textContent : '', checks: document.querySelector('#studio-integration-checks')?.textContent || '', packet: document.querySelector('#studio-integration-packet')?.textContent || '', labels: [...document.querySelectorAll('#studio-version-strip button')].map(button => button.textContent)})); } }, 100); })`,
      awaitPromise: true,
      returnByValue: true,
    }, sessionId);
    const result = JSON.parse(ran.result.result.value);
    if (result.outcome !== 'pass') throw new Error(result.text || 'integration run did not pass in the browser');
    if (result.dataset.scientific !== 'unvalidated') throw new Error('browser candidate changed scientific status');
    if (result.dataset.clearance !== 'unknown' || result.dataset.drag !== 'unknown') throw new Error('browser candidate hid an unknown');
    if (result.dataset.packet !== 'consistent' || result.dataset.tampered !== 'tampered-row') throw new Error('browser packet check did not match the offline contract');
    if (result.dataset.dualModel !== 'NOT_RUN' || result.dataset.humanTrial !== 'NOT_RUN') throw new Error('browser candidate marked a live trial as run');
    if (!result.labels.includes('原版') || !result.labels.includes('A') || !result.labels.includes('B') || !result.labels.includes('C')) {
      throw new Error('version strip is missing original, A, B, or C');
    }
    const scene = await client.send('Runtime.evaluate', {
      expression: `JSON.stringify({packet: globalThis.studioQa && studioQa.snapshot().packet, status: document.querySelector('#studio-status').textContent, selection: document.querySelector('#studio-selection').textContent})`,
      returnByValue: true,
    }, sessionId);
    const live = JSON.parse(scene.result.result.value);
    if (live.packet && live.packet.engineeringBodyId === 'original-sculpted-fastback-engineering-v2' && live.packet.solverReady === false) {
      report.nativeDisplay = 'LOADED_UNVALIDATED';
      report.nativeIdentity = live.packet.engineeringBodyId;
    } else {
      report.nativeDisplay = exporter ? 'NOT_RUN' : 'BLOCKED';
      report.nativeStatus = live.status;
    }
    if (process.env.DISPLAY) {
      const shot = await client.send('Page.captureScreenshot', {format: 'png'}, sessionId);
      await writeFile(path.join(evidenceDir, 'studio-g11.png'), Buffer.from(shot.result.data, 'base64'));
      report.screenshot = 'PASS';
      report.screenshotPath = path.join(evidenceDir, 'studio-g11.png');
    }
    if (exceptions.length > 0) throw new Error(exceptions.join('\n'));
    report.browser = 'PASS';
    report.page = `${started.url}/studio`;
    report.candidate = result.dataset;
    ws.close();
  } finally {
    chrome.kill('SIGKILL');
    await new Promise(resolve => started.server.close(resolve));
    await started.studio.dispose();
    for (let attempt = 0; attempt < 5; attempt += 1) {
      try { await rm(profile, {recursive: true, force: true}); break; }
      catch { await new Promise(resolve => setTimeout(resolve, 200)); }
    }
    await writeFile(path.join(evidenceDir, 'browser-report.json'), JSON.stringify(report, null, 2));
  }
});
