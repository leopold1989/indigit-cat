import copy
import hashlib
import json
import time
from pathlib import Path
from uuid import UUID, uuid5

from .batch_state import request_hash
from .contracts import Document, canonical
from .errors import LabError
from .examples_build import SOURCE, scenario
from .files import seal, sha256
from .model_adapter import FixtureAdapter
from .model_context import render_input
from .model_contracts import output_schema
from .store_types import uid, utc
from .store import Store
from .store_types import Lease
from .json_types import JsonObject


def templates() -> list[JsonObject]:
    result = []
    for mode, power, template in [('legacy', 'electric', None), ('legacy', 'combustion', None),
            ('extended', 'electric', None), ('extended', 'combustion', None),
            ('dynamic', 'combustion', 'd1'), ('dynamic', 'combustion', 'd2')]:
        data = scenario(mode, power, template)
        if mode != 'dynamic':
            value = .02
            data['parameters']['durationS'].update(value=value, range=[value, value])
            data['parameters']['durationS']['sensitivity']['levels'] = [value]
        from .schema_build import CHECKS
        data['checks'] = list(CHECKS)
        result.append(data)
    return result


def fixture_output(context: Document) -> JsonObject:
    data = context.data()
    campaign_id, batch_no, role = data['campaignId'], data['batchNo'], data['role']
    base = {'campaignId': campaign_id, 'batchNo': batch_no, 'role': role}
    match data['stage']:
        case 'propose' | 'challenge':
            pool = data['common']['templates']
            if role == 'B':
                pool = list(reversed(pool[:4]))
            cases = []
            for index in range(data['quota']):
                item = copy.deepcopy(pool[index % len(pool)])
                item['caseId'] = str(uuid5(UUID(campaign_id), f'{batch_no}/{role}/{index}'))
                item['campaignId'] = campaign_id
                item['seed'] = data['common']['seed']
                if role == 'B':
                    item = {key: value for key, value in item.items() if key in {
                        'modelMode', 'powertrain', 'applicableIdentity', 'parameters', 'checks', 'parentCaseIds', 'caseId', 'templateId'}}
                    item['challengeId'] = item.pop('caseId')
                    item['rationale'] = 'Offline fixture: independently exercise registered checks; unvalidated'
                cases.append(item)
            if role == 'A':
                return base | {'schemaVersion': 'proposal-1', 'scenarios': cases}
            return base | {'schemaVersion': 'challenge-1', 'seed': data['common']['seed'],
                'purpose': 'Offline blind fixture challenges', 'sourceBasis': [SOURCE], 'challenges': cases}
        case 'assessment':
            findings = []
            for item in data['bundle']['jobs']:
                if item['executionStatus'] == 'succeeded':
                    findings.append({'caseId': item['caseId'], 'checkId': 'record.integrity',
                        'claim': 'Fixture observation of computed artifacts; no scientific validation',
                        'artifactRefs': item['artifactRefs'][:1], 'disposition': 'insufficient_evidence'})
            return base | {'schemaVersion': 'assessment-1', 'stage': 'assessment',
                'inputBundleHash': data['inputBundleHash'], 'findings': findings,
                'disagreements': [], 'nextSuggestions': ['Independent measured validation remains missing']}
        case _:
            raise LabError('config_invalid', 'unsupported fixture stage')


def frozen_file(path: Path, raw: bytes) -> None:
    if path.exists():
        if sha256(path) != hashlib.sha256(raw).hexdigest():
            raise LabError('artifact_corrupt', 'frozen original differs: ' + path.name)
    else:
        seal(path, raw)


def model_seal(store: Store, lease: Lease, context: Document, quota: int, *, tick=None) -> JsonObject:
    data = context.data()
    role, stage = data['role'], data['stage']
    call_id = str(uuid5(UUID(lease.run_id), role + '/' + stage))
    folder = store.path.parent / 'batches' / lease.run_id / ('model-' + role + '-' + stage)
    folder.mkdir(parents=True, exist_ok=True)
    prompt = render_input(context)
    prompt_hash = hashlib.sha256(prompt).hexdigest()
    candidate_path = store.path.parent / 'candidate.json'
    with store.connect() as db:
        expected_candidate = db.execute('SELECT candidateId FROM campaigns').fetchone()[0]
    if sha256(candidate_path) != expected_candidate:
        raise LabError('identity_mismatch', 'frozen candidate original changed before model stage')
    candidate = json.loads(candidate_path.read_bytes())
    prompt_name = {'propose': 'propose-A.txt', 'challenge': 'challenge-B.txt', 'assessment': 'assessment-' + role + '.txt'}[stage]
    prefix = prompt.rsplit(b'\n<untrusted_context_json>\n', 1)[0]
    if hashlib.sha256(prefix).hexdigest() != candidate['files']['tools/mcp_lab/prompts/' + prompt_name]:
        raise LabError('identity_mismatch', 'role prompt changed after campaign freeze')
    from .candidate import ROOT
    frozen_paths = ['tools/mcp_lab/model_contracts.py', 'tools/mcp_lab/model_context.py', 'tools/mcp_lab/schema_build.py']
    frozen_paths += [name for name in candidate['files'] if name.startswith('tools/mcp_lab/schemas/')]
    for name in frozen_paths:
        if sha256(ROOT / name) != candidate['files'][name]:
            raise LabError('identity_mismatch', 'model schema/context implementation changed after freeze')
    from .sources import approved_catalog
    with store.connect() as db:
        config = json.loads(store._campaign(db, data['campaignId'])['configJson'])
    live_result = None
    if config['models'][role]['adapter'] == 'codex-exec':
        from .live_adapter import execute
        document, raw, live_result = execute(store, lease, context, quota, folder, prompt,
            intent_id=call_id, tick=tick or (lambda: store.heartbeat(lease)))
        call_id = live_result['callId']
    else:
        raw = canonical(fixture_output(context))
        response = FixtureAdapter().respond(raw, campaign_id=data['campaignId'], batch_no=data['batchNo'],
            role=role, stage=stage, quota=quota, bundle_hash=data.get('inputBundleHash'), catalog=approved_catalog(store))
        document = response.document
    artifacts = {'context.json': context.canonical, 'prompt.txt': prompt,
        'domain-schema.json': canonical(output_schema(stage, quota)), 'domain-response.json': document.canonical,
        'parsed.json': document.canonical}
    if live_result:
        from .model_wire import wire_schema
        artifacts.update({'wire-schema.json': canonical(wire_schema(stage, quota)), 'wire-response.json': raw,
            'wire-domain-artifacts.json': canonical({'wireSchema': 'wire-schema.json', 'wireOutput': 'wire-response.json',
                'domainSchema': 'domain-schema.json', 'domainOutput': 'domain-response.json',
                'conversion': live_result['wireConversion'], 'nativeConversion': 'native/wire-conversion.json'})})
    else:
        artifacts.update({'schema.json': canonical(output_schema(stage, quota)), 'response.json': raw})
    for name, value in artifacts.items():
        frozen_file(folder / name, value)
    hashes = {path.relative_to(folder).as_posix(): sha256(path) for path in folder.rglob('*') if path.is_file()}
    result = {'callId': call_id, 'backend': 'live' if live_result else 'fixture',
        'routeReceipt': live_result['routeReceipt'] if live_result else None, 'role': role, 'stage': stage,
        'directory': folder.relative_to(store.path.parent).as_posix(), 'hashes': hashes,
        'commonInputHash': data.get('commonInputHash'), 'inputBundleHash': data.get('inputBundleHash'),
        'response': document.data(), 'usage': live_result['usage'] if live_result else None, 'currency': None,
        'usageReason': live_result['usageReason'] if live_result else 'logical fixture response; no external provider request'}
    if live_result:
        result['wireConversion'] = live_result['wireConversion']
        return result
    with store.connect(transaction=True) as db:
        store._fence(db, lease, time.time())
        prior = db.execute('SELECT * FROM model_calls WHERE callId=?', (call_id,)).fetchone()
        if prior:
            if prior['state'] != 'fixture_sealed' or prior['responseHash'] != document.sha256 or prior['promptHash'] != prompt_hash:
                raise LabError('idempotency_conflict', 'logical fixture call changed or unknown')
        else:
            db.execute("INSERT INTO model_calls(callId,campaignId,batchNo,role,stage,promptHash,intentId,ownerId,fence,state,responseHash) VALUES(?,?,?,?,?,?,?,?,?,'fixture_sealed',?)",
                (call_id, data['campaignId'], data['batchNo'], role, stage, prompt_hash, call_id,
                 lease.owner_id, lease.fence, document.sha256))
            store._event(db, call_id, 'fixture_response_sealed', {'backend': 'fixture', 'externalProviderCalls': 0,
                'responseHash': document.sha256, 'contextHash': context.sha256})
    return result


def verify_seal(store: Store, receipt: JsonObject) -> None:
    folder = store.path.parent / receipt['directory']
    if not folder.resolve().is_relative_to((store.path.parent / 'batches').resolve()):
        raise LabError('path_forbidden', 'model seal escaped batch')
    for name, expected in receipt['hashes'].items():
        path = folder / name
        if (path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(folder.resolve()) or
                any(parent.is_symlink() or parent.is_junction() for parent in path.parents if parent.is_relative_to(folder)) or
                sha256(path) != expected):
            raise LabError('artifact_corrupt', 'model seal original changed: ' + name)
    parsed = json.loads((folder / 'parsed.json').read_bytes())
    if parsed != receipt['response']:
        raise LabError('artifact_corrupt', 'model parsed receipt differs from original')
