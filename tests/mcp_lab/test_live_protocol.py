import copy
import unittest

from guard_support import events, sse
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_sse import parse_sse
from tools.mcp_lab.guard_wire import digest


FORMAT = {'type': 'json_schema', 'name': 'codex_output_schema', 'strict': True,
          'schema': {'type': 'object', 'properties': {'ok': {'type': 'boolean'}},
                     'required': ['ok'], 'additionalProperties': False}}


def envelope(text='{"ok":true}', format_value=None):
    value = events(text)
    metadata = {'parallel_tool_calls': True, 'tool_choice': 'auto', 'tools': [],
        'metadata': {'note': 'function_call is data'}, 'instructions': None, 'background': False,
        'completed_at': None, 'conversation': None, 'max_output_tokens': None, 'max_tool_calls': None,
        'moderation': None, 'previous_response_id': None, 'prompt': None, 'prompt_cache_diagnostics': None,
        'prompt_cache_key': None, 'prompt_cache_options': None, 'prompt_cache_retention': None,
        'reasoning': {'effort': 'high', 'context': 'all_turns', 'generate_summary': None,
                      'mode': 'standard', 'summary': None},
        'safety_identifier': None, 'service_tier': 'default', 'temperature': 1, 'top_p': 1,
        'text': {'format': format_value or FORMAT, 'verbosity': 'medium'}, 'top_logprobs': 0,
        'truncation': 'disabled', 'user': None, 'access_programs': {'cyber': 'standard'}}
    for index in (0, 7):
        value[index]['response'].update(copy.deepcopy(metadata))
    value[7]['response']['completed_at'] = 2
    value[7]['response']['usage'] = {'input_tokens': 200000, 'output_tokens': 12, 'total_tokens': 200012,
        'input_tokens_details': {'cached_tokens': 0, 'cache_write_tokens': 200000},
        'output_tokens_details': {'reasoning_tokens': 1}}
    return value


class LiveProtocolTests(unittest.TestCase):
    def test_complete_official_response_envelope_preserves_original_bytes(self):
        # Given a closed official envelope; When parsed; Then the exact raw transcript is accepted.
        raw = sse(envelope())
        parsed = parse_sse(raw, format_hash=digest(canonical(FORMAT)))
        self.assertEqual(parsed.raw_hash, digest(raw))
        self.assertEqual(parsed.inventory, ('message',))

    def test_nullable_reasoning_item_completes_without_synthetic_text(self):
        # Given official nullable content/status; When a reasoning item completes; Then no text is invented.
        value = events()
        item = {'id': 'rs_live', 'type': 'reasoning', 'summary': [], 'content': None,
                'status': None, 'encrypted_content': None}
        value[-1]['response']['output'].append(item)
        value[-1:-1] = [{'type': 'response.output_item.added', 'output_index': 1, 'item': item},
                       {'type': 'response.output_item.done', 'output_index': 1, 'item': item}]
        self.assertEqual(parse_sse(sse(value)).inventory, ('message', 'reasoning'))

    def test_returned_format_must_match_the_sealed_request(self):
        # Given strict output metadata; When its schema differs; Then it cannot pass by being valid JSON.
        value = envelope()
        value[-1]['response']['text']['format']['schema']['properties']['ok'] = {'type': 'string'}
        with self.assertRaises(LabError):
            parse_sse(sse(value), format_hash=digest(canonical(FORMAT)))

    def test_envelope_tools_and_unknown_protocol_fields_remain_denied(self):
        # Given complete text; When metadata advertises tools or an unknown field; Then reject it.
        for changes in ({'tools': [{'type': 'function', 'name': 'shell'}]},
                        {'tool_choice': {'type': 'function', 'name': 'shell'}},
                        {'additional_tools': []}, {'parallel_tool_calls': 1}):
            value = envelope()
            value[-1]['response'].update(changes)
            with self.subTest(changes=changes), self.assertRaises(LabError):
                parse_sse(sse(value), format_hash=digest(canonical(FORMAT)))

    def test_metadata_is_a_bounded_string_map_not_a_protocol_escape(self):
        # Given official metadata; When a value is a nested tool object; Then reject the wrong type.
        value = envelope()
        value[-1]['response']['metadata'] = {'note': {'type': 'function_call'}}
        with self.assertRaises(LabError):
            parse_sse(sse(value), format_hash=digest(canonical(FORMAT)))

    def test_escaped_private_value_in_metadata_never_passes(self):
        # Given a fake private header value; When JSON escapes it in metadata; Then reject before release.
        marker = b'fake-live-private-9c4a'
        value = envelope()
        value[-1]['response']['metadata'] = {'note': marker.decode()}
        raw = sse(value).replace(marker, marker.replace(b'-', b'\\u002d'))
        self.assertNotIn(marker, raw)
        with self.assertRaises(LabError) as caught:
            parse_sse(raw, private=(marker,), format_hash=digest(canonical(FORMAT)))
        self.assertNotIn(marker.decode(), str(caught.exception))
