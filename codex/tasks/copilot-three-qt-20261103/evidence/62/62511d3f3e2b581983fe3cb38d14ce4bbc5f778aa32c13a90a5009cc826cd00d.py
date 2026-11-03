#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: rtk fixedPython -X utf8 -B -s <this file>, explicit ROOT cwd.
"""Read frozen artifacts and ASTs only; never import or execute product runtime."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import site
import sys
from scope_preflight import BASE, ROOT, INITIAL, COUNTS, GRANT, LEASE
from validate_proposals import main as validate_proposals


def main() -> None:
    """Qualify exact bytes, statically count unchanged branches, then run pure guard."""
    assert Path.cwd().resolve() == ROOT and sys.version_info[:3] == (3, 12, 6)
    assert sys.dont_write_bytecode and not site.ENABLE_USER_SITE
    packet = json.loads((BASE / 'http-command-packet.json').read_bytes())
    rows = []
    bindings = [*packet['bindings'], *packet['qualifiedBindings'],
                *packet['qualifiedNativeUnitProof'].values(), packet['qualifiedWorker'],
                packet['sourceIndependentReview'], packet['qualifiedWorkerZeroPolicyProof']['binding']]
    for b in bindings:
        p = Path(b['path'])
        raw = p.read_bytes()
        assert str(p.resolve(strict=True)).casefold() == b['canonicalPath'].casefold(), str(p)
        assert len(raw) == b['bytes'] > 0, str(p)
        assert hashlib.sha256(raw).hexdigest() == b['sha256'], str(p)
        rows.append(b)
    assert packet['executorSha256'] == hashlib.sha256((BASE / 'execute_http_packet.py').read_bytes()).hexdigest()
    for f in ('scope_preflight.py', 'run_selected.py', 'execute_http_packet.py', 'validate_proposals.py', 'verify_packet_pure.py'):
        compile((BASE / f).read_bytes(), str(BASE / f), 'exec')
    test_path = ROOT / 'tests/workbench_service/test_native_export_http.py'
    tree = ast.parse(test_path.read_bytes())
    recorded = next(n.value for n in tree.body if isinstance(n, ast.AnnAssign) and n.target.id == 'COUNTS')
    recorded = ast.literal_eval(recorded)
    klass = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NativeExportHttpTests')
    methods = {n.name: n for n in klass.body if isinstance(n, ast.FunctionDef)}
    happy_indices = {'legacy_grade': 1, 'extended_flat': 2, 'extended_grade': 3, 'dynamic_bsfc': 5, 'dynamic_rate': 6}
    count_rows = []
    for name in INITIAL:
        method = methods['test_' + name]
        starts = sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                     and n.func.attr == 'start' for n in ast.walk(method))
        admissions = 0
        provenance = [f'tests/workbench_service/test_native_export_http.py:{method.lineno}']
        if name in happy_indices:
            target = happy_indices[name]
            assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                       and n.func.attr == 'completed' and ast.literal_eval(n.args[0]) == target for n in ast.walk(method))
            admissions = int(target >= 5)
            assert starts == 0
            provenance.append('completed():216 launch once; 217..235 one configuration POST only for index>=5; 236 ready submits once')
        if name in ('files_recovery', 'corrupt_recovery'):
            assert starts == 0
            starts = sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                         and n.func.attr == 'start' for n in ast.walk(methods['interrupted_export']))
            provenance.append('interrupted_export():338 launch once; 351 start once; 355 reconciliation never resends native')
        simulation = int(name != 'mapped_history')
        total_native, services = simulation + admissions, 1 + starts
        assert (total_native, services, admissions) == COUNTS[name]
        assert recorded[name] == total_native
        command = next(c for c in packet['commands'] if c['scenario'] == name)
        assert (command['nativeChildren'], command['serviceChildren'], command['configurationAdmissionChildren']) == (total_native, services, admissions)
        provenance.extend(['test_http_api.py:62..89 Process creates one service; 180..185 start appends exactly one',
                           'configurations.py:110..115 one admission Worker; solver min(10, template cap)',
                           'application.py:502..512 _launch creates one recording-v2 Worker; no CLI invocation'])
        count_rows.append({'scenario': name, 'nativeTotal': total_native, 'simulationNative': simulation,
                           'configurationAdmissionNative': admissions, 'services': services, 'cliSolvers': 0,
                           'argvSha256': command['argvSha256'], 'sourceRefs': provenance})
    assert sum(r['nativeTotal'] for r in count_rows) == 11 <= 12
    assert sum(r['services'] for r in count_rows) == 15 <= 16
    assert sum(r['configurationAdmissionNative'] for r in count_rows) == 2
    assert len(count_rows) == 10 <= 20 and 'legacy_flat' not in INITIAL
    schema = json.loads((ROOT / 'workbench/contracts/workbench-api-v1.schema.json').read_bytes())
    assert schema['x-resourceProfiles']['verification-1']['maxCasesPerBatch'] == 20
    assert schema['x-resourceProfiles']['interactive-1']['maxCasesPerBatch'] == 1
    counts_report = {'status': 'PASS_PURE_STATIC_NOT_RUNTIME', 'rows': count_rows,
                     'totals': {'native': 11, 'simulationNative': 9, 'admissionNativeSubset': 2, 'services': 15, 'cli': 0},
                     'profileMeaning': 'Ten serial case invocations; each run retains caseCount/maxCasesPerBatch=1; verification ceiling remains20.',
                     'mappedHistory': 'Seeded negative-only; zero native, two real services; never positive native/map/CFD proof.'}
    (BASE / 'STATIC_COUNTS_PROOF.json').write_text(json.dumps(counts_report, indent=2), encoding='utf-8')
    units = packet['qualifiedNativeUnitProof']
    formatter = json.loads(Path(units['format']['path']).read_bytes())
    assert formatter['continuousFormatterParityPassed'] and formatter['manualDynamicQtParity']
    assert (formatter['formatCases'], formatter['manifestCases'], formatter['replayCases']) == (12, 12, 12)
    assert Path(units['session']['path']).read_text(encoding='utf-8').startswith('PASS workbench.session\n')
    for label in ('strict_json', 'canonical_optional', 'uint64_exact'):
        assert Path(units[label]['path']).read_text(encoding='utf-8').startswith('[PASS] ' + label + ' ')
    receipts = []
    names = {'configure', 'build', 'dynamic-strict_json', 'dynamic-canonical_optional', 'dynamic-uint64_exact',
             'recording-format', 'session', 'worker-signed-zero-v2'}
    for b in packet['qualifiedBindings']:
        p = Path(b['path'])
        if p.name.removesuffix('.receipt.json') in names and p.name.endswith('.receipt.json'):
            r = json.loads(p.read_bytes())
            assert r['exitCode'] == 0 and r['cleanupConfirmed'] is True and r['ownedJobActiveAfterCleanup'] == 0
            assert not r['unexpectedActiveDescendants']
            receipts.append(b)
    assert len(receipts) == 8
    worker_receipt = json.loads(Path(packet['currentProducerQualification']['workerReceipt']).read_bytes())
    assert worker_receipt['observedNativeWorkers'] == 3 and worker_receipt['batchesAcknowledged'] == 6
    before = LEASE.read_bytes()
    assert not GRANT.exists() and not Path(packet['proposedOutputRoot']).exists()
    validate_proposals()
    assert LEASE.read_bytes() == before
    assert not any(n in sys.modules for n in ('tools.three_qa', 'tools.workbench_service', 'win32job'))
    report = {'status': 'PASS_PURE_PREPARATION_NOT_RUNTIME', 'qualifiedFileMetadataChecked': rows,
              'eightHistoricalCommandReceiptsChecked': receipts, 'counts': counts_report['totals'],
              'runtimeImports': False, 'nativeLaunches': 0, 'serviceLaunches': 0, 'httpRequests': 0,
              'actualGrantAbsent': True, 'actualLeaseBytesUnchanged': True, 'freshOutputAbsent': True,
              'rootRegistrationBoundary': ['application.py:510..513 Worker enter before public job.process publication',
                  'native_rpc.py:66..78 atomic suspended spawn, retained identity, observe(job), resume',
                  'native_process.py:57..75 observe Job PID identities; explicit preexisting-root registration is absent'],
              'rootRegistrationVerdict': 'Source boundary recorded; no new runtime reproduction and no product edit. Existing historical receipt proof remains distinct.',
              'scientificStatus': 'unvalidated'}
    (BASE / 'PURE_PREFLIGHT_PROOF.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'qualifiedBindingsChecked': len(rows),
                      'historicalReceipts': len(receipts), 'native': 11, 'services': 15,
                      'runtimeLaunches': 0}))


if __name__ == '__main__':
    main()
