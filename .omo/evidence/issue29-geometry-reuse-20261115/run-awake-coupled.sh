#!/bin/sh
# One fresh run after both original tests finish; keep the sleep-interrupted evidence.
set -u
evidence="$PWD/.omo/evidence/issue29-geometry-reuse-20261115"
python=/Users/wuray/Downloads/digit-cat/project/tools/python/cpython-3.12.6-macos-x86_64-none/bin/python3.12
ctest=/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin/ctest
if [ ! -f "$evidence/long-suspension/result.json" ] || [ -e "$evidence/long-coupled-awake" ]; then exit 2; fi
"$python" - <<'PY'
import hashlib
import json
from pathlib import Path
p = Path('.omo/evidence/issue29-geometry-reuse-20261115')
identity = json.loads((p / 'long-preflight-identity.json').read_text())
for name, expected in identity['files'].items():
    actual = hashlib.sha256(Path(name).read_bytes()).hexdigest()
    if actual != expected['sha256']:
        raise SystemExit(f'Frozen input changed: {name}')
source = Path('build-reuse-candidate/Testing/Task13/ctest')
archive = source.with_name('ctest-sleep-interrupted-20261115')
if archive.exists() or not source.is_dir():
    raise SystemExit('Original trajectory archive precondition failed')
files = []
for f in sorted(source.rglob('*')):
    if f.is_file():
        files.append({'relative_path': str(f.relative_to(source)), 'bytes': f.stat().st_size,
                      'sha256': hashlib.sha256(f.read_bytes()).hexdigest()})
if not files:
    raise SystemExit('Original trajectory directory is empty')
source.rename(archive)
for row in files:
    if hashlib.sha256((archive / row['relative_path']).read_bytes()).hexdigest() != row['sha256']:
        raise SystemExit('Archive hash mismatch')
(p / 'sleep-interrupted-trajectories.json').write_text(json.dumps({
    'original': str(source), 'retained_at': str(archive), 'operation': 'rename, hash verified',
    'raw_data_committed': False, 'files': files,
}, indent=2) + '\n')
PY
preflight=$?
if [ "$preflight" -ne 0 ]; then exit "$preflight"; fi
"$python" "$evidence/monitor_run.py" "$evidence/long-coupled-awake" /usr/bin/caffeinate -i "$ctest" --test-dir build-reuse-candidate -R '^prototype_drive\.coupled_pitch$' -j 1 -VV --output-junit "$evidence/long-coupled-awake.xml"
code=$?
cp build-reuse-candidate/Testing/Temporary/LastTest.log "$evidence/long-coupled-awake/LastTest.log" || exit 3
printf '%s\n' "$code" > "$evidence/long-coupled-awake.exit"
exit "$code"
