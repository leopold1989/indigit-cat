import unittest

import test_guard_native


class ControlNativeTests(unittest.TestCase):
    def test_fixed_native_accepts_original_closed_metadata_then_strict_proposal(self):
        value = test_guard_native.GuardNativeTests.run_case(self, 'safe-wire-metadata', 'propose')
        self.assertTrue(value['native']['complete'])
        self.assertEqual(value['nativeTerminal'], 'turn.completed')
        self.assertEqual(value['nativeToolEvents'], [])
        self.assertEqual(value['transport']['encodedRawSha256'], value['transport']['releasedSha256'])
        self.assertEqual(value['transport']['firstHopDispatches'], 1)
        self.assertEqual(value['wireConversion']['wireSchemaVersion'], 'model-wire-nullable-3')
