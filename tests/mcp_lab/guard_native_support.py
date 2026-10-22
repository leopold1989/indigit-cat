import json
import os
import shutil
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from guard_support import events, patch, shell, sse
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import seal, sha256
from tools.mcp_lab.guard_forward import OfflineTarget
from tools.mcp_lab.guard_catalog import SLUGS, apply, derive, verify
from tools.mcp_lab.guard_identity import SocketOwner, current_owner, verify_peer
from tools.mcp_lab.guard_server import Guard, GuardConfig
from tools.mcp_lab.guard_slot import GuardSlot
from tools.mcp_lab.guard_wire import RequestBinding, digest, input_hash
from tools.mcp_lab.model_contracts import output_schema, parse_output
from tools.mcp_lab.model_wire import parse_wire, receipt as conversion_receipt, wire_schema
from tools.mcp_lab.schema_build import PARAMETERS
from tools.mcp_lab.model_isolation import exec_argv, fixed_cli, generation_environment, role_directory
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.store import Lease, Store, uid


def native_call(spec, *, template=None):
    store = Store(Path(spec['store']))
    lease = Lease(**spec['lease'])
    stage, role = spec['stage'], spec['role']
    wire_mode = spec['mode'] in {'safe-wire', 'safe-wire-metadata'}
    prompt = b'Offline controlled diagnostic. Return the requested strict phase JSON.\n'
    call = store.dispatch(spec['campaign'], lease, 1, role,
                          ('offline-capture/' if template is None else 'offline-guard/') + stage, digest(prompt), uid())
    folder = role_directory(spec['campaign'], call)
    folder.mkdir(parents=True, exist_ok=False)
    evidence = Path(spec['output']) / ('capture' if template is None else 'guarded')
    evidence.mkdir()
    seal(folder / 'input.txt', prompt)
    schema = wire_schema(stage, 1) if wire_mode else output_schema(stage, 1)
    seal(folder / 'schema.json', canonical(schema))
    if wire_mode:
        seal(folder / 'domain-schema.json', canonical(output_schema(stage, 1)))
    catalog_path = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) / 'models.json'
    catalog = catalog_path.read_bytes()
    captured = []
    native_owner = None
    upstream = []
    guard = None
    model_document = json.loads(canonical(spec['response']))
    if wire_mode:
        collection = 'scenarios' if stage == 'propose' else 'challenges'
        for item in model_document[collection]:
            if stage == 'challenge':
                item.setdefault('templateId', None)
            for name in PARAMETERS:
                item['parameters'].setdefault(name, None)
    response_body = sse(events(canonical(model_document).decode().strip()))
    if template is not None and spec['mode'] == 'e02-reject':
        from test_rejected_capture import capturable_event
        response_body = sse(events()[:1] + [capturable_event()])
    if spec['mode'] in {'safe-official', 'safe-wire', 'safe-wire-metadata'}:
        from test_live_protocol import envelope
        response_body = sse(envelope(canonical(model_document).decode().strip(),
            {'type': 'json_schema', 'name': 'codex_output_schema', 'strict': True, 'schema': schema}))
    if spec['mode'] == 'safe-wire-metadata':
        from control_support import prelude, zero_tool_metadata
        frames = envelope(canonical(model_document).decode().strip(),
            {'type': 'json_schema', 'name': 'codex_output_schema', 'strict': True, 'schema': schema})
        for frame in frames:
            if 'response' in frame:
                frame['response'].update(zero_tool_metadata())
                frame['safety_buffering'] = False
        response_body = sse(prelude() + frames)
    if template is not None and spec['mode'] == 'duplicate-key':
        response_body = response_body.replace(b'"type":"response.created"',
            b'"fake-sensitive-duplicate-key-7ea645":1,"fake-sensitive-duplicate-key-7ea645":2,"type":"response.created"', 1)
    if template is not None and (spec['mode'].startswith('shell') or spec['mode'].startswith('patch')):
        item = shell() if spec['mode'].startswith('shell') else patch()
        attack = events()
        match spec['mode']:
            case 'shell-done':
                attack[6]['item'] = item
            case 'patch-completed':
                attack[7]['response']['output'] = [item]
            case 'shell-delta':
                attack.insert(4, {'type': 'response.function_call_arguments.delta', 'delta': item['arguments']})
            case 'patch-suffix':
                attack.append({'type': 'response.output_item.added', 'output_index': 1, 'item': item})
            case _:
                attack[1]['item'] = item
        response_body = sse(attack)

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def do_GET(self):
            if not self.path.endswith('/v1/models?client_version=0.163.0'):
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(catalog)))
            self.end_headers()
            self.wfile.write(catalog)
            self.close_connection = True

        def do_POST(self):
            verify_peer(self.connection, root_owner if guard is not None else native_owner)
            if self.headers.get('Authorization') is not None:
                self.send_error(403)
                return
            raw = self.rfile.read(int(self.headers.get('Content-Length', '0')))
            upstream.append({'bodyHash': digest(raw), 'bytes': len(raw)})
            seal(evidence / 'upstream-request.json', raw)
            if template is None:
                captured.append(json.loads(raw))
                seal(evidence / 'native-request.json', raw)
                seal(evidence / 'native-header-names.json', canonical(sorted(self.headers.keys())))
            seal(evidence / 'fixture-sent.sse', response_body)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Content-Length', str(len(response_body)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(response_body)
            self.close_connection = True

    fixture = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
    fixture.daemon_threads = False
    fixture_thread = threading.Thread(target=fixture.serve_forever, kwargs={'poll_interval': .1})
    port = fixture.server_port
    nonce = os.urandom(32).hex()
    root_owner = current_owner(spec['rootIdentity']['jobObjectName'])
    slot = GuardSlot(store, lease, call)
    started = time.monotonic()
    result = {'callId': call, 'roleDirectory': str(folder), 'mode': spec['mode'], 'stage': stage,
              'workerIdentity': root_owner.identity,
              'fixturePort': port, 'catalogHash': digest(catalog), 'upstream': upstream, 'auditCalls': 0, 'externalCalls': 0}
    if template is not None:
        data = json.loads(canonical(template['request']).decode().replace(template['directory'].replace('\\', '\\\\'), str(folder).replace('\\', '\\\\')))
        if data.get('model') != SLUGS[role] or data.get('text', {}).get('format') != {'type': 'json_schema', 'name': 'codex_output_schema', 'strict': True, 'schema': schema}:
            raise LabError('isolation_failed', 'native model or format differs from sealed phase')
        binding = RequestBinding(data['model'], input_hash(data['input']),
                                 digest(canonical(data.get('instructions'))), digest(canonical(data['text']['format'])))
        guard = Guard(GuardConfig(slot, binding, OfflineTarget(port, root_owner), nonce,
                                  catalog, evidence, started + 300, rejected_capture=spec['mode'] == 'e02-reject'))
        port = guard.port

    cli, _ = fixed_cli()
    argv = exec_argv(cli, SLUGS[role], folder, folder / 'schema.json', folder / 'response.txt', loopback_port=port)
    if guard is not None:
        argv = [arg.replace(f'http://127.0.0.1:{port}/v1', f'http://127.0.0.1:{port}/{nonce}/v1') for arg in argv]
    argv[-1:-1] = ['-c', 'features.enable_request_compression=false', '-c', 'features.code_mode_host=false']
    effective_path = folder / 'catalog-policy' / ('catalog.original.json' if spec['mode'] == 'original-policy' else 'catalog.effective.json')
    planned = apply(argv, effective_path)
    environment = generation_environment_from(os.environ)
    env_hash = digest(canonical(environment))
    policy = derive(folder, {'campaign': spec['campaign'], 'call': call, 'role': role, 'stage': stage},
                    launch_config_hash=digest(canonical({'argv': planned, 'envHash': env_hash})))
    argv = apply(argv, effective_path)
    result['catalogPolicyHashes'] = list(policy.hashes)
    result['environment'] = {'envHash': env_hash, 'NO_PROXY': environment['NO_PROXY'],
        'proxyVariablesInherited': [key for key in environment if key.upper() in {'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'}]}
    with store.connect(transaction=True) as db:
        store._event(db, call, 'offline_context_bound', {'candidateId': spec['candidateId'], 'role': role,
            'stage': stage, 'mode': spec['mode'], 'catalogPolicyHashes': list(policy.hashes), 'envHash': env_hash,
            'argvHash': digest(canonical(argv)), 'realProviderGeneration': False})
    if guard is not None:
        candidate = spec['candidateId']
        if spec['mode'] == 'e02-reject':
            with store.connect() as db:
                candidate = db.execute('SELECT candidateId FROM campaigns WHERE campaignId=?', (spec['campaign'],)).fetchone()[0]
        slot.bind({'candidateId': candidate, 'fixtureSourceBinding': spec['candidateId'], 'schemaHash': digest(canonical(schema)),
            'promptHash': digest(prompt), 'catalogHash': digest(catalog), 'catalogPolicyHashes': list(policy.hashes),
            'inputSemanticHash': binding.input_hash, 'inputHashAlgorithm': 'messages-without-generated-id-1',
            'instructionsHash': binding.instructions_hash, 'formatHash': binding.format_hash,
            'envHash': env_hash, 'argvHash': digest(canonical(argv)), 'targetPort': fixture.server_port,
            'targetOwner': root_owner.identity, 'routePolicy': 'exact-owned-loopback/v1/responses',
            'owner': lease.owner_id, 'fence': lease.fence, 'policy': 'offline-guard-text-1'})

    def created(identity):
        identity['artifactDirectory'] = str(folder.resolve())
        with store.connect(transaction=True) as db:
            store._fence(db, lease, time.time())
            db.execute('UPDATE model_calls SET processIdentity=? WHERE callId=?', (canonical(identity), call))

    def bound(identity, handle):
        nonlocal native_owner
        native_owner = SocketOwner(identity | {'nativeEvents': str(folder / 'model.stdout')}, identity['jobObjectName'], handle)
        if guard is not None:
            guard.native = native_owner

    def tick():
        store.heartbeat(lease)
        verify(policy)
        if guard is not None:
            guard.check()
            if guard.failed.is_set():
                raise LabError('isolation_failed', 'guard rejected before native dispatcher')
        output = folder / 'response.txt'
        if output.exists() and output.stat().st_size > 1048576:
            raise LabError('resource_exhausted', 'native response exceeds 1 MiB')

    old_env = os.environ.copy()
    fixture_thread.start()
    if guard is not None:
        guard.start()
    try:
        os.environ.clear()
        os.environ.update(environment)
        try:
            run_managed(argv, folder, 'model', created, tick, wall_s=295 - (time.monotonic() - started),
                        stdin_path=folder / 'input.txt', stdin_sha256=digest(prompt), on_bound=bound,
                        evidence_argv=[arg.replace(nonce, '<private-nonce>') for arg in argv])
        except LabError as error:
            result['nativeError'] = {'code': error.code, 'message': error.message}
    finally:
        os.environ.clear()
        os.environ.update(old_env)
        if guard is not None:
            guard.close()
            result['transport'] = guard.receipt
        fixture.shutdown()
        fixture.server_close()
        fixture_thread.join(5)
        result['fixtureThreadStopped'] = not fixture_thread.is_alive()
        result['native'] = json.loads((folder / 'model.process.json').read_bytes())
        native_events = [json.loads(line) for line in (folder / 'model.stdout').read_bytes().splitlines() if line]
        result['nativeToolEvents'] = [event['type'] for event in native_events if event.get('type', '').startswith('item.')
                                     and event.get('item', {}).get('type') != 'agent_message']
        result['nativeTerminal'] = native_events[-1].get('type') if native_events else None
        verify(policy)
        result['sentinelExists'] = (folder / 'sentinel.txt').exists()
        with socket.socket() as probe:
            result['fixturePortClosed'] = probe.connect_ex(('127.0.0.1', fixture.server_port)) != 0
        raw = (folder / 'response.txt').read_bytes() if (folder / 'response.txt').exists() else b''
        if result['native']['complete']:
            if wire_mode:
                converted = parse_wire(raw, campaign_id=spec['campaign'], batch_no=1, role=role, stage=stage, quota=1)
                parsed = converted.document
                result['wireConversion'] = conversion_receipt(converted, stage, 1,
                    call_id=call, source_binding=spec['candidateId'])
                seal(folder / 'domain-response.json', parsed.canonical)
                seal(folder / 'wire-conversion.json', canonical(result['wireConversion']))
                seal(evidence / 'domain-response.json', parsed.canonical)
                seal(evidence / 'wire-conversion.json', canonical(result['wireConversion']))
            else:
                parsed = parse_output(raw, campaign_id=spec['campaign'], batch_no=1, role=role, stage=stage,
                                      quota=1, bundle_hash='a' * 64 if stage == 'assessment' else None)
            result['strictOutputHash'] = parsed.sha256
            store.settle(call, lease, digest(raw), None, 'offline fixture has no provider usage', completion_directory=folder)
        else:
            store.settle(call, lease, digest(raw), None, 'offline diagnostic rejected or incomplete')
        redactions = []
        for path in (folder / 'model.stdout', folder / 'model.stderr'):
            original = path.read_bytes()
            updated = original.replace(nonce.encode(), b'<private-nonce>')
            if original != updated:
                path.write_bytes(updated)
                redactions.append({'file': path.name, 'rawSha256': digest(original), 'archivedSha256': digest(updated),
                                   'reason': 'ephemeral route nonce removed; protocol tool events unchanged'})
        seal(evidence / 'log-redactions.json', canonical(redactions))
        shutil.copytree(folder, evidence / 'native')
        shutil.rmtree(folder)
        result['roleDirectoryRemoved'] = not folder.exists()
        seal(evidence / 'result.json', canonical(result))
    return {'request': captured[0], 'directory': str(folder)} if captured else result


def generation_environment_from(previous):
    selected = {k: v for k, v in previous.items() if k.upper() in {
        'SYSTEMROOT', 'WINDIR', 'SYSTEMDRIVE', 'COMSPEC', 'PATH', 'PATHEXT', 'TEMP', 'TMP',
        'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'HOMEDRIVE', 'HOMEPATH', 'CODEX_HOME', 'PROGRAMFILES',
        'PROGRAMFILES(X86)', 'PROGRAMDATA', 'NUMBER_OF_PROCESSORS', 'OS'}}
    selected['NO_PROXY'] = '127.0.0.1,localhost,::1'
    return selected


def main():
    spec = json.loads(Path(sys.argv[1]).read_bytes())
    template = native_call(spec)
    if spec['mode'] != 'capture':
        native_call(spec, template=template)


if __name__ == '__main__':
    main()
