import fs from 'node:fs';
import crypto from 'node:crypto';
process.env.TASK15_ADAPTER_SOURCE_UNIT = '1';
process.env.TASK14_15_ROOT = 'C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench';
const base = 'C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench/.omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z/ui/revision-03';
const adapter = await import('file:///C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench/.omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z/ui/revision-03/corrections-01/candidate/workbench/tests/native-ui-integration.browser.test.mjs');
const { verifyDomainLedger, recordShippingObservation, sourceLeaseClock, verifyToolBinding, verifyDownloadMetric, validateSourceGate } = adapter;
const sha = value => crypto.createHash('sha256').update(value).digest('hex');
const rows = JSON.parse(fs.readFileSync('C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench/.omo/evidence/three-qt-full/core-20261102T065702Z/task-15/original-row-scope.json', 'utf8')).rows;
const fixturePath = base + '/review/blanket-fixture.json';
const fixture = Buffer.from(JSON.stringify({ id: 'blanket', domain: 'happy', feature: 'blanket', source: [], scenarios: [], assertionNames: [] }));
fs.writeFileSync(fixturePath, fixture);
const assertions = [];
const slots = [];
for (const row of rows) {
  for (const domain of ['happy', ...row.rejectionDomains]) {
    const name = row.id + ': ' + domain + ' blanket fixture';
    assertions.push({ name, passed: true, observed: 1, expected: 1, boundary: { rowId: row.id, runId: 'r', generation: 1, acceptedStep: 0, domain } });
    slots.push({ id: row.id, domain, passed: true, scenario: 'blanket', invocation: 'blanket', binaryObservable: { fixture: true }, assertionNames: [name], artifact: { path: fixturePath, sha256: sha(fixture), bytes: fixture.length } });
  }
}
const artifacts = new Map([[fixturePath, fixture]]);
const result = { scope: 'targeted static recheck of registered r2 findings', fixtureBlanketRejected: false, semanticDedup: [], clock: {}, toolBinding: {}, downloads: {}, sourceGate: {} };
try { verifyDomainLedger(rows, slots, assertions, artifacts); } catch (error) { result.fixtureBlanketRejected = true; result.fixtureRejection = error.message.slice(0, 300); }
const state = { entries: [], incomplete: null, bytes: 0, identityBytes: 0, lastIdentity: null, maxCount: 2048, maxBytes: 8 * 1024 * 1024 };
const entry = { runId: 'r', generation: 1, step: 1, state: 'paused', sides: [{ id: 'A', motion: { timeS: 1 } }] };
const channels = { runId: 'r', generation: 1, sides: [{ id: 'A', motion: { timeS: 1 }, powertrain: 'combustion' }] };
result.semanticDedup.push(recordShippingObservation(state, entry, channels));
result.semanticDedup.push(recordShippingObservation(state, entry, channels));
result.semanticDedup.push(recordShippingObservation(state, { ...entry, state: 'running' }, channels));
result.semanticDedup.push(recordShippingObservation(state, entry, { ...channels, sides: [{ ...channels.sides[0], motion: { timeS: 2 } }] }));
const clockContext = { firstClock: '2026-11-03T09:14:37.158Z', deadline: '2026-11-03T13:14:37.158Z' };
result.clock.current = sourceLeaseClock({ task: 15, shipping: true, context: clockContext, env: {} });
try { sourceLeaseClock({ task: 15, shipping: true, context: clockContext, env: { TASK15_OPENED_AT: '2026-11-02T08:21:37.711Z' } }); result.clock.oldRejected = false; } catch (error) { result.clock.oldRejected = true; result.clock.oldMessage = error.message; }
const toolBytes = Buffer.from('exe');
try { verifyToolBinding({ path: 'C:/x/rtk.CMD', bytes: toolBytes.length, sha256: sha(toolBytes) }, 'C:/x/rtk.CMD', toolBytes); result.toolBinding.cmdRejected = false; } catch (error) { result.toolBinding.cmdRejected = true; }
result.toolBinding.exeAccepted = verifyToolBinding({ path: 'C:/x/rtk.exe', bytes: toolBytes.length, sha256: sha(toolBytes) }, 'C:/x/rtk.exe', toolBytes);
const downloads = []; const starts = []; const progress = new Map();
for (let i = 0; i < 3; i += 1) {
  const types = ['csv', 'manifest', 'receipt'];
  const descriptors = types.map(type => ({ artifactId: 'export_' + i + '_' + type, sha256: sha(Buffer.from(type)), bytes: Buffer.byteLength(type) }));
  const files = descriptors.map((descriptor, j) => {
    const guid = 'guid-' + i + '-' + j; const event = { guid, suggestedFilename: descriptor.artifactId + '.out' };
    starts.push(event); progress.set(guid, { guid, state: 'completed' });
    return { descriptor, savedSha256: descriptor.sha256, savedBytes: descriptor.bytes, browserEvent: event, progress: progress.get(guid), suggestedFilename: event.suggestedFilename };
  });
  downloads.push({ receipt: { runId: 'run', exportId: 'export-' + i, generation: 1, sideId: 'A', acceptedStep: 1, artifacts: descriptors }, files });
}
result.downloads.metric = verifyDownloadMetric(downloads, starts, progress);
try { verifyDownloadMetric(downloads, starts.slice(0, 3), progress); result.downloads.shortRejected = false; } catch (error) { result.downloads.shortRejected = true; }
const names = ['tools/three_qa.py', 'tools/three_qa_native_ui.py', 'workbench/tests/native-ui-integration.browser.test.mjs'];
const sources = Object.fromEntries(names.map((name, i) => [name, String(i + 1).repeat(64)]));
const gate = { verdict: 'SOURCE_APPROVE', acceptedSources: sources };
result.sourceGate.valid = validateSourceGate({ candidate: { sources } }, gate);
try { validateSourceGate({ candidate: { sources } }, { ...gate, acceptedSources: { ...sources, extra: 'f'.repeat(64) } }); result.sourceGate.extraRejected = false; } catch (error) { result.sourceGate.extraRejected = true; }
fs.writeFileSync(base + '/review/TARGETED_VALIDATION.json', JSON.stringify(result, null, 2) + '\n');
process.stdout.write(JSON.stringify(result) + '\n');
