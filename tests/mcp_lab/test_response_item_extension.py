import unittest

from guard_support import events, sse
from support import workspace
from test_live_protocol import FORMAT, envelope
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_scan import EarlyScan
from tools.mcp_lab.guard_schema import admit
from tools.mcp_lab.guard_sse import parse_sse
from tools.mcp_lab.guard_wire import digest


def reasoning_item():
    return {'id': 'rsn_ext', 'type': 'reasoning', 'summary': [], 'content': None, 'encrypted_content': None}


class ResponseItemExtensionTests(unittest.TestCase):
    def test_benign_top_level_extension_is_admitted_for_reasoning_and_message(self):
        for item in (reasoning_item() | {'fixture_metadata': {'a': 1, 'nested': {'type': 'opaque'}}},
                     {'id': 'msg_ext', 'type': 'message', 'role': 'assistant', 'status': 'completed',
                      'content': [], 'fixture_note': 'benign-not-live'}):
            with self.subTest(item=item):
                admit({'type': 'response.output_item.added', 'output_index': 0, 'item': item},
                      'response.output_item.added')

    def test_control_key_at_any_depth_rejected(self):
        for extension in ({'input': 'control'}, {'tool_calls': []},
                          {'fixture': {'arguments': '{}'}}, {'fixture': {'nested': {'name': 'x'}}}):
            with self.subTest(extension=extension), self.assertRaises(LabError) as caught:
                admit({'type': 'response.output_item.added', 'output_index': 0,
                       'item': reasoning_item() | extension}, 'response.output_item.added')
            self.assertEqual(caught.exception.code, 'isolation_failed')

    def test_tool_type_at_any_depth_rejected(self):
        for kind in ('function_call', 'custom_tool_call', 'local_shell_call', 'computer_call', 'mcp_call_tool'):
            with self.subTest(kind=kind), self.assertRaises(LabError):
                admit({'type': 'response.output_item.added', 'output_index': 0,
                       'item': reasoning_item() | {'fixture': {'nested': {'type': kind}}}},
                      'response.output_item.added')

    def test_known_field_strictness_is_preserved(self):
        cases = [({'id': 'rsn_ext', 'type': 'reasoning'}, 'missing summary'),
                 (reasoning_item() | {'id': 7}, 'wrong id type'),
                 ({'id': 'msg_ext', 'type': 'message', 'role': 'user', 'content': []}, 'non-assistant role')]
        for item, label in cases:
            with self.subTest(label=label), self.assertRaises(LabError):
                admit({'type': 'response.output_item.done', 'output_index': 0, 'item': item},
                      'response.output_item.done')

    def test_unknown_item_type_and_additional_tools_still_rejected(self):
        for kind in ('function_call', 'agent_message', 'additional_tools', 'unknown_item'):
            with self.subTest(kind=kind), self.assertRaises(LabError):
                admit({'type': 'response.output_item.added', 'output_index': 0,
                       'item': {'id': 'x', 'type': kind}}, 'response.output_item.added')

    def test_secret_in_extension_rejected_before_archive(self):
        marker = b'fixture-secret-e03'
        root = workspace(self)
        event = {'type': 'response.output_item.added', 'output_index': 0,
                 'item': reasoning_item() | {'fixture_ext': marker.decode()}}
        raw = sse([event]).replace(marker, marker.replace(b'-', b'\\u002d'))
        scanner = EarlyScan(private=(marker,), rejected_directory=root)
        with self.assertRaises(LabError) as caught:
            scanner.feed(raw)
        self.assertEqual(caught.exception.message, 'secret_reflection')
        self.assertFalse(list(root.glob('provider-rejected*')))

    def test_full_transcript_benign_extension_passes_unchanged_and_is_non_live(self):
        value = envelope()
        benign = {'fixture_extension': {'note': 'benign-not-live', 'nested': {'type': 'opaque'}}}
        value[1]['item'].update(benign)
        value[6]['item'].update(benign)
        raw = sse(value)
        parsed = parse_sse(raw, format_hash=digest(canonical(FORMAT)))
        self.assertEqual(parsed.inventory, ('message',))
        self.assertEqual(parsed.raw_hash, digest(raw))

    def test_full_transcript_control_extension_rejected(self):
        value = envelope()
        bad = {'fixture_bad': {'nested': {'type': 'function_call'}}}
        value[1]['item'].update(bad)
        value[6]['item'].update(bad)
        with self.assertRaises(LabError) as caught:
            parse_sse(sse(value), format_hash=digest(canonical(FORMAT)))
        self.assertEqual(caught.exception.message, 'response item extension contains control structure')

    def test_full_transcript_secret_extension_rejected(self):
        marker = b'fixture-secret-e03'
        value = envelope()
        value[1]['item'].update({'fixture_ext': marker.decode()})
        value[6]['item'].update({'fixture_ext': marker.decode()})
        raw = sse(value).replace(marker, marker.replace(b'-', b'\\u002d'))
        with self.assertRaises(LabError) as caught:
            parse_sse(raw, private=(marker,), format_hash=digest(canonical(FORMAT)))
        self.assertEqual(caught.exception.message, 'secret_reflection')


if __name__ == '__main__':
    unittest.main()
