// Public Node/CDP QA adapter. No agent runtime or installed npm QA dependency.
import assert from 'node:assert/strict';
import {spawn, spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdir, readFile, writeFile, rm} from 'node:fs/promises';
import net from 'node:net';
import {basename, resolve, relative, isAbsolute, join} from 'node:path';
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

export function browserTransport(request, context, platform = process.platform) {
  const selected = request.browserTransport === undefined ? 'pipe' : request.browserTransport;
  if (context.task16?.browserTransport !== undefined && context.task16.browserTransport !== selected)
    throw Error('browser transport differs from the Task16 context');
  if (selected === 'pipe') return selected;
  const powershell = context.tools?.powershell;
  if (selected !== 'loopback' || platform !== 'win32' || context.task16?.browserTransport !== 'loopback'
      || typeof powershell?.path !== 'string' || !isAbsolute(powershell.path)
      || !Number.isSafeInteger(powershell.bytes) || powershell.bytes <= 0
      || typeof powershell.sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(powershell.sha256))
    throw Error('explicit Windows Task16 loopback transport and bound PowerShell are required');
  return selected;
}

export function parseDevToolsActivePort(raw) {
  const [portText, route, ...extra] = raw.trim().split(/\r?\n/);
  const port = Number(portText);
  if (!/^[0-9]+$/.test(portText) || !Number.isInteger(port) || port < 1 || port > 65535
      || !/^\/devtools\/browser\/[a-f0-9-]+$/.test(route) || extra.length)
    throw Error('invalid owned DevTools endpoint');
  return {port, route};
}

export function selectOwnedBrowser(processes, launcherPid, browserPath, profile) {
  if (!Array.isArray(processes) || !Number.isInteger(launcherPid) || launcherPid <= 0)
    throw Error('valid launcher and browser process inventory are required');
  const hasProfile = command => {
    const option = '--user-data-dir=';
    const start = command.toLowerCase().indexOf(option);
    if (start < 0) return false;
    const value = command.slice(start + option.length), quoted = value.startsWith('"');
    const expected = quoted ? '"' + profile + '"' : profile;
    if (!value.toLowerCase().startsWith(expected.toLowerCase())) return false;
    const next = value[expected.length];
    return next === undefined || /[\s"]/.test(next);
  };
  const candidates = processes.filter(item =>
    Number.isInteger(item.ProcessId) && item.ProcessId > 0
    && (item.ProcessId === launcherPid || item.ParentProcessId === launcherPid)
    && typeof item.ExecutablePath === 'string'
    && item.ExecutablePath.toLowerCase() === browserPath.toLowerCase()
    && typeof item.CommandLine === 'string' && hasProfile(item.CommandLine)
    && /(?:^|[\s"])--remote-debugging-port=0(?:[\s"]|$)/.test(item.CommandLine)
    && !item.CommandLine.includes('--type='));
  if (candidates.length !== 1) throw Error('cannot uniquely bind browser process to owned launcher and profile');
  return candidates[0];
}

export function ownedBrowserInventory(processes, launcherPid, browserPid, profile) {
  if (!Array.isArray(processes) || !Number.isInteger(launcherPid) || launcherPid <= 0
      || (browserPid !== undefined && (!Number.isInteger(browserPid) || browserPid <= 0))
      || typeof profile !== 'string' || !profile)
    throw Error('valid browser process inventory and ownership roots are required');
  const owned = new Set([launcherPid, ...(browserPid === undefined ? [] : [browserPid])]);
  for (const item of processes) {
    if (Number.isInteger(item.ProcessId) && item.ProcessId > 0 && typeof item.CommandLine === 'string'
        && item.CommandLine.toLowerCase().includes(profile.toLowerCase()))
      owned.add(item.ProcessId);
  }
  let changed;
  do {
    changed = false;
    for (const item of processes) {
      if (Number.isInteger(item.ProcessId) && item.ProcessId > 0
          && owned.has(item.ParentProcessId) && !owned.has(item.ProcessId)) {
        owned.add(item.ProcessId);
        changed = true;
      }
    }
  } while (changed);
  return processes.filter(item => owned.has(item.ProcessId));
}

export function browserCleanupConfirmed(cleanup, transport) {
  const closed = cleanup.rootExited === true && cleanup.exitCode === 0
    && cleanup.closeAcknowledged === true && !cleanup.forcedOwnedHandle && !cleanup.closeError;
  if (transport === 'pipe') return closed;
  return transport === 'loopback' && closed && Number.isInteger(cleanup.browserPid)
    && cleanup.browserPid > 0 && cleanup.portClosed === true
    && Array.isArray(cleanup.profileProcesses) && cleanup.profileProcesses.length === 0
    && !cleanup.inspectionError;
}

function ownedBrowserProcesses(powershell, browser, profile) {
  const name = basename(browser);
  if (!/^[a-zA-Z0-9._-]+$/.test(name)) throw Error('invalid browser executable name');
  const script = `$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new()
$p=@(Get-CimInstance Win32_Process -Filter ("Name='" + $env:QA_BROWSER_NAME + "'"))
$p=@($p | Select-Object ProcessId,ParentProcessId,ExecutablePath,CreationDate,
  @{Name='CommandLine';Expression={if ($_.CommandLine -and
    $_.CommandLine.IndexOf($env:QA_BROWSER_PROFILE,[System.StringComparison]::OrdinalIgnoreCase) -ge 0) {
    $_.CommandLine
  } else { $null }}})
ConvertTo-Json -InputObject $p -Compress`;
  const result = spawnSync(powershell, ['-NoProfile', '-NonInteractive', '-Command', script], {
    windowsHide: true, encoding: 'utf8', timeout: 10000,
    env: {...process.env, QA_BROWSER_NAME: name, QA_BROWSER_PROFILE: profile},
  });
  if (result.status !== 0 || result.error)
    throw Error('owned browser process inspection failed: ' + result.stderr + (result.error?.message ?? ''));
  const value = JSON.parse(result.stdout);
  if (!Array.isArray(value)) throw Error('invalid owned browser process inspection');
  return value;
}

function portClosed(port) {
  return new Promise((accept, reject) => {
    const socket = net.connect({host: '127.0.0.1', port});
    socket.setTimeout(1000, () => {socket.destroy(); reject(Error('port check timed out'));});
    socket.once('connect', () => {socket.destroy(); accept(false);});
    socket.once('error', error => error.code === 'ECONNREFUSED' ? accept(true) : reject(error));
  });
}

export async function drive(request) {
  const root = resolve(request.checkoutRoot), out = contained(root, request.evidenceDirectory);
  const contextRaw = await readFile(request.context.path);
  if (hash(contextRaw) !== request.context.sha256) throw Error('stale browser context');
  const context = JSON.parse(contextRaw);
  if (context.schema !== 'three-qa-context-1' || resolve(context.checkoutRoot) !== root
      || JSON.stringify(request.candidate) !== JSON.stringify(context.candidate)) throw Error('browser context/candidate differs');
  const transport = browserTransport(request, context);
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
  let socket, port, browserPid, browserVerified = false;
  const stderr = [], stdout = [];
  const cleanup = {confirmed: false, profile, ports: [], closeAcknowledged: false,
    protocol: transport === 'pipe' ? 'CDP remote-debugging-pipe; no listening port' : 'CDP explicit loopback; Task16 only'};
  let failure;
  const rejectPending = error => {
    for (const entry of pending.values()) {clearTimeout(entry.timeout); entry.reject(error);}
    pending.clear();
  };
  const receive = raw => {
    let message;
    try {message = JSON.parse(raw);}
    catch (error) {failure ??= error; rejectPending(error); return;}
    log.push({direction: 'receive', at: Date.now(), message});
    const entry = pending.get(message.id);
    if (entry) {
      pending.delete(message.id); clearTimeout(entry.timeout);
      if (message.error) entry.reject(Error(JSON.stringify(message.error))); else entry.accept(message.result);
    }
  };
  const command = (method, params = {}, session) => new Promise((accept, reject) => {
    if (Date.now() >= executionDeadline && method !== 'Browser.close') {reject(Error('browser 120s deadline')); return;}
    const id = ++serial, message = {id, method, params, ...(session ? {sessionId: session} : {})};
    const timeout = setTimeout(() => { pending.delete(id); reject(Error(`CDP timeout: ${method}`)); }, 10000);
    pending.set(id, {accept, reject, timeout});
    log.push({direction: 'send', at: Date.now(), message});
    try {
      if (transport === 'pipe') child.stdio[3].write(JSON.stringify(message) + '\0');
      else if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
      else throw Error('owned CDP websocket is not open');
    } catch (error) {
      pending.delete(id); clearTimeout(timeout); reject(error);
    }
  });
  const evaluate = async expression => {
    const answer = await command('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true}, sessionId);
    if (answer.exceptionDetails) throw Error(JSON.stringify(answer.exceptionDetails));
    return answer.result.value;
  };
  try {
    const browserArgs = ['--headless=new', '--no-first-run', '--no-default-browser-check',
      ...(transport === 'pipe' ? ['--remote-debugging-pipe'] :
        ['--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1']),
      `--user-data-dir=${profile}`, '--window-size=1280,900', 'about:blank'];
    child = spawn(request.browser.path, browserArgs, {
      cwd: root, windowsHide: true, stdio: transport === 'pipe' ? ['ignore', 'pipe', 'pipe', 'pipe', 'pipe'] : ['ignore', 'pipe', 'pipe'],
    });
    cleanup.pid = child.pid;
    child.stderr.on('data', data => stderr.push(data));
    child.stdout.on('data', data => stdout.push(data));
    child.once('exit', (code, signal) => {exited = true; cleanup.exitCode = code; cleanup.signal = signal;});
    child.once('error', error => {failure = error; rejectPending(error);});
    if (transport === 'pipe') {
      child.stdio[3].on('error', error => {if (pending.size) {failure ??= error; rejectPending(error);}});
      child.stdio[4].on('data', data => {
        buffer = Buffer.concat([buffer, data]);
        let index;
        while ((index = buffer.indexOf(0)) >= 0) {
          const raw = buffer.subarray(0, index); buffer = buffer.subarray(index + 1);
          if (raw.length) receive(raw.toString('utf8'));
        }
      });
    } else {
      let active;
      const deadline = Date.now() + 15000;
      while (!active && Date.now() < deadline) {
        if (failure) throw failure;
        try {active = await readFile(join(profile, 'DevToolsActivePort'), 'utf8');}
        catch (error) {
          if (error.code !== 'ENOENT' && error.code !== 'EBUSY') throw error;
        }
        if (!active) await delay(50);
      }
      if (!active) throw Error('owned DevTools endpoint not published');
      const endpoint = parseDevToolsActivePort(active);
      port = endpoint.port;
      cleanup.ports = [port];
      socket = new WebSocket(`ws://127.0.0.1:${port}${endpoint.route}`);
      await new Promise((accept, reject) => {
        const timer = setTimeout(() => reject(Error('DevTools websocket timeout')), 10000);
        socket.addEventListener('open', () => {clearTimeout(timer); accept();}, {once: true});
        socket.addEventListener('error', () => {clearTimeout(timer); reject(Error('DevTools websocket error'));}, {once: true});
      });
      socket.addEventListener('message', event => receive(String(event.data)));
      socket.addEventListener('close', () => {if (pending.size) rejectPending(Error('CDP websocket closed before response'));});
      const owned = selectOwnedBrowser(
        ownedBrowserProcesses(context.tools.powershell.path, request.browser.path, profile),
        child.pid, request.browser.path, profile);
      browserPid = owned.ProcessId;
      cleanup.browserPid = browserPid;
      cleanup.browserCreationDate = owned.CreationDate;
    }
    const version = await command('Browser.getVersion');
    if (transport === 'loopback') {
      const processes = await command('SystemInfo.getProcessInfo');
      if (processes.processInfo.filter(item => item.type === 'browser' && item.id === browserPid).length !== 1)
        throw Error('CDP browser PID differs from owned process');
      browserVerified = true;
    }
    if (!version.product.endsWith('/' + request.browser.version)) throw Error('actual CDP browser version mismatch');
    await json(join(out, 'browser-identity.json'), {binary: request.browser, actual: version, argv: child.spawnargs,
      cwd: root, windowsHide: true, transport, launcherPid: child.pid, ...(browserPid ? {browserPid} : {})});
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
      if (transport === 'loopback') {
        if (browserVerified && socket?.readyState === WebSocket.OPEN) {
          try {await command('Browser.close'); cleanup.closeAcknowledged = true;}
          catch (error) {cleanup.closeError = error.message;}
        }
        try {
          const deadline = Date.now() + 15000;
          let owned = [], closed = false;
          do {
            owned = ownedBrowserInventory(
              ownedBrowserProcesses(context.tools.powershell.path, request.browser.path, profile),
              child.pid, browserPid, profile);
            closed = port ? await portClosed(port) : false;
            if (!owned.length && closed && exited) break;
            await delay(100);
          } while (Date.now() < deadline);
          cleanup.profileProcesses = owned.map(item => ({pid: item.ProcessId, parentPid: item.ParentProcessId}));
          cleanup.portClosed = closed;
        } catch (error) {cleanup.inspectionError = error.message;}
        if (socket?.readyState === WebSocket.OPEN) socket.close();
      } else if (!exited) {
        try {await command('Browser.close'); cleanup.closeAcknowledged = true;}
        catch (error) {cleanup.closeError = error.message;}
        const deadline = Date.now() + 5000;
        while (!exited && Date.now() < deadline) await delay(50);
        if (!exited) {child.stdio[3].destroy(); child.kill(); cleanup.forcedOwnedHandle = true;}
        const forcedDeadline = Date.now() + 5000;
        while (!exited && Date.now() < forcedDeadline) await delay(50);
      }
      cleanup.rootExited = exited;
      cleanup.confirmed = browserCleanupConfirmed(cleanup, transport);
      rejectPending(Error('browser closed'));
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
