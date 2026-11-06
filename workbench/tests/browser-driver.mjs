// Public Node/CDP QA adapter. No agent runtime or installed npm QA dependency.
import assert from 'node:assert/strict';
import {spawn, spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdir, readFile, writeFile, rm} from 'node:fs/promises';
import {resolve, relative, isAbsolute, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {syncBuiltinESMExports} from 'node:module';
import {setTimeout as delay} from 'node:timers/promises';

const hash = raw => createHash('sha256').update(raw).digest('hex');
const json = (file, value) => writeFile(file, JSON.stringify(value, null, 2) + '\n');
const contained = (owner, target) => {
  const difference = relative(resolve(owner), resolve(target));
  if (!difference || difference.startsWith('..') || isAbsolute(difference)) throw Error('profile/evidence outside owned target');
  return resolve(target);
};

// Fixed suites use assert.method(...). Callable assert(...) is deliberately not
// claimed; a suite with no measured methods is rejected even if TAP exits0.
if (process.env.THREE_QA_NODE_ASSERTIONS && process.env.NODE_TEST_CONTEXT) {
  const methodCounts = {};
  for (const name of Object.keys(assert)) {
    if (typeof assert[name] !== 'function' || ['AssertionError', 'strict', 'CallTracker'].includes(name)) continue;
    const original = assert[name];
    assert[name] = function (...args) {
      methodCounts[name] = (methodCounts[name] ?? 0) + 1;
      return Reflect.apply(original, this, args);
    };
  }
  syncBuiltinESMExports();
  // Synchronous exit write is required: promises cannot outlive this event.
  const {writeFileSync} = await import('node:fs');
  process.on('exit', code => writeFileSync(join(process.env.THREE_QA_NODE_ASSERTIONS, `assertions-${process.pid}.json`),
    JSON.stringify({schema: 'node-assert-method-calls-1', pid: process.pid, exitCode: code,
      methodCounts, total: Object.values(methodCounts).reduce((a, b) => a + b, 0)}) + '\n'));
}

export function pngValid(raw) {
  return raw.length >= 45 && raw.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))
    && raw.toString('ascii', 12, 16) === 'IHDR' && raw.readUInt32BE(16) > 0 && raw.readUInt32BE(20) > 0;
}

export async function drive(request) {
  const root = resolve(request.checkoutRoot), out = contained(root, request.evidenceDirectory);
  const contextRaw = await readFile(request.context.path);
  if (hash(contextRaw) !== request.context.sha256) throw Error('stale browser context');
  const context = JSON.parse(contextRaw);
  if (context.schema !== 'three-qa-context-1' || resolve(context.checkoutRoot) !== root
      || JSON.stringify(request.candidate) !== JSON.stringify(context.candidate)) throw Error('browser context/candidate differs');
  if (resolve(process.execPath).toLowerCase() !== resolve(context.tools.node.path).toLowerCase()
      || request.browser.sha256 !== context.tools.browser.sha256) throw Error('browser/Node tool mismatch');
  const headRecords = [];
  const verifyHead = () => {
    const result = spawnSync(context.tools.rtk.path, [context.tools.git.path, 'rev-parse', 'HEAD'],
      {cwd: root, windowsHide: true, timeout: 10000, maxBuffer: 1048576, encoding: 'utf8'});
    headRecords.push({argv: [context.tools.rtk.path, context.tools.git.path, 'rev-parse', 'HEAD'], cwd: root,
      exitCode: result.status, stdout: result.stdout, stderr: result.stderr});
    if (result.status !== 0 || result.stdout.trim() !== context.head) throw Error('stale browser HEAD');
  };
  if (!isAbsolute(request.browser.path) || !request.browser.sha256 || !request.browser.version) throw Error('verified installed browser identity required');
  if (!Array.isArray(request.actions) || request.actions.length === 0 || request.actions.length > 128) throw Error('actions must contain 1..128 steps');
  const url = new URL(request.url);
  if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1') throw Error('explicit loopback HTTP URL required');
  if (!request.candidate?.sources || !request.candidate?.head) throw Error('candidate binding required');
  const served = [], bindingChecks = [];
  const verifyFiles = async value => {
    if (!value || typeof value !== 'object') return;
    if ('path' in value && 'sha256' in value && 'bytes' in value) {
      const raw = await readFile(value.path);
      if (!raw.length || raw.length !== value.bytes || hash(raw) !== value.sha256) throw Error('stale browser binding: ' + value.path);
    } else {
      for (const child of Object.values(value)) await verifyFiles(child);
    }
  };
  const verifyBindings = async phase => {
    if (hash(await readFile(request.context.path)) !== request.context.sha256) throw Error('stale browser context');
    await verifyFiles(context);
    if (hash(await readFile(request.browser.path)) !== request.browser.sha256) throw Error('stale browser binary');
    for (const [name, digest] of Object.entries(request.candidate.sources)) {
      if (hash(await readFile(contained(root, resolve(root, name)))) !== digest) throw Error(`stale candidate: ${name}`);
    }
    verifyHead();
    if (!request.servedInputs?.length) throw Error('actual served candidate inputs required');
    for (const item of request.servedInputs) {
      const response = await fetch(new URL(item.route, url), {signal: AbortSignal.timeout(10000)});
      const raw = Buffer.from(await response.arrayBuffer());
      if (response.status !== 200 || !raw.length || hash(raw) !== item.sha256) throw Error(`stale served input: ${item.route}`);
      served.push({phase, route: item.route, sha256: hash(raw), bytes: raw.length});
    }
    bindingChecks.push({phase, context: request.context, completed: true});
  };
  await verifyBindings('preflight');
  await mkdir(out, {recursive: false});
  const profile = contained(out, join(out, 'owned-browser-profile'));
  await mkdir(profile);
  const log = [], checks = [], screenshots = [], pending = new Map();
  const executionDeadline = Date.now() + 120000;
  let serial = 0, buffer = Buffer.alloc(0), sessionId, child, exited = false, screenshot;
  const stderr = [], stdout = [];
  const cleanup = {confirmed: false, profile, ports: [], protocol: 'CDP remote-debugging-pipe; no listening port'};
  let failure;
  const command = (method, params = {}, session) => new Promise((accept, reject) => {
    if (Date.now() >= executionDeadline && method !== 'Browser.close') {reject(Error('browser 120s deadline')); return;}
    const id = ++serial, message = {id, method, params, ...(session ? {sessionId: session} : {})};
    const timeout = setTimeout(() => { pending.delete(id); reject(Error(`CDP timeout: ${method}`)); }, 10000);
    pending.set(id, {accept, reject, timeout});
    log.push({direction: 'send', at: Date.now(), message});
    child.stdio[3].write(JSON.stringify(message) + '\0');
  });
  const evaluate = async expression => {
    const answer = await command('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true}, sessionId);
    if (answer.exceptionDetails) throw Error(JSON.stringify(answer.exceptionDetails));
    return answer.result.value;
  };
  try {
    child = spawn(request.browser.path, ['--headless=new', '--no-first-run', '--no-default-browser-check',
      '--remote-debugging-pipe', `--user-data-dir=${profile}`, '--window-size=1280,900', 'about:blank'],
    {cwd: root, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe', 'pipe', 'pipe']});
    cleanup.pid = child.pid;
    child.stderr.on('data', data => stderr.push(data));
    child.stdout.on('data', data => stdout.push(data));
    child.once('exit', (code, signal) => {exited = true; cleanup.exitCode = code; cleanup.signal = signal;});
    child.once('error', error => {failure = error; for (const entry of pending.values()) {clearTimeout(entry.timeout); entry.reject(error);} pending.clear();});
    child.stdio[4].on('data', data => {
      buffer = Buffer.concat([buffer, data]);
      let index;
      while ((index = buffer.indexOf(0)) >= 0) {
        const raw = buffer.subarray(0, index); buffer = buffer.subarray(index + 1);
        if (!raw.length) continue;
        const message = JSON.parse(raw.toString('utf8'));
        log.push({direction: 'receive', at: Date.now(), message});
        const entry = pending.get(message.id);
        if (entry) {
          pending.delete(message.id); clearTimeout(entry.timeout);
          if (message.error) entry.reject(Error(JSON.stringify(message.error))); else entry.accept(message.result);
        }
      }
    });
    const version = await command('Browser.getVersion');
    if (!version.product.endsWith('/' + request.browser.version)) throw Error('actual CDP browser version mismatch');
    await json(join(out, 'browser-identity.json'), {binary: request.browser, actual: version, argv: child.spawnargs, cwd: root, windowsHide: true});
    const target = await command('Target.createTarget', {url: 'about:blank'});
    if(request.downloads===true){
      const downloads=join(out,'downloads');await mkdir(downloads);
      await command('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads,eventsEnabled:true});
    }
    sessionId = (await command('Target.attachToTarget', {targetId: target.targetId, flatten: true})).sessionId;
    await command('Page.enable', {}, sessionId);
    await command('Runtime.enable', {}, sessionId);
    await command('Page.navigate', {url: request.url}, sessionId);
    const deadline = Date.now() + 15000;
    while (await evaluate('document.readyState') !== 'complete') {
      if (Date.now() >= deadline) throw Error('navigation deadline');
      await delay(50);
    }
    for (const action of request.actions) {
      log.push({direction: 'action', action});
      switch (action.kind) {
        case 'click': {
          const location = await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(action.selector)});if(!e||e.disabled)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return r.width&&r.height?{x:r.x+r.width/2,y:r.y+r.height/2}:null})()`);
          if (!location) throw Error('missing click target');
          await command('Input.dispatchMouseEvent', {type: 'mousePressed', button: 'left', clickCount: 1, ...location}, sessionId);
          await command('Input.dispatchMouseEvent', {type: 'mouseReleased', button: 'left', clickCount: 1, ...location}, sessionId);
          break;
        }
        case 'click-point': {
          if (typeof action.expression !== 'string') throw Error('click point expression required');
          const location = await evaluate(action.expression);
          const viewport = await evaluate('({width:innerWidth,height:innerHeight})');
          if (!location || !Number.isFinite(location.x) || !Number.isFinite(location.y)
              || location.x < 0 || location.y < 0 || location.x > viewport.width || location.y > viewport.height)
            throw Error('invalid click point: ' + JSON.stringify({location, viewport}));
          await command('Input.dispatchMouseEvent', {type: 'mousePressed', button: 'left', clickCount: 1, ...location}, sessionId);
          await command('Input.dispatchMouseEvent', {type: 'mouseReleased', button: 'left', clickCount: 1, ...location}, sessionId);
          break;
        }
        case 'expect': {
          const observed = await evaluate(action.expression);
          const passed = JSON.stringify(observed) === JSON.stringify(action.equals);
          checks.push({name: action.name, expected: action.equals, observed, passed});
          if (!passed) throw Error('browser assertion failed: ' + action.name);
          break;
        }
        case 'wait': {
          const deadline=Date.now()+15000;
          while(!await evaluate(action.expression)){
            if(Date.now()>=deadline)throw Error('browser readiness deadline: '+action.name);
            await delay(50);
          }
          checks.push({name:action.name,expected:true,observed:true,passed:true});
          break;
        }
        case 'screenshot': {
          if(typeof action.name!=='string'||!/^[a-z0-9-]+$/.test(action.name))throw Error('invalid screenshot name');
          if(action.selector)await evaluate(`(async()=>{
            const e=document.querySelector(${JSON.stringify(action.selector)});if(!e)throw Error('missing screenshot target');
            e.scrollIntoView({block:'center'});await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
          })()`);
          const raw=Buffer.from((await command('Page.captureScreenshot',{format:'png'},sessionId)).data,'base64');
          if(!pngValid(raw))throw Error('empty/invalid screenshot');
          const name=action.name+'.png';await writeFile(join(out,name),raw);
          screenshots.push({path:join(out,name),bytes:raw.length,sha256:hash(raw)});
          break;
        }
        default: throw Error('unknown browser action');
      }
    }
    if (!checks.length) throw Error('zero browser data assertions');
    screenshot = Buffer.from((await command('Page.captureScreenshot', {format: 'png'}, sessionId)).data, 'base64');
    if (!pngValid(screenshot)) throw Error('empty/invalid screenshot');
    await writeFile(join(out, 'screenshot.png'), screenshot);
    await verifyBindings('postflight');
  } catch (error) { failure = error; }
  finally {
    if (child) {
      if (!exited) {
        try {await command('Browser.close');} catch (error) {cleanup.closeError = error.message;}
        const deadline = Date.now() + 5000;
        while (!exited && Date.now() < deadline) await delay(50);
        if (!exited) {child.stdio[3].destroy(); child.kill(); cleanup.forcedOwnedHandle = true;}
        const forcedDeadline = Date.now() + 5000;
        while (!exited && Date.now() < forcedDeadline) await delay(50);
      }
      cleanup.rootExited = exited;
      // Browser.close is the tree shutdown protocol. Forced/incomplete closure
      // keeps the profile and returns FAIL, never infers descendant cleanup.
      cleanup.confirmed = exited && cleanup.exitCode === 0 && !cleanup.forcedOwnedHandle && !cleanup.closeError;
      for (const entry of pending.values()) {clearTimeout(entry.timeout); entry.reject(Error('browser closed'));}
      pending.clear();
      if (cleanup.confirmed) {contained(out, profile); await rm(profile, {recursive: true}); cleanup.profileRemoved = true;}
    }
    await json(join(out, 'actions.json'), log);
    await writeFile(join(out, 'browser.stdout'), Buffer.concat(stdout));
    await writeFile(join(out, 'browser.stderr'), Buffer.concat(stderr));
    await json(join(out, 'request.json'), request);
    await json(join(out, 'head-commands.json'), headRecords);
    await json(join(out, 'assertions.json'), checks);
    await json(join(out, 'cleanup.json'), cleanup);
    await json(join(out, 'receipt.json'), {status: failure || !cleanup.confirmed ? 'FAIL' : 'PASS',
      error: failure?.message, candidate: request.candidate, servedInputs: served, bindingChecks, assertions: checks,
      screenshot: screenshot ? {bytes: screenshot.length, sha256: hash(screenshot)} : null,screenshots,
      cleanup, scientificValidation: 'unvalidated', scope: request.scope});
  }
  if (failure) throw failure;
  if (!cleanup.confirmed) throw Error('browser cleanup unconfirmed');
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    if (process.argv.length !== 3) throw Error('usage: fixed Node browser-driver.mjs REQUEST.json');
    await drive(JSON.parse(await readFile(process.argv[2], 'utf8')));
  } catch (error) {process.stderr.write(error.stack + '\n'); process.exitCode = 1;}
}
