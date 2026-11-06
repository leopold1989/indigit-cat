"""Task25 software QA. Finite tests never certify production or all-writer storage."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B tools/three_qa.py --task 25
# --case happy|failure --context <absolute current execution-context.json>.
from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING, Final
import json
import unittest

from tools import three_qa as qa

if TYPE_CHECKING:
    from tools.three_qa import Runner

MODULE: Final = 'tools.cfd.tests.test_task25_runtime'
EXCLUDED: Final = frozenset({
    'test_owned_runtime_probe_is_reversible',
    'test_post_replace_failure_keeps_rollback_armed',
    'test_live_file_limit_refusal_preserves_exact_size_and_quoted_path',
    'test_live_wrong_limit_is_not_enforcement_evidence',
    'test_live_existing_probe_is_refused_without_truncation',
    'test_traversal_grant_is_revoked_on_exact_owned_directory',
    'test_replaced_directory_is_not_modified_on_revoke',
    'test_service_file_recheck_rejects_wrong_owner_or_size',
})
HAPPY: Final = frozenset({
    'test_success_reports_limits_without_registry_limits_key',
    'test_service_failure_restores_registry_parent_and_preserves_base',
    'test_rollback_failure_still_removes_empty_owned_registry_parent',
    'test_parent_cleanup_does_not_remove_preexisting_or_nonempty_directory',
    'test_install_and_remove_owned_entry',
    'test_install_preserves_unrelated_entries',
    'test_prior_bytes_are_restored_exactly',
    'test_all_writer_command_requires_exact_file_limit_refusal',
    'test_service_reports_scoped_file_limit_observation',
})


def _methods() -> tuple[str, ...]:
    """Return portable methods; live Linux file/rename and root tests run separately."""
    def leaves(suite: unittest.TestSuite) -> Iterator[str]:
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                yield from leaves(item)
            else:
                yield item.id()

    names = tuple(leaves(unittest.defaultTestLoader.loadTestsFromName(MODULE)))
    return tuple(name for name in names if name.rsplit('.', 1)[1] not in EXCLUDED)


def test_names(case: str) -> tuple[str, ...]:
    """Split finite software evidence from explicit refusal tests."""
    if case not in ('happy', 'failure'):
        raise qa.QaError('unknown Task25 case')
    methods = _methods()
    missing = sorted(HAPPY.difference(name.rsplit('.', 1)[1] for name in methods))
    if missing:
        raise qa.QaError('Task25 happy methods are not delivered: ' + ', '.join(missing))
    selected = tuple(name for name in methods if (name.rsplit('.', 1)[1] in HAPPY) == (case == 'happy'))
    if not selected:
        raise qa.QaError('Task25 case has no delivered tests')
    return selected


def require_finite_only(document: dict) -> None:
    """Reject any document that turns a finite probe into production acceptance."""
    if not isinstance(document, dict):
        raise qa.QaError('Task25 evidence must be one object')
    for field in ('fullTask25', 'runtimeReady', 'sourceReady', 'allWriterStorage', 'actualRuntimeProof'):
        if document.get(field) is not False:
            raise qa.QaError('Task25 finite evidence cannot claim ' + field)
    authority = document.get('registryAuthority')
    if (not isinstance(authority, dict)
            or authority.get('kind') != 'synthetic-capability-probe'
            or any(authority.get(field) is not False for field in
                   ('task20Authority', 'productionPackageBound', 'productionApprovalBound'))):
        raise qa.QaError('synthetic Task25 authority cannot bind production approval')


def finite_software_receipt() -> dict:
    """The only receipt this software entry is allowed to emit."""
    return {
        'fullTask25': False,
        'runtimeReady': False,
        'sourceReady': False,
        'allWriterStorage': False,
        'actualRuntimeProof': False,
        'registryAuthority': {
            'kind': 'synthetic-capability-probe',
            'task20Authority': False,
            'productionPackageBound': False,
            'productionApprovalBound': False,
        },
    }


def run(runner: Runner, case: str) -> None:
    """Run source-bound Task25 tests and keep production claims false."""
    runner.report.update(
        scope='Task25 finite software tests only; root all-writer storage and production acceptance remain open',
        fullTask25=False, runtimeReady=False, sourceReady=False, allWriterStorage=False,
        actualRuntimeProof=False, scientificValidation='unvalidated',
        gaps=['opt-in root probe is not part of this QA entry',
              'DynamicUser all-writer FSIZE/directory/accounting proof is not established',
              'synthetic registry entry is not a Task20 production approval'])
    names = test_names(case)
    artifact = runner.directory / 'component-assertions.json'
    runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B',
                    str(runner.root / 'tools/three_qa.py'), '--unittest', *names, '--assertions', str(artifact)])
    rows = json.loads(artifact.read_bytes())
    runner.report['tests'].extend(rows)
    runner.check('actual selected Task25 method IDs', [row['name'] for row in rows], list(names))
    runner.check('all selected Task25 tests passed with assertions',
                 bool(rows) and all(row['outcome'] == 'passed' and row['assertions'] > 0 for row in rows))
    receipt = finite_software_receipt()
    if case == 'failure':
        forged = dict(receipt, fullTask25=True)
        try:
            require_finite_only(forged)
        except qa.QaError:
            refused = True
        else:
            refused = False
        runner.check('forged full Task25 claim is refused', refused)
    elif case == 'happy':
        require_finite_only(receipt)
        runner.check('finite software receipt stays closed', receipt['fullTask25'], False)
    else:
        raise qa.QaError('unknown Task25 case')
    qa.write_json(runner.directory / 'task25-software-receipt.json', receipt)
