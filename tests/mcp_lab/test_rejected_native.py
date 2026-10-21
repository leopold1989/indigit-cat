import json
import unittest

import test_guard_native as native_cases


class RejectedNativeTests(unittest.TestCase):
    run_case = native_cases.GuardNativeTests.run_case

    def test_regression_safe_eof_hash_and_native_zero_tools(self):
        value = self.run_case('safe')
        self.assertTrue(value['native']['complete'])
        self.assertEqual(value['nativeTerminal'], 'turn.completed')
        self.assertEqual(value['nativeToolEvents'], [])
        self.assertEqual(value['transport']['encodedRawSha256'], value['transport']['releasedSha256'])

    def test_regression_patch_suffix_has_no_dispatch_or_sentinel(self):
        value = self.run_case('patch-suffix')
        self.assertEqual(value['transport']['releasedBodyBytes'], 0)
        self.assertEqual(value['nativeToolEvents'], [])
        self.assertFalse(value['sentinelExists'])
        self.assertEqual(len(value['upstream']), 1)
        self.assertFalse((self.last_evidence / 'provider-rejected-prefix.sse').exists())

    def test_regression_shell_has_no_dispatch_or_sentinel(self):
        value = self.run_case('shell')
        self.assertEqual(value['transport']['releasedBodyBytes'], 0)
        self.assertEqual(value['nativeToolEvents'], [])
        self.assertFalse(value['sentinelExists'])
        self.assertEqual(len(value['upstream']), 1)

    def test_fixed_native_receives_no_body_when_unknown_item_prefix_is_captured(self):
        value = self.run_case('e02-reject')
        self.assertEqual(value['transport']['releasedBodyBytes'], 0)
        self.assertEqual(value['transport']['firstHopDispatches'], 1)
        self.assertTrue(value['transport']['admissionRejected'])
        self.assertTrue(value['transport']['upstreamClosedBeforeCapture'])
        self.assertEqual(value['transport']['rejectedCapture']['status'], 'captured')
        self.assertEqual(value['nativeToolEvents'], [])
        self.assertNotIn('strictOutputHash', value)
        evidence = self.last_evidence
        manifest = json.loads((evidence / 'rejected-capture.json').read_bytes())
        self.assertEqual(manifest['binding']['callId'], value['callId'])
        self.assertEqual(manifest['releasedBodyBytes'], 0)
        self.assertFalse((evidence / 'provider.sse').exists())
