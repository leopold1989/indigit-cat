import json
import os
import time
from datetime import datetime

import anyio

from .batch_models import model_seal, templates, verify_seal
from .batch_state import begin, checkpoint, end, load_checkpoint, request_hash
from .contracts import canonical, parse
from .errors import LabError
from .model_context import generation_context
from .runtime_store import release
from .service_host import endpoint
from .store_types import uid


class Execution:
    def __init__(self, store, batch, lease, descriptor, resuming: bool):
        self.store, self.batch, self.lease = store, batch, lease
        self.descriptor, self.resuming = descriptor, resuming
        self.last_heartbeat = 0.0

    def tick(self) -> None:
        if time.monotonic() - self.last_heartbeat >= 5:
            self.store.heartbeat(self.lease)
            self.last_heartbeat = time.monotonic()
        with self.store.connect() as db:
            campaign = self.store._campaign(db, self.batch['campaignId'])
            self.store._runnable(campaign)
        if time.time() >= datetime.fromisoformat(self.batch['deadlineAt'].replace('Z', '+00:00')).timestamp():
            raise LabError('resource_exhausted', 'original batch wall deadline reached')

    def load(self, stage: str):
        return load_checkpoint(self.store, self.lease.run_id, stage)

    def save(self, stage: str, body):
        self.tick()
        result = checkpoint(self.store, self.lease, stage, body)
        if os.environ.get('MCP_LAB_FAULT_CHECKPOINT') == stage:
            os._exit(86)
        return result

    def model(self, stage: str, context, quota: int):
        self.tick()
        prior = self.load(stage)
        if prior:
            verify_seal(self.store, prior)
            return prior
        return self.save(stage, model_seal(self.store, self.lease, context, quota, tick=self.tick))

    def observe_fault(self, result) -> None:
        pause = False
        with self.store.connect(transaction=True) as db:
            self.store._fence(db, self.lease, time.time())
            observed = db.execute("SELECT 1 FROM events WHERE entityId=? AND type='batch_job_observed'", (result['jobId'],)).fetchone()
            if observed:
                return
            failed = result['executionStatus'] == 'failed'
            db.execute('UPDATE campaigns SET consecutiveFailures=CASE WHEN ? THEN consecutiveFailures+1 ELSE 0 END', (failed,))
            self.store._event(db, result['jobId'], 'batch_job_observed', {'failed': failed})
            if db.execute('SELECT consecutiveFailures FROM campaigns').fetchone()[0] >= 3:
                pause = True
        if pause:
            raise LabError('paused', 'consecutive_failures')


async def stages(execution):
    batch, store = execution.batch, execution.store
    config = json.loads((store.path.parent / 'campaign.json').read_bytes())
    freeze = execution.load('freeze')
    if freeze is None:
        from .oracle_methods import registry
        from .candidate import Candidate
        candidate = Candidate.capture()
        common = {'domainVersion': config['domainVersion'], 'goal': config['purpose'], 'seed': config['seed'],
            'templates': templates(), 'completedReports': []}
        freeze = execution.save('freeze', {'common': common, 'configHash': request_hash(config),
            'candidateId': candidate.digest, 'registry': registry(),
            'backend': 'live' if config['liveEnabled'] else 'fixture',
            'aQuota': (batch['maxCases'] + 1) // 2, 'bQuota': batch['maxCases'] // 2})
    common = freeze['common']
    sealed = {}
    for role, stage, quota in [('A', 'propose-A', freeze['aQuota']), ('B', 'challenge-B', max(1, freeze['bQuota']))]:
        context = generation_context(batch['campaignId'], batch['batchNo'], role, quota, common)
        sealed[role] = execution.model(stage, context, quota)
    execution.save('sealed', sealed)
    from .batch_execution import execute_jobs, assess
    bundle = execution.load('execute')
    if bundle is None:
        bundle = execution.save('execute', await execute_jobs(execution, sealed))
    for role in ('A', 'B'):
        await assess(execution, sealed, bundle, role)
    from .batch_reduction import reduce_failures
    await reduce_failures(execution, bundle)
    report = execution.load('report')
    if report is None:
        from .report import rebuild
        report = execution.save('report', rebuild(store, batch['campaignId']))
    from .report import verify_report
    verify_report(store, report)
    execution.save('end', {'reason': 'finite_batch_exhausted', 'report': report, 'scientificStatus': 'unvalidated'})
    from .batch_reduction import record_discoveries
    record_discoveries(execution, bundle)


def run(store, campaign_id: str, args):
    if type(args.max_cases) is not int or not 1 <= args.max_cases <= 20 or type(args.max_batches) is not int or args.max_batches < 1:
        raise LabError('config_invalid', 'N must be 1..20; M must be a finite positive integer')
    trigger = getattr(args, 'trigger', 'manual')
    if trigger == 'heartbeat' and (args.max_batches != 1 or not args.idempotency_key):
        raise LabError('config_invalid', 'heartbeat requires explicit key and M=1')
    config = parse(args.campaign.read_bytes(), 'campaign-1')
    if args.backend == 'live':
        if not config.data()['liveEnabled']:
            raise LabError('isolation_failed', 'fixture campaign has no registered live preflight; zero external dispatch')
        from .model_preflight import require_preflight_ready
        require_preflight_ready(config, store)
    elif config.data()['liveEnabled']:
        raise LabError('config_invalid', 'live campaign cannot silently substitute fixture backend')
    elif any(config.data()['models'][role]['adapter'] != 'fixture' for role in ('A', 'B')):
        raise LabError('config_invalid', 'fixture backend requires fixture model adapters')
    with store.connect() as db:
        expected_config = store._campaign(db, campaign_id)['configHash']
    if config.sha256 != expected_config:
        raise LabError('idempotency_conflict', 'frozen campaign content changed; create a new explicit campaign')
    unknown = False
    with store.connect(transaction=True) as db:
        unknown = bool(db.execute("SELECT 1 FROM model_calls WHERE state IN ('dispatched','unknown')").fetchone())
        if unknown:
            db.execute("UPDATE campaigns SET status='paused',reason='billing_unknown' WHERE status IN ('ready','running','paused')")
    if unknown:
        raise LabError('billing_unknown', 'unknown dispatch is paused; no automatic reissue')
    checkpoint_id = getattr(args, 'checkpoint', None)
    if checkpoint_id == 'latest':
        with store.connect() as db:
            checkpoint_id = store._campaign(db, campaign_id)['lastCheckpointId']
        if not checkpoint_id:
            raise LabError('config_invalid', 'no checkpoint to resume')
    key = args.idempotency_key or uid()
    payload = {'backend': args.backend, 'maxCases': args.max_cases, 'maxBatches': args.max_batches,
        'trigger': trigger, 'checkpoint': getattr(args, 'checkpoint', None), 'configHash': config.sha256}
    results = []
    for index in range(args.max_batches if checkpoint_id is None else 1):
        batch_key = key if index == 0 else key[:48] + '/' + request_hash(key)[:32] + '/' + str(index)
        batch, lease = begin(store, campaign_id, payload | {'index': index}, batch_key, checkpoint_id)
        if lease is None:
            if batch['state'] == 'completed':
                from .report import facts
                facts(store, campaign_id)
            results.append(batch)
            if batch['state'] == 'skipped_overlap':
                break
            continue
        try:
            with endpoint(store, campaign_id) as descriptor:
                execution = Execution(store, batch, lease, descriptor, checkpoint_id is not None)
                anyio.run(stages, execution)
                end(store, lease, 'completed')
        except (LabError, OSError) as error:
            reason = error.code if isinstance(error, LabError) else 'recording_failed'
            if isinstance(error, LabError) and error.message == 'consecutive_failures':
                reason = error.message
            end(store, lease, 'interrupted', reason)
            raise
        with store.connect() as db:
            results.append(dict(db.execute('SELECT * FROM batches WHERE runId=?', (batch['runId'],)).fetchone()))
            paused = db.execute('SELECT status FROM campaigns').fetchone()[0] == 'paused'
        if paused:
            break
    from .report import verify_report
    for result in results:
        report = load_checkpoint(store, result['runId'], 'report')
        if report is not None:
            verify_report(store, report)
            result['report'] = report
    return {**results[0], 'batches': results, 'idempotencyKey': key, 'scientificStatus': 'unvalidated'}
