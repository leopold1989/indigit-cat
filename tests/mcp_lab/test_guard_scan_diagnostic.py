import unittest
from support import workspace

from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_scan import EarlyScan


class EarlyDiagnosticTests(unittest.TestCase):
    def test_rejected_nontext_prelude_original_is_bounded_and_secret_checked(self):
        root = workspace(self)
        raw = b'data: ' + canonical({'type': 'codex.rate_limits', 'credits': {'balance': 'fake-quota'}}).rstrip(b'\n') + b'\n\n'
        scanner = EarlyScan(rejected_directory=root)
        with self.assertRaises(LabError):
            scanner.feed(raw)
        self.assertFalse((root / 'provider-rejected-prefix.sse').exists())
        scanner.capture(check=lambda: None, binding=lambda: {}, eof_observed=False)
        self.assertEqual((root / 'provider-rejected-prefix.sse').read_bytes(), raw)
        for key, value in (('unknown', 'sensitive-marker'), ('text', 'nonsecret')):
            leaf = root / key
            leaf.mkdir()
            raw = b'data: ' + canonical({'type': 'codex.rate_limits', key: value}).replace(b'-', b'\\u002d') + b'\n\n'
            scanner = EarlyScan(rejected_directory=leaf, private=(b'sensitive-marker',))
            with self.assertRaises(LabError):
                scanner.feed(raw)
            scanner.capture(check=lambda: None, binding=lambda: {}, eof_observed=False)
            self.assertFalse((leaf / 'provider-rejected-prefix.sse').exists())
    def test_known_metadata_type_and_offset_are_classified_without_values_or_unknown_keys(self):
        observed = {}
        event = {'type': 'codex.response.metadata', 'headers': {'openai-model': 'private-value',
                                                               'private-key': 'private-value'}}
        scanner = EarlyScan(observations=observed)
        with self.assertRaises(LabError):
            scanner.feed(b'event: codex.response.metadata\ndata: ' + canonical(event) + b'\n\n')
        value = observed['firstRejectedEvent']
        self.assertEqual(value['knownProtocolType'], 'codex.response.metadata')
        self.assertEqual(value['eventOrdinal'], 1)
        self.assertEqual(value['byteOffset'], 0)
        self.assertEqual(value['shape']['fields']['headers']['unknownFieldCount'], 1)
        self.assertNotIn(b'private-value', canonical(value))
        self.assertNotIn(b'private-key', canonical(value))

    def test_decoded_secret_or_arbitrary_type_cannot_be_reflected_by_diagnostics(self):
        for key in ('type', 'metadata'):
            observed = {}
            raw = canonical({'type': 'codex.response.metadata', key: 'sensitive-marker'}).replace(b'-', b'\\u002d')
            with self.assertRaises(LabError):
                EarlyScan(observations=observed, private=(b'sensitive-marker',)).feed(b'data: ' + raw + b'\n\n')
            self.assertTrue(observed['admissionRejected'])
            self.assertNotIn('firstRejectedEvent', observed)
            self.assertNotIn(b'sensitive-marker', canonical(observed))
