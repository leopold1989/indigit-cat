from dataclasses import dataclass

from .errors import LabError
from .guard_wire import BODY_BYTES, strict
from .json_types import JsonObject


@dataclass(frozen=True, slots=True)
class Frame:
    start: int
    end: int
    event: JsonObject | None


def boundary(raw: bytes, start: int = 0) -> int | None:
    candidates = [(raw.find(marker, start), len(marker)) for marker in (b'\n\n', b'\r\n\r\n')]
    found = [(index, size) for index, size in candidates if index >= 0]
    return sum(min(found)) if found else None


def frame(raw: bytes, start: int, end: int) -> Frame:
    try:
        block = raw[start:end].decode('utf8')
    except UnicodeError:
        raise LabError('isolation_failed', 'SSE encoding denied') from None
    if (start == 0 and block.startswith('\ufeff')) or '\r' in block.replace('\r\n', ''):
        raise LabError('isolation_failed', 'SSE BOM or bare CR denied')
    lines = block.replace('\r\n', '\n').removesuffix('\n\n').split('\n')
    name, data = '', []
    for line in lines:
        if line.startswith(':') or not line:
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
    if not data:
        if name:
            raise LabError('isolation_failed', 'SSE event without data')
        return Frame(start, end, None)
    event = strict('\n'.join(data).encode('utf8'))
    kind = event.get('type')
    if not isinstance(kind, str) or name and name != kind:
        raise LabError('isolation_failed', 'SSE event/type conflict')
    return Frame(start, end, event)


def frames(raw: bytes):
    if len(raw) > BODY_BYTES:
        raise LabError('resource_exhausted', 'SSE exceeds 1 MiB')
    start, count = 0, 0
    while start < len(raw):
        end = boundary(raw, start)
        if end is None:
            raise LabError('isolation_failed', 'SSE incomplete event in read buffer')
        value = frame(raw, start, end)
        if value.event is not None:
            count += 1
            if count > 16384:
                raise LabError('resource_exhausted', 'SSE event count exceeds 16384')
        yield value
        start = end
