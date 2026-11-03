#!/usr/bin/env -S uv run --script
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
import importlib.machinery
import inspect
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import site
from native_scope import GRANT, ScopeRefused, read_authorization
from verify_native_scope import pure_checks
from typing import Final

ROOT: Final = Path('C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench')
BASE: Final = Path(__file__).resolve().parent
OWNED: Final = ('src/workbench_worker.cpp', 'tests/workbench_worker_test.py')


def main() -> None:
    """Freeze evidence of static checks without claiming native execution."""
    if Path.cwd().resolve() != ROOT or sys.version_info[:3] != (3, 12, 6) or not sys.dont_write_bytecode or site.ENABLE_USER_SITE:
        raise SystemExit('Explicit ROOT cwd and fixed Python3.12.6 -B -s required')
    def audit(event: str, _args: tuple) -> None:
        if event in ('subprocess.Popen', 'os.system', 'socket.bind', 'socket.connect'):
            raise ScopeRefused('Source-only preflight forbids process/network execution')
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
    if len(packet['nativeSourceBindings']) != 171:
        raise SystemExit('Exact 171 frozen native inputs required')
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
    from tools import three_qa as qa
    import win32job
    api_checks = {name: callable(getattr(qa.OwnedJob, name, None))
                  for name in ('attach', 'birth', 'active', 'settle', 'stop', '__enter__', '__exit__')}
    api_checks.update({name: callable(getattr(win32job, name, None))
                       for name in ('QueryInformationJobObject', 'SetInformationJobObject')})
    if not all(api_checks.values()):
        raise SystemExit('Existing OwnedJob/Win32 API absent')
    if tuple(inspect.signature(qa.OwnedJob.birth).parameters) != ('self', 'child'):
        raise SystemExit('OwnedJob birth signature differs')
    tests_spec = importlib.machinery.PathFinder.find_spec('tests', sys.path)
    if tests_spec is None or str(ROOT / 'tests') not in tuple(tests_spec.submodule_search_locations or ()):
        raise SystemExit('Exact unittest package resolution would not use ROOT/tests')
    if GRANT.exists():
        raise SystemExit('Preparation requires new grant absent')
    try:
        read_authorization(packet_path, GRANT)
    except FileNotFoundError:
        grant_absent_denied = True
    else:
        raise SystemExit('Missing parent grant unexpectedly authorized')
    guard_cases = pure_checks(packet)
    syntax = []
    for name in ('execute_packet.py', 'preflight.py', 'native_scope.py', 'verify_native_scope.py'):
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
    source_ready = json.loads(Path(packet['sourceOnlyReady']['path']).read_bytes())
    for item in [*source_ready['ownedEditFiles'], *source_ready['restoredGlobalFiles']]:
        if hashlib.sha256((ROOT / item['path']).read_bytes()).hexdigest() != item['currentSha256']:
            raise SystemExit('SOURCE_ONLY_READY frozen code/restoration drift: ' + item['path'])
    guard_result = {'status': 'PASS_PURE_ONLY_NOT_RUNTIME', 'scenarios': guard_cases,
                    'checks': len(guard_cases), 'negativeCases': len(guard_cases) - 1,
                    'missingGrantDeniedBeforeRuntimeImports': grant_absent_denied,
                    'syntheticGrantPersisted': False, 'processOrNetworkStarted': False}
    (BASE / 'guard-negative-purechecks.json').write_text(json.dumps(guard_result, indent=2), encoding='utf-8')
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
              'sourceDiff': packet['sourcePatch']['path'], 'ownedJobWin32APIs': api_checks,
              'unittestPackageResolution': list(tests_spec.submodule_search_locations),
              'newParentGrantAbsent': True, 'newParentGrantMissingDenied': grant_absent_denied,
              'guardNegativeCases': len(guard_cases) - 1, 'ownedJobCreated': False, 'nativeExecuted': False,
              'nativePSParity': 'PENDING', 'http': 'NOT_RUN', 'scientificStatus': 'unvalidated'}
    with (BASE / 'preflight-final.json').open('x', encoding='utf-8') as output:
        output.write(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
