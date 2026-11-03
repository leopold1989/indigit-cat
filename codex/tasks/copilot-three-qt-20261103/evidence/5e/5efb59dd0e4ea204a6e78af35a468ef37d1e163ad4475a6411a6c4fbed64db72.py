"""Run the identical seven regressions against exact before/after source bytes."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

E = Path(__file__).resolve().parent
ROOT = E.parents[3]
if Path.cwd() != ROOT:
    raise RuntimeError('Explicit assigned ROOT required')
out = E / 'same-test-red-green'
out.mkdir(exist_ok=False)
test_source = ROOT / 'tools/cfd/tests/test_task20_completion.py'
(out / 'same-test-source.py').write_bytes(test_source.read_bytes())
with tempfile.TemporaryDirectory(prefix='t20rg-') as temporary:
    sandbox = Path(temporary).resolve()
    if not sandbox.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError('Unsafe fixture cleanup scope')
    candidate = sandbox / 'candidate'
    for directory in ('tools/cfd', 'tools/cfd/tests', 'tools/cfd/schemas'):
        destination = candidate / directory
        destination.mkdir(parents=True, exist_ok=True)
        for source in (ROOT / directory).glob('*'):
            if source.is_file() and source.suffix in ('.py', '.json'):
                shutil.copyfile(source, destination / source.name)
    records = []
    argv = ['rtk', sys.executable, '-I', '-S', '-B', '-c',
            'import sys,unittest;sys.path.insert(0,sys.argv.pop(1));unittest.main(module=None)',
            str(candidate), '-v', 'tools.cfd.tests.test_task20_completion']
    for phase, folder in [('RED', 'before'), ('GREEN', 'after')]:
        hashes = []
        for relative in ('tools/cfd/job.py', 'tools/cfd/linux_job.py', 'tools/cfd/task20_transactions.py'):
            raw = (E / 'source-package' / folder / relative).read_bytes()
            (candidate / relative).write_bytes(raw)
            hashes.append({'path': relative, 'sha256': hashlib.sha256(raw).hexdigest()})
        child = subprocess.run(argv, cwd=ROOT, env=dict(os.environ,
            CFD_TEST_EVIDENCE=str(sandbox / phase), PYTHONDONTWRITEBYTECODE='1'),
            capture_output=True, timeout=30)
        (out / (phase + '.stdout.bin')).write_bytes(child.stdout)
        (out / (phase + '.stderr.log')).write_bytes(child.stderr)
        assert (child.returncode != 0) == (phase == 'RED'), child.stderr
        assert b'Ran 7 tests' in child.stderr
        assert b'skipped' not in child.stderr
        record = {'phase': phase, 'argv': argv, 'cwd': str(ROOT), 'exit': child.returncode,
                  'expectedExitClass': 'nonzero' if phase == 'RED' else 'zero', 'tests': 7,
                  'sameTestSha256': hashlib.sha256(test_source.read_bytes()).hexdigest(),
                  'productSourceHashes': hashes, 'actualRuntimeProof': False}
        records.append(record)
        shutil.copytree(sandbox / phase, out / (phase + '-components'))
(out / 'receipt.json').write_text(json.dumps({'passed': True, 'sameInvocationAndTestBytes': True,
    'scope': 'nonprivileged actual component calls; simulated Linux observations', 'phases': records}, indent=2), encoding='utf-8')
print(json.dumps({'passed': True, 'testsPerPhase': 7, 'receipt': str(out / 'receipt.json')}))
