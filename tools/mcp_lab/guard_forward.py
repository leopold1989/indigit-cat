import socket
import hashlib
from pathlib import Path
from dataclasses import dataclass
from typing import Protocol
from collections.abc import Callable

import h11

from .errors import LabError
from .contracts import canonical
from .files import seal
from .guard_http import HttpMessage, receive, send
from .guard_identity import SocketOwner, listener, verify_peer
from .guard_wire import digest, private_reflected, strict
from .guard_scan import EarlyScan
from .json_types import JsonObject


class Target(Protocol):
    port: int
    def check(self) -> None: ...
    def verify_connection(self, connection: socket.socket) -> None: ...
    def response_headers(self, response: h11.Request | h11.Response, observations: JsonObject) -> None: ...


@dataclass(frozen=True, slots=True)
class RejectionHandler:
    latch: Callable[[], None]
    closed: Callable[[EarlyScan, h11.Connection], None]


@dataclass(frozen=True, slots=True)
class OfflineTarget:
    port: int
    owner: SocketOwner

    def check(self) -> None:
        actual = listener(self.port)
        if any(actual[k] != self.owner.identity[k] for k in ('pid', 'creationFileTime', 'executableHash')):
            raise LabError('identity_mismatch', 'offline listener changed')

    def verify_connection(self, connection: socket.socket) -> None:
        verify_peer(connection, self.owner)

    def response_headers(self, response: h11.Request | h11.Response, observations: JsonObject) -> None:
        return None


FORWARDED = frozenset({b'authorization', b'chatgpt-account-id', b'openai-organization', b'openai-project',
    b'user-agent', b'originator', b'version', b'session_id', b'x-codex-turn-metadata', b'x-codex-parent-thread-id',
    b'x-codex-beta-features', b'x-codex-thread-id', b'x-request-id', b'x-openai-client-user-agent'})
LOCAL = frozenset({b'host', b'content-length', b'content-type', b'accept', b'accept-encoding', b'connection'})
FORWARDED = FORWARDED | frozenset({b'session-id', b'thread-id', b'x-client-request-id', b'x-codex-window-id',
                                 b'x-openai-internal-codex-responses-lite', b'x-codex-routing-hint'})


def secrets(headers: list[tuple[bytes, bytes]]) -> tuple[bytes, ...]:
    values = []
    for key, value in headers:
        if key.lower() in {b'authorization', b'chatgpt-account-id', b'openai-organization', b'openai-project',
                           b'x-codex-routing-hint'}:
            values.append(value)
            if value.lower().startswith(b'bearer '):
                values.append(value[7:])
    return tuple(v for v in values if v)


def reflected(raw: bytes, private: tuple[bytes, ...]) -> bool:
    return any(value in raw for value in private)


HEADER_DIAGNOSTIC_KINDS = frozenset({b'openai-beta', b'x-codex-installation-id', b'x-codex-routing-hint',
    b'x-codex-turn-state', b'x-responsesapi-include-timing-metrics', b'traceparent', b'tracestate',
    b'baggage', b'accept-language', b'content-encoding', b'x-oai-attestation'})


def validate_headers(headers: list[tuple[bytes, bytes]], *, require_auth: bool = False, observations=None) -> None:
    if observations is not None:
        denied = [key for key, _ in headers if key not in FORWARDED | LOCAL]
        observations['unregisteredHeaderCount'] = len(denied)
        observations['knownUnregisteredHeaderKinds'] = sorted(key.decode('ascii') for key in set(denied) & HEADER_DIAGNOSTIC_KINDS)
        observations['unclassifiedHeaderCount'] = sum(key not in HEADER_DIAGNOSTIC_KINDS for key in denied)
    if any(k not in FORWARDED | LOCAL for k, _ in headers):
        raise LabError('isolation_failed', 'unregistered native HTTP header')
    authorization = [value for key, value in headers if key == b'authorization']
    if require_auth and (len(authorization) != 1 or not authorization[0].strip()):
        raise LabError('auth_forbidden', 'original native authorization is absent or ambiguous')


def forward(target: Target, message: HttpMessage, check, *, observations, rejected_directory: Path | None = None,
            rejection: RejectionHandler | None = None) -> HttpMessage:
    if not isinstance(target, OfflineTarget):
        from .current_routes import require_live_routes
        require_live_routes()
    headers = list(message.start.headers)
    validate_headers(headers)
    target.check()
    protocol = h11.Connection(h11.CLIENT, max_incomplete_event_size=32768)
    scanner = EarlyScan(observations=observations, private=secrets(headers), rejected_directory=rejected_directory)
    try:
        result = exchange(target, message, check, observations, protocol, scanner, rejection)
    except LabError:
        if scanner.failure is not None and rejection is not None:
            observations['upstreamClosedBeforeCapture'] = True
            rejection.closed(scanner, protocol)
        raise
    private = secrets(headers)
    if reflected(result.body, private) or any(reflected(k + v, private) for k, v in result.start.headers):
        raise LabError('isolation_failed', 'secret_reflection')
    observations['upstreamStatus'] = result.start.status_code
    if not isinstance(result.start, h11.Response) or result.start.status_code != 200:
        if rejected_directory is not None:
            types = [v.split(b';')[0].strip().lower() for k, v in result.start.headers if k == b'content-type']
            if types == [b'application/json']:
                decoded = strict(result.body)
                if private_reflected(decoded, private):
                    raise LabError('isolation_failed', 'secret_reflection')
                seal(rejected_directory / 'provider-rejected-body.bin', result.body)
                seal(rejected_directory / 'provider-http-rejection.json', canonical({
                    'status': result.start.status_code, 'bodySha256': digest(result.body),
                    'bodyBytes': len(result.body), 'bodyReleased': False, 'privateReflectionChecked': True}))
        raise LabError('isolation_failed', 'upstream HTTP status denied')
    types = [v for k, v in result.start.headers if k == b'content-type']
    encodings = [v for k, v in result.start.headers if k == b'content-encoding']
    if len(types) != 1 or types[0].split(b';')[0].strip().lower() != b'text/event-stream':
        raise LabError('isolation_failed', 'upstream Content-Type denied')
    if encodings not in ([], [b'identity']):
        raise LabError('isolation_failed', 'upstream encoding unsupported; accepts identity only')
    return result


def exchange(target, message, check, observations, protocol, scanner, rejection) -> HttpMessage:
    headers = list(message.start.headers)
    with socket.create_connection(('127.0.0.1', target.port), timeout=1) as upstream:
        upstream.settimeout(.1)
        target.verify_connection(upstream)
        target.check()
        check()
        approved = [(k, v) for k, v in headers if k in FORWARDED]
        approved += [(b'host', f'127.0.0.1:{target.port}'.encode()), (b'content-type', b'application/json'),
                     (b'content-length', str(len(message.body)).encode()), (b'accept-encoding', b'identity'),
                     (b'connection', b'close')]
        observations['sendAttempted'] = True
        observations['firstHopDispatches'] = None
        observations['firstHopUnknownReason'] = 'upstream application send in progress'
        send(upstream, protocol, h11.Request(method=b'POST', target=b'/v1/responses', headers=approved))
        send(upstream, protocol, h11.Data(data=message.body))
        send(upstream, protocol, h11.EndOfMessage())
        def received_headers(response):
            observations.update(firstHopDispatches=1, firstHopUnknownReason=None,
                                firstHopEvidence='response headers observed on sole application request socket')
            if any(reflected(k + v, secrets(headers)) for k, v in response.headers):
                raise LabError('isolation_failed', 'secret_reflection')
            target.response_headers(response, observations)
            types = [v.split(b';')[0].strip().lower() for k, v in response.headers if k == b'content-type']
            encodings = [v for k, v in response.headers if k == b'content-encoding']
            observations['rejectedCaptureTransportEligible'] = (
                isinstance(response, h11.Response) and response.status_code == 200 and
                types == [b'text/event-stream'] and encodings in ([], [b'identity']))

        rolling = hashlib.sha256()
        observations.update(inboundReadBytes=0, inboundComplete=False)

        def received_data(chunk):
            rolling.update(chunk)
            observations['inboundReadBytes'] += len(chunk)
            observations['inboundReadSha256'] = rolling.hexdigest()
            try:
                scanner.feed(chunk)
            except LabError:
                if rejection is not None:
                    rejection.latch()
                raise

        result = receive(upstream, protocol, check, eof_required=True, on_data=received_data, on_start=received_headers)
        observations['inboundComplete'] = True
    return result
