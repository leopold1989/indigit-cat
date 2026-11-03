# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# Run from explicit ROOT: rtk <fixed Python3.12.6> -X utf8 -B -s <this file>
"""Pure source/packet inspection; never launch a process, service, or native binary."""
from __future__ import annotations

import ast
import ctypes
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Final

ROOT: Final = Path('C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench')
BASE: Final = Path(__file__).resolve().parent
OWNED: Final = ('src/workbench_worker.cpp', 'tests/workbench_worker_test.py')


def main() -> None:
    """Freeze evidence of static checks without claiming native execution."""
    if Path.cwd().resolve() != ROOT or sys.version_info[:3] != (3, 12, 6) or not sys.dont_write_bytecode:
        raise SystemExit('Explicit ROOT cwd and fixed Python3.12.6 -B -s required')
    def audit(event: str, _args: tuple) -> None:
        if event in ('subprocess.Popen', 'os.system', 'socket.bind', 'socket.connect'):
            raise RuntimeError('Source-only preflight forbids process/network execution')
    sys.addaudithook(audit)
    packet_path = BASE / 'native-build-unit.packet.json'
    packet = json.loads(packet_path.read_bytes())
    if Path(packet['buildRoot']).exists():
        raise SystemExit('Fresh native build already exists; do not reuse or remove it')
    if datetime.now(timezone.utc) >= datetime.fromisoformat(packet['deadlineUtc'].replace('Z', '+00:00')):
        raise SystemExit('Retained deadline expired')
    for binding in packet['bindings']:
        target = Path(binding['path'])
        if hashlib.sha256(target.read_bytes()).hexdigest() != binding['sha256']:
            raise SystemExit('Tool/helper/data binding mismatch: ' + str(target))
        if target.resolve(strict=True) != Path(binding['canonicalPath']):
            raise SystemExit('Canonical path mismatch: ' + str(target))
    for binding in packet['nativeSourceBindings']:
        if hashlib.sha256((ROOT / binding['path']).read_bytes()).hexdigest() != binding['sha256']:
            raise SystemExit('Source binding mismatch: ' + binding['path'])
    temp_root = Path(packet['tempRoot'])
    temp_parent = (ROOT / '.omo/tmp').resolve()
    temp_resolved = temp_root.resolve()
    expected_temp = ROOT / '.omo/tmp/native-signed-zero-20261103T063030Z'
    if (not temp_root.is_absolute() or temp_root != expected_temp or
            temp_parent != ROOT.resolve() / '.omo/tmp' or temp_resolved.parent != temp_parent or
            not temp_resolved.is_relative_to(temp_parent) or os.path.lexists(temp_root)):
        raise SystemExit('Owned temp must be absent at the exact unredirected ROOT/.omo/tmp path')
    if any(packet['environment'].get(key) != str(temp_root) for key in ('TEMP', 'TMP', 'TMPDIR')):
        raise SystemExit('TEMP/TMP/TMPDIR do not bind the exact owned temp root')
    temp_apis = {'Path.resolve': callable(Path.resolve), 'Path.mkdir': callable(Path.mkdir),
                 'Path.is_relative_to': callable(Path.is_relative_to), 'Path.is_junction': callable(Path.is_junction),
                 'shutil.copytree': callable(shutil.copytree), 'shutil.rmtree': callable(shutil.rmtree)}
    if not all(temp_apis.values()):
        raise SystemExit('Required existing temp ownership/archive/cleanup API absent')
    mappings = {}
    for drive in ('R:', 'V:'):
        buffer = ctypes.create_unicode_buffer(32768)
        if not ctypes.windll.kernel32.QueryDosDeviceW(drive, buffer, len(buffer)):
            raise SystemExit('Cannot inspect existing mapping: ' + drive)
        mappings[drive] = buffer.value
    if mappings != packet['driveMappings']:
        raise SystemExit('Parent-owned R/V mappings differ; no remap authorized')
    sys.path.insert(0, str(ROOT))
    from tools.workbench_service.__main__ import configure_runtime
    configure_runtime(Path(packet['runtimeSite']))
    from jsonschema import Draft202012Validator
    schema = json.loads((BASE / 'native-build-unit.packet.schema.json').read_bytes())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(packet)
    syntax = []
    for name in ('execute_packet.py', 'preflight.py'):
        ast.parse((BASE / name).read_text(encoding='utf-8'), filename=name)
        syntax.append(name)
    test_path = ROOT / 'tests/workbench_worker_test.py'
    test_tree = ast.parse(test_path.read_text(encoding='utf-8'), filename=str(test_path))
    selected = 'test_recording_v2_when_snapshot_zero_sign_matches_native_csv'
    methods = [method for node in test_tree.body if isinstance(node, ast.ClassDef) and node.name == 'WorkerTest'
               for method in node.body if isinstance(method, ast.FunctionDef) and method.name == selected]
    if len(methods) != 1:
        raise SystemExit('Exact selected worker regression is missing or duplicated')
    syntax.append(str(test_path))
    patch = ''
    for name in OWNED:
        before = (BASE / 'snapshot-wire-before' / name.replace('/', '__')).read_bytes().decode('utf-8')
        after = (ROOT / name).read_bytes().decode('utf-8')
        patch += ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                            fromfile='a/' + name, tofile='b/' + name))
    with (BASE / 'source.patch').open('x', encoding='utf-8', newline='') as output:
        output.write(patch)
    result = {'status': 'PASS_PURE_PREFLIGHT_ONLY', 'recordedUtc': datetime.now(timezone.utc).isoformat(),
              'packetSha256': hashlib.sha256(packet_path.read_bytes()).hexdigest(),
              'driveMappings': mappings, 'buildRootAbsent': True, 'packetSchemaValid': True,
              'nativeSourcesVerified': len(packet['nativeSourceBindings']),
              'toolHelperDataBindingsVerified': len(packet['bindings']), 'pythonAstParsed': syntax,
              'tempRoot': str(temp_root), 'resolvedTempRoot': str(temp_resolved),
              'resolvedTempParent': str(temp_parent), 'tempRootAbsent': True,
              'tempParentAlreadyExists': temp_parent.exists(), 'tempEnvironmentBound': True,
              'tempAPIChecks': temp_apis, 'tempDirectoryCreated': False,
              'selectedWorkerTest': 'tests.workbench_worker_test.WorkerTest.' + selected,
              'plannedNativeWorkers': 3, 'selectedWorkerTestImportedOrRun': False,
              'sourceDiff': str(BASE / 'source.patch'), 'nativeExecuted': False,
              'nativePSParity': 'PENDING', 'http': 'NOT_RUN', 'scientificStatus': 'unvalidated'}
    with (BASE / 'preflight-result.json').open('x', encoding='utf-8') as output:
        output.write(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
