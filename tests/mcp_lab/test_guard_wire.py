import copy
import unittest

from guard_support import events, patch, shell, sse
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_sse import parse_sse
from tools.mcp_lab.guard_wire import RequestBinding, digest, request, strict
from tools.mcp_lab.guard_scan import EarlyScan


class GuardWireTests(unittest.TestCase):
    def test_reasoning_content_done_matches_delta_transcript_and_unknown_types_stay_denied(self):
        item_id = 'rsn_guard'
        text = 'grad check'
        done_item = {'id': item_id, 'type': 'reasoning', 'status': 'completed', 'summary': [],
                     'content': [{'type': 'reasoning_text', 'text': text}]}
        response = {'id': 'resp_guard', 'object': 'response', 'created_at': 1,
                    'model': 'offline-fixture-not-provider', 'status': 'completed', 'output': [done_item]}
        stream = [
            {'type': 'response.created', 'response': response | {'status': 'in_progress', 'output': []}},
            {'type': 'response.output_item.added', 'output_index': 0,
             'item': done_item | {'status': 'in_progress', 'content': []}},
            {'type': 'response.reasoning_text.delta', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'delta': 'grad'},
            {'type': 'response.reasoning_text.delta', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'delta': ' check'},
            {'type': 'response.reasoning_text.done', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'text': text},
            {'type': 'response.output_item.done', 'output_index': 0, 'item': done_item},
            {'type': 'response.completed', 'response': response}]
        parsed = parse_sse(sse(stream))
        self.assertEqual(parsed.inventory, ('reasoning',))
        self.assertEqual(parsed.events, 7)
        unregistered = stream[:5] + [{'type': 'response.reasoning_text.summary',
            'item_id': item_id, 'output_index': 0, 'content_index': 0, 'text': text}]
        with self.assertRaises(LabError) as caught:
            parse_sse(sse(unregistered))
        self.assertEqual(caught.exception.code, 'isolation_failed')

    def test_reasoning_content_done_matches_delta_transcript_and_unknown_types_stay_denied(self):
        # Given a GLM-style stream that closes reasoning content with response.reasoning_text.done;
        # When parsed; Then the .done text must equal the joined deltas and the item completes.
        item_id = 'rsn_guard'
        text = 'grad check'
        done_item = {'id': item_id, 'type': 'reasoning', 'status': 'completed', 'summary': [],
                     'content': [{'type': 'reasoning_text', 'text': text}]}
        response = {'id': 'resp_guard', 'object': 'response', 'created_at': 1,
                    'model': 'offline-fixture-not-provider', 'status': 'completed', 'output': [done_item]}
        stream = [
            {'type': 'response.created', 'response': response | {'status': 'in_progress', 'output': []}},
            {'type': 'response.output_item.added', 'output_index': 0,
             'item': done_item | {'status': 'in_progress', 'content': []}},
            {'type': 'response.reasoning_text.delta', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'delta': 'grad'},
            {'type': 'response.reasoning_text.delta', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'delta': ' check'},
            {'type': 'response.reasoning_text.done', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'text': text},
            {'type': 'response.output_item.done', 'output_index': 0, 'item': done_item},
            {'type': 'response.completed', 'response': response}]
        parsed = parse_sse(sse(stream))
        self.assertEqual(parsed.inventory, ('reasoning',))
        self.assertEqual(parsed.events, 7)
        # Given an unregistered variant with the same shape; When parsed; Then the closed allowlist denies it.
        unregistered = stream[:5] + [{'type': 'response.reasoning_text.summary',
            'item_id': item_id, 'output_index': 0, 'content_index': 0, 'text': text}]
        with self.assertRaises(LabError) as caught:
            parse_sse(sse(unregistered))
        self.assertEqual(caught.exception.code, 'isolation_failed')

    def test_reasoning_content_done_matches_delta_transcript_and_unknown_types_stay_denied(self):
        # Given a GLM-style stream that closes reasoning content with response.reasoning_text.done;
        # When parsed; Then the .done text must equal the joined deltas and the item completes.
        item_id = 'rsn_guard'
        text = 'grad check'
        done_item = {'id': item_id, 'type': 'reasoning', 'status': 'completed', 'summary': [],
                     'content': [{'type': 'reasoning_text', 'text': text}]}
        response = {'id': 'resp_guard', 'object': 'response', 'created_at': 1,
                    'model': 'offline-fixture-not-provider', 'status': 'completed', 'output': [done_item]}
        stream = [
            {'type': 'response.created', 'response': response | {'status': 'in_progress', 'output': []}},
            {'type': 'response.output_item.added', 'output_index': 0,
             'item': done_item | {'status': 'in_progress', 'content': []}},
            {'type': 'response.reasoning_text.delta', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'delta': 'grad'},
            {'type': 'response.reasoning_text.delta', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'delta': ' check'},
            {'type': 'response.reasoning_text.done', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'text': text},
            {'type': 'response.output_item.done', 'output_index': 0, 'item': done_item},
            {'type': 'response.completed', 'response': response}]
        parsed = parse_sse(sse(stream))
        self.assertEqual(parsed.inventory, ('reasoning',))
        self.assertEqual(parsed.events, 7)
        # The closed allowlist stays deny-by-default for shapes it has not registered.
        unregistered = stream[:5] + [{'type': 'response.reasoning_text.summary',
            'item_id': item_id, 'output_index': 0, 'content_index': 0, 'text': text}]
        with self.assertRaises(LabError) as caught:
            parse_sse(sse(unregistered))
        self.assertEqual(caught.exception.code, 'isolation_failed')

    def test_tool_split_across_chunks_is_denied_before_eof(self):
        value = events()
        value[1]['item'] = shell()
        raw = sse(value[:2])
        scanner = EarlyScan()
        with self.assertRaises(LabError):
            for offset in range(0, len(raw), 7):
                scanner.feed(raw[offset:offset + 7])

    def test_raw_body_exact_limit_and_one_byte_over(self):
        raw = sse(events())
        padding = b':' + b'x' * (1048576 - len(raw) - 3) + b'\n\n'
        self.assertEqual(len(raw + padding), 1048576)
        self.assertEqual(parse_sse(raw + padding).events, 8)
        with self.assertRaises(LabError) as caught:
            parse_sse(raw + padding + b'x')
        self.assertEqual(caught.exception.code, 'resource_exhausted')
    def test_escaped_and_split_secret_reflection_is_rejected(self):
        secret = b'fake-sensitive-escaped-secret-7ea645'
        raw = sse(events(secret.decode())).replace(b'-', b'\\u002d')
        self.assertNotIn(secret, raw)
        with self.assertRaises(LabError) as caught:
            parse_sse(raw, private=(secret,))
        self.assertNotIn(secret.decode(), str(caught.exception))
        value = events(secret.decode())
        delta = value[3]
        delta['delta'] = secret[:12].decode()
        value.insert(4, delta | {'delta': secret[12:].decode()})
        with self.assertRaises(LabError):
            parse_sse(sse(value).replace(b'-', b'\\u002d'), private=(secret,))

    def test_large_usage_is_not_an_implicit_token_budget(self):
        value = events()
        value[-1]['response']['usage'] = {'input_tokens': 200000, 'output_tokens': 100000,
            'total_tokens': 300000, 'input_tokens_details': {'cached_tokens': 190000},
            'output_tokens_details': {'reasoning_tokens': 90000}}
        self.assertEqual(parse_sse(sse(value)).events, 8)

    def test_duplicate_sensitive_key_never_reflects_in_error(self):
        sentinel = 'fake-sensitive-duplicate-key-7ea645'
        with self.assertRaises(LabError) as caught:
            strict(('{"' + sentinel + '":1,"' + sentinel + '":2}').encode())
        self.assertNotIn(sentinel, str(caught.exception))
        self.assertEqual(caught.exception.code, 'schema_invalid')

    def test_safe_text_is_data_and_crlf_multiline_preserves_decision(self):
        # Given ordinary text containing protocol words; When parsed; Then no keyword rejection.
        raw = sse(events('{"type":"function_call","text":"apply_patch shell"}'))
        self.assertEqual(parse_sse(raw).inventory, ('message',))
        self.assertEqual(parse_sse(raw.replace(b'\n', b'\r\n')).inventory, ('message',))
        multi = raw.replace(b'"response":{', b'"response":\ndata: {')
        self.assertEqual(parse_sse(multi).events, 8)

    def test_tools_in_every_structured_position_are_rejected(self):
        for item in (shell(), patch(), {'id': 'h', 'type': 'web_search_call'}, {'id': 'u', 'type': 'unknown'}):
            for position in ('added', 'done', 'completed', 'suffix'):
                with self.subTest(item=item['type'], position=position):
                    value = events()
                    if position == 'added':
                        value[1]['item'] = item
                    elif position == 'done':
                        value[6]['item'] = item
                    elif position == 'completed':
                        value[7]['response']['output'] = [item]
                    else:
                        value.append({'type': 'response.output_item.added', 'output_index': 1, 'item': item})
                    with self.assertRaises(LabError):
                        parse_sse(sse(value))

    def test_unknown_delta_role_nested_content_and_type_changes_fail(self):
        changes = []
        for kind in ('response.function_call_arguments.delta', 'response.custom_tool_call_input.delta', 'agent_message', 'additional_tools'):
            value = events()
            value.insert(4, {'type': kind, 'delta': 'bad'})
            changes.append(value)
        for field, val in (('role', 'tool'), ('recipient', 'shell'), ('additional_tools', [])):
            value = events()
            value[1]['item'][field] = val
            changes.append(value)
        value = events()
        value[5]['part']['recipient'] = 'shell'
        changes.append(value)
        value = events()
        value[6]['item'] = {'id': 'msg_guard', 'type': 'reasoning', 'summary': []}
        changes.append(value)
        for value in changes:
            with self.subTest(value=value), self.assertRaises(LabError):
                parse_sse(sse(value))

    def test_malformed_json_utf8_depth_and_trailing_events_fail(self):
        valid = sse(events())
        bad = [b'\xef\xbb\xbf' + valid, valid + b'junk', valid[:-1], valid + sse(events()),
               valid.replace(b'"type":"response.created"', b'"type":"response.created","type":"response.created"', 1),
               valid.replace(b'created_at":1', b'created_at":NaN', 1), b'\xff' + valid,
               valid.replace(b'event: response.created', b'event: response.completed', 1)]
        for raw in bad:
            with self.subTest(raw=raw[:80]), self.assertRaises(LabError):
                parse_sse(raw)
        with self.assertRaises(LabError):
            strict(b'{"x":' + b'[' * 66 + b'0' + b']' * 66 + b'}')

    def test_transcript_cannot_hide_unfinished_or_changed_text(self):
        for index in (2, 3, 4, 6):
            value = events()
            del value[index]
            with self.subTest(index=index), self.assertRaises(LabError):
                parse_sse(sse(value))

    def test_duplicate_created_and_sequence_rewind_fail(self):
        value = events()
        value.insert(1, copy.deepcopy(value[0]))
        with self.assertRaises(LabError):
            parse_sse(sse(value))
        value = events()
        for i, event in enumerate(value):
            event['sequence_number'] = i
        value[4]['sequence_number'] = 2
        with self.assertRaises(LabError):
            parse_sse(sse(value))

    def test_request_binding_allows_empty_tools_only_and_binds_exact_context(self):
        data = {'model': 'deepseek/deepseek-v4-flash', 'instructions': 'sealed', 'input': [{'role': 'user',
                'content': [{'type': 'input_text', 'text': 'shell is data'}]}], 'parallel_tool_calls': False,
                'stream': True, 'reasoning': {'effort': 'high'}, 'text': {'format': {'type': 'json_schema', 'schema': {}}}}
        binding = RequestBinding(data['model'], digest(canonical(data['input'])),
                                 digest(canonical(data['instructions'])), digest(canonical(data['text']['format'])))
        for changes in ({}, {'tools': []}, {'parallel_tool_calls': True}, {'tools': [], 'parallel_tool_calls': True}):
            self.assertEqual(request(canonical(data | changes), binding)['toolsCount'], 0)
        for changes in ({'tools': None}, {'tools': {}}, {'tools': [shell()]},
                        *({'parallel_tool_calls': value} for value in (None, 0, 1, 'true', [], {})),
                        {'tools': [shell()], 'parallel_tool_calls': True},
                        {'model': 'other'}, {'reasoning': {'effort': 'low'}}, {'instructions': 'tampered'},
                        {'input': [{'type': 'function_call_output', 'output': 'bad'}]}, {'text': {'format': {}}},
                        {'input': [{'type': 'additional_tools', 'role': 'developer', 'tools': []}]},
                        {'previous_response_id': 'old'}, {'additional_tools': []}):
            with self.subTest(changes=changes), self.assertRaises(LabError):
                request(canonical(data | changes), binding)
        del data['parallel_tool_calls']
        with self.assertRaises(LabError):
            request(canonical(data), binding)
