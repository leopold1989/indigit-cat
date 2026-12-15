import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

// Read the independent inventory and the actual checkout bytes, including line endings.
export async function displaySourceFingerprint(root: string): Promise<string> {
  const inputs = await readFile(join(root, 'tests/data/studio-display-inputs.txt'), 'utf8');
  const names = inputs.trimEnd().split(/\r?\n/);
  assert.equal(new Set(names).size, names.length, 'duplicate Studio display input');
  const digest = createHash('sha256');
  for (const name of names) {
    const bytes = await readFile(join(root, name));
    digest.update(name + ':' + createHash('sha256').update(bytes).digest('hex') + ';');
  }
  return digest.digest('hex');
}
