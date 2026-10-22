"""R2/R4 regressions: tool objects must never pass the text-only boundary."""
import copy
import unittest

from guard_support import events, sse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_schema import admit, control_free
from tools.mcp_lab.guard_sse import parse_sse


TOOL_TYPES = (
    'function_call', 'function_call_output', 'custom_tool_call', 'custom_tool_call_output',
    'web_search_call', 'file_search_call', 'image_generation_call', 'mcp_call',
    'mcp_list_tools', 'mcp_approval_request', 'mcp_approval_response',
    'computer_call', 'computer_call_output', 'code_interpreter_call',
    'local_shell_call', 'local_shell_call_output', 'shell_call', 'shell_call_output',
    'apply_patch_call', 'apply_patch_call_output', 'tool_search_call', 'tool_search_output',
)


class Task006GuardTests(unittest.TestCase):
    def test_r2_tool_types_denied_at_top_level_and_nested_in_all_item_events(self):
        for tool in TOOL_TYPES:
            for depth in (0, 1, 8, 32):
                payload = {'type': tool}
                for _ in range(depth):
                    payload = {'opaque': [payload]}
                with self.subTest(tool=tool, depth=depth):
                    self.assertFalse(control_free(payload))
                for kind in ('response.output_item.added', 'response.output_item.done',
                             'response.created', 'response.in_progress', 'response.completed'):
                    item = {'id': 'fixture', 'type': 'reasoning', 'summary': [], 'extension': payload}
                    value = ({'type': kind, 'output_index': 0, 'item': item}
                             if 'output_item' in kind else {'type': kind, 'response': {
                                 'id': 'fixture', 'status': 'completed' if kind.endswith('completed') else 'in_progress',
                                 'output': [item]}})
                    with self.subTest(tool=tool, depth=depth, kind=kind), self.assertRaises(LabError):
                        admit(value, kind)
            for kind in ('response.output_item.added', 'response.output_item.done'):
                with self.subTest(tool=tool, top_level=kind), self.assertRaises(LabError):
                    admit({'type': kind, 'output_index': 0, 'item': {'id': 'tool', 'type': tool}}, kind)

    def test_r2_complete_transcript_cannot_hide_hosted_tool_objects(self):
        for tool in TOOL_TYPES:
            transcript = copy.deepcopy(events())
            extension = {'opaque': [{'metadata': {'type': tool}}]}
            transcript[1]['item']['extension'] = extension
            transcript[6]['item']['extension'] = extension
            transcript[7]['response']['output'][0]['extension'] = extension
            with self.subTest(tool=tool), self.assertRaises(LabError):
                parse_sse(sse(transcript))

    def test_r4_additional_tools_is_denied_as_key_and_type_at_any_depth(self):
        for payload in ({'additional_tools': []}, {'type': 'additional_tools'}):
            for depth in (0, 1, 16):
                extension = copy.deepcopy(payload)
                for _ in range(depth):
                    extension = {'opaque': [extension]}
                transcript = copy.deepcopy(events())
                for item in (transcript[1]['item'], transcript[6]['item'],
                             transcript[7]['response']['output'][0]):
                    item['extension'] = extension
                with self.subTest(payload=payload, depth=depth), self.assertRaises(LabError):
                    parse_sse(sse(transcript))

    def test_ordinary_tool_words_remain_text(self):
        transcript = copy.deepcopy(events())
        for item in (transcript[1]['item'], transcript[6]['item'], transcript[7]['response']['output'][0]):
            item['extension'] = {'note': 'additional_tools web_search_call shell_call are words'}
        self.assertIsNotNone(parse_sse(sse(transcript)))
