"""Task-scoped offline verification; never launches a provider, solver or host.

This is an explicit verification inventory, not TASK-007's test-layering fix.
Excluded tests remain NOT-RUN and are recorded individually, not counted as passes.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]

SAFE = (
    'test_task006_guard', 'test_task006_schedule', 'test_task006_work', 'test_task006_dynamic',
    'test_contracts', 'test_store', 'test_sources', 'test_model_wire', 'test_guard_wire',
    'test_response_item_extension', 'test_guard_inventory', 'test_guard_scan_diagnostic',
    'test_rejected_boundaries', 'test_rejected_capture', 'test_guard_capture',
    'test_live_protocol', 'test_live_control_metadata', 'test_live_receipts', 'test_live_lease_clock',
    'test_service_descriptor', 'test_report', 'test_report_publication',
    'test_models.ModelContractTests', 'test_models.ModelLedgerTests', 'test_models.ModelOutputBoundaryTests',
)


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def main():
    output = Path(__file__).parent / 'task006_evidence'
    output.mkdir(exist_ok=True)
    loader = unittest.TestLoader()
    all_tests = list(flatten(loader.discover(str(Path(__file__).parent))))
    selected = loader.loadTestsFromNames(SAFE)
    selected_ids = {test.id() for test in flatten(selected)}
    not_run = [test.id() for test in all_tests if test.id() not in selected_ids]
    with (output / 'broad-offline-python312.txt').open('w', encoding='utf-8') as stream:
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(selected)
    summary = {'python': sys.version, 'executed': result.testsRun, 'failures': [test.id() for test, _ in result.failures],
        'errors': [test.id() for test, _ in result.errors], 'skipped': [(test.id(), reason) for test, reason in result.skipped],
        'notRun': not_run, 'notRunReason': 'outside the audited offline inventory; native binaries/historical originals '
        'are absent and provider/solver/host actions are not authorized; no full-suite pass is claimed',
        'exitCode': int(not result.wasSuccessful())}
    (output / 'broad-offline-summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in summary.items() if key not in {'notRun', 'notRunReason'}}))
    print('NOT-RUN:', len(not_run))
    return summary['exitCode']


if __name__ == '__main__':
    raise SystemExit(main())
