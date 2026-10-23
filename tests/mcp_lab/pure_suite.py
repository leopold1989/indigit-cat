import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]

PURE_MODULES = (
    'test_task006_guard', 'test_task006_schedule', 'test_task006_work', 'test_task006_dynamic',
    'test_contracts', 'test_store', 'test_sources', 'test_model_wire', 'test_guard_wire',
    'test_response_item_extension', 'test_guard_inventory', 'test_guard_scan_diagnostic',
    'test_rejected_boundaries', 'test_rejected_capture', 'test_guard_capture',
    'test_live_protocol', 'test_live_control_metadata', 'test_live_receipts', 'test_live_lease_clock',
    'test_service_descriptor', 'test_guard_slot', 'test_rejected_slot', 'test_rejected_http_buffer',
    'test_host_auth_acl', 'test_host_config', 'test_host_origin', 'test_host_rpc_notifications',
    'test_model_stdin',
    'test_process_observation', 'test_native_process_bytes', 'test_dependencies',
    'test_models.ModelContractTests', 'test_models.ModelLedgerTests', 'test_models.ModelOutputBoundaryTests',
)


def main():
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(PURE_MODULES)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.skipped:
        print('PURE-ENTRY-SKIPPED:', [(test.id(), reason) for test, reason in result.skipped])
        return 1
    return int(not result.wasSuccessful())


if __name__ == '__main__':
    raise SystemExit(main())
