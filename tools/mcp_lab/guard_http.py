import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import h11

from .errors import LabError
from .guard_wire import BODY_BYTES

HEADERS: Final = 32768


@dataclass(frozen=True, slots=True)
class HttpMessage:
    start: h11.Request | h11.Response
    body: bytes


def framing(headers: list[tuple[bytes, bytes]]) -> None:
    names = [k.lower() for k, _ in headers]
    if (names.count(b'content-length') > 1 or names.count(b'transfer-encoding') > 1 or
            (b'content-length' in names and b'transfer-encoding' in names)):
        raise LabError('isolation_failed', 'ambiguous HTTP framing')
    if sum(len(k) + len(v) + 4 for k, v in headers) > HEADERS or any(len(k) + len(v) > 8192 for k, v in headers):
        raise LabError('resource_exhausted', 'HTTP headers exceed guard bounds')


def receive(connection: socket.socket, protocol: h11.Connection, check: Callable[[], None],
            *, eof_required: bool = False, on_data: Callable[[bytes], None] | None = None,
            on_start: Callable[[h11.Request | h11.Response], None] | None = None) -> HttpMessage:
    start = None
    body = bytearray()
    header_raw = bytearray()
    ended = False
    while True:
        check()
        event = protocol.next_event()
        match event:
            case h11.NEED_DATA | h11.PAUSED:
                try:
                    chunk = connection.recv(8192)
                except socket.timeout:
                    continue
                if start is None:
                    header_raw.extend(chunk)
                    marker = header_raw.find(b'\r\n\r\n')
                    if marker >= 0:
                        if marker + 4 > HEADERS or any(len(line) > 8192 for line in header_raw[:marker].split(b'\r\n')):
                            raise LabError('resource_exhausted', 'HTTP header block exceeds limit')
                        lines = bytes(header_raw[:marker]).split(b'\r\n')[1:]
                        if any(b':' not in line or line[:1] in {b' ', b'\t'} for line in lines):
                            raise LabError('isolation_failed', 'HTTP header syntax denied')
                        framing([tuple(line.split(b':', 1)) for line in lines])
                    elif len(header_raw) > HEADERS:
                        raise LabError('resource_exhausted', 'HTTP header block exceeds limit')
                if ended and chunk:
                    raise LabError('isolation_failed', 'HTTP suffix after complete message')
                protocol.receive_data(chunk)
                if not chunk and ended:
                    return HttpMessage(start, bytes(body))
                if not chunk and start is None:
                    raise LabError('isolation_failed', 'HTTP empty EOF')
            case h11.Request() | h11.Response():
                if start is not None:
                    raise LabError('isolation_failed', 'multiple HTTP starts')
                start = event
                framing(list(event.headers.raw_items()))
                if on_start is not None:
                    on_start(event)
            case h11.Data():
                body.extend(event.data)
                if len(body) > BODY_BYTES:
                    raise LabError('resource_exhausted', 'HTTP body exceeds 1 MiB')
                if on_data is not None:
                    on_data(event.data)
            case h11.EndOfMessage():
                if event.headers:
                    raise LabError('isolation_failed', 'HTTP trailers denied')
                if start is None:
                    raise LabError('isolation_failed', 'HTTP start missing')
                if protocol.trailing_data[0]:
                    raise LabError('isolation_failed', 'HTTP pipelining denied')
                if not eof_required:
                    return HttpMessage(start, bytes(body))
                ended = True
            case h11.ConnectionClosed():
                if ended:
                    return HttpMessage(start, bytes(body))
                raise LabError('isolation_failed', 'HTTP incomplete EOF')
            case _:
                raise LabError('isolation_failed', 'HTTP event denied')


def send(connection: socket.socket, protocol: h11.Connection, event) -> None:
    raw = protocol.send(event)
    if raw:
        connection.sendall(raw)


def already_read(protocol: h11.Connection, remember: Callable[[bytes], None],
                 check: Callable[[], None]) -> bool:
    """Consume only h11's existing memory after the upstream socket has closed."""
    while True:
        check()
        event = protocol.next_event()
        match event:
            case h11.Data():
                remember(event.data)
            case h11.EndOfMessage():
                if event.headers or protocol.trailing_data[0]:
                    raise LabError('isolation_failed', 'HTTP buffered trailers or suffix denied')
                return protocol.trailing_data[1]
            case h11.NEED_DATA | h11.PAUSED:
                pending, eof = protocol.trailing_data
                if pending:
                    raise LabError('isolation_failed', 'HTTP incomplete already-read framing')
                return eof
            case h11.ConnectionClosed():
                return protocol.trailing_data[1]
            case _:
                raise LabError('isolation_failed', 'HTTP buffered event denied')


def deadline_check(deadline: float) -> None:
    if time.monotonic() >= deadline:
        raise LabError('deadline_exceeded', 'guard deadline expired')
