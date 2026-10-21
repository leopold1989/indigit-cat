"""Verify a complete local CLI response independently of optional provider usage."""
import json
import hashlib
from pathlib import Path

from .contracts import canonical, decode
from .errors import LabError
from .files import sha256
from .json_types import JsonObject


def complete_evidence(directory: Path, process_identity: JsonObject | None, response_hash: str) -> str:
    if process_identity is None or process_identity.get('artifactDirectory') != str(directory.resolve()):
        raise LabError('artifact_corrupt', 'completion directory is not the persisted call process directory')
    try:
        process = json.loads((directory / 'model.process.json').read_bytes())
        fixed = json.loads((Path(__file__).parent / 'codex-cli.json').read_bytes())
        if any(process.get(key) != process_identity.get(key) for key in
               ('pid', 'creationFileTime', 'executable', 'executableHash', 'processNonce', 'jobObjectName')):
            raise LabError('identity_mismatch', 'completion process differs from pre-resume persisted identity')
        if process.get('executableHash') != fixed['sha256']:
            raise LabError('identity_mismatch', 'completion executable is not the fixed CLI')
        if (process.get('complete') is not True or process.get('nativeExitCode') != 0 or
                process.get('activeAfterCleanup') != 0 or process.get('rootExitConfirmed') is not True or
                not all(item.get('exitConfirmed') is True for item in process.get('controlledIdentities', []))):
            raise LabError('billing_unknown', 'CLI successful completion and tree cleanup not confirmed')
        response = directory / 'response.txt'
        if not 0 < response.stat().st_size <= 1048576 or sha256(response) != response_hash:
            raise LabError('artifact_corrupt', 'complete response bytes missing or hash mismatch')
        events_path = directory / 'model.stdout'
        raw = events_path.read_bytes()
        if len(raw) > 1048576:
            raise LabError('resource_exhausted', 'CLI event stream exceeds 1 MiB')
        events = [decode(line) for line in raw.splitlines() if line]
        if not events or not isinstance(events[-1], dict) or events[-1].get('type') != 'turn.completed':
            raise LabError('billing_unknown', 'terminal CLI turn.completed event missing')
        if any(not isinstance(event, dict) or event.get('type') in {'error', 'turn.failed'} for event in events):
            raise LabError('billing_unknown', 'CLI response contains an error or invalid event')
        return hashlib.sha256(canonical({'process': sha256(directory / 'model.process.json'),
            'events': sha256(events_path), 'response': response_hash})).hexdigest()
    except (OSError, ValueError, KeyError) as error:
        raise LabError('artifact_corrupt', f'completion artifacts unavailable: {error}') from error
