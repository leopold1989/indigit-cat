import unittest

import test_guard_native


class ModelWireNativeTests(unittest.TestCase):
    def test_a_proposal_native_wire_and_domain_conversion_are_separately_sealed(self):
        self.verify('propose')

    def test_b_challenge_native_wire_and_domain_conversion_are_separately_sealed(self):
        self.verify('challenge')

    def verify(self, stage):
        result = test_guard_native.GuardNativeTests.run_case(self, 'safe-wire', stage)
        self.assertTrue(result['native']['complete'])
        self.assertEqual(result['nativeTerminal'], 'turn.completed')
        self.assertEqual(result['nativeToolEvents'], [])
        self.assertEqual(result['transport']['firstHopDispatches'], 1)
        self.assertEqual(result['transport']['encodedRawSha256'], result['transport']['releasedSha256'])
        conversion = result['wireConversion']
        self.assertEqual(conversion['wireSchemaVersion'], 'model-wire-nullable-2')
        self.assertEqual(conversion['mappingVersion'], 'model-wire-to-domain-1')
        self.assertEqual(conversion['callId'], result['callId'])
        self.assertEqual(conversion['domainCanonicalSha256'], result['strictOutputHash'])
        self.assertNotEqual(conversion['wireOutputRawSha256'], conversion['domainCanonicalSha256'])
        self.assertTrue(conversion['omittedParameters'])
