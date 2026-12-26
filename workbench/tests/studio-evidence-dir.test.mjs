import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, rmSync, existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname, join} from 'node:path';
import {studioEvidenceDir} from './studio-evidence-dir.mjs';

test('studio evidence groups both stages under the explicit root without a host mount', () => {
  const root = mkdtempSync(join(tmpdir(), 'studio-evidence-root-test-'));
  try {
    assert.equal(studioEvidenceDir('G11', root), join(root, 'G11-evidence'));
    assert.equal(studioEvidenceDir('G12', root), join(root, 'G12-evidence'));
    assert.throws(() => studioEvidenceDir('G11', 'relative'), /absolute path/);
    assert.throws(() => studioEvidenceDir('../unknown', root), /Unknown/);
  } finally { rmSync(root, {recursive: true, force: true}); }
});

test('default studio evidence roots are fresh, writable temp directories', () => {
  const previous = process.env.WORKBENCH_STUDIO_EVIDENCE_ROOT;
  delete process.env.WORKBENCH_STUDIO_EVIDENCE_ROOT;
  const first = studioEvidenceDir('G11');
  const second = studioEvidenceDir('G11');
  try {
    assert.notEqual(dirname(first), dirname(second));
    assert.ok(existsSync(dirname(first)) && existsSync(dirname(second)));
  } finally {
    rmSync(dirname(first), {recursive: true, force: true});
    rmSync(dirname(second), {recursive: true, force: true});
    if (previous !== undefined) process.env.WORKBENCH_STUDIO_EVIDENCE_ROOT = previous;
  }
});
