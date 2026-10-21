"""Extract only API-envelope metadata from a verified native SSE trace.

This observer is diagnostic. A loopback response can exercise the parser but cannot
attest a live provider. Assistant message text is never parsed as route metadata.
"""
import hashlib
import json
import re
from pathlib import Path

from .contracts import canonical, decode
from .errors import LabError
from .files import sha256
from .json_types import JsonObject
from .model_completion import complete_evidence
from .store import Store


TRACE = re.compile(rb'^\S+ TRACE codex_api::sse::responses: SSE event: (\{.*\})$')


def observe_call(store: Store, call_id: str, directory: Path) -> JsonObject:
    with store.connect() as db:
        row = db.execute('SELECT * FROM model_calls WHERE callId=?', (call_id,)).fetchone()
        if row is None or row['processIdentity'] is None:
            raise LabError('identity_unknown', 'call has no pre-resume native identity')
        identity = json.loads(row['processIdentity'])
    evidence_hash = complete_evidence(directory, identity, sha256(directory / 'response.txt'))
    completed = []
    raw = (directory / 'model.stderr').read_bytes()
    if len(raw) > 1048576:
        raise LabError('resource_exhausted', 'native trace exceeds 1 MiB')
    for line in raw.splitlines():
        match = TRACE.fullmatch(line)
        if match is None:
            continue
        event = decode(match[1])
        if isinstance(event, dict) and event.get('type') == 'response.completed':
            response = event.get('response')
            if not isinstance(response, dict):
                raise LabError('identity_unknown', 'native completed response envelope missing')
            reasoning = response.get('reasoning')
            completed.append({'responseId': response.get('id'), 'returnedModel': response.get('model'),
                'effectiveEffort': reasoning.get('effort') if isinstance(reasoning, dict) else None,
                'status': response.get('status')})
    return {'callId': call_id, 'source': 'fixed-cli-native-sse-trace', 'metadata': completed,
            'completionEvidenceHash': evidence_hash, 'runtimeEventArtifactHash': sha256(directory / 'model.stdout'),
            'nativeTraceHash': hashlib.sha256(raw).hexdigest(),
            'scope': 'diagnostic only; provider route equivalence and live isolation not attested',
            'selectedModel': None, 'family': 'unknown', 'providerRequestIds': [],
            'metadataHash': hashlib.sha256(canonical(completed)).hexdigest()}
