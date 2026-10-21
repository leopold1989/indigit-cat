import copy
import json
import time
from uuid import UUID, uuid5

from .client import call, connected, wait_job
from .contracts import canonical
from .errors import LabError
from .examples_build import scenario


def signatures(store, item):
    with store.connect() as db:
        data = db.execute('SELECT * FROM jobs WHERE jobId=?', (item['jobId'],)).fetchone()
    original = json.loads(data['inputJson'])
    prefix = original['modelMode'] + '|' + original['powertrain'] + '|'
    if item['executionStatus'] == 'failed':
        return [prefix + 'execution|' + item['error']['code']]
    return [prefix + check['checkId'] + '|quality_failed' for check in item['qualityResults'] if check['status'] == 'failed']


async def reduce_failures(execution, bundle):
    if execution.load('reduce') is not None:
        return
    from .work_limits import allowance
    lineage = []
    failed_inputs = sum(bool(signatures(execution.store, item)) for item in bundle['jobs'])
    async with connected(execution.descriptor, 'operator') as client:
        for item in bundle['jobs']:
            expected = signatures(execution.store, item)
            if not expected:
                continue
            with execution.store.connect() as db:
                original = json.loads(db.execute('SELECT inputJson FROM jobs WHERE jobId=?', (item['jobId'],)).fetchone()[0])
            baseline = scenario(original['modelMode'], original['powertrain'], original['templateId'])
            best = original
            for field in sorted(best['parameters']):
                with execution.store.connect() as db:
                    remaining = allowance(db, execution.lease.run_id)
                if remaining == 0 or len(lineage) >= 10:
                    break
                parameter = best['parameters'][field]
                if parameter['provenance'] != 'assumed' or parameter['value'] is None:
                    continue
                value = (parameter['value'] + baseline['parameters'][field]['value']) / 2
                if value == parameter['value']:
                    continue
                candidate = copy.deepcopy(best)
                candidate.update(caseId=str(uuid5(UUID(execution.lease.run_id), 'reduce/' + item['jobId'] + '/' + field)),
                    parentCaseIds=[best['caseId']])
                candidate['parameters'][field].update(value=value, range=[value, value])
                candidate['parameters'][field]['sensitivity']['levels'] = [value]
                try:
                    execution.store.parse(canonical(candidate), 'scenario-1')
                except LabError:
                    continue
                stage = 'reduce-' + candidate['caseId']
                from .batch_origins import bind_case, origin_for
                origin = origin_for(execution.store, original['caseId'])
                bind_case(execution, candidate, {'role': origin['role'], 'modelCallIds': origin['modelCallIds'],
                    'backend': origin['backend'], 'kind': 'deterministic_reduction'})
                submission = execution.load(stage + '-submitted')
                if submission is None:
                    execution.tick()
                    submission = await call(client, 'submit_case', {'campaignId': execution.batch['campaignId'],
                        'idempotencyKey': 'batch:' + execution.lease.run_id + ':' + candidate['caseId'], 'scenario': candidate})
                    execution.save(stage + '-submitted', submission)
                result = await wait_job(client, submission['jobId'], execution.tick)
                kept = signatures(execution.store, result) == expected
                detail = {'jobId': submission['jobId'], 'parentCaseId': best['caseId'], 'field': field,
                    'value': value, 'failurePreserved': kept, 'signatures': expected}
                execution.save(stage + '-completed', detail)
                lineage.append(detail)
                if kept:
                    best = candidate
    execution.save('reduce', {'attempts': lineage, 'limit': 10, 'scope': execution.lease.run_id,
        'reason': 'reduction_completed' if lineage else 'not_run_no_failed_signature' if failed_inputs == 0 else 'not_run_batch_quota_exhausted'})


def record_discoveries(execution, bundle) -> None:
    failures = sorted({value for item in bundle['jobs'] for value in signatures(execution.store, item)})
    with execution.store.connect(transaction=True) as db:
        execution.store._fence(db, execution.lease, time.time())
        if db.execute("SELECT 1 FROM events WHERE entityId=? AND type='batch_discoveries'", (execution.lease.run_id,)).fetchone():
            return
        known = {value for row in db.execute("SELECT bodyJson FROM events WHERE type='batch_discoveries'")
            for value in json.loads(row[0])['signatures']}
        fresh = sorted(set(failures) - known)
        execution.store._event(db, execution.lease.run_id, 'batch_discoveries', {'signatures': failures, 'newSignatures': fresh})
        db.execute('UPDATE campaigns SET noNewBatches=CASE WHEN ? THEN 0 ELSE noNewBatches+1 END', (bool(fresh),))
        if db.execute('SELECT noNewBatches FROM campaigns').fetchone()[0] >= 3:
            db.execute("UPDATE campaigns SET status='paused',reason='no_new_failure' WHERE status IN ('ready','running')")
