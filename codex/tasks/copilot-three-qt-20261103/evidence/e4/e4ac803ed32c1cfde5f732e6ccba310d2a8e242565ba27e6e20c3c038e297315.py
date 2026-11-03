"""Apply/rollback the source package in a private local copy, preserving conflicts."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

E = Path(__file__).resolve().parent
ROOT = E.parents[3]
if ROOT != Path.cwd():
    raise RuntimeError('Explicit assigned ROOT required')
P = E / 'source-package'
rows = json.loads((P / 'manifest.json').read_text(encoding='utf-8'))['paths']
out = E / 'package-verification'
out.mkdir(exist_ok=False)
receipts = []
with tempfile.TemporaryDirectory(prefix='t20pkg-') as temporary:
    target = Path(temporary).resolve()
    if not target.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError('Unsafe test cleanup target')
    shutil.copytree(P / 'before', target, dirs_exist_ok=True)
    sentinel = target / 'unrelated-task15.txt'
    sentinel.write_bytes(b'preserve unrelated work')
    for phase in ('apply', 'rollback', 'conflict'):
        if phase == 'conflict':
            (target / rows[0]['path']).write_bytes(b'foreign work')
        before = {p.relative_to(target).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in target.rglob('*') if p.is_file()}
        mode = 'apply' if phase == 'conflict' else phase
        argv = ['rtk', sys.executable, '-X', 'utf8', '-B', str(E / 'source_apply_rollback.py'),
                '--root', str(target), '--mode', mode]
        child = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=20)
        (out / (phase + '.stdout.bin')).write_bytes(child.stdout)
        (out / (phase + '.stderr.bin')).write_bytes(child.stderr)
        after = {p.relative_to(target).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in target.rglob('*') if p.is_file()}
        assert sentinel.read_bytes() == b'preserve unrelated work'
        if phase == 'conflict':
            assert child.returncode != 0 and after == before
        else:
            assert child.returncode == 0, child.stderr
            key = 'afterSha256' if phase == 'apply' else 'beforeSha256'
            assert all(after.get(row['path']) == row[key] for row in rows)
        receipts.append({'scenario': phase, 'argv': argv, 'cwd': str(ROOT), 'exit': child.returncode,
            'expectedExitClass': 'nonzero' if phase == 'conflict' else 'zero',
            'allExpectedHashesMatched': phase != 'conflict', 'unrelatedPreserved': True,
            'conflictChangedNoFiles': after == before if phase == 'conflict' else None,
            'observedHashes': after, 'runtimeReady': False, 'environmentApply': False})
    shutil.copytree(target, out / 'final-private-copy')
(out / 'receipt.json').write_text(json.dumps({'passed': True, 'sourceOnly': True,
    'realRootApplied': False, 'cases': receipts, 'fixturePathMapping': {'original': str(target),
    'captured': str(out / 'final-private-copy')}}, indent=2), encoding='utf-8')
print(json.dumps({'passed': True, 'scenarios': 3, 'receipt': str(out / 'receipt.json')}))
