import json
import time

import anyio

from .artifact_access import get_job
from .errors import LabError
from .service_identity import active_service


def base_status(store, campaign_id: str):
    with store.connect() as db:
        campaign = store._campaign(db, campaign_id)
        jobs = [dict(row) for row in db.execute('SELECT jobId,caseId,state,cancelRequested,activeAttemptId,recordHash FROM jobs WHERE campaignId=?', (campaign_id,))]
        return {'campaignId': campaign_id, 'status': campaign['status'], 'reason': campaign['reason'],
            'jobs': jobs, 'scientificStatus': 'unvalidated'}


def status(store, campaign_id: str):
    result = store.status(campaign_id)
    with store.connect() as db:
        campaign = store._campaign(db, campaign_id)
        batches = [dict(row) for row in db.execute('SELECT * FROM batches ORDER BY batchNo')]
        lease = db.execute("SELECT * FROM leases WHERE resource='batch'").fetchone()
        result.update(activeRunId=lease['runId'] if lease and lease['ownerId'] else None,
            checkpointId=campaign['lastCheckpointId'], batches=batches,
            modelCalls=[dict(row) for row in db.execute('SELECT callId,role,stage,state,batchNo FROM model_calls')],
            attempts=db.execute('SELECT count(*) FROM attempts').fetchone()[0])
    descriptor = active_service(store)
    result['service'] = {k: descriptor[k] for k in ('backendId', 'serviceNonce', 'port', 'candidateId')} if descriptor else None
    return result


def stop(store, campaign_id: str, scope: str, job_id: str | None, wait_s: float):
    if not 0 <= wait_s <= 30 or (scope == 'job') != (job_id is not None):
        raise LabError('config_invalid', 'stop job requires job-id; wait-s must be 0..30')
    descriptor = active_service(store)
    if scope == 'job':
        from .runtime_cli import scoped_job
        scoped_job(store, campaign_id, job_id)
        targets = [job_id]
    else:
        with store.connect(transaction=True) as db:
            targets = [row[0] for row in db.execute("SELECT jobId FROM jobs WHERE state IN ('queued','running')")]
            if scope == 'campaign':
                db.execute("UPDATE campaigns SET status='stopping',reason='explicit_stop',cancelRequested=1")
                db.execute("UPDATE batches SET state='stopped' WHERE state IN ('running','paused','interrupted')")
                store._event(db, campaign_id, 'campaign_stop_requested', {})
            elif scope == 'service' and db.execute("SELECT 1 FROM batches WHERE state='running'").fetchone():
                db.execute("UPDATE campaigns SET status='paused',reason='interrupted' WHERE status='running'")
                store._event(db, campaign_id, 'service_interrupted_batch', {})
    for target in targets:
        store.cancel(target)
    if scope == 'service' and descriptor:
        with store.connect(transaction=True) as db:
            store._event(db, descriptor['backendId'], 'service_stop_requested', {'scope': scope})
    deadline = time.monotonic() + wait_s
    while True:
        jobs = [get_job(store, target) for target in targets]
        confirmed = all(item['stage'] == 'terminal' for item in jobs)
        if scope == 'service':
            confirmed = confirmed and active_service(store) is None
        if confirmed:
            if scope == 'campaign':
                with store.connect(transaction=True) as db:
                    db.execute("UPDATE campaigns SET status='stopped',reason='explicit_stop'")
            return {'scope': scope, 'terminalConfirmed': True, 'jobs': jobs, 'serviceStopped': scope == 'service'}
        if time.monotonic() >= deadline:
            raise LabError('process_exit_unconfirmed', 'stop persisted; cancellation/shutdown not confirmed before wait deadline')
        time.sleep(.05)


def replay(store, campaign_id: str, job_id: str, key: str):
    from .client import call, connected, wait_job
    from .service_host import endpoint
    async def run(descriptor):
        async with connected(descriptor, 'operator') as client:
            submitted = await call(client, 'replay_case', {'jobId': job_id, 'idempotencyKey': key})
            result = await wait_job(client, submitted['jobId'])
            if result['executionStatus'] != 'succeeded':
                raise LabError('replay_mismatch', result['reason'] or result['executionStatus'])
            return {'ok': True, **submitted, **result}
    with endpoint(store, campaign_id) as descriptor:
        return anyio.run(run, descriptor)
