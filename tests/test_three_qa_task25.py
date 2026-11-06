"""Task25 central QA stays finite and rejects production claims."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -m unittest tests.test_three_qa_task25.
from __future__ import annotations

import unittest

from tools import three_qa as qa
from tools import three_qa_task25 as task25


class Task25QaTests(unittest.TestCase):
    def test_selected_ids_resolve_to_actual_test_methods(self) -> None:
        for case in ('happy', 'failure'):
            with self.subTest(case=case):
                names = task25.test_names(case)
                loader = unittest.TestLoader()
                suite = loader.loadTestsFromNames(names)
                self.assertEqual(loader.errors, [])
                self.assertEqual(tuple(test.id() for group in suite for test in group), names)

    def test_cases_cover_delivered_software_tests_without_root_probe(self) -> None:
        happy = {name.rsplit('.', 1)[1] for name in task25.test_names('happy')}
        failure = {name.rsplit('.', 1)[1] for name in task25.test_names('failure')}
        self.assertEqual(happy, task25.HAPPY)
        self.assertFalse(happy & failure)
        self.assertNotIn('test_owned_runtime_probe_is_reversible', happy | failure)
        self.assertNotIn('test_post_replace_failure_keeps_rollback_armed', happy | failure)
        self.assertNotIn('test_live_file_limit_refusal_preserves_exact_size_and_quoted_path', happy | failure)
        self.assertNotIn('test_live_wrong_limit_is_not_enforcement_evidence', happy | failure)
        self.assertNotIn('test_live_existing_probe_is_refused_without_truncation', happy | failure)
        self.assertNotIn('test_traversal_grant_is_revoked_on_exact_owned_directory', happy | failure)
        self.assertNotIn('test_replaced_directory_is_not_modified_on_revoke', happy | failure)
        self.assertNotIn('test_service_file_recheck_rejects_wrong_owner_or_size', happy | failure)
        self.assertIn('test_all_writer_command_requires_exact_file_limit_refusal', happy)
        self.assertIn('test_service_reports_scoped_file_limit_observation', happy)
        self.assertIn('test_service_refuses_wrong_or_missing_file_limit_observation', failure)
        self.assertIn('test_success_reports_limits_without_registry_limits_key', happy)
        self.assertIn('test_unprivileged_linux_is_refused', failure)

    def test_finite_receipt_is_accepted_and_closed(self) -> None:
        receipt = task25.finite_software_receipt()
        task25.require_finite_only(receipt)
        self.assertFalse(receipt['fullTask25'])
        self.assertFalse(receipt['allWriterStorage'])
        self.assertFalse(receipt['registryAuthority']['task20Authority'])

    def test_forged_full_or_production_authority_is_refused(self) -> None:
        receipt = task25.finite_software_receipt()
        with self.assertRaises(qa.QaError):
            task25.require_finite_only(dict(receipt, fullTask25=True))
        forged = task25.finite_software_receipt()
        forged['registryAuthority'] = dict(forged['registryAuthority'], task20Authority=True)
        with self.assertRaises(qa.QaError):
            task25.require_finite_only(forged)
        with self.assertRaises(qa.QaError):
            task25.require_finite_only(dict(receipt, allWriterStorage=True))

    def test_task25_is_registered_without_opening_neighbors(self) -> None:
        self.assertEqual(qa.availability(25), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(21), ('NOT_IMPLEMENTED', 3))
        self.assertEqual(qa.availability(26), ('NOT_IMPLEMENTED', 3))


if __name__ == '__main__':
    unittest.main()
