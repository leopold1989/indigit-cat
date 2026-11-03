# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B static_validate.py CANDIDATE_DIR OUTPUT
from pathlib import Path
import hashlib
import json
import sys

owner = Path(sys.argv[1])
checks = []
for name in ('tools/three_qa.py', 'tools/three_qa_native_ui.py'):
    path = owner / name
    raw = path.read_bytes()
    compile(raw, str(path), 'exec')
    checks.append({'scenario': 'offline Python syntax', 'invocation': 'compile(bytes, path, exec)', 'binaryObservable': 'compile returned code object without execution', 'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw), 'passed': True})
Path(sys.argv[2]).write_text(json.dumps({'checks': checks, 'nativeBrowserServiceHttpBuildLaunches': 0}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'checks': len(checks), 'passed': True}))
