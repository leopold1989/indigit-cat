#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: only through this checkpoint execute_http_packet.py and NEW parent grant.
"""Exactly the unchanged legacy_flat method plus original signed-zero evidence."""
from __future__ import annotations
from pathlib import Path
from contextlib import ExitStack
import hashlib
import json
import math
import os
import site
import sys
import types
import unittest
from unittest.mock import patch
from scope_preflight import INITIAL, ROOT, read_scope


def main() -> int:
    if (Path.cwd().resolve() != ROOT or sys.version_info[:3] != (3, 12, 6)
            or site.ENABLE_USER_SITE or not sys.dont_write_bytecode
            or os.environ.get('WB_EXPORT_OWNED_RUNTIME') != 'registered-owned-job'):
        raise SystemExit('Fixed Python -B -s, ROOT and registered owned runtime required')
    if len(sys.argv) != 2 or sys.argv[1] not in INITIAL:
        raise SystemExit('Only legacy_flat is selectable in this one-case packet')
    packet, grant = read_scope(Path(os.environ['WB_EXPORT_PACKET']), Path(os.environ['WB_EXPORT_GRANT']))
    command = next(c for c in packet['commands'] if c['scenario'] == sys.argv[1])
    output = Path(os.environ['WB_HTTP_EVIDENCE']).resolve()
    if output != Path(grant['outputRoot']).resolve() / command['outputTag'] or output.exists():
        raise SystemExit('Fresh exact parent-bound case output required')
    output.mkdir(parents=True)
    sys.path.insert(0, str(ROOT))
    namespace = types.ModuleType('tests')
    namespace.__path__ = [str(ROOT / 'tests')]
    sys.modules['tests'] = namespace
    suite = unittest.defaultTestLoader.loadTestsFromName(
        'tests.workbench_service.test_native_export_http.NativeExportHttpTests.test_' + sys.argv[1])
    if suite.countTestCases() != 1:
        raise SystemExit('Exactly one existing test method required')
    from tests.workbench_service import test_http_api as h
    from tools.workbench_service.contracts import Record
    from tools.mcp_lab.process_identity import process_identity
    import pywintypes
    import win32api
    import win32process
    original_wait = h.HttpTests.wait
    dll_file = output / 'actual-loaded-dlls.json'

    def observe_wait(owner: h.HttpTests, run_id: str, states: set[str]) -> Record:
        """Observe the same live Ready worker; preserve the original wait result."""
        job = original_wait(owner, run_id, states)
        if job['state'] == 'ready' and not dll_file.exists():
            expected = job['process']
            observation = {'status': 'UNKNOWN', 'prelaunchGate': False, 'expectedIdentity': expected}
            try:
                with ExitStack() as stack:
                    handle = win32api.OpenProcess(0x0400 | 0x0010, False, expected['pid'])
                    stack.callback(handle.Close)
                    identity = process_identity(expected['pid'], int(handle))
                    if (identity['creationFileTime'], identity['executableHash']) != (expected['creationFileTime'], expected['executableHash']):
                        raise OSError('Live worker identity differs; module evidence unavailable')
                    paths = [win32process.GetModuleFileNameEx(handle, module) for module in win32process.EnumProcessModules(handle)]
                    observation.update(status='OBSERVED_LOADED_MODULES', actualIdentity=identity, modules=[
                        {'path': name, 'sha256': hashlib.sha256(Path(name).read_bytes()).hexdigest()} for name in paths])
            except (OSError, pywintypes.error) as error:
                observation['reason'] = str(error)
            dll_file.write_text(json.dumps(observation, indent=2), encoding='utf-8')
        return job

    with patch.object(h.HttpTests, 'wait', observe_wait):
        with (output / 'unittest.txt').open('x', encoding='utf-8') as stream:
            result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    if not dll_file.exists():
        dll_file.write_text(json.dumps({'status': 'UNKNOWN', 'prelaunchGate': False,
            'reason': 'No live Ready worker observed; static PE/disk resolution is not loaded-module evidence'}), encoding='utf-8')
    passed = result.wasSuccessful() and result.testsRun == 1 and not result.skipped
    if passed:
        originals = sorted(output.glob('*/store/run_*/recording-v2/run_*/*/1.P'))
        counts = sorted(output.glob('*/launch-counts.json'))
        if len(originals) != 1 or len(counts) != 1:
            raise SystemExit('Exactly one original native run/count receipt required')
        launches = json.loads(counts[0].read_bytes())
        passed = (launches['expectedNative'] == 1 and len(launches['observedNativeJournalRoots']) == 1
                  and launches['observedServiceProcesses'] == 1 and launches['cliSolvers'] == 0)
        original = originals[0]
        samples = json.loads(original.read_bytes())
        supplement = json.loads(original.with_suffix('.S').read_bytes())
        side = supplement['sides'][0]
        tokens = dict(zip((column['name'] for column in side['columns']), side['rows'][0].strip().split(','), strict=True))
        proof = []
        for column, field in (('brake_x_N', 'brakeForceN'), ('aero_x_N', 'aeroForceN')):
            value = samples[0]['sides'][0]['motion'][field]
            csv_value = float(tokens[column])
            matched = (isinstance(value, float) and value == csv_value == 0
                       and math.copysign(1, value) == math.copysign(1, csv_value) == -1)
            proof.append({'column': column, 'field': field, 'csvToken': tokens[column],
                          'jsonValue': value, 'jsonType': type(value).__name__, 'negativeZeroMatched': matched})
            passed = passed and matched
        (output / 'signed-zero-original-proof.json').write_text(json.dumps(
            {'originalP': str(original), 'originalS': str(original.with_suffix('.S')),
             'consumerAccepted': result.wasSuccessful(), 'proof': proof, 'passed': passed}, indent=2), encoding='utf-8')
    (output / 'result.json').write_text(json.dumps({'scenario': sys.argv[1], 'testsRun': result.testsRun,
        'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped),
        'passed': passed, 'argv': sys.argv, 'cwd': str(ROOT), 'scientificStatus': 'unvalidated'}, indent=2), encoding='utf-8')
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
