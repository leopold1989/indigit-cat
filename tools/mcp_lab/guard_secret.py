from dataclasses import dataclass

from .errors import LabError
from .guard_wire import BODY_BYTES
from .json_types import JsonObject


@dataclass(frozen=True, slots=True)
class TextSpan:
    head: str
    tail: str
    chars: int


class SecretScan:
    """Bounded reject-independent scan; key/value streams and text channels never interleave."""
    def __init__(self, private: tuple[bytes, ...], *, check=lambda: None):
        self.private = private
        self.check = check
        self.text = tuple(value.decode('latin1') for value in private)
        self.width = max((len(value) for value in self.text), default=0)
        self.raw_tail = b''
        self.tails = {'keys': '', 'values': ''}
        self.parts: dict[tuple[int, str, int], TextSpan] = {}
        self.decoded_bytes = self.state_bytes = self.raw_bytes = 0

    def bounded(self) -> None:
        self.check()
        if self.raw_bytes > BODY_BYTES or self.decoded_bytes + self.state_bytes > BODY_BYTES:
            raise LabError('resource_exhausted', 'secret scan decoded data and state exceed 1 MiB')

    def contains(self, value: str) -> None:
        self.check()
        if any(secret in value for secret in self.text):
            raise LabError('isolation_failed', 'secret_reflection')

    def raw(self, value: bytes) -> None:
        self.check()
        self.raw_bytes += len(value)
        joined = self.raw_tail + value
        if any(secret in joined for secret in self.private):
            raise LabError('isolation_failed', 'secret_reflection')
        tail = joined[-self.width:] if self.width else b''
        self.state_bytes += len(tail) - len(self.raw_tail)
        self.raw_tail = tail
        self.bounded()

    def string(self, stream: str, value: str) -> None:
        try:
            self.decoded_bytes += len(value.encode('utf8'))
        except UnicodeError:
            raise LabError('isolation_failed', 'decoded string encoding denied') from None
        joined = self.tails[stream] + value
        self.contains(joined)
        tail = joined[-self.width:] if self.width else ''
        self.state_bytes += len(tail.encode('utf8')) - len(self.tails[stream].encode('utf8'))
        self.tails[stream] = tail
        self.bounded()

    def part(self, key: tuple[int, str, int], value: str, *, append: bool) -> None:
        if not self.width:
            return
        old = self.parts.get(key, TextSpan('', '', 0))
        joined = old.tail + value if append else value
        self.contains(joined)
        span = TextSpan((old.head + value)[:self.width] if append else value[:self.width],
                        joined[-self.width:], old.chars + len(value) if append else len(value))
        self.state_bytes += sum(len(text.encode('utf8')) for text in (span.head, span.tail))
        self.state_bytes -= sum(len(text.encode('utf8')) for text in (old.head, old.tail))
        self.parts[key] = span
        self.bounded()
        tail = ''
        for index in sorted(part for part in self.parts if part[:2] == key[:2]):
            current = self.parts[index]
            self.contains(tail + current.head)
            tail = (tail + current.head)[-self.width:] if current.chars <= self.width else current.tail

    def item(self, index: int, value: JsonObject) -> None:
        for field in ('content', 'summary'):
            parts = value.get(field)
            if isinstance(parts, list):
                for position, part in enumerate(parts):
                    if isinstance(part, dict) and isinstance(part.get('text'), str):
                        self.part((index, field, position), part['text'], append=False)

    def event(self, event: JsonObject) -> None:
        def walk(value):
            match value:
                case str():
                    self.string('values', value)
                case dict():
                    for key, item in value.items():
                        self.string('keys', key)
                        walk(item)
                case list():
                    for item in value:
                        walk(item)
        walk(event)
        index, kind = event.get('output_index'), event.get('type')
        if type(index) is int and 0 <= index < 16384:
            item = event.get('item')
            if isinstance(item, dict):
                self.item(index, item)
            field = 'summary' if isinstance(kind, str) and 'summary' in kind else 'content'
            position = event.get('summary_index' if field == 'summary' else 'content_index')
            if type(position) is int and 0 <= position < 16384:
                key = (index, field, position)
                if isinstance(kind, str) and kind.endswith('.delta') and isinstance(event.get('delta'), str):
                    self.part(key, event['delta'], append=True)
                text = event.get('text')
                part = event.get('part')
                if isinstance(text, str):
                    self.part(key, text, append=False)
                if isinstance(part, dict) and isinstance(part.get('text'), str):
                    self.part(key, part['text'], append=False)
        response = event.get('response')
        if isinstance(response, dict) and isinstance(response.get('output'), list):
            for index, item in enumerate(response['output']):
                if isinstance(item, dict):
                    self.item(index, item)
