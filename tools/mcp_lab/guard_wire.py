"""Strict bounded JSON and immutable request binding. Text strings remain data."""
import hashlib
from dataclasses import dataclass
from typing import Final

from .contracts import canonical, decode
from .errors import LabError
from .guard_schema import obj, validate
from .json_types import Json, JsonObject

BODY_BYTES: Final = 1048576


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def strict(raw: bytes) -> JsonObject:
    try:
        value = decode(raw, max_bytes=BODY_BYTES)
    except LabError as error:
        raise LabError(error.code, 'wire JSON decoding rejected') from None
    stack = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > 64:
            raise LabError('resource_exhausted', 'wire JSON depth exceeds 64')
        match item:
            case dict():
                stack.extend((v, depth + 1) for v in item.values())
            case list():
                stack.extend((v, depth + 1) for v in item)
    if not isinstance(value, dict):
        raise LabError('isolation_failed', 'wire root must be object')
    return value


@dataclass(frozen=True, slots=True)
class RequestBinding:
    model: str
    input_hash: str
    instructions_hash: str
    format_hash: str


@dataclass(frozen=True, slots=True)
class ProbeBinding:
    model: str
    prompt: str
    format_hash: str


def parsed_request(raw: bytes, model: str) -> JsonObject:
    from .current_routes import is_retired
    data = strict(raw)
    if is_retired(model) or is_retired(data.get('model')):
        raise LabError('isolation_failed', 'retired model rejected before forwarding')
    schema = obj({'model': {'const': model}, 'instructions': {'type': 'string'},
        'input': {'type': 'array', 'minItems': 1, 'items': obj({'id': {'type': 'string', 'pattern': '^msg_[0-9a-f-]+$'},
            'type': {'const': 'message'}, 'role': {'enum': ['developer', 'user', 'system']},
            'internal_chat_message_metadata_passthrough': obj({
                'turn_id': {'type': 'string', 'pattern': '^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$'},
                'create_time': {'type': 'number', 'minimum': 0},
                'content_item_kinds': {'type': 'array', 'items': {'enum': ['model.base_instructions',
                    'host_skills.instructions', 'permissions.instructions', 'collaboration_mode.instructions',
                    'environments.environment_context', 'user.text']}}}, ['content_item_kinds']),
            'content': {'type': 'array', 'minItems': 1, 'items': obj({
                'type': {'const': 'input_text'}, 'text': {'type': 'string'}}, ['type', 'text'])}}, ['role', 'content'])},
        'tools': {'const': []}, 'tool_choice': {'enum': ['auto', 'none']},
        'parallel_tool_calls': {'type': 'boolean'}, 'stream': {'const': True}, 'store': {'const': False},
        'reasoning': obj({'effort': {'const': 'high'}, 'summary': {'enum': ['auto', 'detailed', None]},
                          'context': {'const': 'all_turns'}}, ['effort']),
        'include': {'enum': [[], ['reasoning.encrypted_content']]},
        'access_programs': {'const': {'cyber': 'standard'}},
        'text': obj({'format': {'type': 'object'}, 'verbosity': {'enum': ['low', 'medium', 'high']}}, ['format']),
        'prompt_cache_key': {'type': 'string', 'minLength': 1, 'maxLength': 256},
        'client_metadata': obj({key: {'type': 'string', 'maxLength': 4096} for key in
            ('session_id', 'thread_id', 'turn_id', 'root_turn_id', 'x-codex-window-id', 'x-codex-turn-metadata', 'x-codex-installation-id')}
            | {'mcp_attribution': {'const': '{"status":"none"}'}}, [])},
        ['model', 'input', 'parallel_tool_calls', 'reasoning', 'text', 'stream'])
    validate(data, schema)
    return data


def probe_binding(raw: bytes, expected: ProbeBinding) -> RequestBinding:
    data = parsed_request(raw, expected.model)
    last = data['input'][-1]
    if last['role'] != 'user' or last['content'] != [{'type': 'input_text', 'text': expected.prompt}]:
        raise LabError('isolation_failed', 'native user message differs from sealed stdin')
    if digest(canonical(data['text']['format'])) != expected.format_hash:
        raise LabError('isolation_failed', 'native output format differs from sealed schema')
    return RequestBinding(expected.model, input_hash(data['input']),
                          digest(canonical(data.get('instructions'))), expected.format_hash)


def private_reflected(data: JsonObject, private: tuple[bytes, ...]) -> bool:
    values = tuple(value.decode('latin-1') for value in private)
    stack: list[Json] = [data]
    while stack:
        value = stack.pop()
        match value:
            case str():
                if any(secret in value for secret in values):
                    return True
            case dict():
                stack.extend(value.keys())
                stack.extend(value.values())
            case list():
                stack.extend(value)
    inputs = data.get('input')
    texts = []
    for item in inputs if isinstance(inputs, list) else []:
        content = item.get('content') if isinstance(item, dict) else None
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and isinstance(part.get('text'), str):
                texts.append(part['text'])
    joined = ''.join(texts)
    return any(secret in joined for secret in values)


def request(raw: bytes, binding: RequestBinding) -> JsonObject:
    data = parsed_request(raw, binding.model)
    actual = (input_hash(data['input']), digest(canonical(data.get('instructions'))),
              digest(canonical(data['text']['format'])))
    if actual != (binding.input_hash, binding.instructions_hash, binding.format_hash):
        raise LabError('isolation_failed', 'native request differs from sealed binding')
    return {'nativeRequestRawSha256': digest(raw), 'upstreamRequestRawSha256': digest(raw),
            'requestBytes': len(raw), 'toolsFieldPresent': 'tools' in data, 'toolsCount': 0,
            'inputHashAlgorithm': 'messages-without-generated-id-turn-and-create-time-2',
            'toolChoice': data.get('tool_choice'), 'parallelToolCalls': data['parallel_tool_calls'],
            'model': binding.model, 'requestedEffort': 'high',
            'inputHash': actual[0], 'instructionsHash': actual[1], 'formatHash': actual[2]}


def input_hash(items) -> str:
    values = []
    for item in items:
        value = {key: value for key, value in item.items() if key != 'id'}
        key = 'internal_chat_message_metadata_passthrough'
        if key in value:
            value[key] = {name: data for name, data in value[key].items() if name not in {'turn_id', 'create_time'}}
        values.append(value)
    return digest(canonical(values))
