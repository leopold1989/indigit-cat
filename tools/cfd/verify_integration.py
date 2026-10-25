"""Registered CFD QA. Unimplemented/live-blocked scenarios always return nonzero.

Software fixtures remain software evidence even when their assertions pass.
Usage (from SourceRoot): python tools/cfd/verify_integration.py --context ABS_JSON
--scenario NAME --evidence NEW_ABSOLUTE_DIRECTORY
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.cfd.contracts import ContractError, digest, encoded, strict_json
from tools.cfd import job, linux_job

SCENARIOS = {'application-alpha-domain-reject': '11', 'application-domain-reject': '11', 'application-freeze-replay': '11', 'application-map-tamper': '11', 'application-old-schema-compat': '11', 'bundle-no-false-completion': '18', 'bundle-replay-and-rights': '18', 'deployed-cli-qt': '16', 'deployed-missing-plugin-or-runtime': '16', 'final-code-oracles': 'F2', 'final-ideal-state': 'F4', 'final-plan-compliance': 'F1', 'final-real-gui': 'F3', 'job-cancel-isolation': '7', 'job-command-injection': '7', 'job-ranks-and-block-budgets': '7', 'job-resource-limit': '7', 'job-schema1-readonly': '7', 'job-seal-reopen': '7', 'job-storage-failure': '7', 'job-unknown-recovery': '7', 'live-budget-or-nonconvergence': '17', 'live-cavity-job': '7', 'live-matched-body-map-physics': '17', 'live-standard-three-grid': '17', 'map-fixed-and-scanned-axes': '10', 'map-hash-tamper': '10', 'map-missing-grid-or-geometry': '10', 'map-unqualified-rejected': '10', 'physics-attitude-domain-reject': '13', 'physics-joint-convergence': '13', 'physics-no-double-load-or-commit': '13', 'physics-six-wrench-oracles': '13', 'qt-job-cancel-reopen': '14', 'qt-job-environment-missing': '14', 'qt-job-happy': '14', 'qt-map-export-replay': '15', 'qt-map-unsupported-or-stale': '15', 'quality-missing-evidence': '9', 'quality-small-grid-unstable-loads': '9', 'quality-stable-three-grid': '9', 'result-bad-topology-units': '8', 'result-box-oracle': '8', 'result-partial-surface': '8', 'result-unsupported-format': '8', 'viewer-real-fields': '12', 'viewer-stale-or-invalid-fields': '12'}

SOFTWARE = {
 'job-command-injection': ['tools.cfd.tests.test_job.JobCliTests.test_command_injection_rejected_without_side_effect',
                           'tools.cfd.tests.test_job.JobCliTests.test_injection_reaches_actual_cli_boundary'],
 'job-schema1-readonly': ['tools.cfd.tests.test_job_contract.JobContractTests.test_schema1_readonly_and_stale_log',
                          'tools.cfd.tests.test_job_contract.JobContractTests.test_future_schema_rejected'],
 'job-ranks-and-block-budgets': ['tools.cfd.tests.test_job.JobCliTests.test_explicit_parallel_request_is_not_silently_serial',
                                'tools.cfd.tests.test_job.JobCliTests.test_overbudget_refused_by_actual_cli',
                                'tools.cfd.tests.test_job.BudgetTests'],
 'job-storage-failure': ['tools.cfd.tests.test_job.LogicalWriterTests.test_budget_failure_is_before_target_creation',
                         'tools.cfd.tests.test_job.LogicalWriterTests.test_flush_failure_retains_written_bytes_and_unresolved_precharge'],
 'job-unknown-recovery': ['tools.cfd.tests.test_job.JobCliTests.test_unverified_complete_reopens_as_unknown_without_mutation',
                          'tools.cfd.tests.test_job.LogicalWriterTests.test_crash_journal_truncation_does_not_reset',
                          'tools.cfd.tests.test_job.OwnershipTests.test_failed_owner_leaves_claim_and_does_not_reclaim_stale'],
 'job-seal-reopen': ['tools.cfd.tests.test_job.SealBytesTests',
                     'tools.cfd.tests.test_job.LogicalWriterTests.test_tampered_data_is_unknown_on_reopen',
                     'tools.cfd.tests.test_job.OwnershipTests.test_no_replace_publication_preserves_existing_bytes'],
 'job-cancel-isolation': ['tools.cfd.tests.test_job.JobCliTests.test_cancel_unknown_does_not_kill_unrelated_bounded_process'],
 'job-resource-limit': ['tools.cfd.tests.test_job.LogicalWriterTests.test_concurrent_predebits_cannot_spend_same_remaining_bytes',
                         'tools.cfd.tests.test_job.OwnershipTests.test_concurrent_claim_is_persistent_and_exclusive'],
 'live-cavity-job': ['tools.cfd.tests.test_job.JobCliTests.test_preflight_reports_valid_contract_but_real_missing_capabilities']}
FULL_SOFTWARE = frozenset(('job-command-injection', 'job-schema1-readonly'))
# Scenarios delivered by the Qt/field/map tasks: the handler runs the actual
# registered CTest target in the build directory from the context. A missing
# build directory, missing binary or failing test is never turned into a pass.
CTEST = {
    'qt-job-happy': r'^cfd\.qt_job$',
    'qt-job-cancel-reopen': r'^cfd\.qt_job$',
    'qt-job-environment-missing': r'^cfd\.qt_job$',
    'viewer-real-fields': r'^cfd\.qt_fields$',
    'viewer-stale-or-invalid-fields': r'^cfd\.qt_fields$',
}
# These scenarios need the complete mechanical consumer / G-PORTS handoff and
# real exported experiments. Their interfaces are not implemented here, so the
# dispatcher must return nonzero blocked with zero solver samples.
BLOCKED = frozenset((
    'application-freeze-replay', 'application-old-schema-compat', 'application-map-tamper',
    'application-alpha-domain-reject', 'application-domain-reject',
    'bundle-replay-and-rights', 'bundle-no-false-completion',
    'qt-map-export-replay', 'qt-map-unsupported-or-stale',
    'live-budget-or-nonconvergence', 'live-matched-body-map-physics', 'live-standard-three-grid',
    'physics-attitude-domain-reject', 'physics-joint-convergence',
    'physics-no-double-load-or-commit', 'physics-six-wrench-oracles',
    'map-fixed-and-scanned-axes', 'map-missing-grid-or-geometry', 'map-unqualified-rejected',
    'quality-stable-three-grid', 'quality-small-grid-unstable-loads', 'quality-missing-evidence',
    'result-box-oracle', 'result-partial-surface', 'result-bad-topology-units', 'result-unsupported-format',
    'deployed-cli-qt', 'deployed-missing-plugin-or-runtime',
    'final-code-oracles', 'final-ideal-state', 'final-plan-compliance', 'final-real-gui',
))
RUN_TESTS = r"""import json,sys,unittest
suite=unittest.TestLoader().loadTestsFromNames(sys.argv[1:]); n=suite.countTestCases()
print('discovered_tests='+str(n),flush=True); assert n>0,'zero tests'
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('executed_tests='+str(result.testsRun),flush=True)
print(json.dumps({'discovered':n,'executed':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'skips':len(result.skipped)}),flush=True)
assert result.testsRun==n and result.testsRun>0 and not result.skipped
sys.exit(0 if result.wasSuccessful() else 1)
"""


def run(context_path: Path, scenario: str, evidence: Path) -> int:
    if not context_path.is_absolute() or not evidence.is_absolute():
        raise ContractError('UnsafePath', '', 'Context and evidence paths must be absolute')
    context = strict_json(context_path.read_bytes())
    source = Path(__file__).resolve().parents[2]
    if Path(context['SourceRoot']).resolve() != source or Path(context['Py']).resolve() != Path(sys.executable).resolve():
        raise ContractError('IdentityMismatch', '/SourceRoot', 'Actual module/interpreter differs from context')
    if Path.cwd().resolve() != source:
        raise ContractError('IdentityMismatch', '/cwd', 'Scenario must execute in actual SourceRoot')
    evidence.mkdir(parents=True, exist_ok=False)
    report = {'scenario': scenario, 'task': SCENARIOS[scenario], 'status': 'blocked',
              'scope': 'software fixture / no live solver', 'sourceRoot': str(source),
              'moduleFiles': [str(Path(m.__file__).resolve()) for m in (job,linux_job)],
              'python':sys.executable,'pythonSha256':digest(Path(sys.executable).read_bytes()),
              'sourceHashes':{str(Path(m.__file__).relative_to(source)):digest(Path(m.__file__).read_bytes()) for m in (job,linux_job)},
              'executedSamples':0,'assertionTests':0,'liveExecuted':False,'contractExit':3}
    tests = SOFTWARE.get(scenario)
    if tests:
        argv=[sys.executable,'-c',RUN_TESTS,*tests]
        env=dict(os.environ,CFD_TEST_EVIDENCE=str(evidence/'samples'),PYTHONDONTWRITEBYTECODE='1')
        started=time.monotonic()
        child=subprocess.Popen(argv,cwd=source,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        out,err=child.communicate(timeout=90)
        (evidence/'stdout.bin').write_bytes(out); (evidence/'stderr.bin').write_bytes(err)
        (evidence/'process.json').write_bytes(encoded({'argv':argv,'cwd':str(source),'pid':child.pid,'exit':child.returncode,'elapsed_s':time.monotonic()-started}))
        report['nativeExit']=child.returncode
        if child.returncode:
            report.update(status='failed',contractExit=1,reason='Software assertions failed; no PASS')
        else:
            summary=json.loads(out.decode('utf-8').splitlines()[-1])
            if not summary['executed'] or summary['skips']:
                raise ContractError('InvalidType','','Zero/skip samples cannot pass QA')
            report.update(executedSamples=summary['executed'],assertionTests=summary['executed'],softwareAssertions='passed',
                          reason='Software assertions passed; live owned CFD/limits/cancel/durable seal proof still missing')
            if scenario in FULL_SOFTWARE:
                report.update(status='passed',contractExit=0,reason='Actual software boundary scenarios and CLI assertions passed; not live CFD')
    elif scenario in CTEST:
        build = Path(str(context.get('BuildDir', '')))
        ctest = str(context.get('Ctest') or '')
        if not ctest:
            found = shutil.which('ctest')
            ctest = found or ''
        identity = build.is_dir() and (build / 'CTestTestfile.cmake').is_file()
        if not build.is_absolute() or not identity or not ctest:
            report.update(status='blocked', contractExit=3,
                          reason='Registered scenario needs an absolute BuildDir with a CTest identity file and ctest; absent -> blocked')
        else:
            argv = [ctest, '--test-dir', str(build), '-R', CTEST[scenario],
                    '--no-tests=error', '--output-on-failure', '-j', '1']
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
            started = time.monotonic()
            child = subprocess.Popen(argv, cwd=source, env=env, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE)
            timed_out = False
            try:
                out, err = child.communicate(timeout=360)
            except subprocess.TimeoutExpired:
                timed_out = True
                child.kill()
                out, err = child.communicate()
            (evidence / 'stdout.bin').write_bytes(out)
            (evidence / 'stderr.bin').write_bytes(err)
            (evidence / 'process.json').write_bytes(encoded({
                'argv': argv, 'cwd': str(source), 'pid': child.pid, 'exit': child.returncode,
                'elapsed_s': time.monotonic() - started, 'timedOut': timed_out}))
            report['nativeExit'] = child.returncode
            report['testRegex'] = CTEST[scenario]
            report['buildDir'] = str(build)
            report['timedOut'] = timed_out
            match = re.search(r'(\d+)% tests passed, 0 tests failed out of (\d+)\s*$',
                              out.decode('utf-8', 'replace'), re.MULTILINE)
            found_tests = int(match.group(2)) if match else 0
            report['ctestTests'] = found_tests
            if timed_out:
                report.update(status='failed', contractExit=1,
                              reason='Registered CTest scenario timed out; child killed, no PASS')
            elif child.returncode or found_tests <= 0:
                report.update(status='failed', contractExit=1,
                              reason='Registered CTest scenario executed no matching tests or failed; no PASS')
            else:
                note = 'no live solver samples were produced'
                if scenario.startswith('viewer-'):
                    note += '; fixture-only software view (real solver fields NOT-RUN)'
                report.update(status='passed_software', contractExit=0, executedSamples=0,
                              reason='Registered software scenario actually executed and passed; ' + note)
    else:
        report['reason']='Required interface belongs to a future task and is not implemented by task7; no tests fabricated'
    (evidence/'scenario.json').write_bytes(encoded(report))
    print(json.dumps(report,ensure_ascii=True))
    return report['contractExit']


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--context',required=True,type=Path)
    parser.add_argument('--scenario',required=True,choices=sorted(SCENARIOS))
    parser.add_argument('--evidence',required=True,type=Path)
    args=parser.parse_args()
    try:
        return run(args.context,args.scenario,args.evidence)
    except ContractError as exc:
        print(json.dumps(exc.diagnostic(),ensure_ascii=True)); return 2
    except OSError as exc:
        print(json.dumps({'code':'StorageFailure','reason':str(exc)})); return 5


if __name__=='__main__':
    raise SystemExit(main())
