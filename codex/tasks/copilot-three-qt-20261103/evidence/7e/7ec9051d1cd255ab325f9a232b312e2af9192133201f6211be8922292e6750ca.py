# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B run_fresh_pure.py ROOT CORRECTION_DIR UI_EVIDENCE
"""Fresh relevant pure checks, with before/after candidate, test, driver and tool identities."""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT, CORRECTION, UI = (Path(v).resolve() for v in sys.argv[1:])
OUT = CORRECTION / 'pure-v2/attempt-03'
OUT.mkdir(parents=True, exist_ok=False)
context = json.loads((UI / 'execution-preparation/execution-context.partial.json').read_bytes())
shim = context['tools']['rtk']
shim_raw = Path(shim['path']).read_bytes()
assert hashlib.sha256(shim_raw).hexdigest() == shim['sha256']
match = re.fullmatch(r'@echo off\r?\n"([^"\r\n]+[.]exe)" %[*]\r?\n?', shim_raw.decode('utf-8'))
assert match is not None
rtk = Path(match.group(1)).resolve()
node, python = Path(context['tools']['node']['path']), Path(context['tools']['python']['path'])
files = {name: CORRECTION / 'candidate' / name for name in (
    'tools/three_qa.py', 'tools/three_qa_native_ui.py', 'workbench/tests/native-ui-integration.browser.test.mjs')}
files.update({'browserDriver': ROOT / 'workbench/tests/browser-driver.mjs', 'observerDriver': ROOT / 'workbench/tests/native-observer-capture.mjs',
    'nodeExecutable': node, 'pythonExecutable': python, 'rtkExecutable': rtk, 'rtkRegisteredShim': Path(shim['path']),
    'adapterTest': CORRECTION / 'pure-v2/adapter-contracts.test.mjs', 'pythonContractTest': CORRECTION / 'pure-v2/qa_contracts_pure.py',
    'nativeScopeTest': UI / 'revision-03/pure-v2/native_scope_pure.py', 'downloadAuditTest': CORRECTION / 'pure-v2/native_ui_download_audit_pure.py', 'testRunner': Path(__file__).resolve(),
    'old26TapPreservedOnly': UI / 'static/frozen-pure-adapter.tap'})

def bindings():
    return {name: {'path': str(file.resolve()), 'bytes': file.stat().st_size, 'sha256': hashlib.sha256(file.read_bytes()).hexdigest()} for name, file in files.items()}

before = bindings()
(OUT / 'IDENTITIES_BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
syntax = []
for name in ('tools/three_qa.py', 'tools/three_qa_native_ui.py'):
    compile(files[name].read_bytes(), str(files[name]), 'exec')
    syntax.append({'path': str(files[name]), 'sha256': before[name]['sha256'], 'compiledWithoutExecution': True})
(OUT / 'PYTHON_SYNTAX.json').write_text(json.dumps(syntax, indent=2) + '\n', encoding='utf-8')
stages = [
    ('browser-syntax', [str(node), '--check', str(files['workbench/tests/native-ui-integration.browser.test.mjs'])]),
    ('browser-pure', [str(node), '--import', files['browserDriver'].resolve().as_uri(), '--test', '--test-reporter=tap', str(files['adapterTest'])]),
    ('python-contracts', [str(python), '-X', 'utf8', '-B', str(files['pythonContractTest']), str(ROOT), str(CORRECTION)]),
    ('native-ui-download-audit-pure', [str(python), '-X', 'utf8', '-B', str(files['downloadAuditTest']), str(ROOT), str(CORRECTION)]),
    ('native-scope-pure', [str(python), '-X', 'utf8', '-B', str(files['nativeScopeTest']), str(ROOT), str(UI / 'revision-03'), str(UI / 'execution-preparation/scoped-normalization')]),
]
records = []
environment = dict(os.environ, PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
environment.pop('THREE_QA_NODE_ASSERTIONS', None)
for label, argv in stages:
    invocation = [str(rtk), *argv]
    result = subprocess.run(invocation, cwd=ROOT, env=environment, capture_output=True, timeout=60, check=False)
    stdout, stderr = OUT / (label + '.stdout'), OUT / (label + '.stderr')
    stdout.write_bytes(result.stdout)
    stderr.write_bytes(result.stderr)
    records.append({'scenario': label, 'invocation': invocation, 'cwd': str(ROOT), 'exitCode': result.returncode, 'stdout': str(stdout), 'stderr': str(stderr)})
    print(json.dumps({'stage': label, 'exitCode': result.returncode}), flush=True)
    if result.returncode != 0:
        break
(OUT / 'COMMAND_RECEIPTS.json').write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
after = bindings()
(OUT / 'IDENTITIES_AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
record = {'status': 'PASS' if len(records) == len(stages) and all(r['exitCode'] == 0 for r in records) and before == after else 'FAIL',
    'identitiesBeforeAfterEqual': before == after, 'candidateHashes': {name: before[name]['sha256'] for name in files if name.startswith(('tools/', 'workbench/'))},
    'beforeArtifact': str(OUT / 'IDENTITIES_BEFORE.json'), 'afterArtifact': str(OUT / 'IDENTITIES_AFTER.json'), 'syntaxArtifact': str(OUT / 'PYTHON_SYNTAX.json'),
    'commandsArtifact': str(OUT / 'COMMAND_RECEIPTS.json'), 'onlyStaticAndPureChecks': True,
    'nativeWorkerBrowserServiceHttpBuildLaunches': 0, 'automaticRetry': False, 'old26TapBackfilled': False,
    'implementerModelProofRole': 'implementer only; independent reviewer proof remains reviewer-owned'}
(OUT / 'FRESH_PURE_RESULT.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
raise SystemExit(0 if record['status'] == 'PASS' else 1)
