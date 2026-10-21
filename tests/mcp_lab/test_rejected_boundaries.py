import copy
import json
import unittest
from unittest.mock import patch

from guard_support import events, sse
from support import workspace
from test_rejected_capture import fixture_binding, rejected_event
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_rejected_capture import eligible, inspect
from tools.mcp_lab.guard_scan import EarlyScan
from tools.mcp_lab.guard_secret import SecretScan
from tools.mcp_lab.guard_frames import frames


class RejectedBoundaryTests(unittest.TestCase):
    def test_remaining_raw_secret_crosses_receive_boundaries(self):
        scanner = SecretScan((b'fixture-secret',))
        scanner.raw(b'data: fixture-')
        with self.assertRaises(LabError) as caught:
            scanner.raw(b'secret\n\n')
        self.assertEqual(caught.exception.message, 'secret_reflection')

    def test_remaining_opaque_and_assistant_message_extensions_are_data_but_secret_checked(self):
        message = events()[1]
        message['item']['fixture_extension'] = {'fixture_tool_word': 'apply_patch'}
        self.assertTrue(eligible(message))
        event = rejected_event()
        event['item']['encrypted_content'] = 'fixture-secret'
        with self.assertRaises(LabError):
            inspect(sse([event]).replace(b'-', b'\\u002d'), (b'fixture-secret',))

    def test_remaining_raw_and_event_count_limits_have_no_prefix_exception(self):
        short = b'data:{"type":"codex.response.metadata","headers":{}}\n\n'
        self.assertEqual(sum(1 for _ in frames(short * 16384)), 16384)
        for raw in (short * 16385, b'x' * 1048577):
            with self.subTest(size=len(raw)), self.assertRaises(LabError) as caught:
                list(frames(raw))
            self.assertEqual(caught.exception.code, 'resource_exhausted')

    def test_remaining_sse_conflict_duplicate_field_and_partial_escape_are_denied(self):
        cases = [b'event: x\ndata: {"type":"codex.response.metadata","headers":{}}\n\n',
                 b'event: x\nevent: x\ndata: {}\n\n', b'data: {"x":"\\u',
                 b'\xef\xbb\xbfdata: {}\n\n', b'data: {}\r\n\r\n\r']
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(LabError):
                inspect(raw, ())

    def test_remaining_decoded_surrogate_is_sanitized_failure(self):
        benign = {'type': 'response.output_item.added', 'output_index': 0,
                  'item': {'id': 'fixture-reasoning', 'type': 'reasoning', 'summary': [],
                           'fixture_extension': {'note': 'SURROGATE_TARGET'}}}
        with self.assertRaises(LabError) as caught:
            inspect(sse([benign]).replace(b'SURROGATE_TARGET', b'\\ud800'), ())
        self.assertEqual(caught.exception.message, 'decoded string encoding denied')

    def test_known_protocol_controls_and_wrong_known_fields_never_qualify(self):
        base = rejected_event()
        invalid = [base | {'fixture_root': True}, base | {'output_index': True},
                   base | {'type': 'fixture.unknown'},
                   base | {'item': base['item'] | {'summary': [{'type': 'image', 'text': 'x'}]}},
                   base | {'item': base['item'] | {'arguments': '{}'}},
                   base | {'item': base['item'] | {'type': 'function_call'}},
                   base | {'item': base['item'] | {'id': 7}},
                   {'type': 'codex.rate_limits', 'text': 'not quota'},
                   {'type': 'codex.response.metadata', 'input': 'control'}]
        for value in invalid:
            with self.subTest(value=value):
                self.assertFalse(eligible(value))

    def test_decoded_key_and_value_streams_detect_split_secrets_independently(self):
        marker = b'fixture-secret'
        for value in ({'fixture-': 'interposed', 'secret': 'unrelated'},
                      {'one': 'fixture-', 'two': 'secret'},
                      {'opaque': 'fixture-secret'}):
            with self.subTest(value=value), self.assertRaises(LabError) as caught:
                inspect(sse([rejected_event() | {'item': rejected_event()['item'] | {'fixture_extension': value}}])
                        .replace(b'-', b'\\u002d'), (marker,))
            self.assertEqual(caught.exception.message, 'secret_reflection')

    def test_interleaved_delta_channels_and_ordered_text_parts_cannot_hide_secret(self):
        marker = b'fixture-secret'
        sequences = [
            [(0, 0, 'fixture-'), (1, 0, 'noise'), (0, 0, 'secret')],
            [(0, 1, 'secret'), (1, 0, 'noise'), (0, 0, 'fixture-')]]
        for sequence in sequences:
            scan = SecretScan((marker,))
            with self.subTest(sequence=sequence), self.assertRaises(LabError) as caught:
                for index, part, text in sequence:
                    scan.event({'type': 'response.output_text.delta', 'output_index': index,
                        'content_index': part, 'item_id': 'fixture', 'delta': text})
            self.assertEqual(caught.exception.message, 'secret_reflection')

    def test_large_late_control_trigger_rejected_and_not_archived(self):
        root = workspace(self)
        before = b':fixture comment\r\n\r\n' + sse(events()[:1]) * 17
        value = copy.deepcopy(rejected_event())
        value['item']['fixture_extension'] = {'fixture_control': {'type': 'function_call', 'payload': 'x' * 40000}}
        encoded = json.dumps(value, indent=2).encode()
        block = b'event: response.output_item.added\r\n' + b'\r\n'.join(b'data: ' + line for line in encoded.splitlines()) + b'\r\n\r\n'
        scanner = EarlyScan(rejected_directory=root)
        raw = before + block
        with self.assertRaises(LabError):
            for start in range(0, len(raw), 137):
                scanner.feed(raw[start:start + 137])
        scanner.capture(check=lambda: None, binding=fixture_binding, eof_observed=False)
        self.assertEqual(scanner.observations['rejectedCapture']['status'], 'suppressed')
        self.assertFalse((root / 'provider-rejected-prefix.sse').exists())
        trigger = scanner.observations['firstRejectedEvent']
        self.assertEqual(trigger['eventOrdinal'], 18)
        self.assertEqual(trigger['byteOffset'], len(before))

    def test_cancel_or_seal_failure_preserves_first_error_and_no_complete_manifest(self):
        root = workspace(self)
        for mode in ('cancel', 'seal'):
            folder = root / mode
            folder.mkdir()
            scanner = EarlyScan(rejected_directory=folder)
            with self.assertRaises(LabError) as first:
                scanner.feed(sse([rejected_event()]))
            def check():
                if mode == 'cancel':
                    raise LabError('cancelled', 'fixture cancellation')
            with patch('tools.mcp_lab.guard_rejected_capture.seal', side_effect=OSError('fixture disk failure')):
                scanner.capture(check=check, binding=fixture_binding, eof_observed=False)
            self.assertEqual(scanner.failure, first.exception)
            self.assertEqual(scanner.observations['rejectedCapture']['status'], 'suppressed')
            self.assertFalse((folder / 'rejected-capture.json').exists())

    def test_duplicate_key_nonfinite_bad_utf8_and_depth_never_archive(self):
        raw_values = [b'data: {"type":"x","type":"x"}\n\n', b'data: {"v":NaN}\n\n',
                      b'data: {"v":"\xff"}\n\n', b'data: {"v":' + b'[' * 65 + b'0' + b']' * 65 + b'}\n\n']
        for raw in raw_values:
            with self.subTest(raw=raw), self.assertRaises(LabError):
                inspect(raw, ())
