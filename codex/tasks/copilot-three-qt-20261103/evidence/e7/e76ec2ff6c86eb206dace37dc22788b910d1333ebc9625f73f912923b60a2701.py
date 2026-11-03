"""Loopback-only, bounded, authenticated HTTP facade for the application actor."""
from __future__ import annotations

from concurrent.futures import TimeoutError
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
from queue import Full
import re
import secrets
import socket
import threading
from typing import Final
from urllib.parse import parse_qs, urlsplit

from tools.mcp_lab.errors import LabError
from .application import Application, error_document
from .contracts import ContractError, Record, SCHEMA_PATH, encoded

BODY_BYTES: Final = 1048576
STATUSES: Final = {'MissingValue': 404, 'IdempotencyConflict': 409, 'InvalidTransition': 409,
    'StaleSequence': 409, 'StaleGeneration': 409, 'StaleStep': 409,
    'ResourceExceeded': 429, 'UnsupportedCombination': 422, 'HashMismatch': 422,
    'UnsafePath': 403, 'ExecutionFailed': 502, 'RecordingFailed': 507}


@dataclass(slots=True)  # noqa: MUTABLE_OK — exception traceback is mutable.
class Rejected(Exception):
    status: int
    error: ContractError


class Server(ThreadingHTTPServer):
    """No non-loopback host option; cap concurrent handlers and socket lifetime."""
    daemon_threads = False
    block_on_close = True

    def __init__(self, application: Application, port: int = 0):
        self.application = application
        self.token = secrets.token_urlsafe(32)
        self.slots = threading.BoundedSemaphore(16)
        super().__init__(('127.0.0.1', port), Handler)
        self.authority = f'127.0.0.1:{self.server_port}'
        self.origin = 'http://' + self.authority

    def process_request(self, request: socket.socket, client_address: tuple[str, int]) -> None:
        if not self.slots.acquire(blocking=False):
            request.close()
            return
        try:
            super().process_request(request, client_address)
        except RuntimeError:
            self.slots.release()
            raise

    def process_request_thread(self, request: socket.socket, client_address: tuple[str, int]) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = 'HTTP/1.1'

    def setup(self) -> None:
        self.request.settimeout(3)
        super().setup()

    def log_message(self, format: str, *args: str) -> None:
        """Never log request credentials or untrusted request-line content."""

    def _reject(self, status: int, code: str, pointer: str, reason: str) -> None:
        raise Rejected(status, ContractError(code, pointer, reason))

    def _gate(self) -> None:
        hosts = self.headers.get_all('Host', [])
        if hosts != [self.server.authority]:
            self._reject(403, 'UnsafePath', '', 'Host denied')
        origins = self.headers.get_all('Origin', [])
        if origins and origins != [self.server.origin]:
            self._reject(403, 'UnsafePath', '', 'Origin denied')
        auth = self.headers.get_all('Authorization', [])
        if len(auth) != 1 or not hmac.compare_digest(auth[0].encode('utf-8'), ('Bearer ' + self.server.token).encode('ascii')):
            self._reject(401, 'UnsafePath', '', 'Session token denied')

    def _body(self) -> bytes:
        if self.headers.get_all('Transfer-Encoding'):
            self._reject(400, 'InvalidType', '', 'Chunked transfer is not accepted; send bounded Content-Length')
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,10}', lengths[0]):
            self._reject(411, 'InvalidType', '', 'One Content-Length required')
        size = int(lengths[0])
        if size > BODY_BYTES:
            self._reject(413, 'ResourceExceeded', '', 'Request body exceeds 1 MiB')
        if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            self._reject(415, 'InvalidType', '', 'application/json required')
        raw = self.rfile.read(size)
        self.body_consumed = True
        if len(raw) != size:
            self._reject(400, 'InvalidJson', '', 'Incomplete body')
        return raw

    def _route(self) -> Record:
        self._gate()
        # Reject escapes before URL normalization can erase their provenance.
        url = urlsplit(self.path)
        if url.scheme or url.netloc or '%' in self.path or '\\' in self.path or '..' in self.path or url.fragment:
            self._reject(403, 'UnsafePath', '', 'Only literal API paths and opaque IDs accepted')
        app = self.server.application
        if self.command == 'GET' and url.path == '/api/v1/schema' and not url.query:
            import json
            return json.loads(SCHEMA_PATH.read_bytes())
        if self.command == 'GET' and url.path == '/api/v1/capabilities' and not url.query:
            return app.invoke('capabilities')
        template = re.fullmatch(r'/api/v1/templates/([A-Za-z0-9][A-Za-z0-9_-]{0,127})', url.path)
        if self.command == 'GET' and template is not None and not url.query:
            return app.invoke('template', template.group(1))
        if self.command == 'POST' and url.path == '/api/v1/configurations' and not url.query:
            if self.headers.get_all('Origin', []) != [self.server.origin]:
                self._reject(403, 'UnsafePath', '', 'Configuration admission requires same-origin credentials')
            return app.invoke('configure', raw=self._body())
        configuration = re.fullmatch(r'/api/v1/configurations/([A-Za-z0-9][A-Za-z0-9_-]{0,127})', url.path)
        if self.command == 'GET' and configuration is not None and not url.query:
            return app.invoke('configuration', configuration.group(1))
        if self.command == 'POST' and url.path in ('/api/v1/prepare', '/api/v1/runs') and not url.query:
            return app.invoke('prepare' if url.path.endswith('prepare') else 'submit', raw=self._body())
        export = re.fullmatch(r'/api/v1/runs/([A-Za-z0-9_-]{1,128})/exports(?:/([0-9a-f]{32}|reconcile))?', url.path)
        if export is not None and not url.query:
            run, export_id = export.groups()
            if self.command == 'GET' and export_id is None:
                return app.invoke('exportContext', run)
            if self.command == 'POST' and export_id is None:
                return app.invoke('export', run, self._body())
            if self.command == 'GET' and export_id is not None and export_id != 'reconcile':
                return app.invoke('exportRead', run, encoded({'exportId': export_id}))
            if self.command == 'POST' and export_id == 'reconcile':
                return app.invoke('exportRecover', run, self._body())
            self._reject(405, 'UnsupportedCombination', '', 'Export method unavailable')
        match = re.fullmatch(r'/api/v1/runs/([A-Za-z0-9_-]{1,128})(?:/(command|replay|artifacts/([A-Za-z0-9_-]{1,128})))?', url.path)
        if match is None:
            self._reject(404, 'MissingValue', '', 'Unknown API route')
        run_id, action, artifact_id = match.groups()
        if self.command == 'GET' and action is None and not url.query:
            return app.invoke('status', run_id)
        if self.command == 'POST' and action in ('command', 'replay') and not url.query:
            return app.invoke(action, run_id, self._body())
        if self.command == 'GET' and artifact_id:
            params = parse_qs(url.query, keep_blank_values=True)
            if set(params) - {'offset', 'limit'} or any(len(values) != 1 for values in params.values()):
                self._reject(400, 'InvalidType', '', 'Unknown/repeated artifact query')
            try:
                offset, limit = int(params.get('offset', ['0'])[0]), int(params.get('limit', ['65536'])[0])
            except ValueError as exc:
                raise Rejected(400, ContractError('InvalidType', '', 'Integer artifact page required')) from exc
            return app.invoke('artifact', run_id, encoded({'artifactId': artifact_id, 'offset': offset, 'limit': limit}))
        self._reject(405, 'UnsupportedCombination', '', 'Method unavailable')

    def _handle(self) -> None:
        try:
            value, status = self._route(), 200
        except Rejected as failure:
            value, status = error_document(failure.error), failure.status
        except ContractError as failure:
            value, status = error_document(failure), STATUSES.get(failure.code, 400)
        except (LabError, OSError, TimeoutError, Full) as failure:
            value = error_document(ContractError('ExecutionFailed', '', str(failure)))
            status = 503
        body = encoded(value)
        self.close_connection = True
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()
            # Half-close the response before discarding a bounded unread body.
            # Closing with pending TCP input can otherwise reset a real 413.
            if status >= 400 and not getattr(self, 'body_consumed', False):
                self.connection.shutdown(socket.SHUT_WR)
                self.connection.settimeout(.1)
                remaining = BODY_BYTES + 1
                while remaining:
                    discarded = self.rfile.read1(min(65536, remaining))
                    if not discarded:
                        break
                    remaining -= len(discarded)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    do_GET = do_POST = do_PUT = do_DELETE = do_OPTIONS = _handle
