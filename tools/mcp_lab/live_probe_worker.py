import json
import os
import shutil
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

from .contracts import canonical
from .current_routes import provider as role_provider
from .errors import LabError
from .files import seal
from .guard_catalog import SLUGS, derive, verify
from .guard_identity import SocketOwner
from .guard_server import Guard, GuardConfig
from .guard_wire import ProbeBinding, digest
from .live_gateway import GatewayRegistration
from .live_launch import arguments, environment
from .live_probe import ProbeJournal
from .json_types import JsonObject
from .model_isolation import role_directory
from .native_process import run_managed
from .store import Lease, Store, uid


def run(spec: JsonObject) -> None:
    from .current_routes import require_live_routes
    require_live_routes()
    store, lease = Store(Path(spec['store'])), Lease(**spec['lease'])
    role, probe_id = spec['role'], spec['probeId']
    evidence = Path(spec['output'])
    folder = role_directory(spec['campaign'], probe_id)
    journal = ProbeJournal(store, lease, probe_id)
    gateway = GatewayRegistration.capture()
    prompt = bytes.fromhex(spec['promptHex'])
    schema = spec['schema']
    format_value = {'type': 'json_schema', 'name': 'codex_output_schema', 'strict': True, 'schema': schema}
    folder.mkdir(parents=True, exist_ok=False)
    guard = Guard(GuardConfig(journal, ProbeBinding(SLUGS[role], prompt.decode(), digest(canonical(format_value))),
                             None, os.urandom(32).hex(), b'{"models":[]}', evidence, time.monotonic() + 295,
                             local_ws_fallback=True, original_auth_required=True))
    guard.receipt.update(offlineOnly=False, firstHopProviderId='openai', roleProvider=role_provider(role),
                         nonGenerationProbe=True,
                         originalGateway=gateway.projection())
    base_url = f'http://127.0.0.1:{guard.port}/{guard.config.nonce}/v1'
    argv, env = arguments(role, folder, base_url), environment()
    try:
        seal(folder / 'input.txt', prompt)
        seal(folder / 'schema.json', canonical(schema))
        policy = derive(folder, {'campaign': spec['campaign'], 'call': probe_id, 'role': role, 'stage': spec['stage']},
                        launch_config_hash=digest(canonical({'argv': argv, 'envHash': digest(canonical(env))})))
        guard.config = replace(guard.config, catalog=policy.effective.read_bytes())
        guard.receipt['catalogReplaySha256'] = digest(guard.config.catalog)
        journal.begin({'campaignId': spec['campaign'], 'role': role, 'model': SLUGS[role], 'stage': spec['stage'],
            'promptHash': digest(prompt), 'schemaHash': digest(canonical(schema)), 'candidateId': spec['candidateId'],
            'firstHopProviderId': 'openai', 'roleProvider': role_provider(role),
            'generationAllowed': False, 'catalogPolicyHashes': list(policy.hashes),
            'argvHash': digest(canonical(argv)), 'envHash': digest(canonical(env)), 'gateway': gateway.projection()})
    except BaseException:
        guard.server.server_close()
        shutil.copytree(folder, evidence / 'setup-failure')
        shutil.rmtree(folder)
        raise

    def created(identity):
        identity['artifactDirectory'] = str(folder.resolve())
        with store.connect(transaction=True) as db:
            store._fence(db, lease, time.time())
            store._event(db, probe_id, 'native_wire_probe_process', identity)

    def bound(identity, handle):
        guard.native = SocketOwner(identity | {'nativeEvents': str(folder / 'model.stdout')}, identity['jobObjectName'], handle)

    def tick():
        store.heartbeat(lease)
        verify(policy)
        gateway.check()
        guard.check()

    result = {'probeId': probe_id, 'role': role, 'generationAllowed': False, 'roleDirectory': str(folder.resolve())}
    old_env = os.environ.copy()
    guard.start()
    try:
        os.environ.clear()
        os.environ.update(env)
        try:
            run_managed(argv, folder, 'model', created, tick, wall_s=285, stdin_path=folder / 'input.txt',
                        stdin_sha256=digest(prompt), on_bound=bound,
                        evidence_argv=[arg.replace(guard.config.nonce, '<private-nonce>') for arg in argv])
        except LabError as error:
            result['nativeStop'] = {'code': error.code, 'message': error.message}
    finally:
        os.environ.clear()
        os.environ.update(old_env)
        guard.close()
        try:
            verify(policy)
            gateway.check()
        except LabError as error:
            result['postCheckFailure'] = {'code': error.code, 'message': error.message}
        result.update(transport=guard.receipt, native=json.loads((folder / 'model.process.json').read_bytes()),
                      catalogPolicyHashes=list(policy.hashes))
        for name in ('model.stdout', 'model.stderr'):
            path = folder / name
            raw = path.read_bytes()
            updated = raw.replace(guard.config.nonce.encode(), b'<private-nonce>')
            if raw != updated:
                seal(evidence / (name + '.redaction.json'), canonical({'rawSha256': digest(raw), 'archivedSha256': digest(updated)}))
                path.write_bytes(updated)
        shutil.copytree(folder, evidence / 'native')
        shutil.rmtree(folder)
        result['roleDirectoryRemoved'] = not folder.exists()
        result['probeComplete'] = guard.receipt.get('probeComplete') is True
        with store.connect(transaction=True) as db:
            store._fence(db, lease, time.time())
            store._event(db, probe_id, 'native_wire_probe_terminal', {'probeComplete': result['probeComplete'],
                'firstHopDispatches': guard.receipt['firstHopDispatches'], 'releasedBodyBytes': guard.receipt['releasedBodyBytes'],
                'activeAfterCleanup': result['native']['activeAfterCleanup']})
        seal(evidence / 'result.json', canonical(result))
        if 'postCheckFailure' in result:
            raise LabError('identity_mismatch', 'probe post-check failed; originals retained')


if __name__ == '__main__':
    run(json.loads(Path(sys.argv[1]).read_bytes()))
