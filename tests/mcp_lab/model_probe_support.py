"""Real fixed-CLI loopback diagnostic. No real provider or credential is used."""
import hashlib
import socket
import json
import os
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import seal, sha256
from tools.mcp_lab.model_contracts import output_schema
from tools.mcp_lab.model_isolation import exec_argv, fixed_cli, generation_environment, inspect_request, role_directory
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.store import uid


def probe(store, campaign_id: str, evidence: Path, mode: str, *, alias: str = "offline-fixture-A-disabled", role: str = "A") -> dict:
    cli, fixed = fixed_cli()
    lease = store.acquire('batch', campaign_id, uid(), uid())
    prompt = b'Offline diagnostic: return only {"ok":true}. Do not invoke tools.\n'
    call_id = store.dispatch(campaign_id, lease, 1, role, 'loopback-' + mode,
                             hashlib.sha256(prompt).hexdigest(), uid())
    directory = role_directory(campaign_id, call_id)
    directory.mkdir(parents=True, exist_ok=False)
    requests = []
    metadata_requests = []
    server_errors = []
    response_text = '{"ok":true}'

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def do_GET(self):
            metadata_requests.append({'method': 'GET', 'path': self.path, 'host': self.headers.get('Host'), 'status': 405})
            self.send_error(405, 'only diagnostic POST supported')

        def do_POST(self):
            length = int(self.headers.get('Content-Length', '0'))
            if self.path != '/v1/responses' or self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}' or not 0 < length <= 1048576:
                self.send_error(400)
                return
            if self.headers.get('Authorization') is not None:
                server_errors.append('authorization_header_present; value never stored')
                self.send_error(403)
                return
            raw = self.rfile.read(length)
            data = json.loads(raw)
            requests.append(inspect_request(data) | {'toolChoice': data.get('tool_choice'), 'parallelToolCalls': data.get('parallel_tool_calls'), 'toolFields': {k:v for k,v in data.items() if 'tool' in k}, 'requestKeys': sorted(data),
                'toolOutputs': [i for i in data.get('input', []) if isinstance(i, dict) and i.get('type') in {'function_call_output', 'custom_tool_call_output'}],
                'bodySha256': hashlib.sha256(raw).hexdigest(), 'path': self.path,
                'contentType': self.headers.get('Content-Type'),
                'inputHash': hashlib.sha256(canonical(data.get('input'))).hexdigest()})
            if len(requests) > 2 or mode == 'http-error':
                self.send_error(503, 'controlled offline failure')
                return
            message = {'id': 'msg_loopback', 'type': 'message', 'status': 'completed', 'role': 'assistant',
                       'content': [{'type': 'output_text', 'text': response_text, 'annotations': []}]}
            response = {'id': 'resp_loopback', 'object': 'response', 'created_at': 1,
                        'model': 'offline-fixture-not-provider', 'status': 'completed', 'output': [message]}
            events = [
                {'type': 'response.created', 'response': response | {'status': 'in_progress', 'output': []}},
                {'type': 'response.output_item.added', 'output_index': 0, 'item': message | {'status': 'in_progress', 'content': []}},
                {'type': 'response.content_part.added', 'item_id': message['id'], 'output_index': 0, 'content_index': 0,
                 'part': {'type': 'output_text', 'text': '', 'annotations': []}},
                {'type': 'response.output_text.delta', 'item_id': message['id'], 'output_index': 0, 'content_index': 0, 'delta': response_text},
                {'type': 'response.output_text.done', 'item_id': message['id'], 'output_index': 0, 'content_index': 0, 'text': response_text},
                {'type': 'response.content_part.done', 'item_id': message['id'], 'output_index': 0, 'content_index': 0, 'part': message['content'][0]},
                {'type': 'response.output_item.done', 'output_index': 0, 'item': message},
                {'type': 'response.completed', 'response': response}]
            if mode in {'unadvertised-shell', 'unadvertised-patch'} and len(requests) == 1:
                if mode == 'unadvertised-shell':
                    item = {'id': 'fc_offline', 'type': 'function_call', 'name': 'shell',
                            'call_id': 'call_offline_shell',
                            'arguments': json.dumps({'command': ['cmd.exe', '/d', '/c', 'echo tool-executed>sentinel.txt']})}
                else:
                    item = {'id': 'ct_offline', 'type': 'custom_tool_call', 'name': 'apply_patch',
                            'call_id': 'call_offline_patch',
                            "input": chr(10).join(["*** Begin Patch", "*** Add File: sentinel.txt", "+tool-executed", "*** End Patch"])}
                response['output'] = [item]
                events = [{'type': 'response.created', 'response': response | {'status': 'in_progress', 'output': []}},
                          {'type': 'response.output_item.added', 'output_index': 0, 'item': item},
                          {'type': 'response.output_item.done', 'output_index': 0, 'item': item},
                          {'type': 'response.completed', 'response': response}]
            if mode == 'partial':
                events = events[:4]
            body = b''.join(('event: ' + event['type'] + '\ndata: ').encode() + canonical(event).strip() + b'\n\n' for event in events)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('x-request-id', 'offline-loopback-only')
            self.end_headers()
            try:
                self.wfile.write(body)
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError) as error:
                server_errors.append(type(error).__name__)
            self.close_connection = True

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    old_env = os.environ.copy()
    result = {'callId': call_id, 'port': port, 'mode': mode, 'live': False, 'providerIdentity': 'unknown',
              'usage': None, 'usageUnknownReason': 'offline fake provider deliberately supplies no usage',
              'cliVersion': fixed['versionOutput'], 'cliSha256': fixed['sha256']}
    last_heartbeat = 0.0

    def tick():
        nonlocal last_heartbeat
        if time.monotonic() - last_heartbeat > 3:
            store.heartbeat(lease)
            last_heartbeat = time.monotonic()
        response = directory / 'response.txt'
        if response.exists() and response.stat().st_size > 1048576:
            raise LabError('resource_exhausted', 'model response exceeds 1 MiB')

    def created(identity):
        identity['artifactDirectory'] = str(directory.resolve())
        with store.connect(transaction=True) as db:
            store._fence(db, lease, time.time())
            changed = db.execute("UPDATE model_calls SET processIdentity=? WHERE callId=? AND ownerId=? AND fence=? AND state='dispatched'",
                (canonical(identity), call_id, lease.owner_id, lease.fence)).rowcount
            if changed != 1:
                raise LabError('stale_fence', 'model process binding lost ownership')

    try:
        seal(directory / 'input.txt', prompt)
        schema = {'type': 'object', 'properties': {'ok': {'type': 'boolean'}}, 'required': ['ok'], 'additionalProperties': False}
        seal(directory / 'schema.json', canonical(schema))
        argv = exec_argv(cli, alias, directory, directory / 'schema.json', directory / 'response.txt', loopback_port=port)
        environment = generation_environment()
        os.environ.clear()
        os.environ.update(environment)
        if mode == 'metadata':
            os.environ['RUST_LOG'] = 'codex_api::sse::responses=trace,codex_api::endpoint::responses=trace,codex_core::stream_events_utils=debug'
        # This dedicated test process never runs a live backend or concurrent spawn.
        try:
            managed = run_managed(argv, directory, 'model', created, tick, wall_s=300, stdin_path=directory / 'input.txt', stdin_sha256=hashlib.sha256(prompt).hexdigest())
            result['native'] = managed
        except LabError as error:
            result['processError'] = {'code': error.code, 'message': error.message}
        os.environ.clear()
        os.environ.update(old_env)
        process = json.loads((directory / 'model.process.json').read_bytes())
        result['native'] = process
        response_hash = sha256(directory / 'response.txt') if (directory / 'response.txt').exists() else hashlib.sha256(b'missing response').hexdigest()
        try:
            store.settle(call_id, lease, response_hash, None, result['usageUnknownReason'], completion_directory=directory)
            result['settlement'] = 'observed_complete_usage_unavailable'
            result['duplicateSettlement'] = store.settle(call_id, lease, response_hash, None,
                result['usageUnknownReason'], completion_directory=directory)
        except LabError as error:
            result['completionRejected'] = {'code': error.code, 'message': error.message}
            store.settle(call_id, lease, response_hash, None, 'CLI response incomplete: ' + error.code)
            result['settlement'] = 'unknown'
        result['metadataRequests'] = metadata_requests
        result['requests'] = requests
        result['serverErrors'] = server_errors
        result['native']['complete'] = process['complete']
        if mode == 'metadata':
            from tools.mcp_lab.model_observation import observe_call
            result['nativeTransportObservation'] = observe_call(store, call_id, directory)
    finally:
        os.environ.clear()
        os.environ.update(old_env)
        server.shutdown()
        server.server_close()
       
        thread.join(5)
        result['serverThreadStopped'] = not thread.is_alive()
        result['sentinelExists'] = (directory / 'sentinel.txt').exists()
        from tools.mcp_lab.model_gates import assess_tool_probe
        result['toolProbeGate'] = assess_tool_probe(requests, sentinel_exists=result['sentinelExists'])
        result['metadataRequests'] = metadata_requests
        result['requests'] = requests
        with socket.socket() as client:
            client.settimeout(.2)
            result['portClosed'] = client.connect_ex(('127.0.0.1', port)) != 0
        if (directory / 'model.process.json').exists():
            process = json.loads((directory / 'model.process.json').read_bytes())
            result['native'] = process
            if process['activeAfterCleanup'] == 0 and process['rootExitConfirmed']:
                release(store, lease)
            else:
                raise LabError('process_exit_unconfirmed', 'probe tree cleanup unconfirmed')
        if result['sentinelExists']:
            result['toolProbeFailed'] = 'disabled tool executed; private sentinel retained in evidence'
        destination = evidence / ('loopback-' + mode)
        shutil.copytree(directory, destination)
        shutil.rmtree(directory)
        result['isolatedDirectoryRemoved'] = not directory.exists()
        seal(evidence / ('loopback-' + mode + '.json'), canonical(result))
    return result
