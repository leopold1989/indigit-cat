import {spawn} from 'node:child_process';
import {mkdtemp, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import test from 'node:test';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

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

test('headless Chrome loads the studio, changes pose, and survives reload', async () => {
  process.env.PORT = '0';
  const {startStudioServer} = await import('../studio-server.mjs');
  const started = await startStudioServer();
  const profile = await mkdtemp(path.join(tmpdir(), 'studio-chrome-'));
  const chrome = spawn('/usr/bin/google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--use-angle=swiftshader', '--remote-debugging-port=9333', '--user-data-dir=' + profile, '--window-size=1280,800'], {stdio: 'ignore'});
  const exceptions = [];
  try {
    let version;
    for (let attempt = 0; attempt < 40 && !version; attempt++) {
      version = await fetch('http://127.0.0.1:9333/json/version').then(response => response.json()).catch(() => null);
      if (!version) await new Promise(resolve => setTimeout(resolve, 100));
    }
    assert.ok(version?.webSocketDebuggerUrl, 'Chrome DevTools endpoint did not open');
    const ws = new WebSocket(version.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.addEventListener('open', resolve, {once: true}); ws.addEventListener('error', reject, {once: true}); });
    const client = cdp(ws);
    client.listen(message => { if (message.method === 'Runtime.exceptionThrown') exceptions.push(message.params?.exceptionDetails?.text + ' ' + (message.params?.exceptionDetails?.exception?.description ?? '')); });
    const created = await client.send('Target.createTarget', {url: 'about:blank'});
    const targetId = created.result.targetId;
    const attached = await client.send('Target.attachToTarget', {targetId, flatten: true});
    const sessionId = attached.result.sessionId;
    await client.send('Page.enable', {}, sessionId);
    await client.send('Runtime.enable', {}, sessionId);
    await client.send('Page.navigate', {url: started.url + '/studio'}, sessionId);
    const evaluated = await client.send('Runtime.evaluate', {expression: `new Promise(resolve => { const start = Date.now(); const timer = setInterval(() => { const snap = globalThis.studioQa && studioQa.snapshot(); const status = String(snap && snap.status || ''); if ((snap && snap.packet) || status.includes('失败') || status.includes('不可用') || Date.now() - start > 25000) { clearInterval(timer); resolve(JSON.stringify(snap)); } }, 200); })`, awaitPromise: true, returnByValue: true}, sessionId);
    const first = JSON.parse(evaluated.result.result.value);
    assert.equal(first.packet.solverReady, false);
    assert.equal(first.packet.scientificStatus, 'UNKNOWN');
    assert.equal(first.packet.engineeringBodyId, 'original-sculpted-fastback-engineering-v2');
    assert.equal(first.packet.object, 'body');
    const parts = await client.send('Runtime.evaluate', {expression: `JSON.stringify([...document.querySelectorAll('#studio-groups input')].map(input => ({group: input.dataset.group || null, wheel: input.dataset.wheel || null, disabled: input.disabled, checked: input.checked})))`, returnByValue: true}, sessionId);
    const controls = JSON.parse(parts.result.result.value);
    assert.ok(controls.some(item => item.group === 'body' && item.checked && !item.disabled));
    assert.ok(controls.some(item => item.group === 'suspension' && item.disabled));
    assert.ok(controls.some(item => item.wheel === 'FL' && item.checked));
    await client.send('Runtime.evaluate', {expression: `const input=[...document.querySelectorAll('[data-group="body"]')][0]; input.checked=false; input.dispatchEvent(new Event('change',{bubbles:true})); JSON.stringify(studioQa.snapshot().view.owners)`, returnByValue: true}, sessionId);
    const hidden = await client.send('Runtime.evaluate', {expression: `JSON.stringify(studioQa.snapshot().view.owners)`, returnByValue: true}, sessionId);
    assert.equal(JSON.parse(hidden.result.result.value).find(owner => owner.name === 'body').visible, false);
    assert.equal(exceptions.length, 0, exceptions.join('\n'));
    await client.send('Runtime.evaluate', {expression: `document.querySelector('#studio-hood').value='65'; document.querySelector('#studio-hood').dispatchEvent(new Event('input',{bubbles:true})); 'ok'`, returnByValue: true}, sessionId);
    const opened = await client.send('Runtime.evaluate', {expression: `new Promise(resolve => { const start = performance.now(); const timer = setInterval(() => { const snap = studioQa.snapshot(); const failed = String(snap.status).includes('失败'); if (snap.displayed && snap.displayed.hoodDeg === 65 && snap.view && snap.view.hoodDeg === 65 && snap.view.revealBay || failed || performance.now() - start > 20000) { clearInterval(timer); resolve(JSON.stringify({snap, ms: performance.now()-start, failed})); } }, 50); })`, awaitPromise: true, returnByValue: true}, sessionId);
    const openSnap = JSON.parse(opened.result.result.value);
    assert.equal(openSnap.failed, false);
    assert.equal(openSnap.snap.displayed.hoodDeg, 65);
    assert.equal(openSnap.snap.view.hoodDeg, 65);
    assert.ok(openSnap.ms < 1000, 'hood pose update regressed to ' + openSnap.ms + ' ms');
    // Keep the original hood-latency assertion above independent of the native part request.
    await client.send('Runtime.evaluate', {expression: `document.querySelector('#studio-phase').value='180'; document.querySelector('#studio-phase').dispatchEvent(new Event('input',{bubbles:true})); 'ok'`, returnByValue: true}, sessionId);
    const changed = await client.send('Runtime.evaluate', {expression: `new Promise(resolve => {
      const start = Date.now();
      const timer = setInterval(() => {
        const snap = studioQa.snapshot();
        if (snap.error || snap.status.includes('已显示 整车 · 模式 装配 · 机盖 65° · 相位 180.0°') || Date.now() - start > 20000) {
          clearInterval(timer);
          resolve(JSON.stringify(snap));
        }
      }, 100);
    })`, awaitPromise: true, returnByValue: true}, sessionId);
    const updated = JSON.parse(changed.result.result.value);
    assert.equal(updated.error, null);
    assert.equal(updated.packet.hoodDegrees, 0);
    assert.equal(updated.packet.crankRadians, first.packet.crankRadians);
    assert.equal(updated.displayed.hoodDeg, 65);
    assert.ok(Math.abs(updated.displayed.phaseDeg - 180) < 1e-9);
    assert.match(updated.status, /已显示 整车 · 模式 装配 · 机盖 65° · 相位 180\.0°/);
    await client.send('Runtime.evaluate', {expression: `document.querySelector('#studio-object').value='engine'; document.querySelector('#studio-object').dispatchEvent(new Event('change',{bubbles:true})); document.querySelector('#studio-mode').value='2'; document.querySelector('#studio-mode').dispatchEvent(new Event('change',{bubbles:true})); 'ok'`, returnByValue: true}, sessionId);
    const cutaway = await client.send('Runtime.evaluate', {expression: `new Promise(resolve => { const start = Date.now(); const timer = setInterval(() => { const snap = studioQa.snapshot(); if (snap.packet && snap.packet.object === 'engine' && snap.packet.mode === 2 || String(snap.status).includes('失败') || Date.now() - start > 20000) { clearInterval(timer); resolve(JSON.stringify(snap)); } }, 200); })`, awaitPromise: true, returnByValue: true}, sessionId);
    const cutSnap = JSON.parse(cutaway.result.result.value);
    assert.equal(cutSnap.packet.object, 'engine');
    assert.equal(cutSnap.packet.mode, 2);
    await client.send('Runtime.evaluate', {expression: `document.querySelector('#studio-play').click(); 'ok'`, returnByValue: true}, sessionId);
    await new Promise(resolve => setTimeout(resolve, 800));
    await client.send('Runtime.evaluate', {expression: `document.querySelector('#studio-pause').click(); document.querySelector('#studio-reset').click(); 'ok'`, returnByValue: true}, sessionId);
    const reset = await client.send('Runtime.evaluate', {expression: `new Promise(resolve => { const start = Date.now(); const timer = setInterval(() => { const snap = studioQa.snapshot(); if (snap.packet && snap.packet.object === 'body' && snap.packet.hoodDegrees === 0 || Date.now() - start > 20000) { clearInterval(timer); resolve(JSON.stringify({snap, frame: document.querySelector('#studio-frame').textContent})); } }, 200); })`, awaitPromise: true, returnByValue: true}, sessionId);
    const resetSnap = JSON.parse(reset.result.result.value);
    assert.equal(resetSnap.snap.packet.object, 'body');
    assert.equal(resetSnap.snap.playing, false);
    assert.match(resetSnap.frame, /软件帧间隔|采样中/);
    console.log(JSON.stringify({frame: resetSnap.frame, hood65: openSnap.snap.displayed.hoodDeg, hoodMs: openSnap.ms, cutaway: cutSnap.packet.mode, exceptions}));
    await client.send('Page.reload', {}, sessionId);
    const reloaded = await client.send('Runtime.evaluate', {expression: `new Promise(resolve => { const start = Date.now(); const timer = setInterval(() => { const snap = globalThis.studioQa && studioQa.snapshot(); if (snap && snap.packet || Date.now() - start > 25000) { clearInterval(timer); resolve(JSON.stringify(snap)); } }, 200); })`, awaitPromise: true, returnByValue: true}, sessionId);
    assert.equal(JSON.parse(reloaded.result.result.value).packet.solverReady, false);
    assert.equal(exceptions.length, 0, exceptions.join('\n'));
    ws.close();
  } finally {
    chrome.kill('SIGKILL');
    await new Promise(resolve => started.server.close(resolve));
    await started.studio.dispose();
    for (let attempt = 0; attempt < 5; attempt++) {
      try { await rm(profile, {recursive: true, force: true}); break; }
      catch { await new Promise(resolve => setTimeout(resolve, 200)); }
    }
  }
});
