import dataclasses
from contextlib import contextmanager
import json
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from guard_support import events, sse
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.files import seal
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_forward import OfflineTarget
from tools.mcp_lab.guard_identity import SocketOwner, current_owner
from tools.mcp_lab.guard_server import Guard, GuardConfig
from tools.mcp_lab.guard_slot import GuardSlot
from tools.mcp_lab.guard_wire import RequestBinding, digest
from tools.mcp_lab.store import Lease, Store, uid


def main():
    spec = json.loads(Path(sys.argv[1]).read_bytes())
    root = Path(spec['output'])
    store, lease = Store(Path(spec['store'])), Lease(**spec['lease'])
    call = store.dispatch(spec['campaign'], lease, 1, 'A', 'wire-http', 'a' * 64, uid())
    slot = GuardSlot(store, lease, call)
    data = {'model': 'deepseek/deepseek-v4-flash', 'instructions': 'sealed', 'input': [{'role': 'user',
        'content': [{'type': 'input_text', 'text': 'test'}]}], 'parallel_tool_calls': False,
        'stream': True, 'reasoning': {'effort': 'high'}, 'text': {'format': {'type': 'json_schema', 'schema': {}}}}
    binding = RequestBinding(data['model'], digest(canonical(data['input'])),
                             digest(canonical(data['instructions'])), digest(canonical(data['text']['format'])))
    secret = b'fake-sensitive-secret-7ea645'
    mode = spec['mode']
    capture_reached, disconnected = threading.Event(), threading.Event()
    if mode in {'e02-cancel', 'e02-disconnect'}:
        class InterruptedSlot(GuardSlot):
            @contextmanager
            def rejected_capture(self, publication):
                if mode == 'e02-cancel':
                    self.cancel()
                else:
                    capture_reached.set()
                    if not disconnected.wait(2):
                        raise LabError('deadline_exceeded', 'fixture disconnect synchronization expired')
                with super().rejected_capture(publication) as identity:
                    yield identity
        slot = InterruptedSlot(store, lease, call)
    if mode.startswith('e02-'):
        with store.connect() as db:
            candidate = db.execute('SELECT candidateId FROM campaigns WHERE campaignId=?', (spec['campaign'],)).fetchone()[0]
        slot.bind({'candidateId': candidate, 'fixtureSourceBinding': spec['candidateId'], 'binding': dataclasses.asdict(binding)})
    else:
        slot.bind({'candidateId': spec['candidateId'], 'binding': dataclasses.asdict(binding)})
    upstream = []

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def do_POST(self):
            body = self.rfile.read(int(self.headers['Content-Length']))
            upstream.append({'bodyHash': digest(body), 'authorizationUnchanged': self.headers.get('Authorization') == 'Bearer ' + secret.decode(),
                'routingHintUnchanged': self.headers.get('X-Codex-Routing-Hint') == 'fake-routing-hint-c2'})
            response = sse(events())
            if mode.startswith('e02-'):
                from test_rejected_capture import capturable_event
                response = sse(events()[:1]) + sse([capturable_event()])
                if mode == 'e02-secret-tail':
                    event = {'type': 'response.output_item.added', 'output_index': 1,
                             'item': {'id': 'fixture-secret', 'type': 'reasoning', 'summary': [],
                                      'fixture_extension': secret.decode()}}
                    response += sse([event]).replace(b'-', b'\\u002d')
                if mode == 'e02-incomplete-tail':
                    response += b'data: {"fixture_tail":"\\u'
            if mode.startswith('provider-json-'):
                response = canonical({'error': {'type': 'invalid_request_error', 'message':
                    secret.decode() if mode == 'provider-json-secret' else 'strict schema rejected'}})
                if mode == 'provider-json-secret':
                    response = response.replace(b'-', b'\\u002d')
            if mode == 'secret-escaped':
                response = sse(events(secret.decode())).replace(b'-', b'\\u002d')
            if mode == 'secret-split':
                value = events(secret.decode())
                value[3]['delta'] = secret[:12].decode()
                value.insert(4, value[3] | {'delta': secret[12:].decode()})
                response = sse(value).replace(b'-', b'\\u002d')
            status = 302 if mode == 'redirect' else 200
            if mode.startswith('provider-json-'):
                status = 400
            if mode.startswith('status-'):
                status = int(mode.split('-')[1])
            self.send_response(status)
            self.send_header('Content-Type', 'application/json' if mode == 'json200' or mode.startswith('provider-json-') else 'text/event-stream')
            if mode == 'encoding':
                self.send_header('Content-Encoding', 'gzip')
            if mode == 'redirect':
                self.send_header('Location', 'http://127.0.0.1:9/never')
            self.send_header('Content-Length', str(len(response)))
            self.send_header('Connection', 'close')
            self.end_headers()
            if mode in {'cancel-upstream', 'deadline-upstream', 'disconnect'}:
                self.wfile.write(response[:32])
                self.wfile.flush()
                if mode == 'cancel-upstream':
                    slot.cancel()
                time.sleep(.7)
            if mode == 'truncated':
                self.wfile.write(response[:-20])
                self.close_connection = True
                return
            if mode in {'cancel-upstream', 'deadline-upstream', 'disconnect'}:
                self.close_connection = True
                return
            self.wfile.write(response)
            if mode.startswith('e02-'):
                self.wfile.flush()
                self.connection.settimeout(2)
                try:
                    upstream[-1]['peerClosedAfterReject'] = self.connection.recv(1) == b''
                except (ConnectionResetError, BrokenPipeError):
                    upstream[-1]['peerClosedAfterReject'] = True
            self.close_connection = True

    fixture = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
    thread = threading.Thread(target=fixture.serve_forever, kwargs={'poll_interval': .1})
    thread.start()
    owner = current_owner(spec['identity']['jobObjectName'])
    nonce = 'a' * 64
    guard = Guard(GuardConfig(slot, binding, OfflineTarget(fixture.server_port, owner), nonce, b'{"models":[]}', root,
                              time.monotonic() + (.5 if mode == 'deadline-upstream' else 10),
                              original_auth_required=mode.startswith(('provider-json-', 'e02-'))))
    guard.native = owner
    if mode == 'owner':
        guard.native = SocketOwner(owner.identity | {'creationFileTime': 0}, owner.job_name)
    guard.start()
    try:
        raw = canonical(data)
        header = [f'POST /{nonce}/v1/responses HTTP/1.1', f'Host: 127.0.0.1:{guard.port}',
                  'Content-Type: application/json', f'Content-Length: {len(raw)}', 'Connection: close']
        if mode == 'duplicate-length':
            header.append(f'Content-Length: {len(raw)}')
        if mode == 'te-cl':
            header.append('Transfer-Encoding: chunked')
        if mode == 'origin':
            header.append('Origin: https://unregistered.invalid')
        if mode == 'unknown-header':
            header.append('X-Unregistered: deny')
        if mode == 'request-encoding':
            header.append('Content-Encoding: zstd')
        if mode == 'host':
            header[1] = 'Host: localhost'
        if mode == 'nonce':
            header[0] = 'POST /wrong/v1/responses HTTP/1.1'
        if mode == 'absolute':
            header[0] = 'POST http://127.0.0.1:9/v1/responses HTTP/1.1'
        if mode == 'connect':
            header[0] = 'CONNECT 127.0.0.1:9 HTTP/1.1'
        if mode == 'websocket':
            header[0] = f'GET /{nonce}/v1/responses HTTP/1.1'
            header.append('Upgrade: websocket')
        if mode.startswith('secret-') or mode == 'safe-auth' or mode.startswith(('provider-json-', 'e02-')):
            header.append('Authorization: Bearer ' + secret.decode())
        if mode == 'safe-auth':
            header.append('X-Codex-Routing-Hint: fake-routing-hint-c2')
        if mode == 'cancel':
            slot.cancel()
        if mode == 'oversized':
            raw = b' ' * 1048577
            header[3] = f'Content-Length: {len(raw)}'
        if mode == 'catalog':
            raw = b''
            header[0] = f'GET /{nonce}/v1/models?client_version=0.163.0 HTTP/1.1'
            header[3] = 'Content-Length: 0'
        request = ('\r\n'.join(header) + '\r\n\r\n').encode() + raw
        def exchange():
            with socket.create_connection(('127.0.0.1', guard.port), timeout=2) as client:
                client.settimeout(3)
                try:
                    client.sendall(request)
                    if mode == 'disconnect':
                        client.shutdown(socket.SHUT_RDWR)
                        return b''
                    if mode == 'e02-disconnect':
                        if not capture_reached.wait(2):
                            raise LabError('deadline_exceeded', 'fixture capture synchronization expired')
                        client.shutdown(socket.SHUT_RDWR)
                        disconnected.set()
                        return b''
                    chunks = []
                    while chunk := client.recv(8192):
                        chunks.append(chunk)
                    return b''.join(chunks)
                except (ConnectionResetError, BrokenPipeError):
                    return b''
        if mode == 'concurrent':
            with ThreadPoolExecutor(max_workers=2) as clients:
                replies = list(clients.map(lambda _: exchange(), range(2)))
            received = replies[0]
            responses = sorted(reply.split(b'\r\n', 1)[0].decode('ascii') for reply in replies)
            seal(root / 'second-client-response.bin', replies[1])
        else:
            received = exchange()
            responses = [received.split(b'\r\n', 1)[0].decode('ascii')]
        if mode in {'retry', 'catalog'}:
            responses.append(exchange().split(b'\r\n', 1)[0].decode('ascii'))
        if mode == 'disconnect':
            time.sleep(.2)
        seal(root / 'client-response.bin', received)
    finally:
        guard.close()
        fixture.shutdown()
        fixture.server_close()
        thread.join(5)
    result = {'transport': guard.receipt, 'upstream': upstream, 'workerIdentity': owner.identity,
              'rejectedPrefixArchived': (root / 'provider-rejected-prefix.sse').is_file(),
              'rejectedManifestArchived': (root / 'rejected-capture.json').is_file(),
              'rejectedBodyArchived': (root / 'provider-rejected-body.bin').is_file(),
              'clientStatuses': responses,
              'fixtureThreadStopped': not thread.is_alive(),
              'fixturePort': fixture.server_port, 'secretInArtifacts': any(secret in p.read_bytes() for p in root.rglob('*') if p.is_file())}
    with socket.socket() as probe:
        result['fixturePortClosed'] = probe.connect_ex(('127.0.0.1', fixture.server_port)) != 0
    seal(root / 'result.json', canonical(result))


if __name__ == '__main__':
    main()
