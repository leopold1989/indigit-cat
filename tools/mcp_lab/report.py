import hashlib
import json
import sys
import time

from .batch_models import verify_seal
from .batch_state import load_checkpoint, request_hash
from .contracts import canonical
from .errors import LabError
from .files import seal, sha256
from .native_process import stored_bytes
from .report_records import job_fact
from .store_types import uid, utc
from .store import Store
from .json_types import JsonObject


def facts(store: Store, campaign_id: str) -> JsonObject:
    started = time.monotonic()
    with store.connect() as db:
        db.execute('BEGIN')
        campaign = dict(store._campaign(db, campaign_id))
        event_seq = db.execute('SELECT coalesce(max(seq),0) FROM events').fetchone()[0]
        rows = db.execute('SELECT * FROM jobs ORDER BY rowid LIMIT 10001').fetchall()
        batches = [dict(row) for row in db.execute('SELECT * FROM batches ORDER BY batchNo')]
        calls = [dict(row) for row in db.execute('SELECT callId,batchNo,role,stage,promptHash,state,responseHash,routeReceiptId FROM model_calls')]
        ledger = [dict(row) for row in db.execute('SELECT * FROM budget_ledger ORDER BY createdAt')]
        checkpoint_rows = db.execute('SELECT runId,stage FROM checkpoints').fetchall()
        events = [dict(row) for row in db.execute("SELECT seq,entityId,type,bodyJson,utc FROM events WHERE type IN ('batch_completed','batch_interrupted','campaign_stop_requested','service_stop_requested','billing_unknown','batch_discoveries')")]
        assessments = [dict(row) for row in db.execute('SELECT * FROM assessments')]
    active = campaign['status'] == 'running' or any(row['state'] == 'running' for row in batches)
    partial = campaign['status'] == 'paused' or any(row['state'] in {'paused', 'interrupted'} for row in batches)
    as_of = {'eventSeq': event_seq, 'campaignStatus': campaign['status'],
        'batchStates': {row['runId']: row['state'] for row in batches},
        'kind': 'in_progress' if active else 'paused_partial' if partial else 'quiescent',
        'meaning': 'Database facts selected at this event position; later state transitions are not included. Rebuild for current facts.'}
    if len(rows) > 10000 or len(calls) > 10000 or len(checkpoint_rows) > 100000:
        raise LabError('resource_exhausted', 'bounded report object limit exceeded')
    seals, bundles, reductions = [], [], []
    for row in checkpoint_rows:
        if time.monotonic() - started > 120:
            raise LabError('deadline_exceeded', 'report checkpoint verification exceeded 120 seconds')
        body = load_checkpoint(store, row['runId'], row['stage'])
        if row['stage'] in {'propose-A', 'challenge-B', 'assess-A', 'assess-B'}:
            verify_seal(store, body)
            seals.append(body)
        if row['stage'] == 'execute':
            bundles.append({'runId': row['runId'], 'bundle': body})
        if row['stage'] == 'reduce':
            reductions.append({'runId': row['runId'], 'reduction': body})
    for call in calls:
        if call['state'] == 'fixture_sealed':
            receipt = next((item for item in seals if item['callId'] == call['callId']), None)
            if receipt is None:
                raise LabError('artifact_corrupt', 'logical fixture call lacks a published immutable seal')
            if receipt['hashes']['prompt.txt'] != call['promptHash']:
                raise LabError('artifact_corrupt', 'call promptHash differs from actual prompt bytes')
            if receipt['hashes']['response.json'] != call['responseHash']:
                raise LabError('artifact_corrupt', 'call responseHash differs from actual response bytes')
    for row in ledger:
        row['unitsJson'] = json.loads(row['unitsJson'])
    for row in events:
        row['bodyJson'] = json.loads(row['bodyJson'])
    jobs = []
    for row in rows:
        if time.monotonic() - started > 120:
            raise LabError('deadline_exceeded', 'report rebuild exceeded 120 seconds')
        jobs.append(job_fact(store, row))
    config = json.loads(campaign.pop('configJson'))
    if request_hash(config) != campaign['configHash']:
        raise LabError('artifact_corrupt', 'database campaign configuration hash differs')
    candidate_file = store.path.parent / 'candidate.json'
    if sha256(candidate_file) != campaign['candidateId']:
        raise LabError('artifact_corrupt', 'candidate source identity original differs')
    candidate_identity = json.loads(candidate_file.read_bytes())
    for call in calls:
        call.update(observedModelIdentity=None, effectiveEffort=None,
            identityReason='logical fixture; no provider identity' if call['state'] == 'fixture_sealed' else 'see native ledger evidence; not inferred from alias')
    for assessment in assessments:
        if time.monotonic() - started > 120:
            raise LabError('deadline_exceeded', 'report assessment verification exceeded 120 seconds')
        with store.connect() as db:
            artifact = db.execute('SELECT * FROM artifacts WHERE artifactId=?', (assessment['bodyArtifactId'],)).fetchone()
            owner = db.execute('SELECT j.caseId FROM jobs j JOIN attempts a ON a.jobId=j.jobId WHERE a.attemptId=?', (artifact['ownerId'],)).fetchone()
        path = store.path.parent / 'cases' / owner['caseId'] / artifact['ownerId'] / artifact['relativeName']
        if sha256(path) != assessment['bodyHash']:
            raise LabError('artifact_corrupt', 'assessment original changed')
        assessment['body'] = json.loads(path.read_bytes())
    return {'schemaVersion': 'lab-report-facts-1', 'asOf': as_of, 'campaign': campaign, 'config': config,
        'code': {'candidateId': campaign['candidateId'], 'status': 'implemented', 'sourceSnapshot': candidate_identity},
        'execution': {'jobs': jobs, 'batches': batches, 'bundles': bundles, 'reductions': reductions}, 'review': {'status': 'not_independently_reviewed'},
        'scientific': {'status': 'unvalidated', 'referenceComparison': None, 'reason': 'independent reference and approved method missing'},
        'models': {'calls': calls, 'seals': seals, 'assessments': assessments,
            'logicalFixtureCalls': sum(item['state'] == 'fixture_sealed' for item in calls),
            'externalDispatchIntents': sum(item['state'] != 'fixture_sealed' for item in calls),
            'externalProviderCalls': None if any(item['state'] != 'fixture_sealed' for item in calls) else 0,
            'providerRequestCount': None, 'usage': None, 'currency': None,
            'unknownDispatches': [item['callId'] for item in calls if item['state'] in {'dispatched', 'unknown'}],
            'audit': {'enabled': False, 'calls': 0}}, 'ledger': ledger, 'stopsAndDiscoveries': events,
        'host': {'status': 'not_run'}, 'heartbeat': {'status': 'not_run'}}


def rebuild(store: Store, campaign_id: str) -> JsonObject:
    body = facts(store, campaign_id)
    report_id = uid()
    directory = store.path.parent / 'reports' / report_id
    raw = canonical({'reportId': report_id, 'generatedAt': utc(), 'factsHash': request_hash(body), 'facts': body})
    if len(raw) > 16777216 or stored_bytes(store.path.parent) + len(raw) * 3 > 2147483648:
        raise LabError('resource_exhausted', 'report/campaign capacity exceeded; originals preserved')
    directory.mkdir(parents=True, exist_ok=False)
    seal(directory / 'report.json', raw)
    jobs = body['execution']['jobs']
    lines = ['# MCP laboratory report', '', 'Scientific status: **unvalidated**. Independent review: **not performed**.',
        '', f'Campaign: {campaign_id}', f'Facts SHA256: {request_hash(body)}',
        f'As-of database event: {body["asOf"]["eventSeq"]}; snapshot kind: {body["asOf"]["kind"]}; campaign: {body["asOf"]["campaignStatus"]}.',
        'This immutable snapshot excludes later completion/stop events. Rebuild to observe subsequent state.',
        f'Logical fixture calls: {body["models"]["logicalFixtureCalls"]}; external dispatch intents: {body["models"]["externalDispatchIntents"]}.',
        'Provider request count / tokens / currency: missing (null). Third audit disabled, zero calls.',
        'Prediction is separate from C++ computed artifacts. Parameter ranges are assumed exploration domains.',
        'Sensitivity responses and uncertainty propagation: not_run; no confidence interval claimed.', '',
        '| Job | Operation | Execution | Recording | Quality | Scientific |', '|---|---|---|---|---|---|']
    exports = []
    for job in jobs:
        quality = sorted({item['status'] for item in job['qualityResults']}) if job['qualityResults'] is not None else ['missing']
        lines.append(f'| {job["jobId"]} | {job["operation"]} | {job["executionStatus"]} | {job["recordingStatus"]} | {", ".join(quality)} | unvalidated |')
        if job['scenario'] is not None and (job['executionStatus'] != 'succeeded' or 'failed' in quality):
            name = 'failed-' + job['caseId'] + '.json'
            seal(directory / name, canonical(job['scenario']))
            exports.append({'scenarioFile': str(directory / name), 'replayArgv': [sys.executable, '-m', 'tools.mcp_lab', 'replay',
                '--campaign', str(store.path.parent / 'campaign.json'), '--job-id', job['jobId'], '--idempotency-key', 'report-' + job['jobId'], '--json'],
                'replayable': job['executionStatus'] == 'succeeded'})
    lines += ['', 'Stop reason: ' + str(body['campaign']['reason']),
        'Detailed sources, missing values, checks, actual samples, seals and usage evidence: report.json.']
    for item in body['execution']['bundles']:
        for proposal in item['bundle']['unexecutedProposals']:
            lines.append('Unexecuted proposal: run ' + item['runId'] + ', role ' + proposal['role'] + ': ' + proposal['reason'])
    for event in body['stopsAndDiscoveries']:
        if event['type'] in {'batch_completed', 'batch_interrupted'}:
            lines.append('Batch stop: ' + event['entityId'] + ': ' + str(event['bodyJson']['reason']))
    seal(directory / 'report.md', ('\n'.join(lines) + '\n').encode())
    seal(directory / 'failed-scenarios.json', canonical(exports))
    return {'reportId': report_id, 'reportFile': str(directory / 'report.json'),
        'markdownFile': str(directory / 'report.md'), 'factsHash': request_hash(body),
        'asOf': body['asOf'], 'rebuildArgv': [sys.executable, '-m', 'tools.mcp_lab', 'report',
            '--campaign', str(store.path.parent / 'campaign.json'), '--rebuild', '--json'],
        'sha256': sha256(directory / 'report.json'), 'markdownSha256': sha256(directory / 'report.md'),
        'scientificStatus': 'unvalidated'}


def verify_report(store: Store, receipt: JsonObject) -> None:
    from pathlib import Path
    folder = store.path.parent / 'reports' / receipt['reportId']
    for field, digest in [('reportFile', 'sha256'), ('markdownFile', 'markdownSha256')]:
        path = Path(receipt[field])
        if path.is_symlink() or path.resolve().parent != folder.resolve() or sha256(path) != receipt[digest]:
            raise LabError('artifact_corrupt', 'checkpoint report original differs')
