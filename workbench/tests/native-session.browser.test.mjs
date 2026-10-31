// Reproducible Node-stdlib/CDP scenarios. Real product servers, worker and disk store.
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn, spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {readFile, writeFile, mkdir, rm} from 'node:fs/promises';
import {createHash, randomUUID} from 'node:crypto';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
import http from 'node:http';
import net from 'node:net';
import {pngValid} from './browser-driver.mjs';

const root = process.cwd(), contextPath = process.env.THREE_QA_CONTEXT;
const selected = process.env.THREE_QA_CASE;
assert.ok(contextPath && ['happy', 'failure'].includes(selected), 'actual central context and explicit case required');
const context = JSON.parse(await readFile(contextPath, 'utf8'));
const out = path.resolve(process.env.THREE_QA_CLIENT_EVIDENCE);
const workbench = path.resolve(process.env.THREE_QA_WORKBENCH);
const fixture = 'tests.workbench_service.native_client_qa_fixture';
const sha = raw => createHash('sha256').update(raw).digest('hex');
const json = (file, value) => writeFile(file, JSON.stringify(value, null, 2) + '\n');
const env = {...process.env, PYTHONNOUSERSITE: '1', PYTHONDONTWRITEBYTECODE: '1'};

async function until(read, predicate, label, ms = 15000) {
  const end = Date.now() + ms;
  let last;
  while (Date.now() < end) { last = await read(); if (predicate(last)) return last; await delay(25); }
  throw Error(label + ': ' + JSON.stringify(last));
}
async function portClosed(port) {
  return new Promise(resolve => {
    const socket = net.connect({host: '127.0.0.1', port});
    socket.setTimeout(2000, () => {socket.destroy(); resolve(false);});
    socket.on('connect', () => {socket.destroy(); resolve(false);});
    socket.on('error', () => resolve(true));
  });
}

test('task13 ' + selected + ' real browser native journal', {timeout: 180000}, async () => {
  await mkdir(out, {recursive: false});
  const short = path.join(root, '.omo/build/task-13-qa/r', randomUUID().slice(0, 8));
  await mkdir(short, {recursive: true});
  const checks = [], images = [], processes = [], traffic = [], cdpLog = [], owned = [], runs = [];
  const activeRequests = new Set();
  const check = (actual, expected, name) => {
    checks.push({name, observed: actual, expected, passed: JSON.stringify(actual) === JSON.stringify(expected)});
    assert.deepEqual(actual, expected, name);
  };
  let browser, relay, held, mutation, session, channel, url, client, service, proxy, profile;
  let browserExited = false, browserExitCode, cdpBuffer = Buffer.alloc(0), serial = 0, failure;
  const pending = new Map(), browserErr = [], browserOut = [];
  const sync = (label, args) => {
    const invocation = [context.tools.rtk.path, ...args];
    const result = spawnSync(invocation[0], invocation.slice(1), {cwd: root, env, windowsHide: true,
      timeout: 20000, encoding: 'utf8', maxBuffer: 16 * 1024 * 1024});
    const record = {invocation, cwd: root, exitCode: result.status, stdout: result.stdout, stderr: result.stderr,
      error: result.error?.message};
    // Invocation streams are written synchronously by the caller's awaited wrapper below.
    return {record, result};
  };
  const python = async (label, args) => {
    const result = sync(label, [context.tools.python.path, '-X', 'utf8', '-B', '-m', fixture, ...args]);
    await json(path.join(out, label + '.command.json'), result.record);
    assert.equal(result.result.status, 0, label + ': ' + result.result.stderr + (result.result.error?.message ?? ''));
    return JSON.parse(result.result.stdout);
  };
  const register = async (pid, label) => {
    const identities = await python(label + '-identity', ['--inventory', String(pid)]);
    owned.push(...identities); await json(path.join(out, 'owned-processes.json'), owned);
  };
  async function launch(label, argv, extra = {}) {
    const child = spawn(context.tools.rtk.path, argv, {cwd: root, env: {...env, ...extra},
      windowsHide: true, stdio: ['pipe', 'pipe', 'pipe']});
    let stdout = '', stderr = '', exitCode, exited = false;
    child.stdout.on('data', b => stdout += b); child.stderr.on('data', b => stderr += b);
    child.once('exit', code => {exitCode = code; exited = true;});
    const resource = {label, child, closed: false, async close() {
      if (this.closed) return; this.closed = true;
      if (!exited) child.stdin.end('shutdown\n');
      await until(async () => exited, Boolean, label + ' graceful shutdown', 15000);
      await writeFile(path.join(out, label + '.stdout'), stdout);
      await writeFile(path.join(out, label + '.stderr'), stderr);
      const port = Number(new URL(this.ready.url).port), closed = await portClosed(port);
      const tokenRemoved = !(await readFile(this.ready.sessionFile).then(() => true, e => {
          if (e.code === 'ENOENT') return false; throw e;
        }));
      await json(path.join(out, label + '.cleanup.json'), {pid: child.pid, exitCode, port, portClosed: closed, tokenRemoved});
      check(exitCode, 0, label + ' exit'); check(closed, true, label + ' port closed');
      check(tokenRemoved, true, label + ' bearer revoked');
    }};
    processes.unshift(resource);
    const reader = createInterface({input: child.stdout});
    resource.ready = await Promise.race([once(reader, 'line').then(([line]) => JSON.parse(line)),
      once(child, 'exit').then(([code]) => {throw Error(label + ' early exit ' + code + ': ' + stderr);}),
      delay(10000).then(() => {throw Error(label + ' readiness timeout');})]);
    await json(path.join(out, label + '.command.json'), {cwd: root, invocation: [context.tools.rtk.path, ...argv],
      pid: child.pid, ready: resource.ready, executable: context.tools[label.startsWith('python') ? 'python' : 'node']});
    await register(child.pid, label);
    return resource;
  }
  // This pipe framing and command discipline is the public browser-driver.mjs CDP pattern.
  function cdp(method, params = {}, target = session) {
    return new Promise((accept, reject) => {
      const id = ++serial, message = {id, method, params, ...(target ? {sessionId: target} : {})};
      const timeout = setTimeout(() => {pending.delete(id); reject(Error('CDP timeout: ' + method));}, 10000);
      pending.set(id, {accept, reject, timeout});
      cdpLog.push({direction: 'send', message, at: Date.now()});
      channel.write(JSON.stringify(message) + '\0');
    });
  }
  const evaluate = async expression => {
    const result = await cdp('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true});
    if (result.exceptionDetails) throw Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const state = () => evaluate(`(()=>({status:document.querySelector('#status')?.textContent,
    identity:document.querySelector('#identity')?.textContent,progress:document.querySelector('#progress')?.textContent,
    raw:document.querySelector('#check-list')?.textContent,notice:document.querySelector('#notice')?.textContent,
    count:document.querySelector('#sample-count')?.textContent,client:document.body.dataset.clientIdentity,
    runDisabled:document.querySelector('#run')?.disabled,recoveryVisible:!!document.querySelector('#native-new-experiment:not([hidden])'),
    index:JSON.parse(localStorage.getItem('vector-native-sessions-v1')),
    rows:[...document.querySelectorAll('#pool-body tr')].map(e=>({id:e.cells[0]?.textContent,disabled:e.querySelector('button')?.disabled})),
    metrics:[...document.querySelectorAll('[data-quantity]')].map(e=>[e.dataset.quantity,e.textContent])}))()`);
  async function click(selector) {
    // Commands intentionally decline while a refresh is busy. Wait on the real
    // transport barrier; the history race deliberately clicks during its held GET.
    if (!selector.startsWith('#pool-body')) await until(async()=>{
      if(activeRequests.size)return false;
      await evaluate('new Promise(r=>requestAnimationFrame(r))');
      return activeRequests.size===0;
    },Boolean,'actual client requests settle before '+selector);
    const observed = await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e||e.disabled||e.hidden)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()`);
    assert.ok(observed, 'observed enabled target ' + selector);
    cdpLog.push({action: 'click', selector, url, observed});
    await cdp('Input.dispatchMouseEvent', {type: 'mousePressed', button: 'left', clickCount: 1, ...observed});
    await cdp('Input.dispatchMouseEvent', {type: 'mouseReleased', button: 'left', clickCount: 1, ...observed});
  }
  async function navigate(route = '/', index = null) {
    const nonce=randomUUID();
    const source='globalThis.__task13Document='+JSON.stringify(nonce)+';'
      +(index===null?'':'localStorage.setItem("vector-native-sessions-v1",'+JSON.stringify(JSON.stringify(index))+');');
    const script=await cdp('Page.addScriptToEvaluateOnNewDocument',{source});
    try {
      await cdp('Page.navigate', {url: url + route});
      await until(() => evaluate('({nonce:globalThis.__task13Document,ready:document.readyState})'),
        s => s.nonce === nonce && s.ready === 'complete', 'new document navigation complete');
    } finally {await cdp('Page.removeScriptToEvaluateOnNewDocument',{identifier:script.identifier});}
  }
  async function captureFrame(label) {
    await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))');
    const raw = Buffer.from((await cdp('Page.captureScreenshot', {format: 'png'})).data, 'base64');
    assert.ok(pngValid(raw), 'actual CDP PNG ' + label);
    const file = path.join(out, label + '.png'); await writeFile(file, raw);
    images.push({path: file, bytes: raw.length, sha256: sha(raw), width: raw.readUInt32BE(16), height: raw.readUInt32BE(20)});
    await json(path.join(out, label + '.dom.json'), await state());
  }
  async function capture(label) {
    if (!label.endsWith('-end')) await evaluate('window.scrollTo(0,0)');
    await captureFrame(label);
    if (selected === 'failure') {
      await cdp('Emulation.setDeviceMetricsOverride', {width:390,height:844,deviceScaleFactor:3,mobile:true});
      await cdp('Emulation.setTouchEmulationEnabled', {enabled:true});
      await evaluate('window.scrollTo(0,0)'); await captureFrame(label + '-mobile');
      await cdp('Emulation.setDeviceMetricsOverride', {width:1440,height:1000,deviceScaleFactor:1,mobile:false});
      await cdp('Emulation.setTouchEmulationEnabled', {enabled:false});
    }
  }
  const record = run => ({runId: run.job.runId, identity: run.job.status.identity,
    generation: run.job.status.generation, committedStep: run.job.status.committedStep});
  async function seed(index) {
    await navigate('/',index);
  }
  async function readRun(id, states, previous = null) {
    return until(() => client.read(id, previous), r => states.includes(r.job.state), 'real native lifecycle ' + states);
  }
  async function create(complete = true) {
    const ids = await client.connect(), job = await client.submit(await client.template(ids[0].configId), randomUUID());
    const ready = await readRun(job.runId, ['ready', 'unknown']);
    check(ready.job.state, 'ready', 'real native ready');
    owned.push(ready.job.process);
    await register(ready.job.process.pid, 'native-' + runs.length + '-' + randomUUID().slice(0,4));
    if (!complete) return ready;
    await client.command(ready.job, 'start'); return readRun(job.runId, ['completed', 'unknown'], ready);
  }
  async function exportRun(run, label) {
    const file = path.join(out, label + '.run.json');
    await json(file, {job: run.job, samples: run.samples});
    for (const artifact of run.artifacts) {
      check(sha(artifact.bytes), artifact.sha256, label + ' P artifact hash');
      await writeFile(path.join(out, label + '-' + artifact.artifactId + '.P.json'), artifact.bytes);
    }
    const result = await python(label + '-store-audit', ['--audit', path.join(short, 'store'), file, path.join(out, label + '.audit.json')]);
    check(result.assertions > 0, true, label + ' independent journal assertions');
  }
  async function matches(run, label) {
    const shown = await state(), status = run.job.status;
    check(shown.identity.startsWith(run.job.runId + ' · g' + status.generation), true, label + ' same run/generation');
    check(shown.progress, `accepted ${status.acceptedStep} / committed ${status.committedStep} / command ${status.lastCommandSequence}`, label + ' UI committed sequence');
    check(JSON.parse(shown.raw), run.samples.at(-1), label + ' UI exact last committed P sample');
    check(shown.metrics, run.samples.at(-1).sides.flatMap(side => ['speedMps', 'positionM', 'accelerationMps2'].map(k => [side.id + '.motion.' + k, String(side.motion[k])])), label + ' rendered numeric values');
    check(run.samples.length, status.committedStep + 1, label + ' contiguous prefix');
  }
  const postCount = () => traffic.filter(t => t.method === 'POST').length;
  const hold = id => {
    let release, notify; const promise = new Promise(r => release = r), arrived = new Promise(r => notify = r);
    held = {id, release, notify, promise, arrived, consumed: false}; return held;
  };
  try {
    const paths = await python('fixture', ['--fixture', short]);
    const registry = JSON.parse(await readFile(paths.registry, 'utf8'));
    check(path.resolve(registry.binary), path.resolve(process.env.VEHICLE_WORKER_BINARY), 'current worker selected');
    check(registry.binarySha256, sha(await readFile(registry.binary)), 'actual native binary bytes');
    await json(path.join(out, 'assumed-input-boundary.json'), {registry: paths.registry, binary: registry.binary,
      binarySha256: registry.binarySha256, geometry: 'fixture sentinel b*64; no engineering geometry claim', config: 'assumed local software input'});
    service = await launch('python', [context.tools.python.path, '-X', 'utf8', '-B', '-m', 'tools.workbench_service', '--registry', paths.registry, '--store', path.join(short, 'store')]);
    const proxyEnv = {PORT: '0', WORKBENCH_PYTHON: context.tools.python.path, WORKBENCH_SERVICE_SESSION: service.ready.sessionFile,
      WORKBENCH_PROXY_SESSION: path.join(short, 'proxy-session.json'), WORKBENCH_CONTROL_STDIN: '1'};
    proxy = await launch('node', [process.execPath, path.join(workbench, 'server.mjs')], proxyEnv);
    const upstream = new URL(proxy.ready.url);
    let trafficId = 0;
    await mkdir(path.join(out, 'http'));
    relay = http.createServer((request, response) => {
      const id = ++trafficId, requestChunks = [];
      if(request.url.startsWith('/api/v1/'))activeRequests.add(id);
      const outgoing = http.request(new URL(request.url, upstream), {method: request.method,
        headers: {...request.headers, host: upstream.host, ...(request.headers.origin ? {origin: upstream.origin} : {})}, timeout: 16000}, incoming => {
        const chunks = []; incoming.on('data', b => chunks.push(b));
        incoming.on('end', async () => {
          try {
            const original = Buffer.concat(chunks); let body = original;
            const entry = {id, method: request.method, path: request.url, status: incoming.statusCode,
              requestBody: Buffer.concat(requestChunks).toString('utf8'), originalSha256: sha(original), bytes: original.length};
            traffic.push(entry);
            // Only a real HTTP response is held/mutated; the worker/store are never replaced.
            if (held && !held.consumed && request.method === 'GET' && request.url === '/api/v1/runs/' + held.id) {
              const gate = held; gate.consumed = true; entry.held = true; gate.notify(entry);
              let timer; await Promise.race([gate.promise, new Promise((_, reject) => timer = setTimeout(() => reject(Error('held GET deadline')), 10000))]); clearTimeout(timer);
            }
            if (mutation && request.url === '/api/v1/runs/' + mutation.id) {
              const value = JSON.parse(original); value.status.generation = 0;
              body = Buffer.from(JSON.stringify(value)); entry.mutation = 'actual status generation -> 0'; mutation = null;
            }
            if (request.url !== '/api/v1/session') await writeFile(path.join(out, 'http', id + '.response.bin'), original);
            else entry.privateSessionBodyOmitted = true;
            entry.deliveredSha256 = sha(body);
            await json(path.join(out, 'http', id + '.json'), entry);
            response.writeHead(incoming.statusCode, incoming.headers); response.end(body);
          } catch (error) {failure = error; response.destroy(error);}
          finally {activeRequests.delete(id);}
        });
      });
      outgoing.on('timeout', () => outgoing.destroy(Error('real upstream timeout')));
      outgoing.on('error', error => {activeRequests.delete(id);response.writeHead(502); response.end(JSON.stringify({error: error.message}));});
      request.on('data', b => requestChunks.push(b)); request.pipe(outgoing);
    });
    await new Promise(resolve => relay.listen(0, '127.0.0.1', resolve));
    url = 'http://127.0.0.1:' + relay.address().port;
    await json(path.join(out, 'url.json'), {url, upstream: proxy.ready.url, store: path.join(short, 'store')});
    const {NativeClient} = await import(pathToFileURL(path.join(workbench, 'dist/native-client.js')));
    client = new NativeClient(url); await client.connect();
    profile = path.join(short, 'profile'); await mkdir(profile);
    browser = spawn(context.tools.browser.path, ['--headless=new', '--no-first-run', '--no-default-browser-check',
      '--remote-debugging-pipe', '--user-data-dir=' + profile, 'about:blank'],
      {cwd: root, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe', 'pipe', 'pipe']});
    channel = browser.stdio[3]; browser.stderr.on('data', b => browserErr.push(b)); browser.stdout.on('data', b => browserOut.push(b));
    browser.once('exit', code => {browserExited = true; browserExitCode = code;});
    browser.stdio[4].on('data', chunk => {
      cdpBuffer = Buffer.concat([cdpBuffer, chunk]); let index;
      while ((index = cdpBuffer.indexOf(0)) >= 0) {
        const raw = cdpBuffer.subarray(0, index); cdpBuffer = cdpBuffer.subarray(index + 1); if (!raw.length) continue;
        const message = JSON.parse(raw), entry = pending.get(message.id);
        if (entry) {pending.delete(message.id); clearTimeout(entry.timeout);
          if (message.error) entry.reject(Error(JSON.stringify(message.error))); else entry.accept(message.result);}
      }
    });
    const version = await cdp('Browser.getVersion', {}, null);
    check(version.product.endsWith('/' + context.task13.browserVersion), true, 'actual browser version');
    await json(path.join(out, 'browser-identity.json'), {binary: context.tools.browser, actual: version, argv: browser.spawnargs, pid: browser.pid});
    const target = await cdp('Target.createTarget', {url: 'about:blank'}, null);
    session = (await cdp('Target.attachToTarget', {targetId: target.targetId, flatten: true}, null)).sessionId;
    await cdp('Page.enable'); await cdp('Runtime.enable');
    await cdp('Emulation.setDeviceMetricsOverride', {width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false});
    await navigate(); await until(state, s => s.status?.includes('连接 connected'), 'native connected');
    await register(browser.pid, 'browser');
    check((await state()).client, 'native-persistent', 'default native route');
    if (selected === 'happy') {
      // Given no native job; When the real create button is clicked; Then completion is journal-bound.
      check((await state()).index, null, 'fresh profile has no imported references');
      await capture('empty'); await click('#run');
      const done = await until(state, s => s.status.includes('生命周期 completed'), 'browser native completed');
      const actual = await client.read(done.index.activeRunId); runs.push(actual);
      check(actual.job.state, 'completed', 'actual native completed');
      check(done.status.includes('科学 unvalidated'), true, 'UI completion and scientific unvalidated coexist');
      await matches(actual, 'completed'); await exportRun(actual, 'completed'); await capture('completed');
      const posts = postCount(); await navigate();
      await until(state, s => s.identity?.includes(actual.job.runId) && s.status.includes('连接 connected'), 'reload same run');
      await matches(actual, 'reload'); await capture('reload'); await click('#reset');
      await until(state, s => s.status.includes('连接 connected') && s.identity.includes(actual.job.runId), 'reconnect same run');
      await matches(actual, 'reconnect'); check(postCount(), posts, 'reload and reconnect create no jobs or commands');
      await capture('reconnect');
      for (const [device, width, height, dpr, mobile] of [['desktop',1440,1000,1,false],['mobile',390,844,3,true]]) {
        await cdp('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: dpr, mobile});
        await cdp('Emulation.setTouchEmulationEnabled', {enabled: mobile});
        for (const theme of ['light', 'dark']) {
          await cdp('Emulation.setEmulatedMedia', {features: [{name:'prefers-color-scheme',value:theme},{name:'prefers-reduced-motion',value:'reduce'}]});
          await click('[data-mode="data"]'); await evaluate('window.scrollTo(0,0)');
          await capture(device + '-' + theme + '-data'); await evaluate('window.scrollTo(0,document.documentElement.scrollHeight)');
          await capture(device + '-' + theme + '-end');
        }
      }
      await cdp('Emulation.setDeviceMetricsOverride', {width:1440,height:1000,deviceScaleFactor:1,mobile:false});
      const {defaultConfig, simulate} = await import(pathToFileURL(path.join(workbench, 'dist/model.js')));
      const {makeEnvelope} = await import(pathToFileURL(path.join(workbench, 'dist/records.js')));
      const config = defaultConfig(); config.duration = 1;
      const legacy = await makeEnvelope(config, simulate(config), 'task13-explicit-historical-record', 'completed');
      const legacyFile = path.join(short, 'legacy.workbench.json'); await json(legacyFile, legacy);
      await navigate('/?client=legacy'); await until(state, s => s.client === 'legacy-ts-demo', 'explicit legacy route');
      await click('[data-mode="data"]');
      const node = await cdp('DOM.getDocument');
      const input = await cdp('DOM.querySelector', {nodeId:node.root.nodeId,selector:'#file-input'});
      await cdp('DOM.setFileInputFiles', {nodeId: input.nodeId, files:[legacyFile]});
      await until(() => evaluate('document.querySelector("#selection-detail").textContent'), s => s.includes(JSON.parse(legacy.payloadJson).configHash), 'legacy read-only replay');
      check((await state()).identity.includes('generic-awd-1.0.0'), true, 'legacy retains original model identity');
      check((await state()).index.activeRunId, actual.job.runId, 'legacy does not replace native reference');
      await capture('legacy-replay');
    } else {
      // Given real persisted A/B; When a completed A GET arrives late after B selection; Then newest wins.
      const a = await create(), b = await create(); runs.push(a,b);
      const index = {version:1,activeRunId:a.job.runId,records:[record(a),record(b)]}; await seed(index);
      await until(state, s => s.identity?.includes(a.job.runId), 'A rendered'); await click('[data-mode="data"]');
      const gate = hold(a.job.runId); await until(async()=>gate.consumed,Boolean,'actual A GET held');
      const before = await state(), bRow = before.rows.findIndex(r => r.id === b.job.runId);
      await click(`#pool-body tr:nth-child(${bRow+1}) button`);
      check((await state()).index.activeRunId, b.job.runId, 'B selected while A GET held'); gate.release();
      await until(state, s => s.identity?.includes(b.job.runId) && s.status.includes('连接 connected'), 'latest history wins');
      await until(async () => traffic.filter(t => t.path === '/api/v1/runs/' + b.job.runId).length, n => n >= 2, 'B polling resumes');
      await matches(b,'latest selection'); await capture('latest-history');
      const posts = postCount(); mutation = {id:b.job.runId};
      await until(state, s => s.status.includes('连接 error'), 'actual HTTP stale generation rejected');
      await matches(b,'stale rejected'); check(postCount(),posts,'stale generation causes no POST'); await capture('stale-generation');
      await click('#reset'); await until(state,s=>s.status.includes('连接 connected'),'stale recovery');
      const offlineBefore = await state(); await service.close();
      await until(state,s=>s.status.includes('连接 error'),'real service disconnect');
      check((await state()).raw,offlineBefore.raw,'disconnect preserves exact prefix'); await capture('service-offline');
      await proxy.close();
      service = await launch('python-restart',[context.tools.python.path,'-X','utf8','-B','-m','tools.workbench_service','--registry',paths.registry,'--store',path.join(short,'store')]);
      proxy = await launch('node-restart',[process.execPath,path.join(workbench,'server.mjs')],{...proxyEnv,PORT:upstream.port,WORKBENCH_SERVICE_SESSION:service.ready.sessionFile});
      await click('#reset'); await until(state,s=>s.status.includes('连接 connected'),'same-store reconnect');
      await client.connect();
      await matches(b,'service reconnect'); check(postCount(),posts,'service reconnect has no POST'); await capture('service-reconnected');
      const missing = {...record(a),runId:'run_task13_missing_' + randomUUID().slice(0,8)};
      const missingIndex = {...index,activeRunId:missing.runId,records:[...index.records,missing]}; await seed(missingIndex);
      await until(state,s=>s.recoveryVisible&&s.status.includes('连接 error'),'real missing run recovery');
      check((await state()).index,missingIndex,'404 preserves all references'); check(postCount(),posts,'404 has no POST'); await capture('missing-run');
      await click('#native-new-experiment'); await until(state,s=>s.index.activeRunId===null&&!s.runDisabled,'explicit return-to-new');
      check((await state()).index.records,missingIndex.records,'return gesture preserves references'); check(postCount(),posts,'return gesture creates no run');
      await capture('returned-draft'); await click('#run');
      const created = await until(state,s=>s.status.includes('生命周期 completed'),'explicit create after recovery');
      check(traffic.filter(t=>t.method==='POST'&&t.path==='/api/v1/runs').length,3,'exactly one create follows recovery gesture');
      runs.push(await client.read(created.index.activeRunId));
      const cancelReady=await create(false);
      await seed({version:1,activeRunId:cancelReady.job.runId,records:[...created.index.records,record(cancelReady)]});
      await until(state,s=>s.identity?.includes(cancelReady.job.runId)&&s.status.includes('生命周期 ready'),'cancel fixture ready');
      const cancelPosts=postCount();await click('#cancel');
      await until(state,s=>s.status.includes('生命周期 cancelled'),'explicit cancel retains prefix');
      const cancelled=await client.read(cancelReady.job.runId);runs.push(cancelled);
      check(cancelled.samples,cancelReady.samples,'cancel retains exact committed prefix');
      await assert.rejects(()=>client.command(cancelled.job,'resume'),e=>e.code==='InvalidTransition');
      check((await client.read(cancelled.job.runId)).job.status,cancelled.job.status,'resume after cancel rejected without state mutation');
      await navigate();await until(state,s=>s.status.includes('生命周期 cancelled'),'cancelled reload');
      check(postCount(),cancelPosts+2,'cancel and rejected resume are the only explicit POSTs');await capture('cancelled-resume-rejected');
      const ready = await create(false); runs.push(ready);
      await seed({version:1,activeRunId:ready.job.runId,records:[...(await state()).index.records,record(ready)]});
      await until(state,s=>s.status.includes('生命周期 ready'),'ready recovered read-only');
      check((await client.read(ready.job.runId)).job.status.lastCommandSequence,0,'ready reload never auto-starts');
      const binding = path.join(out,'worker-before-kill.json');
      const exact = await python('kill-target-identity',['--inventory',String(ready.job.process.pid)]);
      await json(binding,exact.find(p=>p.pid===ready.job.process.pid));
      await python('actual-worker-kill',['--kill',binding]);
      const beforeKillPosts=postCount(); await click('#pause'); await until(state,s=>s.status.includes('连接 error'),'dead worker command explicit error');
      await click('#reset'); await until(state,s=>s.status.includes('生命周期 unknown'),'dead worker unknown readback');
      const unknown = await client.read(ready.job.runId); runs[runs.length-1]=unknown;
      check(unknown.samples,ready.samples,'actual worker kill retains committed prefix'); check(unknown.job.process,ready.job.process,'no replacement worker identity');
      await matches(unknown,'worker unknown'); await capture('worker-unknown');
      await navigate(); await until(state,s=>s.status.includes('生命周期 unknown'),'unknown reload');
      check(postCount(),beforeKillPosts+1,'only explicit failed command POST; no auto restart on reload');
      const old={version:0,activeRunId:'obsolete',records:[]}; await seed(old);
      await until(state,s=>s.status.includes('连接 error'),'old browser schema rejected');
      check((await state()).index,old,'old schema retained without silent migration'); await capture('old-schema');
      const malformed = await evaluate(`(async()=>{const s=await(await fetch('/api/v1/session')).json();
        const results=[];for(const body of ['{"apiVersion":"workbench-api-v0","kind":"run"}','{"seed":NaN}']){
        const r=await fetch('/api/v1/runs',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+s.token},body});
        results.push({status:r.status,body:await r.json()});}return results})()`);
      check(malformed.map(r=>r.status),[400,400],'authenticated malformed/schema inputs refused before native launch');
      await json(path.join(out,'malformed-external.json'),malformed);
      await client.connect();
      for (const [n,run] of runs.entries()) {
        const current=await client.read(run.job.runId);
        check(current.samples,run.samples,'failure scenarios preserve native prefix '+n);
        await exportRun(current,'failure-'+n);
      }
      check(traffic.some(t=>t.path==='/api/v1/runs/'+missing.runId&&t.status===404),true,'real missing-run HTTP 404 captured');
      check(traffic.some(t=>t.mutation),true,'real stale-generation response boundary captured');
    }
    await register(browser.pid,'browser-final');
    if(failure)throw failure;
  } catch(error) {failure=error; await json(path.join(out,'error.json'),{message:error.message,stack:error.stack});}
  finally {
    held?.release();
    if(browser&&!browserExited){await cdp('Browser.close',{},null);await until(async()=>browserExited,Boolean,'browser closes',10000);}
    if(browser){check(browserExitCode,0,'browser graceful exit'); await writeFile(path.join(out,'browser.stderr'),Buffer.concat(browserErr));await writeFile(path.join(out,'browser.stdout'),Buffer.concat(browserOut));}
    for(const entry of pending.values()){clearTimeout(entry.timeout);entry.reject(Error('closed'));}pending.clear();
    if(profile&&browserExited){assert.ok(profile.startsWith(path.resolve(root,'.omo/build/task-13-qa')+path.sep));await rm(profile,{recursive:true});}
    if(relay){const port=relay.address().port;await new Promise(resolve=>relay.close(resolve));check(await portClosed(port),true,'owned relay port closed');}
    for(const resource of processes)await resource.close();
    await json(path.join(out,'owned-processes.json'),owned);
    await json(path.join(out,'actions.json'),cdpLog);await json(path.join(out,'traffic.json'),traffic);
    await json(path.join(out,'assertions.json'),checks);await json(path.join(out,'images.json'),images);
    await json(path.join(out,'cleanup.json'),{confirmed:browserExited&&browserExitCode===0&&processes.every(r=>r.closed),
      browserClosed:browserExited,profileRemoved:!!profile&&browserExited,profile,store:path.join(short,'store'),ports:processes.map(r=>Number(new URL(r.ready.url).port))});
    await json(path.join(out,'result.json'),{case:selected,status:failure?'FAIL':'PASS',behaviorAssertions:checks.length,
      screenshotChecks:images.length,runIds:runs.map(r=>r.job.runId),store:path.join(short,'store'),url,scientificStatus:'unvalidated'});
  }
  if(failure)throw failure;
});
