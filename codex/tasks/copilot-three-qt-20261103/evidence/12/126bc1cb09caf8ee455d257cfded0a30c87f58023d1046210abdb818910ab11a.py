#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: rtk FIXED_PYTHON -X utf8 -B -s <this file>, cwd=ROOT.
"""Exercise only the pure packet guard; never import the HTTP test or runtime."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Final

from scope_preflight import BASE, BUILD, CHECKPOINT, GRANT, LABEL, LEASE, OLD_WORKER_SHA
from scope_preflight import PYTHON, ScopeRefused, UNITS, bound_documents, read_scope

PREPARED: Final = json.loads((BASE / 'http-command-packet.json').read_bytes())


def main() -> None:
    """Given synthetic metadata, mutate one actual guard boundary at a time."""
    packet = copy.deepcopy(PREPARED)
    packet['qualificationStatus'] = 'QUALIFIED'
    packet['qualifiedWorker'].update(canonicalPath=str(BUILD / 'vehicle_workbench_worker.exe'), sha256='a' * 64, bytes=1)
    packet['qualifiedNativeUnitProof'] = {key: {'path': str(BUILD / ('PURE_ONLY_' + key)), 'sha256': 'b' * 64} for key in UNITS}
    packet['sourceIndependentReview'] = {'path': str(BUILD / 'PURE_ONLY_REVIEW'), 'sha256': 'c' * 64}
    packet['qualifiedWorkerZeroPolicyProof'] = {
        'kind': 'selected-real-WorkerTest-P/S-zero-policy', 'families': ['legacy', 'extended', 'dynamic'],
        'nativeApplications': 3, 'workerSha256': 'a' * 64,
        'binding': {'path': str(BUILD / 'PURE_ONLY_WORKER_PS_RECEIPT'), 'sha256': 'e' * 64, 'bytes': 1}}
    grant = {'label': LABEL, 'leaseId': LABEL, 'status': 'granted', 'consumed': False,
             'scope': 'native signed-zero legacy_flat HTTP one-case', 'checkpoint': CHECKPOINT,
             'outputRoot': packet['proposedOutputRoot'], 'qualifiedNativeUnits': True,
             'qualifiedBindings': [{'path': 'PURE_ONLY_NOT_A_REAL_BINDING'}],
             'qualifiedWorker': packet['qualifiedWorker'], 'nativeUnitProof': packet['qualifiedNativeUnitProof'],
             'sourceIndependentReview': packet['sourceIndependentReview'],
             'workerZeroPolicyProof': packet['qualifiedWorkerZeroPolicyProof'],
             'issuedAtUtc': packet['grantNotBeforeUtc'], 'deadlineUtc': packet['checkpointDeadlineUtc']}
    lease = {'owner': LABEL, 'status': 'held', 'consumed': False, 'checkpoint': CHECKPOINT}
    scenarios = []
    for name in ('schema_only_positive', 'prepared_unknown', 'old_grant', 'consumed_grant', 'available_lease',
                 'wrong_owner', 'consumed_lease', 'old_checkpoint', 'lease_checkpoint', 'packet_sha', 'lease_sha',
                 'extra_case', 'other_case', 'extra_argv', 'wrong_python', 'wrong_output', 'wrong_build',
                 'native_budget', 'service_budget', 'admission_budget', 'cli_budget', 'memory_budget',
                 'solver_budget', 'validation_budget', 'outer_budget', 'cleanup_reserve', 'retry', 'parallel',
                 'old_worker', 'unknown_worker', 'unknown_units', 'unknown_review', 'extended_deadline', 'old_issuance',
                 'unknown_wireproof', 'wireproof_grant_mismatch', 'global_marker_as_wireproof',
                 'python_unit_consumer_as_wireproof', 'missing_dynamic_family', 'wireproof_native_count',
                 'wireproof_worker_mismatch', 'wireproof_receipt_unknown'):
        p, g, current = copy.deepcopy((packet, grant, lease))
        match name:  # noqa: MATCH_OK -- finite explicit adversarial cases; unexpected name fails.
            case 'schema_only_positive': pass
            case 'prepared_unknown': p = copy.deepcopy(PREPARED)
            case 'old_grant': g['label'] = '15-native-http-export-001'
            case 'consumed_grant': g['consumed'] = True
            case 'available_lease': current = json.loads(LEASE.read_bytes())
            case 'wrong_owner': current['owner'] = 'other'
            case 'consumed_lease': current['consumed'] = True
            case 'old_checkpoint': p['checkpoint'] = 'native-ui-export-verification-20261103T042509Z'
            case 'lease_checkpoint': current['checkpoint'] = 'old'
            case 'packet_sha' | 'lease_sha': pass
            case 'extra_case': p['commands'].append(copy.deepcopy(p['commands'][0]))
            case 'other_case': p['commands'][0]['scenario'] = 'legacy_grade'
            case 'extra_argv': p['commands'][0]['argv'].append('reset_cache')
            case 'wrong_python': p['commands'][0]['argv'][1] = 'python.exe'
            case 'wrong_output': p['proposedOutputRoot'] += '-other'
            case 'wrong_build': p['qualifiedBuildRoot'] += '-old'
            case 'native_budget': p['initialNativeChildren'] = 2
            case 'service_budget': p['serviceChildren'] = 2
            case 'admission_budget': p['configurationAdmissionChildren'] = 1
            case 'cli_budget': p['cliChildren'] = 1
            case 'memory_budget': p['jobMemoryBytes'] += 1
            case 'solver_budget': p['solverWallS'] += 1
            case 'validation_budget': p['validationSolverWallS'] += 1
            case 'outer_budget': p['commands'][0]['outerWallS'] += 1
            case 'cleanup_reserve': p['cleanupReserveS'] = 0
            case 'retry': p['automaticRetry'] = True
            case 'parallel': p['serial'] = False
            case 'old_worker': p['qualifiedWorker']['sha256'] = OLD_WORKER_SHA
            case 'unknown_worker': p['qualifiedWorker']['sha256'] = 'UNKNOWN'
            case 'unknown_units': p['qualifiedNativeUnitProof']['strict_json'] = 'UNKNOWN'
            case 'unknown_review': p['sourceIndependentReview'] = 'UNKNOWN'
            case 'extended_deadline': g['deadlineUtc'] = '2026-11-03T08:25:10Z'
            case 'old_issuance': g['issuedAtUtc'] = '2026-11-03T05:00:00Z'
            case 'unknown_wireproof': p['qualifiedWorkerZeroPolicyProof'] = 'UNKNOWN'
            case 'wireproof_grant_mismatch': g['workerZeroPolicyProof'] = 'UNKNOWN'
            case 'global_marker_as_wireproof': p['qualifiedWorkerZeroPolicyProof']['kind'] = 'SIGNED_ZERO_JSON'
            case 'python_unit_consumer_as_wireproof': p['qualifiedWorkerZeroPolicyProof']['kind'] = 'python-native-unit-consumer'
            case 'missing_dynamic_family': p['qualifiedWorkerZeroPolicyProof']['families'] = ['legacy', 'extended']
            case 'wireproof_native_count': p['qualifiedWorkerZeroPolicyProof']['nativeApplications'] = 1
            case 'wireproof_worker_mismatch': p['qualifiedWorkerZeroPolicyProof']['workerSha256'] = 'f' * 64
            case 'wireproof_receipt_unknown': p['qualifiedWorkerZeroPolicyProof']['binding'] = 'UNKNOWN'
            case unexpected: raise AssertionError(unexpected)
        raw = json.dumps(p).encode()
        g['packetSha256'] = hashlib.sha256(raw).hexdigest()
        current['packetSha256'] = g['packetSha256']
        if name == 'packet_sha':
            raw += b' '
        if name == 'lease_sha':
            current['packetSha256'] = 'd' * 64
        rejected, reason = False, ''
        try:
            bound_documents(raw, g, current)
        except ScopeRefused as error:
            rejected, reason = True, str(error)
        expected_rejection = name != 'schema_only_positive'
        assert rejected == expected_rejection, (name, rejected, reason)
        scenarios.append({'scenarioId': name, 'criterionRef': 'NZ3.scope', 'surface': 'pure Python guard',
                          'expected': 'reject' if expected_rejection else 'schema accept only; no authority',
                          'observed': 'rejected: ' + reason if rejected else 'schema accepted', 'verdict': 'PASS'})
    for name, packet_path, grant_path in (
        ('wrong_concrete_packet', BASE / 'old-packet.json', GRANT),
        ('wrong_concrete_grant', BASE / 'http-command-packet.json', BASE / 'old-grant.json')):
        try:
            read_scope(packet_path, grant_path)
        except ScopeRefused as error:
            scenarios.append({'scenarioId': name, 'criterionRef': 'NZ3.binding', 'surface': 'pure Python file boundary',
                              'expected': 'reject before file access', 'observed': str(error), 'verdict': 'PASS'})
        else:
            raise AssertionError(name)
    for filename in ('scope_preflight.py', 'execute_http_packet.py', 'run_selected.py', 'verify_pure.py'):
        ast.parse((BASE / filename).read_bytes(), filename=filename)
    assert math.copysign(1, json.loads('-0')) == 1
    assert math.copysign(1, json.loads('-0.0')) == -1
    assert not GRANT.exists(), 'Preparation must never create an executable parent grant'
    assert not Path(PREPARED['proposedOutputRoot']).exists(), 'Runtime output must remain absent'
    assert not any(name in sys.modules for name in ('tools.three_qa', 'tools.workbench_service', 'tests.workbench_service.test_native_export_http', 'win32job'))
    result = {'status': 'PURE_CHECKS_PASS_HTTP_NOTEXECUTED', 'invocation': 'rtk ' + PYTHON + ' -X utf8 -B -s .omo/evidence/three-qt-full/native-signed-zero-repair-20261103T063030Z/http-reproduction/verify_pure.py',
              'scenarios': scenarios, 'negativeCases': len(scenarios) - 1, 'informationalPythonSemanticsNotProducerProof': {'integerMinusZeroLosesSign': True, 'floatingMinusZeroRetainsSign': True},
              'syntaxParsed': 4, 'syntheticMetadataOnly': True, 'syntheticGrantPersisted': False, 'httpTestImported': False,
              'nativeLaunched': 0, 'serviceLaunched': 0, 'httpRequests': 0, 'runtimeAcceptance': 'NOTEXECUTED'}
    (BASE / 'guard-negative-purechecks.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({'status': result['status'], 'checks': len(scenarios), 'negativeCases': len(scenarios) - 1}))


if __name__ == '__main__':
    main()
