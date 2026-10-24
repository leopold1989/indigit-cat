import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, renameSync, statSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';

const project = realpathSync(process.cwd());
const evidence = resolve(process.argv[2] ?? '.omo/evidence/prototype-product-ten-rounds-20261023/r9/root-cli-attempt-1');
if (existsSync(evidence)) throw new Error('Evidence output must be new');
mkdirSync(evidence, { recursive: true });
const ownedParent = realpathSync('C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ');
const owned = mkdtempSync(join(ownedParent, 'r9-root-'));
const python = 'C:/Python312/python.exe';
const solver = 'C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/build/ten-rounds-baseline/vehicle_cli.exe';
const sdk = 'C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools';
const original = join(project, '.omo/evidence/prototype-product-ten-rounds-20261023/r8/report/root-windows-copies');
const hash = file => createHash('sha256').update(readFileSync(file)).digest('hex');
const check = (condition, reason) => { if (!condition) throw new Error(reason); };
const receipt = { started: new Date().toISOString(), project, ownedParent, owned, evidence, commands: [], checks: [], bundles: [], junctions: [], passed: false };
const record = (label, pass, detail) => { receipt.checks.push({ label, pass, detail }); check(pass, label); };
function tree(root, prefix = '') {
  const entries = {};
  for (const item of readdirSync(root, { withFileTypes: true }).sort((a,b) => a.name.localeCompare(b.name))) {
    const path = join(root, item.name), key = prefix + item.name, stat = lstatSync(path);
    check(!stat.isSymbolicLink(), 'Tree snapshot must not follow links');
    if (stat.isDirectory()) { entries[key + '/'] = { directory: true }; Object.assign(entries, tree(path, key + '/')); }
    else { check(stat.isFile(), 'Only regular files in fixture'); entries[key] = { bytes: stat.size, sha256: hash(path) }; }
  }
  return entries;
}
function unchanged(root, before, label) { record(label, JSON.stringify(tree(root)) === JSON.stringify(before), { root }); }
function assertOwned(path) {
  const parent = realpathSync(dirname(path));
  check(parent === owned || parent.startsWith(owned + sep), 'Target parent outside newly owned QA root');
  check(!lstatSync(parent).isSymbolicLink(), 'Target parent is a link');
  return path;
}
function freshCopy(name, source) {
  const target = join(owned, name);
  check(!existsSync(target), 'Copy target already exists');
  cpSync(source, target, { recursive: true, errorOnExist: true, force: false });
  return target;
}
function json(path, value) { writeFileSync(path, JSON.stringify(value, null, 2) + '\n', { flag: 'wx' }); }
function rights(study, name, modify = value => value) {
  const files = tree(study);
  const metadata = new Set(['bundle.json', 'bundle-rights.json', 'RECONSTRUCT.txt']);
  const grant = { redistribution: 'granted', basis: 'original_content', authority: 'Project operator: self-authored synthetic QA definitions, generated outputs and report metadata', terms: 'Permission for local study verification and redistribution of these exact synthetic QA artifacts; not a third-party license or independent legal attestation.' };
  const value = { schema: 'longitudinal-design-rights-1', study_identity: JSON.parse(readFileSync(join(study, 'execution.json'), 'utf8')).study_identity, operator: 'indigit-cat root acceptance operator', metadata_rights: grant, artifacts: Object.entries(files).filter(([path, fact]) => !fact.directory && !metadata.has(path)).map(([path, fact]) => ({ path, size_bytes: fact.bytes, sha256: fact.sha256, ...grant })) };
  const path = join(owned, name + '-rights.json');
  json(path, modify(value));
  return path;
}
function invoke(label, args, expected, options = {}) {
  const env = { ...process.env, PYTHONDONTWRITEBYTECODE: '1', PYTHONIOENCODING: 'utf-8', PYTHONPATH: project, TMP: owned, TEMP: owned, TMPDIR: owned };
  env.PATH = options.noTools ? '' : sdk + '/qt/Tools/mingw1310_64/bin;' + sdk + '/qt/6.8.3/mingw_64/bin;' + (process.env.PATH ?? '');
  const argv = ['-m', 'tools.design_study', ...args];
  const r = spawnSync(python, argv, { cwd: options.cwd ?? project, env, windowsHide: true, encoding: 'utf8', timeout: 120000, maxBuffer: 33554432 });
  const result = { label, argv: [python, ...argv], cwd: options.cwd ?? project, emptyPath: options.noTools ?? false, exitCode: r.status, timedOut: r.error?.code === 'ETIMEDOUT', stdout: r.stdout, stderr: r.stderr, error: r.error?.message };
  receipt.commands.push(result);
  json(join(evidence, 'command-' + String(receipt.commands.length).padStart(2, '0') + '.json'), result);
  record(label, !r.error && (expected === 'reject' ? r.status !== 0 : r.status === 0), { exitCode: r.status, expected });
  if (r.status !== 0) return null;
  try { return JSON.parse(r.stdout); } catch { return r.stdout; }
}
function makeBundle(label, study, output, declaration) {
  const before = tree(study);
  const result = invoke(label, ['bundle', '--study', study, '--output', output, '--rights', declaration], 'success');
  unchanged(study, before, label + ': source unchanged');
  return result;
}
function negativeSource(label, prepare, declarationTransform = value => value) {
  const study = freshCopy(label, join(original, 'legacy'));
  prepare(study);
  const declaration = rights(study, label, declarationTransform);
  const before = tree(study), output = join(owned, label + '-bundle');
  invoke(label, ['bundle', '--study', study, '--output', output, '--rights', declaration], 'reject');
  unchanged(study, before, label + ': rejection did not alter source');
}
try {
  receipt.solver = { path: solver, sha256: hash(solver), historicalNativeSource: '64b096ecff7ff7f79b0549c781a0a4fd67de9eb5', currentRebuild: false };
  check(receipt.solver.sha256 === 'a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d', 'Retained solver byte identity changed');
  receipt.originals = Object.fromEntries(['legacy', 'ev'].map(name => [name, tree(join(original, name))]));
  receipt.candidate = Object.fromEntries(['tools/design_study', 'tests/design_study'].map(path => [path, tree(join(project, path))]));
  invoke('bundle-help', ['bundle', '--help'], 'success');
  invoke('verify-help', ['verify', '--help'], 'success');
  for (const name of ['legacy', 'ev']) {
    const study = freshCopy(name + '-source', join(original, name));
    invoke(name + '-inspect', ['inspect', '--study', study, '--seal'], 'success');
    const declaration = rights(study, name);
    const originalBundle = join(owned, name + '-bundle-original');
    makeBundle(name + '-bundle', study, originalBundle, declaration);
    const bundleBefore = tree(originalBundle);
    const moved = join(owned, name + '-bundle-moved');
    assertOwned(originalBundle); assertOwned(moved);
    renameSync(originalBundle, moved);
    const hiddenStudy = join(owned, name + '-source-unavailable');
    assertOwned(study); assertOwned(hiddenStudy);
    renameSync(study, hiddenStudy);
    record(name + ': original locations absent', !existsSync(study) && !existsSync(originalBundle), { study, originalBundle, moved });
    const verified = invoke(name + '-moved-verify-empty-PATH', ['verify', '--bundle', moved], 'success', { noTools: true, cwd: owned });
    record(name + ': untouched reserved replay budget', verified.replay_consumed === 0 && verified.replay_remaining === 6 && !verified.replay_interrupted, verified);
    record(name + ': pure verification does not claim science or numerical replay', verified.numerical_reproduction === 'not_checked' && verified.scientific_validation === 'unvalidated' && verified.rights_status === 'operator_declared_not_independently_verified', verified);
    record(name + ': manifest identity matches actual bytes', verified.bundle_manifest_sha256 === hash(join(moved, 'bundle.json')), null);
    record(name + ': bundle bytes unchanged by move and verify', JSON.stringify(bundleBefore) === JSON.stringify(tree(moved)), { moved });
    const sealed = join(evidence, name + '-sealed-bundle');
    cpSync(moved, sealed, { recursive: true, errorOnExist: true, force: false });
    const beforeReplay = tree(moved);
    const replay = invoke(name + '-matching-native-replay', ['replay', '--study', moved, '--solver', solver], 'success', { cwd: owned });
    record(name + ': actual numerical replay and budget result', replay.state === 'reproduced' && replay.invocations_consumed === 6 && replay.invocations_remaining === 0 && replay.scientific_validation === 'unvalidated', replay);
    const afterReplay = tree(moved);
    record(name + ': durable attempts created', Object.keys(afterReplay).filter(x => /replays\/attempts\/\d+\/attempt.json$/.test(x)).length === 6, { replay });
    for (const [path, fact] of Object.entries(beforeReplay)) {
      if (!fact.directory) record(name + ': original artifact retained ' + path, afterReplay[path]?.sha256 === fact.sha256, null);
    }
    invoke(name + '-changed-seal-rejected', ['verify', '--bundle', moved], 'reject', { noTools: true, cwd: owned });
    const renewed = rights(moved, name + '-renewed');
    const renewedBundle = join(owned, name + '-renewed-bundle');
    makeBundle(name + '-rebundle-after-replay', moved, renewedBundle, renewed);
    const renewedVerified = invoke(name + '-renewed-verify', ['verify', '--bundle', renewedBundle], 'success', { noTools: true, cwd: owned });
    record(name + ': rewrapping did not refund replay budget', renewedVerified.replay_consumed === 6 && renewedVerified.replay_remaining === 0, renewedVerified);
    const renewedBefore = tree(renewedBundle);
    invoke(name + '-spent-budget-rejected', ['replay', '--study', renewedBundle, '--solver', solver], 'reject', { cwd: owned });
    record(name + ': consumed attempt markers retained', Object.entries(renewedBefore).filter(([p]) => /replays\/attempts\/\d+\/attempt.json$/.test(p)).every(([p, value]) => hash(join(renewedBundle, p)) === value.sha256), null);
    const locked = join(renewedBundle, 'replays', 'lock');
    record(name + ': rejected replay remains fail-closed', existsSync(locked) && statSync(locked).isDirectory() && readdirSync(locked).length === 0, { locked });
    const lockedRights = rights(renewedBundle, name + '-locked');
    const lockedBundle = join(owned, name + '-locked-bundle');
    makeBundle(name + '-lock-preserved-bundle', renewedBundle, lockedBundle, lockedRights);
    const lockedVerified = invoke(name + '-lock-preserved-verify', ['verify', '--bundle', lockedBundle], 'success', { noTools: true, cwd: owned });
    record(name + ': interrupted state remains explicit', lockedVerified.replay_consumed === 6 && lockedVerified.replay_remaining === 0 && lockedVerified.replay_interrupted, lockedVerified);
    record(name + ': empty interruption lock copied', existsSync(join(lockedBundle, 'replays/lock')) && readdirSync(join(lockedBundle, 'replays/lock')).length === 0, null);
    const lockedBefore = tree(lockedBundle);
    invoke(name + '-interrupted-replay-rejected', ['replay', '--study', lockedBundle, '--solver', solver], 'reject', { cwd: owned });
    unchanged(lockedBundle, lockedBefore, name + ': interrupted rejection preserves all bytes');
    receipt.bundles.push({ name, sealed, sealedTree: tree(sealed), moved, hiddenStudy, verified, replay, lockedBundle, lockedTree: tree(lockedBundle) });
  }
  negativeSource('denied-rights', () => {}, value => { value.artifacts[0].redistribution = 'denied'; return value; });
  negativeSource('missing-rights-entry', () => {}, value => { value.artifacts.pop(); return value; });
  negativeSource('wrong-rights-hash', () => {}, value => { value.artifacts[0].sha256 = '0'.repeat(64); return value; });
  negativeSource('traversal-rights', () => {}, value => { value.artifacts[0].path = '../outside.json'; return value; });
  negativeSource('absolute-rights', () => {}, value => { value.artifacts[0].path = 'C:/outside.json'; return value; });
  negativeSource('unknown-source-file', study => writeFileSync(join(study, 'unexpected.exe'), 'not an executable; synthetic rejection fixture', { flag: 'wx' }));
  negativeSource('missing-native-csv', study => { const path = Object.keys(tree(study)).find(x => x.endsWith('.csv')); check(path, 'missing CSV fixture'); unlinkSync(assertOwned(join(study, path))); });
  const sealed = receipt.bundles[0].sealed;
  for (const [label, transform] of [
    ['manifest-traversal', manifest => { manifest.files[0].path = '../outside.json'; }],
    ['manifest-absolute', manifest => { manifest.files[0].path = 'C:/outside.json'; }],
    ['manifest-duplicate', manifest => { manifest.files.push(manifest.files[0]); }],
  ]) {
    const copy = freshCopy(label, sealed), path = join(copy, 'bundle.json');
    const manifest = JSON.parse(readFileSync(path, 'utf8'));
    check(Array.isArray(manifest.files) && manifest.files.length > 0, 'Actual manifest file list required');
    transform(manifest);
    writeFileSync(path, JSON.stringify(manifest, null, 2) + '\n');
    const before = tree(copy);
    invoke(label, ['verify', '--bundle', copy], 'reject');
    unchanged(copy, before, label + ': verification remains read-only');
  }
  for (const label of ['missing-bundled-csv', 'unlisted-bundle-file']) {
    const copy = freshCopy(label, sealed);
    if (label === 'missing-bundled-csv') {
      const path = Object.keys(tree(copy)).find(x => x.endsWith('.csv'));
      check(path, 'Actual bundled native CSV required');
      unlinkSync(assertOwned(join(copy, path)));
    } else writeFileSync(join(copy, 'unlisted.txt'), 'synthetic unexpected artifact', { flag: 'wx' });
    const before = tree(copy);
    invoke(label, ['verify', '--bundle', copy], 'reject');
    unchanged(copy, before, label + ': verification remains read-only');
  }
  for (const extension of ['.csv', '.log', '.html']) {
    const copy = freshCopy('tamper-' + extension.slice(1), sealed), path = Object.keys(tree(copy)).find(x => x.endsWith(extension));
    check(path, 'No tamper fixture for ' + extension);
    writeFileSync(join(copy, path), Buffer.concat([readFileSync(join(copy, path)), Buffer.from('\nR9 root deliberate tamper\n')]));
    const before = tree(copy);
    invoke('tampered-' + extension, ['verify', '--bundle', copy], 'reject');
    unchanged(copy, before, 'tampered verify read-only ' + extension);
  }
  const output = join(owned, 'existing-output'); mkdirSync(output);
  writeFileSync(join(output, 'sentinel.txt'), 'existing user-content sentinel', { flag: 'wx' });
  const protectedBefore = tree(output), source = join(original, 'legacy'), declaration = rights(source, 'existing');
  invoke('existing-output-rejected', ['bundle', '--study', source, '--output', output, '--rights', declaration], 'reject');
  unchanged(output, protectedBefore, 'existing output sentinel preserved');
  invoke('missing-rights-flag-rejected', ['bundle', '--study', source, '--output', join(owned, 'missing-rights-output')], 'reject');
  for (const kind of ['root', 'ancestor']) {
    const link = join(owned, 'junction-' + kind), target = kind === 'root' ? source : original;
    symlinkSync(target, link, 'junction'); receipt.junctions.push({ link, target });
    const linkedSource = kind === 'root' ? link : join(link, 'legacy');
    invoke('junction-source-' + kind, ['bundle', '--study', linkedSource, '--output', join(owned, kind + '-junction-output'), '--rights', declaration], 'reject');
    check(lstatSync(link).isSymbolicLink(), 'Expected owned junction before unlink');
    unlinkSync(link); receipt.junctions.at(-1).removed = !existsSync(link);
  }
  const linkedBundle = join(owned, 'junction-bundle'); symlinkSync(sealed, linkedBundle, 'junction');
  receipt.junctions.push({ link: linkedBundle, target: sealed });
  invoke('junction-verify-root', ['verify', '--bundle', linkedBundle], 'reject');
  check(lstatSync(linkedBundle).isSymbolicLink(), 'Expected owned bundle junction'); unlinkSync(linkedBundle);
  receipt.junctions.at(-1).removed = !existsSync(linkedBundle);
  for (const name of ['legacy', 'ev']) unchanged(join(original, name), receipt.originals[name], 'historical fixture untouched ' + name);
  receipt.passed = true;
} catch (error) {
  receipt.failure = { message: error.message, stack: error.stack }; process.exitCode = 1;
} finally {
  for (const entry of receipt.junctions.filter(x => !x.removed)) {
    try { if (existsSync(entry.link) && lstatSync(entry.link).isSymbolicLink()) unlinkSync(entry.link); entry.removed = !existsSync(entry.link); }
    catch (error) { entry.cleanupError = error.message; process.exitCode = 1; }
  }
  receipt.finished = new Date().toISOString();
  receipt.cleanup = { ownedFixtureRootRetainedForReview: owned, junctionsRemoved: receipt.junctions.every(x => x.removed), backgroundChildren: 'all synchronous direct children completed or timeout recorded', userStudiesMovedOrDeleted: false };
  json(join(evidence, 'receipt.json'), receipt);
  console.log(JSON.stringify({ passed: receipt.passed, commands: receipt.commands.length, checks: receipt.checks.length, failure: receipt.failure, evidence, owned }));
}
