"""Capture bounded local software tests; no native runtime authority."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
if ROOT != Path.cwd() or not (ROOT / 'tools/cfd/job.py').is_file():
    raise RuntimeError('The invocation must use the explicit assigned ROOT')
EVIDENCE = Path(__file__).resolve().parent
LABEL = sys.argv[1]
TARGET = EVIDENCE / LABEL
TARGET.mkdir(exist_ok=False)
MODULES = sys.argv[2:] or [
    'tools.cfd.tests.test_task20_' + name for name in
    ('runtime', 'corrections', 'transactions', 'maintenance', 'preparation', 'startup')
] + ['tools.cfd.tests.test_job', 'tools.cfd.tests.test_linux_output_binding']
ARGV = [sys.executable, '-X', 'utf8', '-B', '-m', 'unittest', '-v', *MODULES]
temporary = tempfile.TemporaryDirectory(prefix='t20-')
fixture_root = Path(temporary.name).resolve()
if not fixture_root.is_relative_to(Path(tempfile.gettempdir()).resolve()):
    raise RuntimeError('Fixture cleanup target must stay in the temporary directory')
environment = dict(os.environ, CFD_TEST_EVIDENCE=str(fixture_root), PYTHONDONTWRITEBYTECODE='1')
started = time.time()
with (TARGET / 'stdout.log').open('xb') as out, (TARGET / 'stderr.log').open('xb') as err:
    child = subprocess.run(ARGV, cwd=ROOT, env=environment, stdout=out, stderr=err, timeout=180)
shutil.copytree(fixture_root, TARGET / 'components')
temporary.cleanup()
receipt = {'argv': ARGV, 'cwd': str(ROOT), 'exit': child.returncode,
           'startedEpoch_s': started, 'elapsed_s': time.time() - started,
           'interpreterSha256': hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest(),
           'fixturePathMapping': {'original': str(fixture_root), 'captured': str(TARGET / 'components')},
           'scope': 'nonprivileged software components; simulated Linux capabilities',
           'actualRuntimeProof': False, 'runtimeReady': False}
(TARGET / 'invocation.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt))
print((TARGET / 'stderr.log').read_text(encoding='utf-8')[-6000:])
raise SystemExit(child.returncode)
