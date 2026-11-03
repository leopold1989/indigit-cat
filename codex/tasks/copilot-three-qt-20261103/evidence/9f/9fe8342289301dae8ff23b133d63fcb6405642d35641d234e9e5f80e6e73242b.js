const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { DatabaseSync } = require('node:sqlite');

const root = path.resolve(__dirname, '../../../../../../');
const evidence = path.join(root, '.omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z/http');
const raw = path.join(root, '.omo/build/native-signed-zero-20261103/proof/http-remaining-001');
const workerPath = path.join(root, '.omo/build/native-signed-zero-20261103/vehicle_workbench_worker.exe');
const testPath = path.join(root, 'tests/workbench_service/test_native_export_http.py');
const workerSha = '98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a';
const testSha = '8da9fa6a5826fd376177a90c96b1f8f6c70ed0bd3f61110ca4ce05d9f39e31e0';
const expected = [
  ['legacy_grade', '01', 1, 1], ['extended_flat', '02', 1, 1],
  ['extended_grade', '03', 1, 1], ['dynamic_bsfc', '04', 2, 1],
  ['dynamic_rate', '05', 2, 1], ['mapped_history', '06', 0, 2],
  ['files_recovery', '07', 1, 2], ['lost_ack', '08', 1, 2],
  ['corrupt_recovery', '09', 1, 2], ['reset_cache', '10', 1, 2]
];
const failures = [];
const checks = [];
const check = (id, ok, detail = '') => {
  checks.push({ id, ok: Boolean(ok), detail });
  if (!ok) failures.push({ id, detail });
};
const read = (file) => fs.readFileSync(file);
const text = (file) => fs.readFileSync(file, 'utf8');
const json = (file) => JSON.parse(text(file));
const buf = (value) => value == null ? null : Buffer.isBuffer(value) ? value : Buffer.from(value);
const sha = (value) => crypto.createHash('sha256').update(buf(value)).digest('hex');
const same = (a, b) => (a == null && b == null) || (a != null && b != null && Buffer.compare(buf(a), buf(b)) === 0);
const all = (dir) => fs.readdirSync(dir, { withFileTypes: true });
const recursiveFiles = (dir) => all(dir).flatMap((entry) => {
  const file = path.join(dir, entry.name);
  return entry.isDirectory() ? recursiveFiles(file) : [file];
});
const canonical = (value) => {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map((k) => [k, canonical(value[k])]));
  return value;
};
const encoded = (value) => Buffer.from(JSON.stringify(canonical(value)) + '\n', 'utf8');

const handoff = json(path.join(evidence, 'FINAL_RUNTIME_HANDOFF.json'));
const lease = json(path.join(evidence, 'LEASE_YIELD_READY.json'));
const actual = json(path.join(evidence, 'ACTUAL_HTTP_EVIDENCE.json'));
const adversarial = json(path.join(evidence, 'ACTUAL_ADVERSARIAL_EVIDENCE.json'));
const pins = json(path.join(evidence, 'FINAL_SOURCE_PINS_UNCHANGED.json'));
const manifest = json(path.join(evidence, 'RAW_ARTIFACTS_SHA256.json'));
const closure = json(path.join(evidence, 'FINAL_CLOSURE_INDEX.json'));
const grant = json(path.join(evidence, 'parent-grant-15-http-remaining-001.json'));

check('packet_hash_binding', [handoff.packetSha256, lease.packetSha256, actual.packetSha256, grant.packetSha256].every((x) => x === handoff.packetSha256));
check('source_gate_approve', json(path.join(evidence, 'review-attempt02/adversarial-verify.json')).status === 'SOURCE_APPROVE');
check('worker_hash', fs.existsSync(workerPath) && sha(read(workerPath)) === workerSha, workerPath);
check('test_hash', fs.existsSync(testPath) && sha(read(testPath)) === testSha, testPath);

let rawBad = [];
for (const entry of manifest.artifacts) {
  if (!path.resolve(entry.path).startsWith(raw) || !fs.existsSync(entry.path)) rawBad.push(entry.path);
  else if (fs.statSync(entry.path).size !== entry.bytes || sha(read(entry.path)) !== entry.sha256) rawBad.push(entry.path);
}
check('raw_manifest_427', manifest.artifacts.length === 427 && rawBad.length === 0, `${manifest.artifacts.length} entries; ${rawBad.length} bad`);
let pinBad = [];
for (const row of pins.rows) {
  if (!fs.existsSync(row.path) || sha(read(row.path)) !== row.expectedSha256 || row.actualSha256 !== row.expectedSha256) pinBad.push(row.path);
}
check('source_pins_211', pins.rows.length === 211 && pinBad.length === 0, `${pins.rows.length} pins; ${pinBad.length} bad`);

const commandReceipts = all(raw).filter((e) => e.isFile() && e.name.endsWith('.process.json')).map((e) => json(path.join(raw, e.name)));
const batch = json(path.join(raw, 'batch.json'));
check('ten_outer_jobs', commandReceipts.length === 10 && batch.commands.length === 10);
check('serial_one_attempt', lease.oneAttempt === true && lease.automaticRetry === false && batch.automaticRetry === false && handoff.executionTime.oneAttempt === true);
let priorEnd = null;
for (const job of batch.commands) {
  check(`outer_job_${job.scenario}`, job.assignedBeforeResume && job.exitCode === 0 && job.unexpectedDescendants === 0 && job.activeAfterCleanup === 0 && job.cleanupConfirmed && (priorEnd == null || Date.parse(job.startedUtc) >= priorEnd));
  priorEnd = Date.parse(job.endedUtc);
}

const nativeFacts = [];
const serviceFacts = [];
let httpTotal = 0;
let cliTotal = 0;
let nackTotal = 0;
for (const [scenario, number, nativeExpected, serviceExpected] of expected) {
  const caseRoot = path.join(raw, number);
  const dirs = all(caseRoot).filter((e) => e.isDirectory());
  check(`${scenario}_single_run_dir`, dirs.length === 1);
  const caseDir = path.join(caseRoot, dirs[0].name);
  const result = json(path.join(caseRoot, 'result.json'));
  const counts = json(path.join(caseDir, 'launch-counts.json'));
  const process = json(path.join(raw, `${scenario}.process.json`));
  const unit = text(path.join(caseRoot, 'unittest.txt'));
  check(`${scenario}_test_count`, result.scenario === scenario && result.testsRun === 1 && result.passed && result.failures === 0 && result.errors === 0 && result.skipped === 0 && /Ran 1 test/.test(unit) && /\bOK\b/.test(unit));
  check(`${scenario}_counts`, counts.observedNativeJournalRoots.length === nativeExpected && counts.observedServiceProcesses === serviceExpected && counts.cliSolvers === 0 && process.nativeChildrenBudget === nativeExpected && process.cleanupConfirmed && process.exitCode === 0 && process.unexpectedDescendants === 0 && process.activeAfterCleanup === 0);
  cliTotal += counts.cliSolvers;

  const assertionRows = json(path.join(caseDir, 'assertions.json'));
  check(`${scenario}_all_assertions`, assertionRows.length > 0 && assertionRows.every((row) => row.passed && row.actual === row.expected));
  const responseFiles = all(caseDir).filter((e) => /^http-\d+\.response\.json$/.test(e.name)).map((e) => path.join(caseDir, e.name));
  httpTotal += responseFiles.length;
  const responses = responseFiles.map((file) => ({ file, value: json(file) }));
  const caseEvidence = actual.cases.find((c) => c.scenario === scenario);
  const statusCounts = responses.reduce((out, row) => (out[row.value.status] = (out[row.value.status] || 0) + 1, out), {});
  check(`${scenario}_http_count`, responses.length === caseEvidence.httpResponses && JSON.stringify(statusCounts) === JSON.stringify(caseEvidence.statusCounts), `${responses.length} responses`);
  for (const expectedError of caseEvidence.expectedErrorResponses) {
    const response = json(expectedError.artifact);
    const body = JSON.parse(response.body);
    check(`${scenario}_typed_${expectedError.code}`, response.status === expectedError.status && body.error?.code === expectedError.code && body.error?.pointer === expectedError.pointer, expectedError.artifact);
  }
  const bodies = responses.map((row) => JSON.parse(row.value.body));
  const reconciliation = bodies.find((body) => body.kind === 'exportReconciliation');
  if (scenario === 'files_recovery') check('files_recovery_reconcile_typed', reconciliation?.nativeLaunched === false && reconciliation.reconciledBatches === 1 && reconciliation.unresolved.length === 0);
  if (scenario === 'lost_ack') check('lost_ack_reconcile_unresolved', reconciliation?.nativeLaunched === false && reconciliation.reconciledBatches === 0 && reconciliation.unresolved.length === 1 && reconciliation.unresolved[0].reason === 'native-origin-byte-mismatch');
  if (scenario === 'corrupt_recovery') check('corrupt_recovery_reconcile_unknown', reconciliation?.nativeLaunched === false && reconciliation.reconciledBatches === 1);
  if (scenario === 'reset_cache') check('reset_cache_generation2_ready', bodies.some((body) => body.state === 'ready' && body.status?.generation === 2));

  const serviceDirs = all(caseDir).filter((e) => e.isDirectory() && /^process-\d+$/.test(e.name)).map((e) => path.join(caseDir, e.name));
  const closureRows = text(path.join(caseDir, 'service-closures.ndjson')).trim().split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line));
  check(`${scenario}_service_count`, serviceDirs.length === serviceExpected && closureRows.length === serviceExpected);
  for (const serviceDir of serviceDirs) {
    const cleanup = json(path.join(serviceDir, 'cleanup.json'));
    check(`${scenario}_service_${path.basename(serviceDir)}`, cleanup.exitCode === 0 && cleanup.rootExitConfirmed && cleanup.portClosed && cleanup.tokenRemoved && cleanup.databaseRenameAfterExit);
    serviceFacts.push({ scenario, cleanup });
  }
  const storeCleanup = json(path.join(caseDir, 'store', 'service-cleanup.json'));
  check(`${scenario}_store_cleanup`, storeCleanup.activeRun === null && storeCleanup.ownerJoined === true && storeCleanup.modelCalls === 0);
  const allStoreFiles = recursiveFiles(path.join(caseDir, 'store'));
  check(`${scenario}_db_wal_clean`, allStoreFiles.filter((file) => file.endsWith('-wal')).every((file) => fs.statSync(file).size === 0));
  const caseNacks = allStoreFiles.filter((file) => file.endsWith('.NACK'));
  nackTotal += caseNacks.length;
  if (scenario === 'lost_ack') {
    const lost = json(path.join(caseDir, 'store', 'run_8849d02c8deb4e889e76bdb967d1f579', 'native', 'injected-lost-ack.json'));
    check('lost_ack_no_nack', caseNacks.length === 0 && lost.protocol === 'workbench-worker-v2' && lost.durable === false && lost.pendingSamples === 0);
  }
  if (scenario === 'files_recovery' || scenario === 'corrupt_recovery') {
    check(`${scenario}_injected_stage`, json(path.join(caseDir, 'store', 'injected-checkpoint.json')).stage === 'export_after_files');
  }

  const nativeFiles = allStoreFiles.filter((file) => path.basename(file) === 'app-server.process.json');
  check(`${scenario}_native_process_count`, nativeFiles.length === nativeExpected);
  for (const file of nativeFiles) {
    const native = json(file);
    const conhost = native.controlledIdentities?.find((item) => /conhost\.exe$/i.test(item.executable));
    const worker = native.controlledIdentities?.find((item) => /\.exe$/i.test(item.executable) && !/conhost\.exe$/i.test(item.executable));
    const expectedExit = ['files_recovery', 'lost_ack', 'corrupt_recovery'].includes(scenario) ? { code: 2, error: 'recording_failed' } : scenario === 'reset_cache' ? { code: 2, error: 'cancelled' } : { code: 0, error: null };
    check(`${scenario}_native_${native.pid}`, native.nativeExitCode === expectedExit.code && native.primaryErrorCode === expectedExit.error && native.cleanupConfirmed && native.cleanupInformationUnknown === false && native.activeAfterCleanup === 0 && native.rootExitConfirmed && native.registeredHandleCount === 8 && native.registeredHandlesClosed === 8 && native.assignedBeforeResume && native.jobObjectName && worker?.exitConfirmed && worker.executableHash === workerSha && conhost?.exitConfirmed);
    nativeFacts.push({ scenario, admission: /\\configurations\\/.test(file), pid: native.pid, handles: native.registeredHandlesClosed, conhost: Boolean(conhost) });
  }

  const publicDbPath = path.join(caseDir, 'store', 'workbench-records-v1.sqlite3');
  const publicDb = new DatabaseSync(publicDbPath, { readOnly: true });
  check(`${scenario}_db_integrity`, publicDb.prepare('PRAGMA integrity_check').get().integrity_check === 'ok');
  const runs = publicDb.prepare('SELECT * FROM runs ORDER BY generation').all();
  const jobs = publicDb.prepare('SELECT * FROM application_jobs ORDER BY rowid').all();
  const exports = publicDb.prepare('SELECT * FROM recording_exports ORDER BY rowid').all();
  const intents = publicDb.prepare('SELECT * FROM recording_export_intents ORDER BY rowid').all();
  const expectedJob = ['files_recovery', 'lost_ack', 'corrupt_recovery', 'reset_cache'].includes(scenario) ? 'unknown' : 'completed';
  check(`${scenario}_typed_job`, jobs.length === 1 && jobs[0].state === expectedJob, jobs.map((j) => j.state).join(','));
  if (scenario === 'dynamic_bsfc' || scenario === 'dynamic_rate') check(`${scenario}_completed_150`, jobs[0].state === 'completed' && runs[0].confirmed === 150 && runs[0].committed === 150);
  if (scenario === 'mapped_history') check('mapped_history_zero_native_negative', nativeExpected === 0 && nativeFiles.length === 0 && responses.filter((r) => r.value.status === 422).length === 3);
  if (scenario === 'lost_ack') check('lost_ack_pending_unknown', runs.length === 1 && runs[0].confirmed == null && runs[0].pending != null && exports.length === 0 && intents.length === 0);
  if (scenario === 'corrupt_recovery') check('corrupt_recovery_unknown_not_promoted', exports.length === 0 && intents.length === 1 && intents[0].state === 'unknown' && intents[0].response == null);
  if (scenario === 'reset_cache') check('reset_two_generations', runs.length === 2 && runs[0].generation === 1 && runs[1].generation === 2 && exports.length === 1 && exports[0].generation === 1);

  const supplements = new Map();
  let privateBatchTotal = 0;
  const ackPaths = new Set();
  for (const run of runs) {
    const runStore = path.join(caseDir, 'store', run.run);
    const privatePath = path.join(runStore, 'recording-v2', 'recording-v2.sqlite3');
    const privateDb = new DatabaseSync(privatePath, { readOnly: true });
    check(`${scenario}_private_integrity_${run.generation}`, privateDb.prepare('PRAGMA integrity_check').get().integrity_check === 'ok');
    const input = privateDb.prepare('SELECT raw FROM inputs WHERE run=? AND generation=?').get(run.run, run.generation);
    const publicBatches = publicDb.prepare('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first').all(run.run, run.generation);
    const privateBatches = privateDb.prepare('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first').all(run.run, run.generation);
    privateBatchTotal += privateBatches.length;
    check(`${scenario}_batch_count_${run.generation}`, publicBatches.length === privateBatches.length);
    check(`${scenario}_input_original_${run.generation}`, input && same(input.raw, run.raw));
    const wirePath = path.join(runStore, 'native', 'stdout.ndjson');
    if (!fs.existsSync(wirePath)) {
      check('mapped_history_seeded_negative_store', scenario === 'mapped_history' && nativeExpected === 0);
      privateDb.close();
      continue;
    }
    const wire = text(wirePath).split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line));
    const storeAckPath = path.join(runStore, 'native', 'store-ack.ndjson');
    const storeAcks = fs.existsSync(storeAckPath) ? text(storeAckPath).split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line)) : [];
    if (fs.existsSync(storeAckPath)) ackPaths.add(storeAckPath);
    const runSupplements = [];
    let previous = sha(run.canonical);
    for (const [index, left] of publicBatches.entries()) {
      const right = privateBatches[index];
      check(`${scenario}_ack_ledger_${run.generation}_${left.first}`, right && left.first === right.first && left.last === right.last && same(left.raw, right.B) && same(left.payload, right.P) && same(left.ack, right.ACK) && left.confirmed === right.confirmed);
      const nb = JSON.parse(buf(right.NB).toString('utf8'));
      const ack = JSON.parse(buf(right.ACK).toString('utf8'));
      const nack = right.NACK == null ? null : JSON.parse(buf(right.NACK).toString('utf8'));
      const supplement = JSON.parse(buf(right.S).toString('utf8'));
      const genDir = path.join(runStore, 'recording-v2', run.run, String(run.generation));
      for (const [label, expectedBytes] of Object.entries({ B: right.B, P: right.P, ACK: right.ACK, NB: right.NB, S: right.S })) {
        const file = path.join(genDir, `${nb.batchSequence}.${label}`);
        check(`${scenario}_original_${label}_${nb.batchSequence}`, fs.existsSync(file) && same(read(file), expectedBytes));
      }
      if (nack) check(`${scenario}_original_NACK_${nb.batchSequence}`, same(read(path.join(genDir, `${nb.batchSequence}.NACK`)), right.NACK));
      check(`${scenario}_payload_bind_${nb.batchSequence}`, Buffer.from(nb.samplesJson, 'utf8').equals(buf(right.P)) && nb.payloadSha256 === sha(right.P) && supplement.payloadSha256 === sha(right.P));
      check(`${scenario}_supplement_bind_${nb.batchSequence}`, scenario === 'lost_ack' ? nack == null && supplement.payloadSha256 === sha(right.P) : nack && nack.recordingSha256 === sha(right.S) && nack.protocol === 'workbench-worker-v2' && nack.generation === run.generation && nack.acceptedStep === left.last && nack.acknowledgedBatch === nb.batchSequence);
      const pages = wire.filter((message) => message.kind === 'recording' && message.batchSequence === nb.batchSequence);
      check(`${scenario}_supplement_pages_${nb.batchSequence}`, pages.length > 0 && Buffer.concat(pages.map((message) => Buffer.from(message.dataHex, 'hex'))).equals(buf(right.S)));
      const pair = storeAcks.find((row) => row.nativeAck?.acknowledgedBatch === nb.batchSequence);
      check(`${scenario}_public_private_ack_${nb.batchSequence}`, scenario === 'lost_ack' ? pair == null : pair && JSON.stringify(pair.publicAck) === JSON.stringify(ack) && JSON.stringify(pair.nativeAck) === JSON.stringify(nack) && pair.batchSha256 === ack.batchSha256 && pair.nativePayloadSha256 === nb.payloadSha256);
      previous = sha(encoded({ previous, batchSha256: sha(left.canonical), payloadSha256: sha(left.payload) }));
      check(`${scenario}_journal_chain_${nb.batchSequence}`, ack.journalSha256 === previous && ack.durable === true);
      runSupplements.push(supplement);
    }
    check(`${scenario}_run_journal_${run.generation}`, scenario === 'lost_ack' ? /^[0-9a-f]{64}$/.test(run.journal) && run.confirmed == null : run.journal === previous && (publicBatches.length === 0 || run.confirmed === publicBatches.at(-1).last));
    supplements.set(run.generation, runSupplements);
    privateDb.close();
  }
  const pairedAckTotal = [...ackPaths].reduce((sum, file) => sum + text(file).split(/\r?\n/).filter(Boolean).length, 0);
  check(`${scenario}_ack_pairing_presence`, ['lost_ack', 'mapped_history'].includes(scenario) ? pairedAckTotal === 0 : pairedAckTotal === privateBatchTotal);

  for (const exported of scenario === 'mapped_history' ? [] : exports) {
    const apiReceipt = JSON.parse(buf(exported.receipt).toString('utf8'));
    const slug = `export_${apiReceipt.exportId}`;
    const csvDownload = path.join(caseDir, `${slug}_csv.download`);
    const manifestDownload = path.join(caseDir, `${slug}_manifest.download`);
    const receiptDownload = path.join(caseDir, `${slug}_receipt.download`);
    const exportDir = path.join(caseDir, 'store', exported.run, 'recording-v2', 'exports', apiReceipt.exportId);
    const csvStore = path.join(exportDir, 'A.csv');
    const manifestStore = path.join(exportDir, 'A.csv.manifest.json');
    const receiptStore = path.join(exportDir, 'export-receipt.json');
    const downloadFiles = [csvDownload, manifestDownload, receiptDownload];
    const storeFiles = [csvStore, manifestStore, receiptStore];
    const hasDownloads = downloadFiles.every((file) => fs.existsSync(file));
    check(`${scenario}_download_presence`, scenario === 'reset_cache' ? !hasDownloads : hasDownloads);
    check(`${scenario}_store_export_presence`, storeFiles.every((file) => fs.existsSync(file)));
    if (!storeFiles.every((file) => fs.existsSync(file))) continue;
    const csv = hasDownloads ? read(csvDownload) : read(csvStore);
    const manifestBytes = hasDownloads ? read(manifestDownload) : read(manifestStore);
    const receiptBytes = hasDownloads ? read(receiptDownload) : read(receiptStore);
    const fileReceipt = JSON.parse(receiptBytes.toString('utf8'));
    const manifestJson = JSON.parse(manifestBytes.toString('utf8'));
    if (hasDownloads) check(`${scenario}_download_store_equal`, csv.equals(read(csvStore)) && manifestBytes.equals(read(manifestStore)) && receiptBytes.equals(read(receiptStore)));
    check(`${scenario}_receipt_hashes`, sha(csv) === fileReceipt.csvSha256 && csv.length === fileReceipt.csvBytes && sha(manifestBytes) === fileReceipt.manifestSha256 && manifestJson.csv_sha256 === sha(csv) && manifestJson.csv_bytes === csv.length);
    check(`${scenario}_receipt_completeness`, apiReceipt.completeness === fileReceipt.completeness);
    const genSupplements = supplements.get(exported.generation) || [];
    if (genSupplements.length) {
      const sourceCsv = genSupplements[0].sides[0].header + genSupplements.flatMap((supplement) => supplement.sides[0].rows).join('');
      check(`${scenario}_csv_native_source`, Buffer.from(sourceCsv, 'utf8').equals(csv));
    }
    for (const ref of apiReceipt.artifacts) {
      const pages = responses.map((r) => JSON.parse(r.value.body)).filter((body) => body.kind === 'nativeExportPage' && body.artifactId === ref.artifactId).sort((a, b) => a.offset - b.offset);
      const reassembled = Buffer.concat(pages.map((page) => Buffer.from(page.data, 'base64')));
      const downloaded = ref.artifactId.endsWith('_csv') ? csv : ref.artifactId.endsWith('_manifest') ? manifestBytes : receiptBytes;
      check(`${scenario}_paged_${ref.artifactId}`, scenario === 'reset_cache' ? pages.length === 0 : pages.length > 0 && pages.every((page) => page.sha256 === ref.sha256 && page.totalBytes === ref.bytes) && reassembled.equals(downloaded) && sha(downloaded) === ref.sha256);
    }
    const receiptBodies = responses.map((r) => JSON.parse(r.value.body)).filter((body) => body.kind === 'nativeExportReceipt' && body.exportId === apiReceipt.exportId);
    const expectedReceiptCount = adversarial.cases.find((c) => c.scenario === scenario).identicalExportReceiptResponses;
    check(`${scenario}_receipt_responses`, receiptBodies.length === expectedReceiptCount && receiptBodies.every((body) => JSON.stringify(canonical(body)) === JSON.stringify(canonical(apiReceipt))));
    if (scenario === 'dynamic_bsfc' || scenario === 'dynamic_rate') {
      const lastSupplement = genSupplements.at(-1);
      check(`${scenario}_fuel_completed`, manifestJson.execution_status === 'completed' && fileReceipt.completeness === 'complete' && lastSupplement.sides[0].acceptedStatuses.includes('completed'));
    }
  }

  if (scenario === 'legacy_grade' || scenario === 'extended_flat' || scenario === 'extended_grade' || scenario === 'dynamic_bsfc' || scenario === 'dynamic_rate') {
    check(`${scenario}_complete_export`, exports.length === 1 && JSON.parse(buf(exports[0].receipt).toString('utf8')).completeness === 'complete' && intents.length === 2 && intents.every((row) => row.state === 'ready'));
  }
  if (scenario === 'files_recovery') check('files_recovery_partial_explicit', exports.length === 1 && JSON.parse(buf(exports[0].receipt).toString('utf8')).completeness === 'partial' && intents.length === 1 && intents[0].state === 'ready');
  if (scenario === 'reset_cache') check('reset_partial_receipt_retained', JSON.parse(buf(exports[0].receipt).toString('utf8')).generation === 1 && JSON.parse(buf(exports[0].receipt).toString('utf8')).completeness === 'partial');
  publicDb.close();
}

const conhostPath = 'C:/Windows/System32/conhost.exe';
check('conhost_identity_hash', fs.existsSync(conhostPath) && sha(read(conhostPath)) === 'c86146188b78e484f32cc29e2331689659943b47689a85570342044f499938ac');
check('totals_cases_http', actual.cases.length === 10 && httpTotal === 372 && lease.completedCases === 10);
check('totals_native_services_cli', nativeFacts.length === 11 && serviceFacts.length === 15 && cliTotal === 0 && nativeFacts.filter((row) => row.admission).length === 2 && nativeFacts.filter((row) => !row.admission).length === 9);
check('closure_index_counts', closure.services.length === 15 && closure.native.length === 11 && closure.allServiceExit0 && closure.allServicePortsClosed && closure.allServiceTokensRemoved && closure.allServiceDbRenameAfterExit && closure.allNativeRootsRegistered && closure.allNativeActiveAfterCleanup0 && closure.allCaseJobActiveAfterCleanup0);
check('all_native_cleanup', nativeFacts.every((row) => row.handles === 8 && row.conhost));
check('all_services_cleanup', serviceFacts.every((row) => row.cleanup.exitCode === 0 && row.cleanup.rootExitConfirmed && row.cleanup.portClosed && row.cleanup.tokenRemoved && row.cleanup.databaseRenameAfterExit));
const core = json(path.join(root, '.omo/ulw-execute/three-qt-complete-physics-platform-20261031/checkpoints/core-20261102T065702Z/native-resource-lease.json'));
check('grant_consumed_core_available', grant.consumed === true && core.status === 'available' && core.owner == null && core.priorOwner === '15-http-remaining-001');
check('scope_boundary', handoff.preservedBoundaries.scientificStatus === 'unvalidated' && handoff.preservedBoundaries.wholeTask15Complete === false && handoff.preservedBoundaries.extraTestsOrNativeRuns === 0);

process.stdout.write(JSON.stringify({
  recommendation: failures.length === 0 ? 'CONFIRMED' : 'REJECT',
  checks: checks.length,
  passed: checks.filter((row) => row.ok).length,
  failed: failures.length,
  failures,
  totals: { cases: actual.cases.length, httpResponses: httpTotal, native: nativeFacts.length, admission: nativeFacts.filter((row) => row.admission).length, simulation: nativeFacts.filter((row) => !row.admission).length, services: serviceFacts.length, cliSolvers: cliTotal, nackFiles: nackTotal },
  workerSha256: sha(read(workerPath)),
  testSha256: sha(read(testPath))
}, null, 2));
