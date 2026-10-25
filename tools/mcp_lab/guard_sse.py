"""Closed Responses SSE transcript parser; no bytes are released by this module."""
from dataclasses import dataclass

from .contracts import canonical
from .errors import LabError
from .guard_schema import admit, event_schema, validate
from .guard_wire import BODY_BYTES, digest, strict
from .guard_secret import SecretScan
from .json_types import Json, JsonObject


@dataclass(frozen=True, slots=True)
class SafeResponse:
    response_id: str
    raw_hash: str
    events: int
    inventory: tuple[str, ...]


def parse_sse(raw: bytes, *, private: tuple[bytes, ...] = (), format_hash: str | None = None) -> SafeResponse:
    secret_scan = SecretScan(private)
    secret_scan.raw(raw)
    if len(raw) > BODY_BYTES:
        raise LabError('resource_exhausted', 'SSE exceeds 1 MiB')
    try:
        text = raw.decode('utf-8', errors='strict')
    except UnicodeError as error:
        raise LabError('isolation_failed', 'SSE encoding denied') from error
    if text.startswith('\ufeff') or '\r' in text.replace('\r\n', ''):
        raise LabError('isolation_failed', 'SSE BOM or bare CR denied')
    private_text = tuple(value.decode('latin-1') for value in private)
    if any(value in raw for value in private):
        raise LabError('isolation_failed', 'secret_reflection')
    tail = ''
    tail_length = max((len(value) for value in private_text), default=0)
    text = text.replace('\r\n', '\n')
    if not text.endswith('\n\n'):
        raise LabError('isolation_failed', 'SSE incomplete event at EOF')
    transcript = Transcript(format_hash)
    for block in text.split('\n\n'):
        if not block:
            continue
        name, data = '', []
        for line in block.split('\n'):
            if line.startswith(':'):
                continue
            key, separator, value = line.partition(':')
            if not separator or key not in {'event', 'data'}:
                raise LabError('isolation_failed', 'SSE field denied')
            value = value.removeprefix(' ')
            if key == 'event':
                if name:
                    raise LabError('isolation_failed', 'duplicate SSE event field')
                name = value
            else:
                data.append(value)
        if data:
            event = strict('\n'.join(data).encode('utf-8'))
            secret_scan.event(event)
            stack: list[Json] = [event]
            while stack:
                value = stack.pop()
                match value:
                    case str():
                        if any(secret in value for secret in private_text):
                            raise LabError('isolation_failed', 'secret_reflection')
                    case dict():
                        stack.extend(value.keys())
                        stack.extend(value.values())
                    case list():
                        stack.extend(value)
            if event.get('type') in {'response.output_text.delta', 'response.reasoning_summary_text.delta', 'response.reasoning_text.delta'}:
                tail += event.get('delta', '')
                if any(secret in tail for secret in private_text):
                    raise LabError('isolation_failed', 'secret_reflection')
                tail = tail[-tail_length:] if tail_length else ''
            if name and name != event.get('type'):
                raise LabError('isolation_failed', 'SSE event/type conflict')
            transcript.add(event)
        elif name:
            raise LabError('isolation_failed', 'SSE event without data')
    if not transcript.completed:
        raise LabError('isolation_failed', 'SSE success terminal missing')
    for item in transcript.done.values():
        joined = ''.join(part['text'] for field in ('content', 'summary') for part in (item.get(field) or []))
        if any(secret in joined for secret in private_text):
            raise LabError('isolation_failed', 'secret_reflection')
    return SafeResponse(transcript.response_id, digest(raw), transcript.count,
                        tuple(item['type'] for item in transcript.done.values()))


class Transcript:
    """Mutable accumulator owned only by one bounded parse operation."""
    def __init__(self, format_hash: str | None = None) -> None:
        self.format_hash = format_hash
        self.response_id = ''
        self.completed = False
        self.count = 0
        self.items: dict[int, JsonObject] = {}
        self.done: dict[int, JsonObject] = {}
        self.parts: dict[tuple[int, str, int], str] = {}
        self.closed_parts: set[tuple[int, str, int]] = set()
        self.text_done: set[tuple[int, str, int]] = set()
        self.sequence = -1

    def add(self, event: JsonObject) -> None:
        self.count += 1
        if self.count > 16384 or self.completed:
            raise LabError('isolation_failed', 'SSE event limit or terminal suffix')
        kind = event.get('type')
        if not isinstance(kind, str):
            raise LabError('isolation_failed', 'SSE type missing')
        admit(event, kind)
        sequence = event.get('sequence_number')
        if sequence is not None:
            if sequence <= self.sequence:
                raise LabError('isolation_failed', 'SSE sequence did not increase')
            self.sequence = sequence
        match kind:
            case 'codex.rate_limits' | 'codex.response.metadata':
                pass
            case 'response.created' | 'response.in_progress' | 'response.completed':
                response = event['response']
                output_config = response.get('text')
                returned_format = output_config.get('format') if output_config is not None else None
                if returned_format is not None and (self.format_hash is None or digest(canonical(returned_format)) != self.format_hash):
                    raise LabError('isolation_failed', 'response format differs from sealed request')
                if self.response_id and kind == 'response.created':
                    raise LabError('isolation_failed', 'duplicate response creation')
                if not self.response_id:
                    if kind != 'response.created':
                        raise LabError('isolation_failed', 'SSE must start with created')
                    self.response_id = response['id']
                if response['id'] != self.response_id:
                    raise LabError('isolation_failed', 'response identity changed')
                if kind == 'response.completed':
                    if (response['status'] != 'completed' or len(self.done) != len(self.items) or
                            response['output'] != list(self.done.values())):
                        raise LabError('isolation_failed', 'terminal transcript mismatch')
                    self.completed = True
                elif response['status'] != 'in_progress' or response['output']:
                    raise LabError('isolation_failed', 'unexpected lifecycle output')
            case 'response.output_item.added':
                index, item = event['output_index'], event['item']
                if not self.response_id or index != len(self.items) or any(i['id'] == item['id'] for i in self.items.values()):
                    raise LabError('isolation_failed', 'item index or identity invalid')
                self.items[index] = item
            case 'response.output_item.done':
                index, item = event['output_index'], event['item']
                previous = self.items.get(index)
                if previous is None or index in self.done or (previous['type'], previous['id']) != (item['type'], item['id']):
                    raise LabError('isolation_failed', 'item completion identity invalid')
                if item.get('status') not in (None, 'completed'):
                    raise LabError('isolation_failed', 'item not completed')
                for (idx, field, part), value in self.parts.items():
                    closed = ((idx, field, part) in self.closed_parts or
                              (item.get('type') == 'reasoning' and field == 'content' and
                               (idx, field, part) in self.text_done))
                    if idx == index and (not closed or
                            part >= len(item.get(field) or []) or item[field][part]['text'] != value):
                        raise LabError('isolation_failed', 'item text transcript mismatch')
                self.done[index] = item
            case _:
                self.text_event(event)

    def text_event(self, event: JsonObject) -> None:
        kind = event['type']
        index = event['output_index']
        item = self.items.get(index)
        reasoning = 'reasoning' in kind
        if (item is None or index in self.done or item['id'] != event['item_id'] or
                item['type'] != ('reasoning' if reasoning else 'message')):
            raise LabError('isolation_failed', 'text event identity invalid')
        field = 'summary' if 'summary' in kind else 'content'
        part = event['summary_index' if field == 'summary' else 'content_index']
        key = (index, field, part)
        if key in self.closed_parts:
            raise LabError('isolation_failed', 'text after part completion')
        if kind.endswith('part.added'):
            if key in self.parts or part != sum(1 for i, f, _ in self.parts if i == index and f == field):
                raise LabError('isolation_failed', 'part index invalid')
            self.parts[key] = event['part']['text']
        elif kind.endswith('.delta'):
            if key not in self.parts:
                if field != 'content' or not reasoning:
                    raise LabError('isolation_failed', 'delta before part')
                self.parts[key] = ''
            self.parts[key] += event['delta']
        else:
            value = event['text'] if 'text' in event else event['part']['text']
            if key not in self.parts or value != self.parts[key]:
                raise LabError('isolation_failed', 'part transcript mismatch')
            if kind.endswith('part.done'):
                if key not in self.text_done and not (reasoning and field == 'content'):
                    raise LabError('isolation_failed', 'text done missing before part done')
                self.closed_parts.add(key)
            else:
                if key in self.text_done:
                    raise LabError('isolation_failed', 'duplicate text done')
                self.text_done.add(key)
