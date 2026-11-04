import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp, rm, rmdir, unlink, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

process.env.TASK15_ADAPTER_SOURCE_UNIT = '1';
const entryArgv = ['C:\\Python\\python.exe', '-X', 'utf8', '-B', 'tools\\three_qa.py', '--task', '15', '--case', 'happy'];
process.env.THREE_QA_ENTRY_ARGV = JSON.stringify(entryArgv);
const {resolvePythonExecutable, resolveRegisteredTool, sourceCardGitArgv, task15EntryInvocation, parseTask15Context,
  requireTask15LiveWindow, validateShippingSelection, task15Phase, task15PacketSha256, claimTask15NodeAdmission, TASK15_FROZEN_RUNTIME, TASK15_GRANT_REQUEST_ID, CURRENT_WORKER_SHA, ShippingInputError, expectedChartRow, browserZoomAcceleratorEvents, verifyOriginalResponses, artifactBinding} = await import('./native-ui-integration.browser.test.mjs');
const {stringifyEvidence} = await import('./native-observer-capture.mjs');
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const firstClock = '2026-11-04T02:00:00.000Z', deadline = '2026-11-04T06:00:00.000Z';

async function checkpointFixture(t, {first = firstClock, end = deadline, grant = {}, lease = {}, context = {}} = {}) {
  const directory = await mkdtemp(path.join(tmpdir(), 'task15-checkpoint-'));
  t.after(() => rm(directory, {recursive: true, force: true}));
  const base = {firstClock: first, deadline: end, evidenceRoot: path.join(directory, 'evidence'),
    task14_15: {shipping: {case: 'happy'}}, ...context};
  const grantDocument = {schema: 'copilot-runtime-grant-1', decision: 'issued', task: 15, case: 'happy', runtimeAuthorized: true,
    oldGrantsReusable: false, automaticRetry: false, firstClock: first, deadline: end, owner: 'synthetic-owner',
    runtime: {...TASK15_FROZEN_RUNTIME}, requestId: TASK15_GRANT_REQUEST_ID, argv: entryArgv, cwd: process.cwd(),
    outputRoot: base.evidenceRoot, packet: {sha256: task15PacketSha256(base)}, ...grant};
  const grantBytes = Buffer.isBuffer(grant) ? grant : Buffer.from(JSON.stringify(grantDocument), 'utf8'), grantPath = path.join(directory, 'grant.json');
  await writeFile(grantPath, grantBytes);
  const leaseDocument = {schema: 'copilot-runtime-lease-1', status: 'ACQUIRED', owner: grantDocument.owner, consumed: false,
    runtimeAuthorized: true, firstClock: first, deadlineUtc: end, grant: {sha256: sha(grantBytes), bytes: grantBytes.length}, ...lease};
  const leaseBytes = Buffer.from(JSON.stringify(leaseDocument), 'utf8'), leasePath = path.join(directory, 'lease.json');
  await writeFile(leasePath, leaseBytes);
  return {...base, authorization: {parentGrant: sha(grantBytes), parentLease: sha(leaseBytes)},
    checkpoint: {schema: 'task15-checkpoint-1', firstClock: first, deadline: end, phase: task15Phase(first),
      grant: {path: grantPath, bytes: grantBytes.length, sha256: sha(grantBytes)},
      lease: {path: leasePath, bytes: leaseBytes.length, sha256: sha(leaseBytes)}}};
}

async function fixture(t) {
  const directory = await mkdtemp(path.join(tmpdir(), 'task15-tool-binding-'));
  const executable = path.join(directory, 'python.exe');
  const bytes = Buffer.from('registered executable fixture');
  await writeFile(executable, bytes);
  t.after(async () => {
    await unlink(executable);
    await rmdir(directory);
  });
  return {executable, bytes, context: {tools: {python: {path: executable, bytes: bytes.length, sha256: sha(bytes)}}}};
}

test('shipping Python resolves the context path only after reading its registered bytes', async t => {
  const {executable, context} = await fixture(t);
  assert.equal(resolvePythonExecutable(true, context), executable);
});

test('missing or non-executable tool paths are refused without a historical fallback', async t => {
  const {context} = await fixture(t);
  assert.throws(() => resolvePythonExecutable(true, {}), ShippingInputError);
  assert.throws(() => resolvePythonExecutable(true, {tools: {python: {}}}), ShippingInputError);
  assert.throws(() => resolvePythonExecutable(true, {tools: {python: {...context.tools.python, path: 'relative.exe'}}}), ShippingInputError);
  assert.throws(() => resolvePythonExecutable(true, {tools: {python: {...context.tools.python, path: context.tools.python.path + '.cmd'}}}), ShippingInputError);
});

test('changed executable bytes or declared size are rejected', async t => {
  const {executable, bytes, context} = await fixture(t);
  assert.throws(() => resolvePythonExecutable(true, {tools: {python: {...context.tools.python, bytes: bytes.length + 1}}}), ShippingInputError);
  await writeFile(executable, Buffer.alloc(bytes.length, 1));
  assert.throws(() => resolvePythonExecutable(true, context), ShippingInputError);
});

test('non-shipping Python and other registered tools preserve their existing selection', async t => {
  const {executable, context} = await fixture(t);
  assert.equal(resolvePythonExecutable(false, null), 'C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe');
  assert.equal(resolveRegisteredTool({tools: {rtk: context.tools.python}}, 'rtk'), executable);
});

test('shipping source card selects the bound Git executable instead of a PATH shim', async t => {
  const {executable, bytes, context} = await fixture(t);
  context.tools.git = context.tools.python;
  assert.deepEqual(sourceCardGitArgv(true, context, 'rev-parse', 'HEAD'), [executable, 'rev-parse', 'HEAD']);
  assert.deepEqual(sourceCardGitArgv(true, context, 'branch', '--show-current'), [executable, 'branch', '--show-current']);
  assert.deepEqual(sourceCardGitArgv(false, null, 'rev-parse', 'HEAD'), ['git', 'rev-parse', 'HEAD']);
  assert.throws(() => sourceCardGitArgv(true, {}, 'rev-parse', 'HEAD'), ShippingInputError);
  await writeFile(executable, Buffer.alloc(bytes.length, 1));
  assert.throws(() => sourceCardGitArgv(true, context, 'rev-parse', 'HEAD'), ShippingInputError);
});

test('shipping evidence records the Python process argv without inventing an outer launcher', () => {
  const argv = ['C:\\Python\\python.exe', '-X', 'utf8', '-B', 'tools\\three_qa.py', '--task', '15'];
  assert.equal(task15EntryInvocation(JSON.stringify(argv)), 'Python process argv: ' + JSON.stringify(argv));
});

test('shipping evidence refuses missing or malformed Python argv', () => {
  for (const value of [undefined, '', 'not-json', 'null', '[]', '["python",2]', '[""]']) {
    assert.throws(() => task15EntryInvocation(value), ShippingInputError);
  }
});

test('shipping context accepts one UTF-8 BOM but rejects malformed JSON', () => {
  const json = '{"tools":{"python":{"path":"registered"}}}';
  assert.deepEqual(parseTask15Context(json), parseTask15Context('\uFEFF' + json));
  assert.throws(() => parseTask15Context('\uFEFF\uFEFF' + json), SyntaxError);
  assert.throws(() => parseTask15Context('{"tools":'), SyntaxError);
});

test('shipping phase is derived from the checkpoint opening clock only', () => {
  assert.equal(task15Phase(firstClock), 'current-candidate-task15-acceptance-20261104T020000Z');
  for (const wrong of [undefined, '', '2026-11-04T02:00:00Z', 'fixture-start']) assert.throws(() => task15Phase(wrong), /phase clock/);
});

test('shipping checkpoint accepts only an issued grant and acquired lease inside its live window', async t => {
  const context = await checkpointFixture(t), first = Date.parse(firstClock), end = Date.parse(deadline);
  for (const now of [first, end - 1]) assert.doesNotThrow(() => requireTask15LiveWindow(context, now));
  for (const now of [first - 1, end, end + 1, Number.NaN]) assert.throws(() => requireTask15LiveWindow(context, now), /checkpoint/);
  for (const wrong of [{}, {firstClock, deadline}, {...context, firstClock: '2026-11-04T02:00:01.000Z'},
    {...context, deadline: '2026-11-04T05:00:00.000Z'}, {...context, checkpoint: {...context.checkpoint, phase: 'current-candidate-task15-acceptance-20261103T091437Z'}},
    {...context, checkpoint: {...context.checkpoint, schema: 'task15-checkpoint-0'}}]) {
    assert.throws(() => requireTask15LiveWindow(wrong, first), /phase clock/);
  }
});

test('historical, inverted or over-four-hour checkpoint clocks are refused', async t => {
  for (const [first, end] of [['2026-11-03T09:14:37.158Z', '2026-11-03T13:14:37.158Z'], ['2026-11-02T08:21:37.711Z', '2026-11-02T12:21:37.711Z']]) {
    const context = await checkpointFixture(t, {first, end});
    assert.throws(() => requireTask15LiveWindow(context, Date.parse(first)), /no old grant\/clock reuse/);
  }
  for (const [first, end] of [['2026-11-03T09:14:37.000Z', '2026-11-03T13:14:37.000Z'], ['2026-11-02T08:21:37.999Z', '2026-11-02T12:21:37.999Z']]) {
    const context = await checkpointFixture(t, {first, end});
    assert.throws(() => requireTask15LiveWindow(context, Date.parse(first)), /no old grant\/clock reuse/, first);
  }
  const rolled = await checkpointFixture(t, {first: '2026-02-30T02:00:00.000Z', end: '2026-02-30T06:00:00.000Z'});
  assert.throws(() => requireTask15LiveWindow(rolled, Date.parse('2026-03-02T02:00:00.000Z')), /invalid calendar instant/);
  for (const end of [firstClock, '2026-11-04T01:00:00.000Z', '2026-11-04T06:00:00.001Z']) {
    const context = await checkpointFixture(t, {end});
    assert.throws(() => requireTask15LiveWindow(context, Date.parse(firstClock)), /inverted or unbounded/);
  }
});

test('grant that is not issued, reusable, retried or off-budget is refused', async t => {
  const now = Date.parse(firstClock);
  for (const grant of [{decision: 'HOLD'}, {case: 'failure'}, {task: 14}, {runtimeAuthorized: false}, {oldGrantsReusable: true},
    {automaticRetry: true}, {deadline: '2026-11-04T05:00:00.000Z'}, {owner: ''}, {schema: 'copilot-runtime-grant-request-1'},
    {runtime: {...TASK15_FROZEN_RUNTIME, jobMemoryBytes: 4294967296}}, {runtime: {...TASK15_FROZEN_RUNTIME, maxCases: 2}},
    {runtime: {...TASK15_FROZEN_RUNTIME, outerCaseSeconds: 10801}}, {runtime: {...TASK15_FROZEN_RUNTIME, stopFirstUnexpectedFailure: 1}},
    {runtime: Object.fromEntries(Object.entries(TASK15_FROZEN_RUNTIME).slice(1))}]) {
    const context = await checkpointFixture(t, {grant});
    assert.throws(() => requireTask15LiveWindow(context, now), /grant is not an issued case-bound grant/, JSON.stringify(grant));
  }
});

test('lease that is not acquired, consumed or of another grant is refused', async t => {
  const now = Date.parse(firstClock);
  for (const lease of [{status: 'NOT_ACQUIRED'}, {consumed: true}, {owner: 'other-owner'}, {runtimeAuthorized: false},
    {deadlineUtc: '2026-11-04T05:00:00.000Z'}, {grant: {sha256: '0'.repeat(64), bytes: 1}}, {schema: 'copilot-runtime-lease-request-1'}]) {
    const context = await checkpointFixture(t, {lease});
    assert.throws(() => requireTask15LiveWindow(context, now), /lease is not an acquired/, JSON.stringify(lease));
  }
});

test('grant must name this request, argv, cwd, output root and packet', async t => {
  const now = Date.parse(firstClock);
  for (const grant of [{requestId: 'task15-windows-other'}, {requestId: undefined}, {argv: [...entryArgv, '--extra']}, {argv: undefined},
    {cwd: path.join(process.cwd(), 'elsewhere')}, {cwd: 'relative'}, {outputRoot: path.join(tmpdir(), 'other-evidence')},
    {packet: {sha256: '0'.repeat(64)}}, {packet: undefined}]) {
    const context = await checkpointFixture(t, {grant});
    assert.throws(() => requireTask15LiveWindow(context, now), /does not name this request/, JSON.stringify(grant));
  }
  const context = await checkpointFixture(t, {context: {tools: {browser: {sha256: 'a'.repeat(64)}}}});
  assert.doesNotThrow(() => requireTask15LiveWindow(context, now));
  assert.throws(() => requireTask15LiveWindow({...context, tools: {browser: {sha256: 'b'.repeat(64)}}}, now), /does not name this request/);
  assert.throws(() => requireTask15LiveWindow(context, now, {argv: entryArgv, cwd: tmpdir()}), /does not name this request/);
  assert.throws(() => requireTask15LiveWindow(context, now, {argv: null, cwd: process.cwd()}), /does not name this request/);
});

test('invalid UTF-8 grant bytes are refused instead of replaced', async t => {
  const context = await checkpointFixture(t, {grant: Buffer.from([0x7b, 0xff, 0x7d])});
  assert.throws(() => requireTask15LiveWindow(context, Date.parse(firstClock)), /not UTF-8 JSON/);
});

test('checkpoint bindings must be absolute, unchanged and match context authorization', async t => {
  const now = Date.parse(firstClock), context = await checkpointFixture(t);
  assert.throws(() => requireTask15LiveWindow({...context, authorization: {...context.authorization, parentGrant: '0'.repeat(64)}}, now), /differ from context authorization/);
  assert.throws(() => requireTask15LiveWindow({...context, authorization: {...context.authorization, parentLease: '0'.repeat(64)}}, now), /differ from context authorization/);
  assert.throws(() => requireTask15LiveWindow({...context, checkpoint: {...context.checkpoint, grant: {...context.checkpoint.grant, path: 'grant.json'}}}, now), /binding required/);
  await writeFile(context.checkpoint.lease.path, Buffer.alloc(context.checkpoint.lease.bytes, 32));
  assert.throws(() => requireTask15LiveWindow(context, now), /lease bytes changed/);
});

test('the repository HOLD grant request cannot be presented as an issued grant', async t => {
  const root = process.env.TASK14_15_ROOT ?? fileURLToPath(new URL('../../', import.meta.url));
  const request = path.join(root, 'codex', 'tasks', 'copilot-three-qt-20261103', 'runtime-prerequisites-20261104', 'task15.grant-request.json');
  const {readFile} = await import('node:fs/promises');
  const raw = await readFile(request), context = await checkpointFixture(t);
  context.checkpoint = {...context.checkpoint, grant: {path: request, bytes: raw.length, sha256: sha(raw)}};
  context.authorization = {...context.authorization, parentGrant: sha(raw)};
  assert.throws(() => requireTask15LiveWindow(context, Date.parse(firstClock)), /grant is not an issued case-bound grant/);
  const leaseRequest = path.join(path.dirname(request), 'task15.lease-request.json'), leaseRaw = await readFile(leaseRequest);
  const held = await checkpointFixture(t);
  held.checkpoint = {...held.checkpoint, lease: {path: leaseRequest, bytes: leaseRaw.length, sha256: sha(leaseRaw)}};
  held.authorization = {...held.authorization, parentLease: sha(leaseRaw)};
  assert.throws(() => requireTask15LiveWindow(held, Date.parse(firstClock)), /lease is not an acquired/);
});

test('Node admits once only for the consumed lease marker of this run', async t => {
  const {mkdir} = await import('node:fs/promises');
  const context = await checkpointFixture(t), lease = context.checkpoint.lease.sha256, run = path.join(context.evidenceRoot, 'run');
  const marker = path.join(context.evidenceRoot, 'task15-consumed-leases', lease + '.json');
  assert.throws(() => claimTask15NodeAdmission(context, marker, run), /consumed-lease marker of this checkpoint/);
  await mkdir(path.dirname(marker), {recursive: true});
  for (const record of [{lease: '0'.repeat(64), grant: context.checkpoint.grant.sha256, runDirectory: run},
    {lease, grant: '0'.repeat(64), runDirectory: run}, {lease, grant: context.checkpoint.grant.sha256, runDirectory: path.join(run, 'other')}]) {
    await writeFile(marker, JSON.stringify(record));
    assert.throws(() => claimTask15NodeAdmission(context, marker, run), /does not name this lease and run/, JSON.stringify(record));
  }
  await writeFile(marker, JSON.stringify({lease, grant: context.checkpoint.grant.sha256, runDirectory: run}));
  assert.throws(() => claimTask15NodeAdmission(context, path.join(tmpdir(), lease + '.json'), run), /consumed-lease marker of this checkpoint/);
  assert.throws(() => claimTask15NodeAdmission(context, undefined, run), /consumed-lease marker of this checkpoint/);
  assert.doesNotThrow(() => claimTask15NodeAdmission(context, marker, run));
  assert.throws(() => claimTask15NodeAdmission(context, marker, run), /already used/);
});

test('frozen JS runtime budget equals the handoff request proposal revised by EXEC-REV-001/EXEC-REV-004', async t => {
  const root = process.env.TASK14_15_ROOT ?? fileURLToPath(new URL('../../', import.meta.url));
  const {readFile} = await import('node:fs/promises');
  const request = JSON.parse(await readFile(path.join(root, 'codex', 'tasks', 'copilot-three-qt-20261103', 'runtime-prerequisites-20261104', 'task15.grant-request.json'), 'utf8'));
  assert.deepEqual({...TASK15_FROZEN_RUNTIME}, {...request.runtimeProposal, outerCaseSeconds: 10800, solverWallSeconds: 3600, harnessJobMemoryBytes: 34359738368});
  assert.equal(TASK15_GRANT_REQUEST_ID, request.requestId);
});

test('shipping selection refuses expired checkpoints and accepts a live complete fixture', async t => {
  const cfg = {mode: 'current-shipping', case: 'happy', phase: task15Phase(firstClock),
    applicationMax: 7, admissionMax: 9, solverWallS: 3600, sourceApproval: 'SOURCE_APPROVE',
    outerCaseS: 10800, jobMemoryBytes: 2147483648, cadenceObservations: 611,
    cadenceIntervalMs: 250, corpusApplications: 6};
  const context = await checkpointFixture(t, {context: {task14_15: {reuseReferenceRelease: false, shipping: cfg}}});
  const root = process.env.TASK14_15_ROOT ?? fileURLToPath(new URL('../../', import.meta.url));
  const registry = {binary: path.join(root, '.omo', 'build', 'native-signed-zero-20261103', 'vehicle_workbench_worker.exe'),
    binarySha256: CURRENT_WORKER_SHA, entries: [{run: {profile: 'interactive-1', identity: {binarySha256: CURRENT_WORKER_SHA},
      resources: {solverConcurrency: 1, queueLimit: 2, maxCasesPerBatch: 1, batchWallS: 3600,
        solverWallS: 3600, jobMemoryBytes: 2147483648, packageBytes: 2147483648, cancelGraceS: 5},
      timing: {durationS: {value: 600}}}}]};
  const clock = t.mock.method(Date, 'now', () => Date.parse(deadline));
  assert.throws(() => validateShippingSelection(context, CURRENT_WORKER_SHA, registry), /checkpoint/);
  clock.mock.mockImplementation(() => Date.parse(firstClock));
  assert.equal(validateShippingSelection(context, CURRENT_WORKER_SHA, registry), cfg);
  const stale = await checkpointFixture(t, {context: {task14_15: {reuseReferenceRelease: false,
    shipping: {...cfg, phase: 'current-candidate-task15-acceptance-20261103T091437Z'}}}});
  assert.throws(() => validateShippingSelection(stale, CURRENT_WORKER_SHA, registry), assert.AssertionError);
  const repacked = {...context, task14_15: {...context.task14_15, reuseReferenceRelease: true}};
  assert.throws(() => validateShippingSelection(repacked, CURRENT_WORKER_SHA, registry), /does not name this request/);
});

test('failure admission binds packet, grant, Python argv and browser selection without happy reuse', async t => {
  const now = Date.parse(firstClock), argv = [...entryArgv.slice(0, -1), 'failure'];
  const invocation = {argv, cwd: process.cwd(), case: 'failure'};
  const context = await checkpointFixture(t, {context: {task14_15: {shipping: {case: 'failure'}}},
    grant: {case: 'failure', argv}});
  assert.doesNotThrow(() => requireTask15LiveWindow(context, now, invocation));
  assert.throws(() => requireTask15LiveWindow(context, now), /does not name this request/);
  assert.throws(() => requireTask15LiveWindow(context, now, {...invocation, case: 'happy'}), /argv\/browser case/);
  for (const [packetCase, grantCase] of [['happy', 'failure'], ['failure', 'happy']]) {
    const mismatch = await checkpointFixture(t, {context: {task14_15: {shipping: {case: packetCase}}},
      grant: {case: grantCase, argv}});
    assert.throws(() => requireTask15LiveWindow(mismatch, now, invocation), /case-bound grant/);
  }
  for (const caseName of [undefined, null, '', 'corpus', [], true]) {
    const invalid = await checkpointFixture(t, {context: {task14_15: {shipping: {case: caseName}}}});
    assert.throws(() => requireTask15LiveWindow(invalid, now), /explicit happy or failure/);
  }
});

test('case flags cannot be missing, duplicated or overridden even when their argv is granted', async t => {
  for (const argv of [[...entryArgv.slice(0, -1), 'failure'], [...entryArgv, '--case', 'happy'],
    [...entryArgv, '--case=failure'], entryArgv.slice(0, -2), entryArgv.slice(0, -1)]) {
    const context = await checkpointFixture(t, {grant: {argv}});
    assert.throws(() => requireTask15LiveWindow(context, Date.parse(firstClock),
      {argv, cwd: process.cwd(), case: 'happy'}), /argv\/browser case/);
  }
});

test('chart rows bind to actual GUI history panels of the accepted run, generation and side', () => {
  const panels = side => [{kind: 'card120', side, runId: 'run_1', generation: 2, retained: 3, thermalRetained: NaN},
    {kind: 'speedplot600', side, runId: 'run_1', generation: 2, retained: 3, thermalRetained: 0}];
  const legacy = {id: 'A', extended: null}, extended = {id: 'A', extended: {}};
  assert.deepEqual(expectedChartRow(161, 'run_1', 2, legacy, panels('A')),
    {available: 'true', reason: null, text: 'SpeedPlot 3 / 600 速度观察 · 0 / 600 温度观察 · km/h / °C · 5/10/20 s 显示窗'});
  assert.equal(expectedChartRow(770, 'run_1', 2, legacy, panels('A')).text, 'Card 3 / 120 GUI 观察 · km/h · 等间距趋势');
  const heated = panels('A').map(p => p.kind === 'speedplot600' ? {...p, thermalRetained: 3} : p);
  assert.equal(expectedChartRow(166, 'run_1', 2, extended, heated).text, 'SpeedPlot 3 / 600 速度观察 · 3 / 600 温度观察 · km/h / °C · 5/10/20 s 显示窗');
  assert.equal(expectedChartRow(166, 'run_1', 2, legacy, heated).reason, 'GUI history panel counts out of bounds');
  // An accepted side whose history panel is lost or belongs to another generation must still expect availability.
  for (const lost of [[], panels('B'), panels('A').map(p => ({...p, generation: 1}))])
    assert.deepEqual(expectedChartRow(165, 'run_1', 2, extended, lost), {available: 'true', text: null, reason: 'accepted side has no actual GUI history panel'});
  // A side absent from the accepted sample must stay unavailable even if a panel claims it.
  assert.deepEqual(expectedChartRow(161, 'run_1', 2, undefined, panels('B')), {available: 'false', text: null, reason: null});
});

test('browser zoom accelerators are raw Windows Ctrl key events that Chrome handles as browser zoom', () => {
  assert.deepEqual(browserZoomAcceleratorEvents('Control+='), [
    {type: 'rawKeyDown', modifiers: 2, key: '=', code: 'Equal', windowsVirtualKeyCode: 187, nativeVirtualKeyCode: 187},
    {type: 'keyUp', modifiers: 2, key: '=', code: 'Equal', windowsVirtualKeyCode: 187, nativeVirtualKeyCode: 187}]);
  assert.deepEqual(browserZoomAcceleratorEvents('Control+0').map(e => [e.type, e.windowsVirtualKeyCode, e.modifiers]), [['rawKeyDown', 48, 2], ['keyUp', 48, 2]]);
  assert.throws(() => browserZoomAcceleratorEvents('Control+-'), /registered browser zoom accelerator/);
});

test('staged observer JSON preserves signed zero without weakening original-response verification', () => {
  const raw = '{"brakeForceN":-0,"nested":[0,-0,{"value":-0}],"text":"-0","ordinary":1.25}',
    requestRaw = '{"value":-0}', original = {id:'b_fixture_1',route:'/api/v1/configurations',method:'POST',status:200,
      raw,bytes:Buffer.byteLength(raw),sha256:sha(raw),requestRaw,requestBytes:Buffer.byteLength(requestRaw)};
  const record = {shippingId:original.id,route:original.route,method:original.method,status:original.status,
    bodyDeferred:false,responseBodySha256:original.sha256,responseBodyBytes:original.bytes,
    response:JSON.parse(raw),body:JSON.parse(requestRaw)};
  const transferred = JSON.parse(stringifyEvidence([record]));
  assert.deepEqual(transferred,[record]);
  assert.ok(Object.is(transferred[0].response.brakeForceN,-0));
  assert.equal(Object.is(transferred[0].response.nested[0],-0),false);
  assert.equal(transferred[0].response.text,'-0');
  assert.deepEqual(verifyOriginalResponses(transferred,[original]),{verified:1,negativeDeliveries:0});
  assert.throws(() => verifyOriginalResponses(JSON.parse(JSON.stringify([record])),[original]));
  for(const changed of [
    {...record,responseBodySha256:'0'.repeat(64)},
    {...record,responseBodyBytes:original.bytes+1},
    {...record,response:{...record.response,ordinary:2}},
    {...record,body:{value:0}},
  ]) assert.throws(() => verifyOriginalResponses(JSON.parse(stringifyEvidence([changed])),[original]));
  const faultRaw = '{"brakeForceN":-0,"fault":"declared"}',
    fault = {id:original.id,raw:faultRaw,bytes:Buffer.byteLength(faultRaw),sha256:sha(faultRaw)};
  const negative = {...record,response:JSON.parse(faultRaw),responseBodySha256:fault.sha256,responseBodyBytes:fault.bytes};
  assert.deepEqual(verifyOriginalResponses(JSON.parse(stringifyEvidence([negative])),[original],[fault]),{verified:1,negativeDeliveries:1});
  assert.equal(stringifyEvidence({text:'{"x":-0}',nothing:null,flag:true}),JSON.stringify({text:'{"x":-0}',nothing:null,flag:true}));
});

test('artifact bindings use native absolute paths and exact bytes for Python identity checks', async t => {
  const directory=await mkdtemp(path.join(tmpdir(),'task15-artifact-binding-'));
  t.after(()=>rm(directory,{recursive:true,force:true}));
  const raw=Buffer.from('native evidence 汉字\n'),file=directory+'/artifact.json';
  await writeFile(file,raw);
  const binding=artifactBinding(file,raw);
  assert.deepEqual(binding,{path:path.join(directory,'artifact.json'),sha256:sha(raw),bytes:raw.length});
  assert.equal(path.isAbsolute(binding.path),true);
  assert.deepEqual(artifactBinding(directory+'/./artifact.json',raw),binding);
  assert.notEqual(artifactBinding(file,Buffer.from('changed')).sha256,binding.sha256);
  assert.notEqual(artifactBinding(file,Buffer.from('changed')).bytes,binding.bytes);
});
