"""Build role inputs from explicit frozen public data, never an ambient transcript."""
import hashlib
import re
from pathlib import Path

from .contracts import Document, canonical, decode
from .errors import LabError
from .json_types import JsonObject


def _identity(campaign_id: str, batch_no: int, role: str) -> None:
    from uuid import UUID
    try:
        valid_id = str(UUID(campaign_id)) == campaign_id
    except ValueError:
        valid_id = False
    if not valid_id or type(batch_no) is not int or batch_no < 1 or role not in {'A', 'B'}:
        raise LabError('config_invalid', 'invalid role context; audit disabled')


def generation_context(campaign_id: str, batch_no: int, role: str, quota: int, common: JsonObject) -> Document:
    _identity(campaign_id, batch_no, role)
    if type(quota) is not int or not 1 <= quota <= 20:
        raise LabError('config_invalid', 'role quota must be 1..20')
    if set(common) != {'domainVersion', 'goal', 'seed', 'templates', 'completedReports'}:
        raise LabError('config_invalid', 'only frozen public inputs may enter generation context')
    if common['domainVersion'] != 'lab-domain-1':
        raise LabError('version_unsupported', 'model context domain')
    reports = common['completedReports']
    if not isinstance(reports, list) or any(not isinstance(r, dict) or
            set(r) != {'batchNo', 'status', 'reportHash', 'report'} or
            type(r['batchNo']) is not int or not 0 < r['batchNo'] < batch_no or
            r['status'] != 'completed' or not re.fullmatch('[0-9a-f]{64}', str(r['reportHash'])) or
            hashlib.sha256(canonical(r['report'])).hexdigest() != r['reportHash'] for r in reports):
        raise LabError('config_invalid', 'only hash-bound completed earlier reports are visible')
    data = {'campaignId': campaign_id, 'batchNo': batch_no, 'role': role, 'quota': quota,
            'stage': 'propose' if role == 'A' else 'challenge', 'common': common,
            'commonInputHash': hashlib.sha256(canonical(common)).hexdigest()}
    raw = canonical(data)
    decode(raw)  # enforce the production input-byte ceiling
    return Document('model-context-1', raw, hashlib.sha256(raw).hexdigest())


def assessment_context(campaign_id: str, batch_no: int, role: str, bundle: JsonObject, seals: JsonObject) -> Document:
    _identity(campaign_id, batch_no, role)
    if set(seals) != {'A', 'B'} or any(not isinstance(v, str) or not re.fullmatch('[0-9a-f]{64}', v) for v in seals.values()):
        raise LabError('config_invalid', 'both immutable A/B seal hashes required')
    data = {'campaignId': campaign_id, 'batchNo': batch_no, 'role': role, 'stage': 'assessment',
            'inputBundleHash': hashlib.sha256(canonical(bundle)).hexdigest(), 'bundle': bundle, 'seals': seals}
    raw = canonical(data)
    decode(raw)
    return Document('model-context-1', raw, hashlib.sha256(raw).hexdigest())


def render_input(context: Document) -> bytes:
    stage = context.data()['stage']
    name = {'propose': 'propose-A.txt', 'challenge': 'challenge-B.txt', 'assessment': 'assessment-' + str(context.data()['role']) + '.txt'}.get(stage)
    if name is None:
        raise LabError('config_invalid', 'unsupported prompt stage')
    prompt = (Path(__file__).parent / 'prompts' / name).read_bytes()
    raw = prompt + b'\n<untrusted_context_json>\n' + context.canonical + b'</untrusted_context_json>\n'
    if len(raw) > 262144:
        raise LabError('resource_exhausted', 'prompt and context exceed 256 KiB')
    return raw
