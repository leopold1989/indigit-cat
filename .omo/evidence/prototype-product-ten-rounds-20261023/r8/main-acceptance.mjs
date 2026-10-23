import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const evidenceRoot = path.dirname(fileURLToPath(import.meta.url));
const candidate = '2812e194c20cc85b342b8b2474f5cd6f07e32aa0';
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
function git(args) {
  const result = spawnSync('git', args, { encoding: 'buffer', windowsHide: true });
  if (result.status !== 0) throw new Error(result.stderr.toString('utf8'));
  return result.stdout;
}
function preserved() {
  const rawRoot = path.resolve('car-data/Mean Results');
  const entries = [];
  function walk(directory) {
    for (const item of fs.readdirSync(directory, { withFileTypes: true })) {
      const file = path.join(directory, item.name);
      if (item.isSymbolicLink()) throw new Error(`Raw-data inventory link: ${file}`);
      if (item.isDirectory()) walk(file);
      else if (item.isFile()) {
        const info = fs.statSync(file);
        entries.push({ path: path.relative(rawRoot, file), bytes: info.size,
          mtimeMs: info.mtimeMs });
      }
    }
  }
  walk(rawRoot);
  entries.sort((a, b) => a.path.localeCompare(b.path));
  return {
    rawFiles: entries.length,
    rawBytes: entries.reduce((total, entry) => total + entry.bytes, 0),
    rawPathSizeMtimeDigest: sha(Buffer.from(JSON.stringify(entries))),
    rawDigestScope: 'Path, size and mtime inventory, not content hashing',
    mainEvd030: sha(fs.readFileSync('docs/evidence/EVD-030.md')),
    taskEvd030: sha(fs.readFileSync('C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/docs/evidence/EVD-030.md')),
  };
}
const result = {
  started: new Date().toISOString(), cwd: process.cwd(),
  candidate: git(['rev-parse', 'HEAD']).toString('utf8').trim(),
  tree: git(['rev-parse', 'HEAD^{tree}']).toString('utf8').trim(),
  originalProduct: candidate,
  originalEvidence: 'f176efea46196434ff5093de5e7bc388f0560f2b',
  before: preserved(), sourceBindings: [], artifactBindings: [],
  limits: 'Full design_study Python regression on merged main; no new native build/CTest, browser run or scientific/cross-family acceptance. Browser acceptance is bound to unchanged report artifacts and product blobs, not claimed rerun here. R9/R10 remain pending.',
};
const files = git(['diff', '--name-only', '-z', `${candidate}^`, candidate,
  '--', 'tools/design_study', 'tests/design_study']).toString('utf8').split('\0').filter(Boolean);
for (const file of files) {
  const original = git(['show', `${candidate}:${file}`]);
  const merged = git(['show', `HEAD:${file}`]);
  result.sourceBindings.push({ path: file, originalBlobSha256: sha(original),
    mergedBlobSha256: sha(merged), workingBytesSha256: sha(fs.readFileSync(file)),
    sameProductBlob: original.equals(merged) });
}
const publication = JSON.parse(fs.readFileSync(path.join(evidenceRoot, 'publication-manifest-v2.json'), 'utf8'));
for (const artifact of publication.published) {
  const bytes = fs.readFileSync(path.join(evidenceRoot, artifact.path));
  result.artifactBindings.push({ path: artifact.path,
    matches: bytes.length === artifact.bytes && sha(bytes) === artifact.sha256 });
}
if (result.sourceBindings.some(item => !item.sameProductBlob)
    || result.artifactBindings.some(item => !item.matches)) {
  throw new Error('Merged source or evidence differs from reviewed candidate');
}
const args = ['-m', 'unittest', 'discover', '-s', 'tests/design_study', '-p', 'test_*.py', '-v'];
const started = Date.now();
const test = spawnSync('C:/Python312/python.exe', args, {
  encoding: 'utf8', timeout: 90000, windowsHide: true,
  env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1', PYTHONIOENCODING: 'utf-8' },
});
result.test = { executable: 'C:/Python312/python.exe', args,
  environmentOverrides: { PYTHONDONTWRITEBYTECODE: '1', PYTHONIOENCODING: 'utf-8' },
  exitCode: test.status, signal: test.signal, elapsedMs: Date.now() - started,
  stdout: test.stdout, stderr: test.stderr,
  spawnError: test.error ? String(test.error) : null };
result.after = preserved();
result.preserved = JSON.stringify(result.before) === JSON.stringify(result.after);
result.passed = test.status === 0 && result.preserved;
result.finished = new Date().toISOString();
fs.writeFileSync(path.join(evidenceRoot, 'main-acceptance.json'),
  `${JSON.stringify(result, null, 2)}\n`, { flag: 'wx' });
console.log(JSON.stringify({ candidate: result.candidate, tree: result.tree,
  sourceBlobsMatched: result.sourceBindings.length,
  artifactsMatched: result.artifactBindings.length,
  exitCode: test.status, stderrTail: test.stderr?.slice(-200),
  preserved: result.preserved, inventory: result.after, passed: result.passed }));
if (!result.passed) process.exitCode = 1;
