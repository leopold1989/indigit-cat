import json
import os
import shutil
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

from .contracts import canonical
from .current_routes import family as route_family
from .errors import LabError
from .files import seal
from .guard_catalog import SLUGS, derive, verify
from .guard_identity import SocketOwner
from .guard_server import Guard, GuardConfig
from .guard_slot import GuardSlot
from .guard_wire import ProbeBinding, RequestBinding, digest
from .json_types import JsonObject
from .live_gateway import GatewayRegistration, OriginalTarget
from .live_launch import arguments, environment
from .live_probe import ProbeJournal
from .live_receipt import RouteCollector
from .live_redact import logs
from .model_wire import parse_wire, receipt as conversion_receipt, wire_schema
from .model_contracts import output_schema
from .model_isolation import role_directory
from .model_routes import verify_route
from .native_process import run_managed
from .sources import approved_catalog
from .store import Lease, Store, uid


def run(spec: JsonObject) -> None:
    from .current_routes import require_live_routes
    require_live_routes()
    store, lease = Store(Path(spec['store'])), Lease(**spec['lease'])
    call_id, campaign, role, stage = (spec[key] for key in ('callId', 'campaign', 'role', 'stage'))
    evidence = Path(spec['output'])
    folder = role_directory(campaign, call_id)
    slot = GuardSlot(store, lease, call_id)
    slot.check()
    with store.connect() as db:
        config = json.loads(store._campaign(db, campaign)['configJson'])
        call = db.execute('SELECT * FROM model_calls WHERE callId=?', (call_id,)).fetchone()
        if (not config['liveEnabled'] or config['models']['audit']['enabled'] or call['stage'] != spec['ledgerStage'] or
                call['role'] != role or config['candidateId'] != spec['candidateId'] or
                config['models'][role]['adapter'] != 'codex-exec' or config['models'][role]['alias'] != SLUGS[role] or
                config['models'][role]['effort'] != 'high' or config['models'][role]['family'] != route_family(role)):
            raise LabError('config_invalid', 'production call is not bound to the frozen live campaign')
    prompt = bytes.fromhex(spec['promptHex'])
    if digest(prompt) != call['promptHash'] or len(prompt) > 262144:
        raise LabError('identity_mismatch', 'production prompt differs from persistent dispatch intent')
    schema = wire_schema(stage, spec['quota'])
    format_hash = digest(canonical({'type': 'json_schema', 'name': 'codex_output_schema', 'strict': True, 'schema': schema}))
    gateway, env = GatewayRegistration.capture(), environment()
    deadline = time.monotonic() + 285
    probe_id = uid()
    journal = ProbeJournal(store, lease, probe_id)
    folder.mkdir(parents=True, exist_ok=False)
    guards = []
    started = []
    collector = None
    scope = None
    result: JsonObject = {'callId': call_id, 'success': False, 'role': role, 'stage': stage, 'ledgerStage': spec['ledgerStage'],
        'originalGateway': gateway.projection(), 'roleDirectory': str(folder.resolve())}
    old_env = os.environ.copy()

    def base_check():
        store.heartbeat(lease)
        slot.check()
        if time.monotonic() >= deadline:
            raise LabError('deadline_exceeded', 'production model call deadline reached')
        verify(policy)
        gateway.check()

    def launch(guard, argv, label, *, generation):
        def created(identity):
            identity['artifactDirectory'] = str(folder.resolve())
            with store.connect(transaction=True) as db:
                store._fence(db, lease, time.time())
                if generation:
                    db.execute('UPDATE model_calls SET processIdentity=? WHERE callId=?', (canonical(identity), call_id))
                store._event(db, call_id, 'generation_process' if generation else 'non_generation_probe_process', identity)

        def bound(identity, handle):
            guard.native = SocketOwner(identity | {'nativeEvents': str(folder / (label + '.stdout'))},
                                       identity['jobObjectName'], handle)

        def tick():
            base_check()
            guard.check()

        guard.start()
        started.append(guard)
        try:
            run_managed(argv, folder, label, created, tick, wall_s=max(1, deadline - time.monotonic() - 5),
                stdin_path=folder / 'input.txt', stdin_sha256=digest(prompt), on_bound=bound,
                evidence_argv=[arg.replace(guard.config.nonce, '<private-nonce>') for arg in argv])
        except LabError as error:
            first = guard.receipt.get('error')
            if first and error.message == 'guard already rejected this call':
                raise LabError(first['code'], first['message']) from error
            raise
        finally:
            guard.close()
            started.remove(guard)

    try:
        seal(folder / 'input.txt', prompt)
        seal(folder / 'schema.json', canonical(schema))
        seal(folder / 'domain-schema.json', canonical(output_schema(stage, spec['quota'])))
        probe = Guard(GuardConfig(journal, ProbeBinding(SLUGS[role], prompt.decode(), format_hash), None,
            os.urandom(32).hex(), b'', folder, deadline, local_ws_fallback=True, original_auth_required=True))
        guards.append(probe)
        guard = Guard(GuardConfig(slot, RequestBinding(SLUGS[role], '0' * 64, '0' * 64, format_hash),
            OriginalTarget(gateway), os.urandom(32).hex(), b'', folder, deadline, local_ws_fallback=True,
            original_auth_required=True))
        guards.append(guard)
        probe_argv = arguments(role, folder, f'http://127.0.0.1:{probe.port}/{probe.config.nonce}/v1')
        argv = arguments(role, folder, f'http://127.0.0.1:{guard.port}/{guard.config.nonce}/v1')
        config_hash = digest(canonical({'probeArgv': probe_argv, 'generationArgv': argv, 'envHash': digest(canonical(env))}))
        policy = derive(folder, {'campaign': campaign, 'call': call_id, 'role': role, 'stage': stage}, launch_config_hash=config_hash)
        for item in guards:
            item.config = replace(item.config, catalog=policy.effective.read_bytes())
            item.receipt['catalogReplaySha256'] = digest(item.config.catalog)
        journal.begin({'campaignId': campaign, 'callId': call_id, 'role': role, 'stage': stage, 'generationAllowed': False,
            'candidateId': spec['candidateId'], 'promptHash': digest(prompt), 'schemaHash': digest(canonical(schema)),
            'catalogPolicyHashes': list(policy.hashes), 'effectiveConfigHash': config_hash})
        os.environ.clear()
        os.environ.update(env)
        try:
            launch(probe, probe_argv, 'wire-probe', generation=False)
        except LabError:
            if probe.receipt.get('probeComplete') is not True:
                raise
        if (probe.receipt.get('probeComplete') is not True or probe.receipt['firstHopDispatches'] != 0 or
                probe.receipt.get('authorizationPresent') is not True):
            raise LabError('isolation_failed', 'same-call original-auth probe did not complete without generation')
        binding = RequestBinding(**probe.receipt['binding'])
        slot.bind({'candidateId': spec['candidateId'], 'promptHash': digest(prompt), 'schemaHash': digest(canonical(schema)),
            'binding': asdict(binding), 'catalogPolicyHashes': list(policy.hashes), 'effectiveConfigHash': config_hash,
            'gateway': gateway.projection(), 'probeId': probe_id, 'owner': lease.owner_id, 'fence': lease.fence})
        collector = RouteCollector(call_id=call_id, role=role, gateway=gateway, policy=policy,
                                   directory=folder, config_hash=config_hash, check=base_check)
        guard.config = replace(guard.config, binding=binding, accept_response=collector.accept)
        guard.receipt.update(offlineOnly=False, cloudUnknownReason='real provider outcome not yet observed')
        launch(guard, argv, 'model', generation=True)
        base_check()
        from .live_terminal import inventory
        native_inventory = inventory(folder / 'model.stdout')
        receipt = verify_route(collector, events=folder / 'model.stdout')
        raw = (folder / 'response.txt').read_bytes()
        converted = parse_wire(raw, campaign_id=campaign, batch_no=spec['batchNo'], role=role, stage=stage,
            quota=spec['quota'], bundle_hash=spec.get('bundleHash'), catalog=approved_catalog(store))
        response = converted.document
        conversion = conversion_receipt(converted, stage, spec['quota'], call_id=call_id, source_binding=spec['candidateId'])
        scope = collector.scope
        store.settle(call_id, lease, digest(raw), scope['usage'], None, completion_directory=folder)
        seal(folder / 'route-receipt.json', canonical(asdict(receipt)))
        seal(folder / 'wire-conversion.json', canonical(conversion))
        seal(folder / 'domain-response.json', response.canonical)
        result.update(success=True, routeReceipt=asdict(receipt), response=response.data(), responseSha256=digest(raw),
            native200Accepted=True, nativeToolEvents=[], nativeItemInventory=native_inventory,
            usage=scope['usage'], usageReason=None, currency=None, currencyReason='provider price not observed',
            catalogPolicyHashes=list(policy.hashes), effectiveConfigHash=config_hash, wireConversion=conversion)
    except (LabError, OSError) as error:
        result['error'] = {'code': error.code if isinstance(error, LabError) else 'recording_failed',
                           'message': error.message if isinstance(error, LabError) else 'production call artifact or transport failed'}
    except Exception:
        result['error'] = {'code': 'internal_guard_error', 'message': 'unexpected production boundary failure; no outcome inferred'}
    finally:
        os.environ.clear()
        os.environ.update(old_env)
        for active in started:
            active.close()
        for item in guards:
            if not item.closed.is_set():
                item.close()
        if guards:
            result['probeTransport'] = guards[0].receipt
        if len(guards) == 2:
            result['transport'] = guards[1].receipt
        private = tuple(set(value for item in guards for value in item.private_values))
        if not result['success']:
            if collector is not None:
                try:
                    scope = collector.reconcile(private, guards[1].receipt)
                    result['billingScope'] = scope
                except (LabError, OSError) as error:
                    result['billingReconciliation'] = {'code': error.code if isinstance(error, LabError) else 'recording_failed',
                        'message': error.message if isinstance(error, LabError) else 'canonical usage unavailable'}
            store.settle(call_id, lease, digest(canonical(result)), scope['usage'] if scope else None,
                         None if scope else 'provider generation outcome or canonical receipt unknown')
            with store.connect(transaction=True) as db:
                store._fence(db, lease, time.time())
                db.execute("UPDATE campaigns SET status='paused',reason=? WHERE campaignId=?", (result['error']['code'], campaign))
        with store.connect(transaction=True) as db:
            store._fence(db, lease, time.time())
            transport = result.get('transport', {})
            store._event(db, call_id, 'model_transport_terminal', {
                'firstHopDispatches': transport.get('firstHopDispatches'),
                'cloudPhysicalSends': transport.get('cloudPhysicalSends'),
                'canonicalSpend': transport.get('canonicalSpend'),
                'canonicalUsageSha256': transport.get('canonicalUsageSha256'),
                'gatewayRequestId': transport.get('gatewayRequestId'),
                'releasedBodyBytes': transport.get('releasedBodyBytes'),
                'cloudUnknownReason': transport.get('cloudUnknownReason')})
        logs(folder, private, tuple(item.config.nonce for item in guards))
        shutil.copytree(folder, evidence / 'native')
        if folder.resolve().parent.name != campaign or folder.name != call_id:
            raise LabError('path_forbidden', 'production role cleanup ownership changed')
        shutil.rmtree(folder)
        result['roleDirectoryRemoved'] = not folder.exists()
        seal(evidence / 'call-result.json', canonical(result))


if __name__ == '__main__':
    run(json.loads(Path(sys.argv[1]).read_bytes()))
