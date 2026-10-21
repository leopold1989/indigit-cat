import hashlib
import json
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .contracts import canonical
from .errors import LabError
from .files import seal, sha256
from .service_identity import alive, current_identity
from .store_types import Lease, uid, utc


def request_hash(payload) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


def load_checkpoint(store, run_id: str, stage: str):
    with store.connect() as db:
        row = db.execute('SELECT * FROM checkpoints WHERE runId=? AND stage=?', (run_id, stage)).fetchone()
    if row is None:
        return None
    ref = json.loads(row['artifactRefs'])
    path = store.path.parent / ref['relativeName']
    expected = store.path.parent / 'batches' / run_id
    if path.is_symlink() or path.resolve().parent != expected.resolve() or sha256(path) != row['contentHash']:
        raise LabError('artifact_corrupt', 'checkpoint original hash/path mismatch')
    return json.loads(path.read_bytes())


def checkpoint(store, lease: Lease, stage: str, body):
    prior = load_checkpoint(store, lease.run_id, stage)
    if prior is not None:
        if request_hash(prior) != request_hash(body):
            raise LabError('idempotency_conflict', 'checkpoint content differs')
        return prior
    checkpoint_id = uid()
    folder = store.path.parent / 'batches' / lease.run_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (checkpoint_id + '.json')
    raw = canonical(body)
    seal(path, raw)
    with store.connect(transaction=True) as db:
        store._fence(db, lease, time.time())
        campaign = db.execute('SELECT * FROM campaigns').fetchone()
        store._runnable(campaign)
        db.execute('INSERT INTO checkpoints VALUES(?,?,?,?,?,?,?)', (checkpoint_id, lease.run_id, stage,
            request_hash(body), canonical({'relativeName': path.relative_to(store.path.parent).as_posix()}), campaign['generation'], utc()))
        db.execute('UPDATE batches SET checkpointId=? WHERE runId=?', (checkpoint_id, lease.run_id))
        db.execute('UPDATE campaigns SET lastCheckpointId=?', (checkpoint_id,))
        store._event(db, lease.run_id, 'checkpoint', {'stage': stage, 'checkpointId': checkpoint_id})
    return body


def begin(store, campaign_id: str, payload, key: str, checkpoint_id: str | None = None):
    if not re.fullmatch(r'[\x21-\x7e]{1,128}', key):
        raise LabError('config_invalid', 'idempotency key must be printable ASCII 1..128')
    digest = request_hash(payload)
    with store.connect(transaction=True) as db:
        prior = db.execute("SELECT * FROM operations WHERE campaignId=? AND operation=? AND idempotencyKey=?",
            (campaign_id, 'resume' if checkpoint_id else 'run-batch', key)).fetchone()
        if prior:
            if prior['payloadHash'] != digest:
                raise LabError('idempotency_conflict', 'batch key changed N/M/backend/content/checkpoint')
            batch = db.execute('SELECT * FROM batches WHERE runId=?', (prior['resultId'],)).fetchone()
            if batch['state'] == 'completed':
                return dict(batch), None
        campaign = store._campaign(db, campaign_id)
        if db.execute("SELECT 1 FROM model_calls WHERE state IN ('dispatched','unknown')").fetchone():
            raise LabError('billing_unknown', 'unknown dispatch cannot be repeated')
        resume_batch = None
        if checkpoint_id:
            row = db.execute('SELECT runId FROM checkpoints WHERE checkpointId=?', (checkpoint_id,)).fetchone()
            if not row:
                raise LabError('config_invalid', 'checkpoint not found')
            resume_batch = db.execute('SELECT * FROM batches WHERE runId=?', (row[0],)).fetchone()
            intent = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='batch_intent' ORDER BY seq LIMIT 1",
                (resume_batch['runId'],)).fetchone()
            if not intent or json.loads(intent[0]).get('backend') != payload['backend']:
                raise LabError('idempotency_conflict', 'resume must retain the frozen backend')
            if resume_batch['maxCases'] != payload['maxCases'] or resume_batch['maxBatches'] != payload['maxBatches']:
                raise LabError('idempotency_conflict', 'resume must retain frozen N/M')
        occupied = db.execute("SELECT * FROM leases WHERE resource='batch'").fetchone()
        if occupied and occupied['ownerId']:
            owner = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='batch_owner' ORDER BY seq DESC LIMIT 1", (occupied['runId'],)).fetchone()
            if owner and alive(json.loads(owner[0])['identity']):
                return {'runId': occupied['runId'], 'state': 'skipped_overlap', 'workStarted': False}, None
            if not resume_batch:
                raise LabError('paused', 'orphaned batch requires explicit resume/reconciliation')
            if resume_batch['runId'] != occupied['runId']:
                raise LabError('paused', 'another unfinished batch owns the lease')
            db.execute("UPDATE leases SET ownerId=NULL WHERE resource='batch'")
        if campaign['status'] == 'paused' and checkpoint_id and campaign['reason'] in {'interrupted', 'recording_failed', 'consecutive_failures', 'no_new_failure'}:
            db.execute("UPDATE campaigns SET status='ready',reason=NULL WHERE campaignId=?", (campaign_id,))
            campaign = store._campaign(db, campaign_id)
        store._runnable(campaign)
        unfinished = db.execute("SELECT * FROM batches WHERE state IN ('running','paused','interrupted')").fetchone()
        if unfinished and (not resume_batch or unfinished['runId'] != resume_batch['runId']):
            raise LabError('paused', 'unfinished batch requires explicit resume')
        if resume_batch and resume_batch['state'] in {'stopped', 'failed'}:
            raise LabError('paused', 'terminal batch cannot resume')
        run_id = resume_batch['runId'] if resume_batch else uid()
        fence = occupied['fence'] + 1 if occupied else 1
        owner_id, boot_id = uid(), uid()
        stamp = time.time()
        db.execute("INSERT INTO leases VALUES('batch',?,?,?,?,?,?) ON CONFLICT(resource) DO UPDATE SET ownerId=excluded.ownerId,runId=excluded.runId,fence=excluded.fence,leaseUntil=excluded.leaseUntil,heartbeatAt=excluded.heartbeatAt,bootId=excluded.bootId",
            (owner_id, run_id, fence, stamp + 30, stamp, boot_id))
        if not resume_batch:
            batch_no = db.execute('SELECT coalesce(max(batchNo),0)+1 FROM batches').fetchone()[0]
            deadline = (datetime.now(UTC) + timedelta(seconds=1800)).isoformat().replace('+00:00', 'Z')
            db.execute('INSERT INTO batches VALUES(?,?,?,?,?,?,?,?,?,NULL)', (run_id, campaign_id, batch_no, uid(), 'running',
                payload['maxCases'], payload['maxBatches'], utc(), deadline))
            store._event(db, run_id, 'batch_intent', payload)
        else:
            if datetime.fromisoformat(resume_batch['deadlineAt'].replace('Z', '+00:00')).timestamp() <= stamp:
                raise LabError('resource_exhausted', 'original batch deadline exhausted; no restart reset')
            db.execute("UPDATE batches SET state='running' WHERE runId=?", (run_id,))
        if not prior:
            db.execute('INSERT INTO operations VALUES(?,?,?,?,?,?)', (uid(), campaign_id, 'resume' if checkpoint_id else 'run-batch', key, digest, run_id))
        db.execute("UPDATE campaigns SET status='running' WHERE campaignId=?", (campaign_id,))
        store._event(db, run_id, 'batch_owner', {'identity': current_identity(), 'ownerId': owner_id, 'fence': fence})
        batch = dict(db.execute('SELECT * FROM batches WHERE runId=?', (run_id,)).fetchone())
        return batch, Lease('batch', owner_id, run_id, fence, boot_id)


def end(store, lease: Lease, state: str, reason: str | None = None) -> None:
    with store.connect(transaction=True) as db:
        store._fence(db, lease, time.time())
        campaign = db.execute('SELECT * FROM campaigns').fetchone()
        if campaign['cancelRequested'] or campaign['status'] in {'stopping', 'stopped'}:
            state = 'stopped'
        db.execute('UPDATE batches SET state=? WHERE runId=?', (state, lease.run_id))
        if campaign['status'] in {'ready', 'running'}:
            db.execute('UPDATE campaigns SET status=?,reason=?', ('ready' if state == 'completed' else 'paused', None if state == 'completed' else reason))
        db.execute("UPDATE leases SET ownerId=NULL,runId=NULL,leaseUntil=NULL WHERE resource='batch'")
        store._event(db, lease.run_id, 'batch_' + state, {'reason': reason or ('finite_batch_exhausted' if state == 'completed' else state)})
