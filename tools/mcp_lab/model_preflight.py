import json
import os
import time
from pathlib import Path
from uuid import UUID, uuid5

from .candidate import Candidate
from .contracts import Document, canonical
from .current_routes import family as route_family, slug as route_slug
from .errors import LabError
from .files import seal, sha256
from .guard_catalog import LIVE_REGISTRATIONS, REGISTRATIONS, SLUGS
from .guard_wire import digest
from .live_gateway import GatewayRegistration
from .live_launch import environment
from .model_isolation import fixed_cli
from .model_wire import MAPPING_VERSION, WIRE_SCHEMA_VERSION
from .runtime_store import release
from .store import Store, uid


def local_admission(campaign: Document, store: Store):
    config = campaign.data()
    if not config['liveEnabled'] or any(config['models'][role]['adapter'] != 'codex-exec' for role in ('A', 'B')):
        raise LabError('config_invalid', 'fixture campaign cannot claim live preflight; no calls dispatched')
    candidate_path = store.path.parent / 'candidate.json'
    if not candidate_path.is_file() or sha256(candidate_path) != config['candidateId']:
        raise LabError('isolation_failed', 'frozen production candidate original missing or mismatched; no dispatch')
    from .current_routes import require_live_routes
    require_live_routes()
    if config['models']['audit']['enabled'] or any(config['models'][role]['alias'] != SLUGS[role] or
            config['models'][role]['effort'] != 'high' or config['models'][role]['family'] != route_family(role)
            for role in ('A', 'B')):
        raise LabError('config_invalid', 'exact A/B models and high with audit disabled required')
    candidate = Candidate.capture()
    if candidate.digest != config['candidateId']:
        raise LabError('identity_mismatch', 'production source changed since campaign freeze')
    with store.connect() as db:
        row = store._campaign(db, config['campaignId'])
        if row['configHash'] != campaign.sha256:
            raise LabError('identity_mismatch', 'production campaign differs from frozen database original')
        store._runnable(row)
        if db.execute("SELECT 1 FROM model_calls WHERE state IN ('dispatched','unknown')").fetchone():
            raise LabError('billing_unknown', 'unresolved generation prevents preflight and resend')
    source = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) / 'models.json'
    raw_hash = sha256(source)
    if raw_hash not in LIVE_REGISTRATIONS:
        raise LabError('isolation_failed', 'catalog does not match the registered live original')
    _, fixed = fixed_cli()
    gateway = GatewayRegistration.capture()
    binding = {'candidateId': candidate.digest, 'campaignHash': campaign.sha256, 'cliSha256': fixed['sha256'],
        'sourceRawHash': raw_hash, 'sourceRegistrationVersion': REGISTRATIONS[raw_hash],
        'wireSchemaVersion': WIRE_SCHEMA_VERSION, 'mappingVersion': MAPPING_VERSION,
        'gateway': gateway.projection(), 'environmentHash': digest(canonical(environment())),
        'permissionVersion': 'guard-text-1/original-provider/empty-tools/eof/single-slot/300s'}
    return digest(canonical(binding)), binding


def existing(store: Store, key: str, role: str):
    with store.connect() as db:
        rows = db.execute("SELECT bodyJson FROM events WHERE type='live_preflight_role' ORDER BY seq DESC").fetchall()
    for row in rows:
        value = json.loads(row[0])
        if value['admissionFingerprint'] != key or value['role'] != role:
            continue
        folder = store.path.parent / value['directory']
        if not folder.resolve().is_relative_to((store.path.parent / 'batches/preflight').resolve()):
            raise LabError('artifact_corrupt', 'preflight evidence path escaped its registered scope')
        for name, expected in value['hashes'].items():
            path = folder / name
            if (not path.resolve().is_relative_to(folder.resolve()) or path.is_symlink() or path.is_junction() or
                    any(parent.is_symlink() or parent.is_junction() for parent in path.parents if parent.is_relative_to(folder)) or
                    sha256(path) != expected):
                raise LabError('artifact_corrupt', 'preflight original changed')
        result = json.loads((folder / 'call-result.json').read_bytes())
        with store.connect() as db:
            call = db.execute('SELECT * FROM model_calls WHERE callId=?', (value['callId'],)).fetchone()
        if (not call or call['state'] != 'settled' or not result['success'] or
                result['transport']['firstHopDispatches'] != 1 or result['transport']['cloudPhysicalSends'] != 1 or
                result['transport']['releasedBodyBytes'] <= 0 or result['probeTransport']['firstHopDispatches'] != 0 or
                result['routeReceipt']['verifier_version'] != 'registered-original-gateway-canonical-1'):
            raise LabError('identity_unknown', 'preflight lacks internally captured generation and canonical route')
        return value
    return None


def require_preflight_ready(campaign: Document, store: Store | None = None) -> None:
    if store is None:
        raise LabError('isolation_failed', 'persisted internally captured preflight evidence required')
    key, _ = local_admission(campaign, store)
    if any(existing(store, key, role) is None for role in ('A', 'B')):
        raise LabError('isolation_failed', 'actual A/B preflight originals for current inputs are not both ready')


def run(campaign: Document, store: Store):
    from .batch_models import templates
    from .live_adapter import execute
    from .model_context import generation_context, render_input
    key, binding = local_admission(campaign, store)
    config = campaign.data()
    lease = store.acquire('batch', config['campaignId'], uid(), uid())
    receipts = []

    def tick():
        store.heartbeat(lease)
        with store.connect() as db:
            store._runnable(store._campaign(db, config['campaignId']))

    try:
        for role in ('A', 'B'):
            prior = existing(store, key, role)
            if prior is not None:
                receipts.append(prior)
                continue
            current, _ = local_admission(campaign, store)
            if current != key:
                raise LabError('identity_mismatch', 'preflight inputs changed between roles')
            folder = store.path.parent / 'batches/preflight' / key / role
            folder.mkdir(parents=True, exist_ok=False)
            common = {'domainVersion': config['domainVersion'], 'goal': config['purpose'] +
                ' Preflight: produce one valid bounded assumed scenario/challenge for protocol verification. ' + key,
                'seed': config['seed'], 'templates': templates(), 'completedReports': []}
            context = generation_context(config['campaignId'], 1, role, 1, common)
            prompt = render_input(context)
            seal(folder / 'context.json', context.canonical)
            seal(folder / 'prompt.txt', prompt)
            _, _, result = execute(store, lease, context, 1, folder, prompt, tick=tick, preflight=key,
                intent_id=str(uuid5(UUID(config['campaignId']), key + '/' + role)))
            receipt = {'admissionFingerprint': key, 'binding': binding, 'role': role, 'callId': result['callId'],
                'directory': folder.relative_to(store.path.parent).as_posix(),
                'hashes': {path.relative_to(folder).as_posix(): sha256(path) for path in folder.rglob('*') if path.is_file()}}
            with store.connect(transaction=True) as db:
                store._fence(db, lease, time.time())
                store._event(db, result['callId'], 'live_preflight_role', receipt)
            receipts.append(receipt)
    finally:
        release(store, lease)
    require_preflight_ready(campaign, store)
    return {'ok': True, 'ready': True, 'admissionFingerprint': key, 'roles': receipts, 'scientificStatus': 'unvalidated'}
