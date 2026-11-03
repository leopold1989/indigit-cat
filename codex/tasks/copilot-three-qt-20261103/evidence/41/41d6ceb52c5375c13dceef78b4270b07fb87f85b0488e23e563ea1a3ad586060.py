"""Hash-bound source copy only; no Git/index, runtime or environment operations."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--root', type=Path, required=True)
parser.add_argument('--mode', choices=('apply', 'rollback'), required=True)
args = parser.parse_args()
if not args.root.is_absolute():
    raise RuntimeError('An explicit absolute source root is required')
root = args.root.resolve(strict=True)
package = Path(__file__).resolve().parent / 'source-package'
rows = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))['paths']
folder, old_key, new_key = ('after', 'beforeSha256', 'afterSha256') if args.mode == 'apply' else ('before', 'afterSha256', 'beforeSha256')
operations = []
for row in rows:
    target = root / row['path']
    if not target.resolve().is_relative_to(root):
        raise RuntimeError('Target escaped the explicitly selected source root')
    for parent in (target, *target.parents):
        if parent == root.parent:
            break
        if parent.is_symlink() or (parent.exists() and getattr(parent.lstat(), 'st_file_attributes', 0) & 0x400):
            raise RuntimeError('Aliased source target refused')
    if target.exists() and not target.is_file():
        raise RuntimeError('Existing source target is not an ordinary file')
    actual = hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None
    if actual != row[old_key]:
        raise RuntimeError('Conflicting source bytes; no source was changed: ' + row['path'])
    raw = (package / folder / row['path']).read_bytes() if row[new_key] is not None else None
    if raw is not None and hashlib.sha256(raw).hexdigest() != row[new_key]:
        raise RuntimeError('Package bytes changed; no source was changed')
    operations.append((target, raw))
for target, raw in operations:
    if raw is None:
        target.unlink()
        continue
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.t20-source-', delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, target)
print(json.dumps({'mode': args.mode, 'root': str(root), 'changedFiles': len(operations),
                  'sourceOnly': True, 'runtimeReady': False, 'environmentApply': False}))
