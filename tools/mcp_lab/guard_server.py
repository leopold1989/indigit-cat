import hmac
import socket
import socketserver
import threading
import time
import select
from dataclasses import asdict, dataclass
from collections.abc import Callable
from pathlib import Path

import h11
import pywintypes

from .errors import LabError
from .files import seal
from .guard_forward import Target, forward, reflected, secrets, validate_headers
from .guard_http import deadline_check, receive, send
from .guard_identity import SocketOwner, verify_peer
from .guard_reject_owner import rejection_handler
from .guard_slot import DispatchSlot
from .guard_metadata import bind_metadata
from .guard_sse import parse_sse
from .guard_wire import ProbeBinding, RequestBinding, digest, private_reflected, probe_binding, request, strict
from .json_types import JsonObject


@dataclass(frozen=True, slots=True)
class GuardConfig:
    slot: DispatchSlot
    binding: RequestBinding | ProbeBinding
    target: Target | None
    nonce: str
    catalog: bytes
    directory: Path
    deadline: float
    local_ws_fallback: bool = False
    accept_response: Callable[[bytes, tuple[bytes, ...], JsonObject], None] | None = None
    original_auth_required: bool = False
    rejected_capture: bool = False


class Guard:
    def __init__(self, config: GuardConfig) -> None:
        self.config = config
        self.native: SocketOwner | None = None
        self.private_values: tuple[bytes, ...] = ()
        self.receipt: JsonObject = {'firstHopDispatches': 0, 'cloudPhysicalSends': None,
            'cloudUnknownReason': 'offline fixture; no real provider', 'releasedBodyBytes': 0,
            'catalogLocalReplays': 0, 'upstreamCatalogDispatches': 0, 'localAttempts': [],
            'acceptEncoding': ['identity'], 'bodyReleaseAfterEof': True, 'offlineOnly': True}
        self.failed = threading.Event()
        self.capture_pending = threading.Event()
        self.lock = threading.Lock()
        guard = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                guard.handle(self.request)

        class Server(socketserver.TCPServer):
            def handle_error(self, _request, _client_address) -> None:
                guard.receipt['error'] = {'code': 'internal_guard_error', 'message': 'guard handler failed'}
                guard.failed.set()

        self.server = Server(('127.0.0.1', 0), Handler, bind_and_activate=True)
        self.server.timeout = .1
        self.port = self.server.server_address[1]
        self.closed = threading.Event()
        self.thread = threading.Thread(target=self.serve, name='guard-accept')

    def check(self) -> None:
        while self.capture_pending.is_set():
            if self.closed.is_set():
                raise LabError('cancelled', 'guard shutdown requested during reject cleanup')
            deadline_check(self.config.deadline)
            time.sleep(.02)
        if self.closed.is_set():
            raise LabError('cancelled', 'guard shutdown requested')
        if self.failed.is_set():
            raise LabError('isolation_failed', 'guard already rejected this call')
        deadline_check(self.config.deadline)
        self.config.slot.check()

    def serve(self) -> None:
        while not self.closed.is_set():
            self.server.handle_request()

    def start(self) -> None:
        self.thread.start()

    def close(self) -> None:
        self.closed.set()
        if self.thread.ident is not None:
            self.thread.join(5)
        self.server.server_close()
        with socket.socket() as probe:
            probe.settimeout(.2)
            closed = probe.connect_ex(('127.0.0.1', self.port)) != 0
        self.receipt.update(port=self.port, portClosed=closed, threadStopped=not self.thread.is_alive())
        if not closed or self.thread.is_alive():
            raise LabError('process_exit_unconfirmed', 'guard shutdown unconfirmed')

    def handle(self, connection: socket.socket) -> None:
        protocol = h11.Connection(h11.SERVER, max_incomplete_event_size=32768)
        connection.settimeout(.1)
        category = 'unclassified'

        def connected_check() -> None:
            self.check()
            if select.select([connection], [], [], 0)[0]:
                if not connection.recv(1, socket.MSG_PEEK):
                    raise LabError('cancelled', 'native disconnected during guard buffering')
                raise LabError('isolation_failed', 'native pipelining denied')

        try:
            self.check()
            if self.native is None:
                raise LabError('identity_unknown', 'native not bound before connection')
            owner = verify_peer(connection, self.native, observations=self.receipt)
            self.receipt['socketOwner'] = owner
            message = receive(connection, protocol, self.check)
            if not isinstance(message.start, h11.Request):
                raise LabError('isolation_failed', 'expected native request')
            headers = list(message.start.headers)
            self.private_values = tuple(set(self.private_values + secrets(headers)))
            prefix = '/' + self.config.nonce + '/v1/'
            target = message.start.target.decode('ascii', errors='strict')
            if (self.config.local_ws_fallback and message.start.method == b'GET' and
                    hmac.compare_digest(target, prefix + 'responses') and not message.body and
                    dict(headers).get(b'host') == f'127.0.0.1:{self.port}'.encode() and
                    dict(headers).get(b'upgrade', b'').lower() == b'websocket' and
                    b'proxy-authorization' not in dict(headers)):
                category = 'websocket_local_rejection'
                self.check()
                send(connection, protocol, h11.Response(status_code=426, headers=[
                    (b'content-length', b'0'), (b'connection', b'close')]))
                send(connection, protocol, h11.EndOfMessage())
                self.receipt['websocketLocalRejections'] = self.receipt.get('websocketLocalRejections', 0) + 1
                return
            if (dict(headers).get(b'host') != f'127.0.0.1:{self.port}'.encode() or
                    any(k in {b'origin', b'proxy-authorization', b'upgrade'} for k, _ in headers)):
                category = 'authority_or_upgrade_denied'
                raise LabError('isolation_failed', 'native authority or upgrade denied')
            if not hmac.compare_digest(target[:len(prefix)], prefix):
                raise LabError('isolation_failed', 'private path binding failed')
            suffix = target[len(prefix):]
            if message.start.method == b'GET' and suffix == 'models?client_version=0.163.0' and not message.body:
                category = 'catalog_local_replay'
                self.check()
                body = self.config.catalog
                content_type = b'application/json'
                self.receipt['catalogLocalReplays'] += 1
            elif message.start.method == b'POST' and suffix == 'responses':
                category = 'generation'
                if self.config.original_auth_required:
                    validate_headers(headers, require_auth=True, observations=self.receipt)
                if dict(headers).get(b'content-encoding', b'identity') != b'identity':
                    raise LabError('isolation_failed', 'native encoding unsupported')
                if dict(headers).get(b'content-type') != b'application/json':
                    raise LabError('isolation_failed', 'native Content-Type denied')
                binding = self.config.binding
                observing = isinstance(binding, ProbeBinding)
                private = secrets(headers)
                decoded = strict(message.body)
                if reflected(message.body, private) or private_reflected(decoded, private):
                    raise LabError('isolation_failed', 'secret_reflection')
                if observing:
                    seal(self.config.directory / 'probe-request.observed.json', message.body)
                    binding = probe_binding(message.body, binding)
                outbound = request(message.body, binding)
                if 'nativeEvents' in self.native.identity:
                    self.receipt['nativeThreadId'] = bind_metadata(strict(message.body), Path(self.native.identity['nativeEvents']))
                self.receipt['outbound'] = outbound
                if observing:
                    self.receipt.update(probeComplete=True, binding=asdict(binding),
                        authorizationPresent=any(k == b'authorization' for k, _ in headers),
                        accountIdPresent=any(k == b'chatgpt-account-id' for k, _ in headers),
                        generationWithheld=True, credentialValuesRetained=False)
                    seal(self.config.directory / 'probe-request.json', message.body)
                    raise LabError('paused', 'non-generation wire probe complete')
                if self.config.target is None:
                    raise LabError('isolation_failed', 'registered upstream target missing')
                if self.config.accept_response is not None:
                    seal(self.config.directory / 'native-request.json', message.body)
                self.config.slot.consume(digest(message.body))
                self.receipt['slotConsumed'] = True
                inbound = forward(self.config.target, message, connected_check, observations=self.receipt,
                    rejected_directory=self.config.directory if self.config.original_auth_required or self.config.rejected_capture else None,
                    rejection=rejection_handler(self, connection))
                safe = parse_sse(inbound.body, private=private, format_hash=binding.format_hash)
                self.check()
                self.receipt.update(encodedRawSha256=safe.raw_hash, decodedSha256=safe.raw_hash,
                                    eventCount=safe.events, responseId=safe.response_id, inventory=list(safe.inventory))
                if self.config.accept_response is not None:
                    seal(self.config.directory / 'provider-checked.sse', inbound.body)
                    self.config.accept_response(inbound.body, private, self.receipt)
                    self.check()
                seal(self.config.directory / 'provider.sse', inbound.body)
                body, content_type = inbound.body, b'text/event-stream'
            else:
                category = 'route_denied'
                raise LabError('isolation_failed', 'native method or path denied')
            self.check()
            send(connection, protocol, h11.Response(status_code=200, headers=[(b'content-type', content_type),
                (b'content-length', str(len(body)).encode()), (b'connection', b'close')]))
            self.check()
            if category == 'generation':
                self.receipt.update(bodyReleaseAttempted=True, releasedBodyBytes=None,
                                    releaseUnknownReason='body send in progress')
            send(connection, protocol, h11.Data(data=body))
            if category == 'generation':
                self.receipt.update(releasedBodyBytes=len(body), releasedSha256=digest(body), status=200, releaseUnknownReason=None)
            send(connection, protocol, h11.EndOfMessage())
        except (LabError, OSError, h11.ProtocolError, UnicodeError, pywintypes.error) as error:
            self.receipt.setdefault('error', {'code': error.code if isinstance(error, LabError) else type(error).__name__,
                                     'message': error.message if isinstance(error, LabError) else 'guard transport failed'})
            if isinstance(error, LabError) and error.diagnostic is not None:
                self.receipt['error'].setdefault('validation', error.diagnostic)
            self.failed.set()
            try:
                connection.sendall(b'HTTP/1.1 502 Guard Rejected\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            except OSError:
                self.receipt['clientDisconnected'] = True
        finally:
            self.receipt['localAttempts'].append({'category': category, 'result': 'locally_rejected' if category == 'websocket_local_rejection'
                else 'rejected' if self.failed.is_set() else 'accepted'})
            try:
                self.config.slot.attempt(category)
            except LabError:
                self.failed.set()
                self.receipt['journalUnavailable'] = True
