import unittest

import test_guard_native


class LiveNativeProtocolTests(unittest.TestCase):
    def test_fixed_a_native_consumes_full_official_metadata_without_tools(self):
        self.verify('assessment')

    def test_fixed_b_native_consumes_full_official_metadata_without_tools(self):
        self.verify('challenge')

    def verify(self, stage):
        result = test_guard_native.GuardNativeTests.run_case(self, 'safe-official', stage)
        self.assertTrue(result['native']['complete'])
        self.assertEqual(result['nativeTerminal'], 'turn.completed')
        self.assertEqual(result['nativeToolEvents'], [])
        self.assertEqual(result['transport']['firstHopDispatches'], 1)
        self.assertEqual(result['transport']['encodedRawSha256'], result['transport']['releasedSha256'])
        self.assertEqual(result['upstream'][0]['bodyHash'], result['transport']['outbound']['nativeRequestRawSha256'])
