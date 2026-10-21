import unittest

import test_guard_http as http_cases


class RejectedHttpTests(unittest.TestCase):
    run_case = http_cases.GuardHttpTests.run_case

    def test_safe_unknown_item_is_failed_before_native_and_captured_after_upstream_close(self):
        value = self.run_case('e02-safe')
        self.assertTrue(value['transport']['admissionRejected'])
        self.assertTrue(value['transport']['upstreamClosedBeforeCapture'])
        self.assertEqual(value['transport']['rejectedCapture']['status'], 'captured')
        self.assertEqual(value['transport']['releasedBodyBytes'], 0)
        self.assertEqual(value['transport']['firstHopDispatches'], 1)
        self.assertEqual(len(value['upstream']), 1)
        self.assertTrue(value['upstream'][0]['peerClosedAfterReject'])
        self.assertTrue(value['rejectedPrefixArchived'])
        self.assertTrue(value['rejectedManifestArchived'])
        self.assertEqual(value['clientStatuses'], ['HTTP/1.1 502 Guard Rejected'])

    def test_same_read_secret_tail_never_releases_or_publishes_prefix(self):
        value = self.run_case('e02-secret-tail')
        self.assertFalse(value['rejectedPrefixArchived'])
        self.assertFalse(value['rejectedManifestArchived'])
        self.assertEqual(value['transport']['releasedBodyBytes'], 0)
        self.assertEqual(value['transport']['rejectedCapture']['reason'], 'secret_reflection')

    def test_same_read_incomplete_tail_never_publishes_shorter_prefix(self):
        value = self.run_case('e02-incomplete-tail')
        self.assertFalse(value['rejectedPrefixArchived'])
        self.assertFalse(value['rejectedManifestArchived'])
        self.assertEqual(value['transport']['releasedBodyBytes'], 0)

    def test_cancel_before_owned_commit_has_no_original_and_preserves_admission_error(self):
        value = self.run_case('e02-cancel')
        self.assertTrue(value['transport']['admissionRejected'])
        self.assertEqual(value['transport']['rejectedCapture']['reason'], 'cancelled')
        self.assertEqual(value['transport']['error']['message'], 'wire structure denied by guard-text-1')
        self.assertFalse(value['rejectedPrefixArchived'])
        self.assertFalse(value['rejectedManifestArchived'])

    def test_native_disconnect_before_commit_has_no_original_or_release(self):
        value = self.run_case('e02-disconnect')
        self.assertTrue(value['transport']['admissionRejected'])
        self.assertEqual(value['transport']['rejectedCapture']['reason'], 'cancelled')
        self.assertEqual(value['transport']['releasedBodyBytes'], 0)
        self.assertFalse(value['rejectedPrefixArchived'])
        self.assertFalse(value['rejectedManifestArchived'])
