import {mkdtempSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {isAbsolute, join} from 'node:path';

// A supplied root groups companion reports for one run. Without it, each
// test process writes in a fresh temporary directory, never a host mount.
export function studioEvidenceDir(stage, root = process.env.WORKBENCH_STUDIO_EVIDENCE_ROOT) {
  if (stage !== 'G11' && stage !== 'G12') throw new Error('Unknown studio evidence stage');
  if (root !== undefined && !isAbsolute(root)) throw new Error('WORKBENCH_STUDIO_EVIDENCE_ROOT must be an absolute path');
  return join(root ?? mkdtempSync(join(tmpdir(), 'vehicle-studio-evidence-')), `${stage}-evidence`);
}
