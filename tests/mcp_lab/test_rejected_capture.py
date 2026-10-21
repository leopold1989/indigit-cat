import json
import unittest

from guard_support import events, sse
from support import workspace
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_scan import EarlyScan
from tools.mcp_lab.guard_wire import digest


def fixture_binding():
    return {'candidateId': 'a' * 64, 'callId': 'fixture-call', 'intentId': 'fixture-intent',
            'ownerId': 'fixture-owner', 'fence': 1, 'campaignId': 'fixture-campaign'}


def rejected_event():
    return {'type': 'response.output_item.added', 'output_index': 0,
        'item': {'id': 'fixture-reasoning', 'type': 'reasoning', 'summary': [],
                 'fixture_extension': {'fixture_value': 'ordinary data; shell is only a word'}}}


class RejectedCaptureTests(unittest.TestCase):
    def test_reasoning_extension_has_no_early_original_then_closed_prefix_preserves_exact_bytes(self):
        root = workspace(self)
        before, event = sse(events()[:1]), rejected_event()
        raw = before + sse([event])
        observed = {}
        scanner = EarlyScan(observations=observed, rejected_directory=root)
        with self.assertRaises(LabError):
            scanner.feed(raw)
        self.assertFalse(list(root.glob('provider-rejected*')))
        scanner.capture(check=lambda: None, binding=fixture_binding, eof_observed=False)
        archived = (root / 'provider-rejected-prefix.sse').read_bytes()
        receipt = json.loads((root / 'rejected-capture.json').read_bytes())
        self.assertEqual(archived, raw)
        self.assertTrue(receipt['admissionRejected'])
        self.assertEqual(receipt['releasedBodyBytes'], 0)
        self.assertFalse(receipt['eofObserved'])
        trigger = receipt['trigger']
        self.assertEqual(trigger['byteOffset'], len(before))
        self.assertEqual(digest(archived[trigger['byteOffset']:]), trigger['eventBlockSha256'])
        self.assertEqual(receipt['binding'], fixture_binding())
        with self.assertRaises(LabError):
            scanner.feed(sse(events()))

    def test_same_read_tail_escaped_secret_suppresses_all_raw_files_and_preserves_first_rejection(self):
        root = workspace(self)
        marker = 'fake-sensitive-e02-6e93'
        tail = {'type': 'response.output_item.added', 'output_index': 1,
                'item': {'id': 'fixture-secret', 'type': 'reasoning', 'summary': [], 'fixture_value': marker}}
        raw = sse([rejected_event(), tail]).replace(b'-', b'\\u002d')
        observed = {}
        scanner = EarlyScan(observations=observed, private=(marker.encode(),), rejected_directory=root)
        with self.assertRaises(LabError) as first:
            scanner.feed(raw)
        scanner.capture(check=lambda: None, binding=fixture_binding, eof_observed=False)
        self.assertEqual(first.exception.message, 'wire structure denied by guard-text-1')
        self.assertEqual(observed['rejectedCapture']['status'], 'suppressed')
        self.assertEqual(observed['rejectedCapture']['reason'], 'secret_reflection')
        self.assertFalse(list(root.glob('provider-rejected*')))
        self.assertFalse(list(root.glob('*.partial')))
        self.assertNotIn(marker.encode(), canonical(observed))

    def test_incomplete_same_read_tail_never_saves_a_shorter_checked_prefix(self):
        root = workspace(self)
        observed = {}
        scanner = EarlyScan(observations=observed, rejected_directory=root)
        with self.assertRaises(LabError):
            scanner.feed(sse([rejected_event()]) + b'data: {"fixture_incomplete":"\\u')
        scanner.capture(check=lambda: None, binding=fixture_binding, eof_observed=False)
        self.assertEqual(observed['rejectedCapture']['status'], 'suppressed')
        self.assertFalse((root / 'provider-rejected-prefix.sse').exists())
