#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -s validate_proposals.py, cwd=ROOT.
"""Validate complete prospective dictionaries without granting or launching runtime."""
from __future__ import annotations

import ast
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from scope_preflight import BASE, GRANT, LEASE, ROOT, ScopeRefused, bound_documents, read_scope


def main() -> None:
    """Use the actual copied pure guard on prospective original JSON dictionaries."""
    assert Path.cwd().resolve() == ROOT and sys.dont_write_bytecode
    raw = (BASE / 'http-command-packet.json').read_bytes()
    packet = json.loads(raw)
    grant = json.loads((BASE / 'GRANT_PROPOSAL.json').read_bytes())
    lease = json.loads((BASE / 'CORE_LEASE_PROPOSAL.json').read_bytes())
    actual_lease_raw = LEASE.read_bytes()
    actual_lease = json.loads(actual_lease_raw)
    grant_types = {'label': str, 'leaseId': str, 'status': str, 'consumed': bool,
                   'checkpoint': str, 'scope': str, 'packetSha256': str, 'qualifiedNativeUnits': bool,
                   'qualifiedBindings': list, 'qualifiedWorker': dict, 'nativeUnitProof': dict,
                   'workerZeroPolicyProof': dict, 'sourceIndependentReview': dict, 'outputRoot': str,
                   'issuedAtUtc': str, 'deadlineUtc': str}
    lease_types = {'owner': str, 'status': str, 'consumed': bool, 'checkpoint': str,
                   'packetSha256': str, 'parentOwnedAliases': dict,
                   'doNotRemoveBorrowedAliases': bool, 'historicalCfdGuestResidual': str}
    assert set(grant) == set(grant_types)
    assert set(lease) == set(lease_types)
    assert all(type(grant[key]) is expected for key, expected in grant_types.items())
    assert all(type(lease[key]) is expected for key, expected in lease_types.items())
    grant_reads, lease_reads = set(), set()
    for filename in ('scope_preflight.py', 'execute_http_packet.py'):
        tree = ast.parse((BASE / filename).read_bytes(), filename=filename)
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and isinstance(node.slice, ast.Constant):
                if node.value.id == 'grant':
                    grant_reads.add(node.slice.value)
                if node.value.id == 'lease':
                    lease_reads.add(node.slice.value)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                if node.func.attr == 'get' and node.args and isinstance(node.args[0], ast.Constant):
                    if node.func.value.id == 'grant':
                        grant_reads.add(node.args[0].value)
                    if node.func.value.id == 'lease':
                        lease_reads.add(node.args[0].value)
    assert grant_reads == set(grant)
    assert lease_reads <= set(lease)
    assert bound_documents(raw, grant, lease) == packet
    assert grant['packetSha256'] == lease['packetSha256'] == hashlib.sha256(raw).hexdigest()
    assert grant['qualifiedWorker'] == packet['qualifiedWorker']
    assert grant['nativeUnitProof'] == packet['qualifiedNativeUnitProof']
    assert grant['workerZeroPolicyProof'] == packet['qualifiedWorkerZeroPolicyProof']
    assert grant['sourceIndependentReview'] == packet['sourceIndependentReview']
    assert grant['qualifiedBindings'] == packet['qualifiedBindings']
    assert grant['qualifiedWorker']['sha256'] == '98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a'
    assert hashlib.sha256(Path(grant['qualifiedWorker']['path']).read_bytes()).hexdigest() == grant['qualifiedWorker']['sha256']
    frozen = ROOT / 'tests/workbench_service/test_native_export_http.py'
    assert hashlib.sha256(frozen.read_bytes()).hexdigest() == '8da9fa6a5826fd376177a90c96b1f8f6c70ed0bd3f61110ca4ce05d9f39e31e0'
    now = datetime.now(timezone.utc)
    assert datetime.fromisoformat(grant['issuedAtUtc'].replace('Z', '+00:00')) <= now
    assert (datetime.fromisoformat(grant['deadlineUtc'].replace('Z', '+00:00')) - now).total_seconds() > 30
    cases = []
    for name in ('missing_packet_sha', 'packet_sha_mismatch', 'old_label', 'old_checkpoint',
                 'unit_mismatch', 'worker_mismatch', 'wireproof_mismatch', 'extra_case', 'memory_cap', 'actual_available_lease', 'native_count', 'service_count', 'admission_count', 'outer_cap',
                 'argv_changed', 'argv_hash', 'case_order', 'legacy_flat_added', 'batch_cap', 'solver_cap',
                 'admission_cap', 'cleanup_cap', 'cancel_cap', 'serial_changed', 'retry_enabled',
                 'second_attempt', 'stop_policy', 'profile_cap', 'output_changed', 'grant_consumed',
                 'lease_consumed', 'extended_deadline'):
        p, g, current = copy.deepcopy((packet, grant, lease))
        match name:  # noqa: MATCH_OK -- explicit finite mutations; unexpected names fail.
            case 'missing_packet_sha': del g['packetSha256']
            case 'packet_sha_mismatch': pass
            case 'old_label': g['label'] = '15-native-signed-zero-http-001'
            case 'old_checkpoint': g['checkpoint'] = 'native-signed-zero-repair-20261103T063030Z'
            case 'unit_mismatch': g['nativeUnitProof']['strict_json']['sha256'] = '0' * 64
            case 'worker_mismatch': g['qualifiedWorker']['sha256'] = '0' * 64
            case 'wireproof_mismatch': g['workerZeroPolicyProof'] = 'UNKNOWN'
            case 'extra_case': p['commands'].append(copy.deepcopy(p['commands'][0]))
            case 'memory_cap': p['jobMemoryBytes'] += 1
            case 'actual_available_lease': current = actual_lease
            case 'native_count': p['commands'][0]['nativeChildren'] += 1
            case 'service_count': p['commands'][0]['serviceChildren'] += 1
            case 'admission_count': p['commands'][3]['configurationAdmissionChildren'] = 0
            case 'outer_cap': p['commands'][0]['outerWallS'] += 1
            case 'argv_changed': p['commands'][0]['argv'].append('--discovery')
            case 'argv_hash': p['commands'][0]['argvSha256'] = '0' * 64
            case 'case_order': p['commands'].reverse()
            case 'legacy_flat_added': p['commands'][0]['scenario'] = 'legacy_flat'
            case 'batch_cap': p['batchWallS'] += 1
            case 'solver_cap': p['solverWallS'] += 1
            case 'admission_cap': p['validationSolverWallS'] += 1
            case 'cleanup_cap': p['cleanupReserveS'] -= 1
            case 'cancel_cap': p['cancelGraceS'] += 1
            case 'serial_changed': p['serial'] = False
            case 'retry_enabled': p['automaticRetry'] = True
            case 'second_attempt': p['attempts'] = 2
            case 'stop_policy': p['stopFirstFailure'] = False
            case 'profile_cap': p['profileCaseCeiling'] = 21
            case 'output_changed': g['outputRoot'] += '-other'
            case 'grant_consumed': g['consumed'] = True
            case 'lease_consumed': current['consumed'] = True
            case 'extended_deadline': g['deadlineUtc'] = '2026-11-03T13:14:38.158Z'
            case unexpected: raise AssertionError(unexpected)
        candidate = json.dumps(p).encode()
        if name != 'missing_packet_sha':
            g['packetSha256'] = hashlib.sha256(candidate).hexdigest()
        current['packetSha256'] = g.get('packetSha256', '')
        if name == 'packet_sha_mismatch':
            candidate += b' '
        try:
            bound_documents(candidate, g, current)
        except (ScopeRefused, KeyError) as error:
            cases.append({'scenarioId': name, 'criterionRef': 'HF1.concrete-grant',
                          'expectedBehavior': 'reject', 'verdict': 'PASS', 'observed': str(error)})
        else:
            raise AssertionError(name)
    try:
        read_scope(BASE / 'http-command-packet.json', BASE / 'GRANT_PROPOSAL.json')
    except ScopeRefused as error:
        cases.append({'scenarioId': 'proposal_path_is_not_actual_grant', 'criterionRef': 'HF1.no-authority',
                      'expectedBehavior': 'reject', 'verdict': 'PASS', 'observed': str(error)})
    else:
        raise AssertionError('Prospective proposal must not be usable as actual grant')
    assert actual_lease['status'] == 'available' and actual_lease['owner'] is None
    assert LEASE.read_bytes() == actual_lease_raw
    assert not GRANT.exists() and not Path(packet['proposedOutputRoot']).exists()
    assert not any(name in sys.modules for name in ('tools.three_qa', 'tools.workbench_service', 'win32job'))
    report = {'status': 'PROSPECTIVE_GRANT_AND_LEASE_PURE_VALIDATED_NOT_RUNTIME',
              'packetSha256': hashlib.sha256(raw).hexdigest(),
              'grantTopLevelKeys': sorted(grant), 'grantTypes': {key: type(value).__name__ for key, value in grant.items()},
              'actualGuardGrantKeys': sorted(grant_reads), 'leaseTopLevelKeys': sorted(lease),
              'leaseTypes': {key: type(value).__name__ for key, value in lease.items()},
              'actualGuardLeaseKeys': sorted(lease_reads), 'allRequiredKeysTypesPresent': True,
              'noRequestTemplateContainer': True, 'shaQualificationAgreement': True,
              'negativeCases': cases, 'actualCoreLeaseAvailableUnchanged': True, 'actualGrantAbsent': True,
              'outputAbsent': True, 'runtimeImports': False, 'runtimeInvocations': 0}
    (BASE / 'PROPOSAL_PURE_PROOF.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'grantKeys': len(grant), 'leaseKeys': len(lease),
                      'guardRequiredGrantKeys': len(grant_reads), 'negativeCases': len(cases)}))


if __name__ == '__main__':
    main()
