"""Closed text transport shapes; OpenAI Python 3.35.1 at 0e5794dc pins added metadata."""
from typing import Final

from jsonschema import Draft202012Validator

from .errors import LabError
from .json_types import Json, JsonObject


def obj(properties: JsonObject, required: list[str]) -> JsonObject:
    return {'type': 'object', 'properties': properties, 'required': required, 'additionalProperties': False}


STRING: Final = {'type': 'string'}
EVENT_TYPES: Final = frozenset({'codex.rate_limits', 'codex.response.metadata',
    'response.created', 'response.in_progress', 'response.completed',
    'response.output_item.added', 'response.output_item.done',
    'response.output_text.delta', 'response.output_text.done',
    'response.content_part.added', 'response.content_part.done',
    'response.reasoning_summary_part.added', 'response.reasoning_summary_part.done',
    'response.reasoning_summary_text.delta', 'response.reasoning_summary_text.done',
    'response.reasoning_text.delta', 'response.reasoning_text.done'})
CONTROL_KEYS: Final = frozenset({'recipient', 'recipient_name', 'arguments', 'input',
                                 'call_id', 'name', 'tool_calls', 'additional_tools'})
CONTROL_TYPES: Final = frozenset({'function', 'function_call', 'function_call_output',
    'custom', 'custom_tool_call', 'custom_tool_call_output', 'local_shell_call', 'tool_search',
    'tool_search_call', 'web_search', 'web_search_preview', 'file_search', 'file_search_call',
    'code_interpreter', 'code_interpreter_call', 'computer', 'computer_call', 'computer_use_preview',
    'image_generation', 'image_gen', 'image', 'mcp', 'mcp_call_tool', 'mcp_list_tools',
    'agent_message', 'additional_tools', 'web', 'file', 'code',
    'web_search_call', 'image_generation_call', 'mcp_call', 'mcp_approval_request',
    'mcp_approval_response', 'computer_call_output', 'local_shell_call_output',
    'shell_call', 'shell_call_output', 'apply_patch_call', 'apply_patch_call_output', 'tool_search_output'})
INDEX: Final = {'type': 'integer', 'minimum': 0, 'maximum': 16383}
TEXT: Final = obj({'type': {'const': 'output_text'}, 'text': STRING,
                  'annotations': {'const': []}, 'logprobs': {'const': []}}, ['type', 'text'])
SUMMARY: Final = obj({'type': {'enum': ['summary_text', 'reasoning_text']}, 'text': STRING}, ['type', 'text'])
MESSAGE: Final = obj({'id': STRING, 'type': {'const': 'message'}, 'role': {'const': 'assistant'},
                     'status': {'enum': ['in_progress', 'completed']},
                     'phase': {'enum': ['commentary', 'final_answer', None]},
                     'content': {'type': 'array', 'items': TEXT}}, ['id', 'type', 'role', 'content'])
REASONING: Final = obj({'id': STRING, 'type': {'const': 'reasoning'},
                       'status': {'enum': ['in_progress', 'completed', None]},
                       'summary': {'type': 'array', 'items': SUMMARY},
                       'content': {'type': ['array', 'null'], 'items': SUMMARY},
                       'encrypted_content': {'type': ['string', 'null']}}, ['id', 'type', 'summary'])
ITEM: Final = {'oneOf': [MESSAGE, REASONING]}
TOKENS: Final = {'type': 'integer', 'minimum': 0}
INPUT_TOKEN_DETAILS: Final = obj({'cached_tokens': TOKENS, 'cache_write_tokens': TOKENS}, [])
OUTPUT_TOKEN_DETAILS: Final = obj({'reasoning_tokens': TOKENS}, [])
ZERO_TOOL_COUNT: Final = {'type': 'integer', 'const': 0}
ZERO_TOOL_DETAILS: Final = obj({'text_tokens': ZERO_TOOL_COUNT, 'image_tokens': ZERO_TOOL_COUNT},
                              ['text_tokens', 'image_tokens'])
TOOL_USAGE: Final = obj({'image_gen': obj({'input_tokens': ZERO_TOOL_COUNT,
    'output_tokens': ZERO_TOOL_COUNT, 'total_tokens': ZERO_TOOL_COUNT,
    'input_tokens_details': ZERO_TOOL_DETAILS, 'output_tokens_details': ZERO_TOOL_DETAILS},
    ['input_tokens', 'output_tokens', 'total_tokens', 'input_tokens_details', 'output_tokens_details']),
    'web_search': obj({'num_requests': ZERO_TOOL_COUNT}, ['num_requests'])}, ['image_gen', 'web_search'])
USAGE: Final = {'anyOf': [{'type': 'null'}, obj({'input_tokens': TOKENS, 'output_tokens': TOKENS,
    'total_tokens': TOKENS, 'input_tokens_details': INPUT_TOKEN_DETAILS, 'output_tokens_details': OUTPUT_TOKEN_DETAILS},
    ['input_tokens', 'output_tokens', 'total_tokens'])]}
RESPONSE: Final = obj({'id': STRING, 'object': {'const': 'response'}, 'created_at': {'type': 'number'},
    'model': STRING, 'status': {'enum': ['in_progress', 'completed']},
    'output': {'type': 'array', 'items': ITEM}, 'usage': USAGE,
    'error': {'type': 'null'}, 'incomplete_details': {'type': 'null'}, 'end_turn': {'const': True},
    'frequency_penalty': {'type': 'number', 'const': 0}, 'presence_penalty': {'type': 'number', 'const': 0},
    'store': {'type': 'boolean', 'const': False}, 'tool_usage': TOOL_USAGE,
    'parallel_tool_calls': {'type': 'boolean'}, 'tools': {'const': []}, 'tool_choice': {'enum': ['auto', 'none']},
    'instructions': {'type': ['string', 'null']},
    'metadata': {'type': ['object', 'null'], 'maxProperties': 16,
                 'propertyNames': {'type': 'string', 'maxLength': 64},
                 'additionalProperties': {'type': 'string', 'maxLength': 512}},
    'access_programs': {'anyOf': [{'type': 'null'}, obj({'cyber': {'enum': ['standard', 'daybreak_blue', 'daybreak_red']}}, ['cyber'])]},
    'background': {'type': ['boolean', 'null']}, 'completed_at': {'type': ['number', 'null']},
    'temperature': {'type': ['number', 'null'], 'minimum': 0, 'maximum': 2},
    'top_p': {'type': ['number', 'null'], 'minimum': 0, 'maximum': 1},
    'max_output_tokens': {'type': ['integer', 'null'], 'minimum': 0},
    'max_tool_calls': {'type': ['integer', 'null'], 'minimum': 0},
    'top_logprobs': {'type': ['integer', 'null'], 'minimum': 0, 'maximum': 20},
    'service_tier': {'enum': ['auto', 'default', 'flex', 'priority', 'ultrafast', None]},
    'safety_identifier': {'type': ['string', 'null'], 'maxLength': 128},
    'user': {'type': ['string', 'null']}, 'prompt_cache_key': {'type': ['string', 'null']},
    'prompt_cache_retention': {'enum': ['in_memory', '24h', None]},
    'prompt_cache_options': {'anyOf': [{'type': 'null'}, obj({'mode': {'enum': ['implicit', 'explicit']},
        'ttl': {'const': '30m'}, 'comparison_response_id': {'type': ['string', 'null']}}, ['mode', 'ttl'])]},
    'prompt_cache_diagnostics': {'type': 'null'}, 'prompt': {'type': 'null'}, 'moderation': {'type': 'null'},
    'conversation': {'type': 'null'}, 'previous_response_id': {'type': 'null'},
    'truncation': {'enum': ['auto', 'disabled', None]},
    'reasoning': {'anyOf': [{'type': 'null'}, obj({'effort': {'enum': ['high', None]},
        'context': {'enum': ['auto', 'current_turn', 'all_turns', None]}, 'mode': {'type': ['string', 'null']},
        'summary': {'enum': ['auto', 'concise', 'detailed', None]},
        'generate_summary': {'enum': ['auto', 'concise', 'detailed', None]}}, [])]},
    'text': {'anyOf': [{'type': 'null'}, obj({'format': {'type': ['object', 'null']},
        'verbosity': {'enum': ['low', 'medium', 'high', None]}}, [])]}},
    ['id', 'status', 'output'])


def event_schema(kind: str) -> JsonObject:
    """Unknown protocol tags are denied at this untrusted boundary."""
    fields: JsonObject = {'type': {'const': kind}, 'sequence_number': INDEX}
    required = ['type']
    match kind:
        case 'codex.rate_limits':
            from .guard_control_schema import RATE_FIELDS
            fields.update(RATE_FIELDS)
            required += ['plan_type', 'rate_limits', 'credits']
        case 'codex.response.metadata':
            from .guard_control_schema import HEADERS
            fields['headers'] = HEADERS
            required += ['headers']
        case 'response.created' | 'response.in_progress' | 'response.completed':
            fields['response'] = RESPONSE
            fields['safety_buffering'] = {'enum': [False, None]}
            required += ['response']
        case 'response.output_item.added' | 'response.output_item.done':
            fields.update(output_index=INDEX, item=ITEM)
            required += ['output_index', 'item']
        case ('response.output_text.delta' | 'response.output_text.done' |
              'response.content_part.added' | 'response.content_part.done' |
              'response.reasoning_summary_part.added' | 'response.reasoning_summary_part.done' |
              'response.reasoning_summary_text.delta' | 'response.reasoning_summary_text.done' |
              'response.reasoning_text.delta' | 'response.reasoning_text.done'):
            fields.update(item_id=STRING, output_index=INDEX)
            required += ['item_id', 'output_index']
            index = 'summary_index' if 'summary' in kind else 'content_index'
            fields[index] = INDEX
            required += [index]
            key = 'delta' if kind.endswith('.delta') else 'text' if kind.endswith('text.done') else 'part'
            fields[key] = (SUMMARY if 'reasoning' in kind else TEXT) if key == 'part' else STRING
            required += [key]
            if kind.startswith('response.output_text.'):
                fields['logprobs'] = {'const': []}
        case _:
            raise LabError('isolation_failed', 'wire event type denied')
    return obj(fields, required)


def validate(value: Json, schema: JsonObject) -> None:
    pending = [iter(Draft202012Validator(schema).iter_errors(value))]
    details: list[Json] = []
    truncated = False
    while pending:
        error = next(pending[-1], None)
        if error is None:
            pending.pop()
            continue
        if len(details) == 32:
            truncated = True
            break
        path = list(error.absolute_schema_path)
        details.append({'schemaPath': path[:64], 'schemaPathTruncated': len(path) > 64,
            'validator': error.validator, 'branchDepth': len(pending) - 1,
            'instanceType': {type(None): 'null', bool: 'boolean', int: 'integer', float: 'number',
                             str: 'string', list: 'array', dict: 'object'}.get(type(error.instance), 'non-json')})
        if error.context:
            pending.append(iter(error.context))
    if details:
        # Paths come only from the trusted schema; never record instance paths, keys, or messages.
        failure = LabError('isolation_failed', 'wire structure denied by guard-text-1')
        failure.diagnostic = {'schemaPath': details[0]['schemaPath'], 'validator': details[0]['validator'],
            'instanceValuesRecorded': False, 'errors': details, 'errorsTruncated': truncated,
            'errorCountLowerBound': len(details) + int(truncated), 'diagnosticVersion': 'guard-errors-2'}
        raise failure


def control_free(value: Json) -> bool:
    stack = [value]
    while stack:
        node = stack.pop()
        match node:
            case dict():
                if node.keys() & CONTROL_KEYS:
                    return False
                kind = node.get('type')
                if isinstance(kind, str) and kind in CONTROL_TYPES:
                    return False
                stack.extend(node.values())
            case list():
                stack.extend(node)
    return True


def _item_fields(item: dict) -> JsonObject | None:
    match item.get('type'):
        case 'message':
            return MESSAGE['properties']
        case 'reasoning':
            return REASONING['properties']
        case _:
            return None


def _check_extension(item: dict, fields: JsonObject) -> None:
    extension = {key: value for key, value in item.items() if key not in fields}
    if extension and not control_free(extension):
        raise LabError('isolation_failed', 'response item extension contains control structure')


def admit(event: JsonObject, kind: str) -> None:
    if kind in {'response.output_item.added', 'response.output_item.done'}:
        item = event.get('item')
        if not isinstance(item, dict):
            validate(event, event_schema(kind))
            return
        fields = _item_fields(item)
        if fields is None:
            validate(event, event_schema(kind))
            return
        known = {key: value for key, value in item.items() if key in fields}
        validate(event | {'item': known}, event_schema(kind))
        _check_extension(item, fields)
        return
    if kind in {'response.created', 'response.in_progress', 'response.completed'}:
        response = event.get('response')
        if not isinstance(response, dict):
            validate(event, event_schema(kind))
            return
        output = response.get('output')
        if not isinstance(output, list):
            validate(event, event_schema(kind))
            return
        known_output = []
        extensions = []
        for item in output:
            if not isinstance(item, dict):
                validate(event, event_schema(kind))
                return
            fields = _item_fields(item)
            if fields is None:
                validate(event, event_schema(kind))
                return
            known_output.append({key: value for key, value in item.items() if key in fields})
            extensions.append({key: value for key, value in item.items() if key not in fields})
        validate(event | {'response': response | {'output': known_output}}, event_schema(kind))
        for extension in extensions:
            if extension and not control_free(extension):
                raise LabError('isolation_failed', 'response item extension contains control structure')
        return
    validate(event, event_schema(kind))
