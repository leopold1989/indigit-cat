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
                 'fixture_extension': {'fixture_control': {'type': 'function_call'}}}}


def capturable_event():
    return {'type': 'codex.rate_limits', 'plan_type': 'plus',
        'rate_limits': {'allowed': True, 'limit_reached': False,
            'primary': {'used_percent': 0, 'window_minutes': 300, 'reset_after_seconds': 10, 'reset_at': 10},
            'secondary': None},
        'credits': {'has_credits': False, 'unlimited': False, 'balance': '0'},
        'fixture_extension': 'benign-not-live'}


class RejectedCaptureTests(unittest.TestCase):
    def test_control_extension_rejected_without_archive(self):
        root = workspace(self)
        observed = {}
        scanner = EarlyScan(observations=observed, rejected_directory=root)
        with self.assertRaises(LabError) as caught:
            scanner.feed(sse([rejected_event()]))
        self.assertEqual(caught.exception.message, 'response item extension contains control structure')
        scanner.capture(check=lambda: None, binding=fixture_binding, eof_observed=False)
        self.assertEqual(observed['rejectedCapture']['status'], 'suppressed')
        self.assertFalse((root / 'provider-rejected-prefix.sse').exists())

    def test_capturable_prelude_extension_preserves_exact_prefix(self):
        root = workspace(self)
        before, event = sse(events()[:1]), capturable_event()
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
        trigger = receipt['trigger']
        self.assertEqual(trigger['byteOffset'], len(before))
        self.assertEqual(digest(archived[trigger['byteOffset']:]), trigger['eventBlockSha256'])
        self.assertEqual(receipt['binding'], fixture_binding())
        with self.assertRaises(LabError):
            scanner.feed(sse(events()))

    def test_same_read_tail_escaped_secret_suppresses_all_raw_files_and_preserves_first_rejection(self):
        root = workspace(self)
        marker = 'fake-sensitive-e02-6e93'
        first = capturable_event()
        tail = {'type': 'response.output_item.added', 'output_index': 1,
                'item': {'id': 'fixture-secret', 'type': 'reasoning', 'summary': [], 'fixture_value': marker}}
        raw = sse([first, tail]).replace(b'-', b'\\u002d')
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
            scanner.feed(sse([capturable_event()]) + b'data: {"fixture_incomplete":"\\u')
        scanner.capture(check=lambda: None, binding=fixture_binding, eof_observed=False)
        self.assertEqual(observed['rejectedCapture']['status'], 'suppressed')
        self.assertFalse((root / 'provider-rejected-prefix.sse').exists())
