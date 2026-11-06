"""Task20 software QA; simulated kernel boundaries never certify Task25."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B tools/three_qa.py --task 20
# --case happy|failure --context <absolute current execution-context.json>.
from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Final
import unittest
import uuid

from tools import three_qa as qa

if TYPE_CHECKING:
    from tools.three_qa import Runner

MODULES: Final = ('maintenance', 'runtime', 'corrections', 'transactions', 'preparation', 'completion',
                 'authority_seal', 'observer', 'continue', 'cancel', 'final_accounting')
HAPPY: Final = frozenset({
    'test_native_uses_real_reader_factory_and_returns_evidence_only',
    'test_actual_original_signalled_handle_has_final_kernel_resources',
    'test_actual_private_peer_wait_join_and_original_log_charges',
    'test_readonly_parser_checks_actual_growth_and_does_not_write',
    'test_finite_final_metrics_are_evidence_only',
    'test_original_client_cancels_after_sealing_without_new_server_thread',
    'test_block_preparation_consumes_original_deadline_and_history',
    'test_all_phases_through_real_cli_use_original_journal_and_end',
    'test_clock_sample_uses_original_host_end_and_guest_sample',
    'test_hello_ready_solver_and_earlier_ack_preserve_one_slot',
    'test_cancel_deadline_never_extends_original_end',
    'test_exact_registry_bytes_match_every_evidence_hash',
    'test_capacity_counts_image_all_inodes_external_and_copy_partition',
    'test_dynamic_unit_has_finite_remaining_time_fixed_filter_and_no_static_uid',
    'test_same_journal_grant_and_both_streams_reopen_without_reset',
    'test_entry_only_revoke_preserves_another_run_and_refuses_changed_original',
    'test_root_manager_is_an_owned_rollback_object',
    'test_complete_buffered_solver_and_finished_frames_do_not_wait_for_pipe',
    'test_exact_limit_frame_with_following_partial_frame_is_not_overflow',
    'test_manager_drains_unread_pipe_after_launcher_exit',
    'test_manager_stops_selecting_stderr_after_eof',
    'test_manager_spools_and_precharges_stderr_before_eof',
    'test_manager_drains_stderr_before_publishing_native_finish',
    'test_continue_carries_history_without_parent_change',
    'test_child_publish_is_same_op_idempotent',
    'test_seal_publish_reopens_same_meter',
    'test_claim_is_charged_in_existing_journal',
    'test_prepare_freezes_finite_requests_without_running_any_helper',
    'test_rounded_actual_inodes_are_checked_without_using_requested_n_as_fact',
    'test_historical_file_identity_and_empty_package_do_not_become_effective_facts',
    'test_lease_starts_only_after_confinement_and_is_closed',
    'test_snapshot_copies_exact_input_when_control_stays_valid',
    'test_solver_ack_can_arrive_while_slot_record_is_persisting',
})


def test_names(case: str) -> tuple[str, ...]:
    """Partition delivered component methods; include the real unknown-PID refusal."""
    def leaves(suite: unittest.TestSuite) -> Iterator[str]:
        for test in suite:
            if isinstance(test, unittest.TestSuite):
                yield from leaves(test)
            else:
                yield test.id()
    modules = ['tools.cfd.tests.test_task20_' + name for name in MODULES]
    modules.append('tools.cfd.tests.test_task20_landlock.LeaseEntryTests')
    modules.append('tools.cfd.tests.test_linux_output_binding.OutputBindingTests.'
                   'test_self_reported_monotone_flag_does_not_create_positive_history')
    names = tuple(leaves(unittest.defaultTestLoader.loadTestsFromNames(modules)))
    selected = tuple(name for name in names if (name.rsplit('.', 1)[1] in HAPPY) == (case == 'happy'))
    return selected + (('tools.cfd.tests.test_job.JobCliTests.test_cancel_unknown_does_not_kill_unrelated_bounded_process',)
                       if case == 'failure' else ())


def check_preparation(runner: Runner, request_path: Path, bundle: Path) -> None:
    """Read actual outputs and reject incomplete, stale or readiness-forging bundles."""
    from tools.cfd.task20_preparation import linux_path
    request = json.loads(request_path.read_bytes())
    manifest = json.loads((bundle / 'source-dependency-manifest.json').read_bytes())
    document = json.loads((bundle / 'owned-apply-rollback.json').read_bytes())
    bounds = json.loads((bundle / 'resource-derivation.json').read_bytes())
    authority = json.loads((bundle / 'authority-entry-template.json').read_bytes())
    expected = [qa.identity(path) for path in sorted((runner.root / 'tools/cfd').glob('*.py'))]
    runner.check('complete current CHECKER CFD source manifest', manifest['source'], expected)
    runner.check('nonempty source closure', bool(expected))
    for binding in [manifest['request'], *manifest['resources']]:
        runner.check('fresh prepared file identity: ' + binding['path'], qa.identity(Path(binding['path'])), binding)
    runner.check('manifest is for this request', manifest['request'], qa.identity(request_path))
    runner.check('bundle request hash', document['requestSha256'], qa.identity(request_path)['sha256'])
    runner.check('historical dependencies remain exact input', manifest['targetDependencies'],
                 json.loads(Path(request['dependencyInput']['path']).read_bytes()))
    runner.check('target closure remains unverified', manifest['currentTargetVerified'], False)
    for field in ('applied', 'applyReady', 'runtimeReady'):
        runner.check('prepared ' + field, document[field], False)
    runner.check('authority template is not installable', authority['installable'], False)
    runner.check('post-apply facts all null', bool(bounds['postApply']) and all(v is None for v in bounds['postApply'].values()))
    budget = bounds['budget']
    for field, expected_value in {'wall_s': 120, 'solverCalls': 0, 'solverWall_s': 0, 'modelCalls': 0,
                                  'cpuWorkers': 1, 'memory_bytes': 268435456, 'concurrency': 1, 'cases': 1}.items():
        runner.check('frozen preparation budget ' + field, budget[field], expected_value)
    runner.check('finite aggregate output within frozen maximum', 0 < bounds['L'] + bounds['W'] <= 53687091200)
    runner.check('finite aggregate logs within frozen maximum', 0 < budget['log_bytes'] <= 67108864)
    runner.check('complete phase argv', sorted(document['phaseArgv']), ['collect', 'initialize', 'probe', 'rollback'])
    for phase in ('initialize', 'probe', 'collect', 'rollback'):
        runner.check('actual local helper argv: ' + phase, document['phaseArgv'][phase],
                     ['/usr/bin/python3.12', '-I', '-S', '-B', linux_path(str(runner.root / 'tools/cfd/task20_initialization.py')),
                      phase, '--request', linux_path(str(request_path))])
    runner.check('manager attaches original absolute end', document['managerSessionArgvPrefix'][-1], '--deadline-s')
    runner.check('rollback retains owned objects', bool(document['rollback']) and bool(document['owned']['managerUnit']))
    qa.write_json(bundle / 'qa-observations.json', {'request': qa.identity(request_path), 'sources': expected,
                  'runtimeReady': False, 'applyReady': False, 'actualRuntimeProof': False})


def prepare(runner: Runner) -> None:
    """Copy the bound finite request, then drive the delivered preparation CLI."""
    binding = runner.context['inputs']['task20Request']
    qa.require_file(binding)
    request = json.loads(Path(binding['path']).read_bytes())
    dependency = request['dependencyInput']
    runner.check('requested dependency input hash', qa.identity(Path(dependency['path']))['sha256'], dependency['sha256'])
    local_dependency = runner.directory / 'historical-dependency-input.json'
    local_dependency.write_bytes(Path(dependency['path']).read_bytes())
    request.update(sourceRoot=str(runner.root), windowsRoot=str(runner.directory / 'future-owned-service'),
                   jobId=str(uuid.uuid4()), runId=str(uuid.uuid4()), nonce=str(uuid.uuid4()))
    request['dependencyInput'] = {'path': str(local_dependency), 'sha256': qa.identity(local_dependency)['sha256']}
    path = runner.directory / 'runtime-proof-request.json'
    qa.write_json(path, request)
    bundle = runner.directory / 'prepared-bundle'
    observed = json.loads(runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B', '-m',
        'tools.cfd.task20_preparation', 'prepare', '--request', str(path), '--output', str(bundle)]))
    runner.check('actual prepare CLI status', observed['status'], 'prepared_only')
    for field in ('runtimeReady', 'rootApply'):
        runner.check('actual prepare CLI ' + field, observed[field], False)
    runner.check('actual prepare CLI solver launches', observed['solverLaunches'], 0)
    check_preparation(runner, path, bundle)


def refusal(runner: Runner) -> None:
    """Exercise public start using valid unauthorized, forged and malformed input."""
    from tools.cfd import contracts
    from tools.cfd.tests.test_job import ConfiguredPreparationTests
    from tools.cfd.tests.test_job_contract import fixture

    for name in ('valid_unconfigured', 'forged_configured_approval', 'malformed_outer_json'):
        work = runner.directory / name
        work.mkdir()
        path, value = fixture(work)
        match name:
            case 'forged_configured_approval':
                value['budget'].update(solverCalls=1, cumulativeSolverCalls=4)
                configured = ConfiguredPreparationTests()
                configured.root, configured.path, configured.value = work, path, value
                binding, binding_art = configured.binding()
                approval = next(a for a in value['inputArtifacts'] if a['id'] == binding['approvalRef'])
                data = contracts.strict_json((work / approval['path']).read_bytes())
                data.update(decision='approved', runtimeBindingSha256=binding_art['sha256'])
                raw = contracts.encoded(data)
                (work / approval['path']).write_bytes(raw)
                approval.update(bytes=len(raw), sha256=contracts.digest(raw))
                path.write_bytes(contracts.encoded(value))
            case 'malformed_outer_json':
                path.write_bytes(b'{not valid JSON')
            case 'valid_unconfigured':
                pass
            case _:
                raise qa.QaError('unknown public refusal scenario')
        before = {p.relative_to(work).as_posix(): qa.identity(p) for p in work.rglob('*') if p.is_file()}
        expected = 2 if name == 'malformed_outer_json' else 3
        observed = json.loads(runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B',
            '-m', 'tools.cfd.job', 'start', '--job', str(path)], expected_exit=expected))
        runner.check(name + ' inputs unchanged',
                     {p.relative_to(work).as_posix(): qa.identity(p) for p in work.rglob('*') if p.is_file()}, before)
        runner.check(name + ' no native log creation', (work / 'native-logs').exists(), False)
        if name != 'malformed_outer_json':
            runner.check(name + ' zero solver launches', observed['solverLaunches'], 0)
        if name == 'forged_configured_approval':
            runner.check('forged approval cannot erase cumulative history', json.loads(path.read_bytes())['budget']['cumulativeSolverCalls'], 4)
        qa.write_json(work / 'qa-observations.json', {'observed': observed, 'expectedExit': expected,
                      'inputs': before, 'runtimeReady': False, 'actualRuntimeProof': False})


def run(runner: Runner, case: str) -> None:
    """Run source-bound component assertions plus an actual public CLI scenario."""
    runner.report.update(scope='Task20 software components and preparation/refusal CLI only; Linux kernel boundaries simulated',
                         fullTask20=False, fullTask25=False, runtimeReady=False, applyReady=False,
                         actualRuntimeProof=False, scientificValidation='unvalidated',
                         gaps=['target dependency closure incomplete', 'Task25 native limits/clock/stop/flush unproven',
                               'Windows symlink privilege checks separate NONPASS', 'original cleanup overrun not PASS'])
    names = test_names(case)
    artifact = runner.directory / 'component-assertions.json'
    runner.environment['CFD_TEST_EVIDENCE'] = str(runner.directory / 'components')
    runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B', str(runner.root / 'tools/three_qa.py'),
                    '--unittest', *names, '--assertions', str(artifact)])
    rows = json.loads(artifact.read_bytes())
    runner.report['tests'].extend(rows)
    runner.check('actual selected component method IDs', [row['name'] for row in rows], list(names))
    runner.check('all selected components passed with actual assertions',
                 bool(rows) and all(row['outcome'] == 'passed' and row['assertions'] > 0 for row in rows))
    match case:
        case 'happy':
            prepare(runner)
        case 'failure':
            refusal(runner)
        case _:
            raise qa.QaError('unknown Task20 case')
