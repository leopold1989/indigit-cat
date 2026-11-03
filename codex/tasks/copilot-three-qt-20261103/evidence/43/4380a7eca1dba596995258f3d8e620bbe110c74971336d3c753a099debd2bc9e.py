"""Freeze the owned source increment; never apply environment or Git changes."""
from __future__ import annotations

import difflib
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
E = Path(__file__).resolve().parent
BASE = '35b96972231d23461159b7fb8f6bd3b207ffc2c7'
if ROOT != Path.cwd():
    raise RuntimeError('Explicit ROOT cwd required')
PATHS = ['tools/cfd/job.py', 'tools/cfd/linux_job.py', 'tools/cfd/task20_transactions.py',
         'tools/cfd/tests/test_linux_output_binding.py', 'tools/cfd/tests/test_task20_maintenance.py',
         'tools/cfd/tests/test_task20_completion.py', 'tools/three_qa_cfd.py',
         'docs/design/cfd-runtime-binding-proposal.md', 'docs/design/cfd-persistent-storage-proposal.md']
P = E / 'source-package'
P.mkdir(exist_ok=False)
rows, patches = [], []
for relative in PATHS:
    after = (ROOT / relative).read_bytes()
    prior = E / 'before' / relative
    original = None
    provenance = 'new assigned test file'
    if prior.exists():
        original = prior.read_bytes()
        provenance = 'direct pre-edit bytes'
    elif relative != 'tools/cfd/tests/test_task20_completion.py':
        # The initial read-only status showed both test files clean. Recover
        # their exact blobs from the verified original HEAD, not from reports.
        invocation = ['rtk', 'git', '--no-optional-locks', 'cat-file', 'blob', BASE + ':' + relative]
        child = subprocess.run(invocation, cwd=ROOT, capture_output=True, check=True, timeout=10)
        original = child.stdout
        expected = subprocess.run(['rtk', 'git', '--no-optional-locks', 'rev-parse', BASE + ':' + relative],
            cwd=ROOT, capture_output=True, check=True, timeout=10).stdout.decode().strip()
        actual = hashlib.sha1(b'blob ' + str(len(original)).encode() + b'\0' + original).hexdigest()
        if actual != expected:
            raise RuntimeError('Git blob output is not exact source bytes')
        prior.parent.mkdir(parents=True, exist_ok=True)
        prior.write_bytes(original)
        provenance = 'original HEAD blob; initially clean in captured worktree status'
    for folder, raw in [('after', after), ('before', original)]:
        if raw is not None:
            target = P / folder / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
    rows.append({'path': relative, 'beforeSha256': hashlib.sha256(original).hexdigest() if original is not None else None,
                 'afterSha256': hashlib.sha256(after).hexdigest(), 'bytes': len(after), 'beforeProvenance': provenance})
    patches.extend(difflib.unified_diff((original or b'').decode('utf-8').splitlines(keepends=True),
        after.decode('utf-8').splitlines(keepends=True), fromfile='before/' + relative, tofile='after/' + relative))
(P / 'review.diff').write_text(''.join(patches), encoding='utf-8', newline='')
(P / 'manifest.json').write_text(json.dumps({'kind': 'source-only-apply-rollback', 'baseHead': BASE,
    'status': 'UNRESOLVED_CONTRACT', 'sourceReady': False, 'runtimeReady': False,
    'environmentApplyReady': False, 'paths': rows}, indent=2) + '\n', encoding='utf-8')
closure = sorted((ROOT / 'tools/cfd').glob('*.py')) + sorted((ROOT / 'tools/cfd/schemas').glob('*.json'))
(E / 'current-source-closure.json').write_text(json.dumps([{'path': p.relative_to(ROOT).as_posix(),
    'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()} for p in closure], indent=2), encoding='utf-8')
print(json.dumps({'package': str(P), 'ownedFiles': len(rows), 'sourceReady': False, 'runtimeReady': False}))
