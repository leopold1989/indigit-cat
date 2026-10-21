from pathlib import Path

from .errors import LabError
from .guard_wire import strict


def inventory(path: Path) -> list[str]:
    raw = path.read_bytes()
    if len(raw) > 1048576:
        raise LabError('resource_exhausted', 'native terminal inventory exceeds 1 MiB')
    events = [strict(line) for line in raw.splitlines() if line]
    if not events or events[-1].get('type') != 'turn.completed':
        raise LabError('isolation_failed', 'native terminal event missing')
    items = []
    for event in events:
        if event.get('type') not in {'thread.started', 'turn.started', 'turn.completed',
                                    'item.started', 'item.updated', 'item.completed'}:
            raise LabError('isolation_failed', 'unregistered native terminal event')
        if event['type'].startswith('item.'):
            item = event.get('item')
            if not isinstance(item, dict) or item.get('type') not in {'agent_message', 'reasoning'}:
                raise LabError('isolation_failed', 'native tool or unknown item denied')
            items.append(item['type'])
    if 'agent_message' not in items:
        raise LabError('isolation_failed', 'native structured response item missing')
    return items
