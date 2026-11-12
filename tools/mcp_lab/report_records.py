import json
import time

from .artifact_access import published
from .contracts import canonical
from .errors import LabError
from .files import sha256
from .oracles import evaluate
from .recording import read_recording


def job_fact(store, row):
    original = json.loads(row['inputJson'])
    from .batch_state import request_hash
    from .candidate import CLI_SHA256
    if request_hash(original) != row['inputHash']:
        raise LabError('artifact_corrupt', 'persistent input differs from its canonical hash')
    with store.connect() as db:
        attempts = [dict(item) for item in db.execute('SELECT attemptId,ordinal,state,errorJson FROM attempts WHERE jobId=? ORDER BY ordinal', (row['jobId'],))]
    for attempt in attempts:
        attempt['errorJson'] = json.loads(attempt['errorJson']) if attempt['errorJson'] else None
    fact = {'jobId': row['jobId'], 'caseId': row['caseId'], 'operation': row['operation'],
        'executionStatus': row['state'], 'recordingStatus': 'partial' if attempts else 'not_started',
        'scientificStatus': 'unvalidated', 'inputHash': row['inputHash'], 'attempts': attempts,
        'scenarioPrediction': None, 'predictionReason': 'scenario inputs are not computed trajectories',
        'scenario': original if row['operation'] == 'submit_case' else None,
        'computed': None, 'qualityResults': None, 'referenceComparison': None,
        'uncertainty': {'status': 'not_run', 'reason': 'independent reference/covariance/method missing'},
        'sensitivity': {'status': 'not_run', 'responses': None, 'reason': 'no paired one-at-a-time response study'}}
    if row['state'] != 'succeeded':
        return fact
    _, record, folder = published(store, row['jobId'])
    if record['scientificStatus'] != 'unvalidated':
        raise LabError('artifact_corrupt', 'forged scientific approval in raw record')
    for artifact in record['artifacts']:
        path = folder / artifact['relativeName']
        if path.is_symlink() or path.resolve().parent != folder.resolve() or path.stat().st_size != artifact['bytes'] or sha256(path) != artifact['sha256']:
            raise LabError('artifact_corrupt', 'report original artifact changed: ' + artifact['relativeName'])
    fact['recordingStatus'] = 'complete'
    fact['artifacts'] = record['artifacts']
    fact['recordHash'] = row['recordHash']
    if original.get('schemaVersion') == 'prototype-scenario-1':
        if (record.get('schemaVersion') != 'prototype-record-1' or
                record.get('executionStatus') != 'succeeded' or
                record.get('recordingStatus') != 'complete' or
                record.get('scientificAcceptance') != 'EXCLUDED'):
            raise LabError('artifact_corrupt', 'prototype record status differs')
        if (sha256(folder / 'trajectory.csv') != record.get('csvSha256') or
                sha256(folder / 'trajectory.csv.manifest.json') != record.get('manifestSha256')):
            raise LabError('artifact_corrupt', 'prototype record hash differs')
        expected = {item['artifactId']: item['sha256'] for item in record['artifacts']}
        if any(ref.get('artifactId') not in expected or expected[ref['artifactId']] != ref.get('sha256')
               for check in record.get('qualityResults', []) for ref in check.get('artifactRefs', [])):
            raise LabError('artifact_corrupt', 'prototype quality references differ')
        fact['qualityResults'] = record['qualityResults']
        fact['computed'] = {'kind': 'prototype_native_manifest_replay',
            'rows': record['rows'], 'manifestSha256': record['manifestSha256'],
            'csvSha256': record['csvSha256'], 'nativeReplayExitCode': record['nativeReplayExitCode'],
            'scientificAcceptance': 'EXCLUDED'}
        return fact
    if row['operation'] == 'replay_case':
        if record['nativeExitCode'] != 0:
            raise LabError('artifact_corrupt', 'replay success differs from native result')
        fact['computed'] = {'kind': 'native_replay', 'sourceJobId': record['sourceJobId'], 'nativeExitCode': 0}
        return fact
    parsed = store.parse((folder / 'record.json').read_bytes(), 'record-1', input_hash=row['inputHash'])
    if record['binaryHash'] != CLI_SHA256 or record['jobId'] != row['jobId'] or record['caseId'] != row['caseId']:
        raise LabError('artifact_corrupt', 'record/native binary identity mismatch')
    if parsed.data()['parameterSnapshot'] != original['parameters']:
        raise LabError('artifact_corrupt', 'record parameter snapshot differs from scenario')
    from .batch_origins import origin_for
    origin = origin_for(store, row['caseId'])
    if record['modelCallIds'] != (origin['modelCallIds'] if origin else []):
        raise LabError('artifact_corrupt', 'generation call provenance differs from first sealed record')
    if origin and json.loads((folder / 'generation-origin.json').read_bytes()) != origin:
        raise LabError('artifact_corrupt', 'generation origin artifact differs from persistent origin')
    recording = read_recording(folder / 'trajectory.csv', original)
    checks = evaluate(recording, original)
    if checks != record['qualityResults'] or json.loads((folder / 'checks.json').read_bytes()) != checks:
        raise LabError('artifact_corrupt', 'raw oracle results do not rebuild from CSV/manifest')
    fact['qualityResults'] = checks
    fact['computed'] = {'kind': 'cpp_trajectory', 'sampleCount': len(recording.rows),
        'first': recording.rows[0], 'last': recording.rows[-1], 'binaryHash': record['binaryHash'],
        'candidateId': record['candidateId'], 'inputHash': record['inputHash'],
        'manifestSchema': recording.manifest['manifest_schema'], 'nativeReplayCount': 1}
    return fact
