#!/usr/bin/env bash
set -euo pipefail
umask 077

bundle_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python_bin='/data/indigit-cat-leiwu/envs/domino-cu129-20261029/bin/python'
run_dir="$(mktemp -d "${bundle_dir}/gpu-run-XXXXXXXX")"
trap 'result=$?; printf "%s\n" "$result" > "${run_dir}/exit-code.txt"; printf "RUN_DIRECTORY=%s\nEXIT_CODE=%s\n" "$run_dir" "$result"' EXIT

"$python_bin" - "$bundle_dir" <<'PY' 2>&1 | tee "${run_dir}/bundle-check.log"
import hashlib
import json
from pathlib import Path
import sys
root = Path(sys.argv[1]).resolve()
manifest = json.loads((root / 'gpu-bundle-manifest.json').read_text(encoding='utf-8'))
entries = list(manifest['files'].items()) + [('sources/' + name, digest) for name, digest in manifest['sources'].items()]
for name, digest in entries:
    path = (root / name).resolve()
    if not path.is_relative_to(root) or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise RuntimeError(f'Bundle verification failed: {name}')
print(f'BUNDLE_SHA256_PASS files={len(entries)}', flush=True)
PY

"$python_bin" -u "${bundle_dir}/test_calculate.py" 2>&1 | tee "${run_dir}/scalar-tests.log"
"$python_bin" -u "${bundle_dir}/test_gpu_verify.py" 2>&1 | tee "${run_dir}/preparation-tests.log"
"$python_bin" -u "${bundle_dir}/calculate.py" --sources "${bundle_dir}/sources" --output "${run_dir}/cpu" 2>&1 | tee "${run_dir}/cpu.log"
"$python_bin" -u "${bundle_dir}/gpu_verify.py" --sources "${bundle_dir}/sources" --cpu-results "${run_dir}/cpu" --output "${run_dir}/gpu-validation.json" 2>&1 | tee "${run_dir}/gpu.log"
