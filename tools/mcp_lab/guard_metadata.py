import re
from pathlib import Path

from .errors import LabError
from .guard_schema import obj, validate
from .guard_wire import strict
from .json_types import JsonObject


def bind_metadata(data: JsonObject, events_path: Path) -> str:
    metadata = data.get('client_metadata')
    if not isinstance(metadata, dict):
        raise LabError('isolation_failed', 'native metadata missing')
    session = data.get('prompt_cache_key')
    if not isinstance(session, str) or re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', session) is None:
        raise LabError('isolation_failed', 'native session identifier invalid')
    raw = events_path.read_bytes()
    if len(raw) > 1048576:
        raise LabError('resource_exhausted', 'native control stream exceeds 1 MiB')
    events = [strict(line) for line in raw.splitlines() if line]
    selected = [event.get('thread_id') for event in events if event.get('type') == 'thread.started']
    if selected != [session] or metadata.get('session_id') != session or metadata.get('thread_id') != session:
        raise LabError('identity_mismatch', 'native control thread and request session differ')
    value = metadata.get('x-codex-turn-metadata')
    if not isinstance(value, str):
        raise LabError('isolation_failed', 'native turn metadata missing')
    turn = strict(value.encode('utf-8'))
    strings = ('installation_id', 'session_id', 'thread_id', 'agent_name', 'turn_id', 'window_id',
               'context_window_id', 'request_kind', 'history_initialization', 'root_turn_id',
               'thread_source', 'turn_trigger', 'sandbox', 'sandbox_mode', 'model', 'reasoning_effort')
    booleans = ('auto_review_enabled', 'node_repl_auto_review_required', 'node_repl_disabled', 'analytics_enabled')
    schema = obj({key: {'type': 'string', 'maxLength': 256} for key in strings} |
                 {key: {'type': 'boolean'} for key in booleans} |
                 {'window_number': {'type': 'integer', 'minimum': 0}, 'turn_started_at_unix_ms': {'type': 'integer', 'minimum': 0}},
                 list(strings) + list(booleans) + ['window_number', 'turn_started_at_unix_ms'])
    validate(turn, schema)
    if (turn['session_id'] != session or turn['thread_id'] != session or turn['model'] != data['model'] or
            turn['reasoning_effort'] != 'high' or turn['sandbox_mode'] != 'read-only' or
            turn['turn_id'] != metadata.get('turn_id') or turn['root_turn_id'] != metadata.get('root_turn_id') or
            turn['installation_id'] != metadata.get('x-codex-installation-id') or turn['window_id'] != metadata.get('x-codex-window-id')):
        raise LabError('identity_mismatch', 'native control metadata differs from sealed role configuration')
    for item in data['input']:
        passthrough = item.get('internal_chat_message_metadata_passthrough')
        if passthrough is None:
            continue
        if len(passthrough['content_item_kinds']) != len(item['content']):
            raise LabError('identity_mismatch', 'native message classifications differ from content inventory')
        if 'turn_id' in passthrough and passthrough['turn_id'] != turn['turn_id']:
            raise LabError('identity_mismatch', 'native message turn differs from bound control metadata')
        if 'create_time' in passthrough and not (-5 <= passthrough['create_time'] - turn['turn_started_at_unix_ms'] / 1000 <= 300):
            raise LabError('identity_mismatch', 'native message creation outside bounded turn')
    return session
