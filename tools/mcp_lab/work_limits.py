import hashlib
import json
import time
from datetime import datetime

from .errors import LabError
from .store_types import utc


def bind_intent(store, db, job_id: str, key: str) -> None:
    if key.startswith('batch:'):
        parts = key.split(':')
        batch = db.execute('SELECT * FROM batches WHERE runId=?', (parts[1],)).fetchone()
        lease = db.execute("SELECT * FROM leases WHERE resource='batch'").fetchone()
        if not batch or batch['state'] != 'running' or not lease or lease['runId'] != batch['runId'] or not lease['ownerId']:
            raise LabError('stale_fence', 'batch work needs its active persisted intent')
        if time.time() > lease['leaseUntil']:
            raise LabError('stale_fence', 'batch work lease expired')
        scope = batch['runId']
        bound = db.execute("SELECT count(*) FROM events WHERE type='work_bound' AND json_extract(bodyJson,'$.scope')=?", (scope,)).fetchone()[0]
        if bound >= batch['maxCases']:
            raise LabError('resource_exhausted', 'batch admission quota exhausted')
        original = db.execute('SELECT caseId,inputHash,inputJson,operation FROM jobs WHERE jobId=?', (job_id,)).fetchone()
        if original['operation'] == 'replay_case':
            replay_input = json.loads(original['inputJson'])
            original = db.execute('SELECT caseId,inputHash FROM jobs WHERE jobId=?', (replay_input['sourceJobId'],)).fetchone()
        origin_row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='case_generation_origin'", (original['caseId'],)).fetchone()
        if not origin_row:
            raise LabError('identity_mismatch', 'batch case lacks frozen generation origin')
        origin = json.loads(origin_row[0])
        if origin['runId'] != scope or origin['inputHash'] != original['inputHash']:
            raise LabError('identity_mismatch', 'batch origin differs from input/intent')
        intent = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='batch_intent' ORDER BY seq DESC LIMIT 1",
                            (scope,)).fetchone()
        backend = origin.get('backend')
        terminal = {'live': 'settled', 'fixture': 'fixture_sealed'}.get(backend)
        role = origin.get('role')
        call_ids = origin.get('modelCallIds')
        if (terminal is None or not intent or json.loads(intent[0]).get('backend') != backend or
                role not in {'A', 'B'} or not isinstance(call_ids, list) or not call_ids or
                any(not isinstance(item, str) for item in call_ids) or len(set(call_ids)) != len(call_ids)):
            raise LabError('identity_mismatch', 'generation backend/role/calls differ from frozen batch intent')
        for call_id in call_ids:
            call = db.execute('SELECT * FROM model_calls WHERE callId=?', (call_id,)).fetchone()
            if (not call or call['campaignId'] != batch['campaignId'] or call['batchNo'] != batch['batchNo'] or
                    call['role'] != role or call['stage'] != ('propose' if role == 'A' else 'challenge') or
                    call['state'] != terminal or not call['responseHash']):
                raise LabError('identity_mismatch', 'generation call is unavailable or mismatched')
            if backend == 'live':
                settlement = db.execute("SELECT * FROM budget_ledger WHERE callId=? AND kind='settlement'",
                                        (call_id,)).fetchone()
                if (not settlement or settlement['receiptHash'] != call['responseHash'] or
                        hashlib.sha256(settlement['unitsJson']).hexdigest() != call['usageHash']):
                    raise LabError('identity_mismatch', 'live generation lacks its bound settlement receipt')
    else:
        active = db.execute("SELECT runId FROM batches WHERE state IN ('running','interrupted','paused')").fetchone()
        if active:
            raise LabError('paused', 'manual work cannot enter an unfinished batch')
        scope = 'manual'
    store._event(db, job_id, 'work_bound', {'scope': scope})


def scope_for(db, job_id: str) -> str:
    row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='work_bound' ORDER BY seq DESC LIMIT 1", (job_id,)).fetchone()
    return json.loads(row[0])['scope'] if row else 'manual'


def allowance(db, scope: str) -> int:
    batch = db.execute('SELECT * FROM batches WHERE runId=?', (scope,)).fetchone()
    reservations = db.execute("SELECT utc FROM events WHERE entityId=? AND type='solver_work_reserved' ORDER BY seq", (scope,)).fetchall()
    ceiling = batch['maxCases'] if batch else 20
    start = batch['startedAt'] if batch else reservations[0]['utc'] if reservations else utc()
    deadline = datetime.fromisoformat(start.replace('Z', '+00:00')).timestamp() + 1800
    if batch and batch['state'] != 'running':
        return 0
    return max(0, ceiling - len(reservations)) if time.time() < deadline else 0


def reserve_claim(store, db, job_id: str, attempt_id: str) -> None:
    scope = scope_for(db, job_id)
    if allowance(db, scope) == 0:
        raise LabError('resource_exhausted', 'persisted work intent exhausted: attempts or 1800 seconds')
    store._event(db, scope, 'solver_work_reserved', {'attemptId': attempt_id, 'jobId': job_id})


class WorkLimit:
    def __init__(self, store, run_id: str):
        self.store = store

    def remaining(self) -> int:
        with self.store.connect() as db:
            return allowance(db, 'manual')
