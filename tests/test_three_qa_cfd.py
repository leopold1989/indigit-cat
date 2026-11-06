"""Reject stale or misleading Task20 preparation evidence after real preparation."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -m unittest tests.test_three_qa_cfd.
from __future__ import annotations

import json
import unittest

from tools import three_qa as qa, three_qa_cfd as cfd
from tools.cfd.task20_preparation import prepare_bundle
from tools.cfd.tests import test_task20_preparation as preparation


class SelectionTests(unittest.TestCase):
    def test_transport_scope_refusals_are_in_failure_selection(self) -> None:
        selected = set(cfd.test_names('failure'))
        self.assertIn(
            'tools.cfd.tests.test_task20_final_accounting.FinalAccountingTests.'
            'test_transport_claims_cannot_substitute_kernel_scope', selected)
        self.assertIn(
            'tools.cfd.tests.test_task20_corrections.CorrectionTests.'
            'test_manager_keeps_forged_transport_coverage_incomplete', selected)
        self.assertIn(
            'tools.cfd.tests.test_task20_final_accounting.FinalAccountingTests.'
            'test_kernel_reader_refuses_incomplete_or_ambiguous_counters', selected)


class PreparationEvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = preparation.PreparationTests()
        self.fixture.setUp()
        self.request = self.fixture.root / 'request.json'
        qa.write_json(self.request, self.fixture.request)
        self.bundle = self.fixture.root / 'bundle'
        prepare_bundle(self.request, self.bundle)
        context = self.fixture.root / 'context.json'
        qa.write_json(context, {'checkoutRoot': str(qa.ROOT), 'evidenceRoot': str(self.fixture.root.resolve())})
        self.runner = qa.Runner(context, 20, 'adapter-unit')

    def test_actual_prepared_bundle_is_accepted_without_runtime_claim(self) -> None:
        # Given real prepared files; When read back; Then actual comparisons pass.
        cfd.check_preparation(self.runner, self.request, self.bundle)
        observed = json.loads((self.bundle / 'qa-observations.json').read_bytes())
        self.assertFalse(observed['actualRuntimeProof'])
        self.assertEqual(observed['request']['sha256'], qa.identity(self.request)['sha256'])
        self.assertTrue(all(row['passed'] for row in self.runner.report['assertions']))

    def test_missing_source_is_rejected_after_actual_preparation(self) -> None:
        # Given actual preparation; When a manifest entry disappears; Then reject.
        path = self.bundle / 'source-dependency-manifest.json'
        manifest = json.loads(path.read_bytes())
        manifest['source'].pop()
        qa.write_json(path, manifest)
        with self.assertRaises(qa.QaError):
            cfd.check_preparation(self.runner, self.request, self.bundle)

    def test_changed_request_is_rejected_after_actual_preparation(self) -> None:
        # Given pinned request bytes; When replaced; Then the real reader rejects.
        request = json.loads(self.request.read_bytes())
        request['workload']['fileCount'] += 1
        qa.write_json(self.request, request)
        with self.assertRaises(qa.QaError):
            cfd.check_preparation(self.runner, self.request, self.bundle)

    def test_prepared_document_cannot_claim_runtime_ready(self) -> None:
        # Given actual preparation; When readiness is forged; Then no software PASS.
        path = self.bundle / 'owned-apply-rollback.json'
        document = json.loads(path.read_bytes())
        document['runtimeReady'] = True
        qa.write_json(path, document)
        with self.assertRaises(qa.QaError):
            cfd.check_preparation(self.runner, self.request, self.bundle)


if __name__ == '__main__':
    unittest.main()
