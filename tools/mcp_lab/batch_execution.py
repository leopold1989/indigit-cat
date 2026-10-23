import base64
import json
from uuid import UUID, uuid5

from .batch_models import verify_seal
from .batch_state import load_checkpoint, request_hash
from .contracts import canonical
from .errors import LabError
from .files import sha256
from .model_context import assessment_context


def expanded(store, batch, sealed):
    for receipt in sealed.values():
        verify_seal(store, receipt)
    a, b = sealed['A']['response'], sealed['B']['response']
    cases = list(a['scenarios'])
    allocated_challenges = b['challenges'] if batch['maxCases'] > 1 else []
    for item in allocated_challenges:
        cases.append({'schemaVersion': 'scenario-1', 'campaignId': batch['campaignId'],
            'caseId': str(uuid5(UUID(batch['runId']), item['challengeId'])), 'seed': b['seed'],
            'purpose': item['rationale'], 'sourceBasis': b['sourceBasis'],
            **{key: item[key] for key in ('modelMode', 'powertrain', 'applicableIdentity', 'parameters', 'checks', 'parentCaseIds')},
            'templateId': item.get('templateId') if item['modelMode'] == 'dynamic' else
                item.get('templateId', item['modelMode'] + '-' + item['powertrain'])})
    if len(cases) > batch['maxCases'] or len({case['caseId'] for case in cases}) != len(cases):
        raise LabError('schema_invalid', 'combined case quota/identity conflict; no truncation')
    for case in cases:
        store.parse(canonical(case), 'scenario-1')
    return cases


async def execute_jobs(execution, sealed):
    from .client import call, connected, wait_job
    cases = expanded(execution.store, execution.batch, sealed)
    jobs = []
    async with connected(execution.descriptor, 'operator') as client:
        for index, case in enumerate(cases):
            from .batch_origins import bind_case
            role = 'A' if index < len(sealed['A']['response']['scenarios']) else 'B'
            bind_case(execution, case, {'role': role, 'modelCallIds': [sealed[role]['callId']],
                'backend': sealed[role]['backend'], 'kind': 'generated_input'})
            stage = 'execute-' + str(index)
            prior = execution.load(stage + '-submitted')
            if prior is None:
                execution.tick()
                submitted = await call(client, 'submit_case', {'campaignId': execution.batch['campaignId'],
                    'idempotencyKey': 'batch:' + execution.lease.run_id + ':' + case['caseId'], 'scenario': case})
                prior = execution.save(stage + '-submitted', {'jobId': submitted['jobId'], 'caseId': case['caseId']})
            result = await wait_job(client, prior['jobId'], execution.tick)
            if result['executionStatus'] == 'interrupted':
                if not execution.resuming:
                    raise LabError('interrupted', 'job interrupted; explicit resume required')
                from .work_limits import allowance
                with execution.store.connect() as db:
                    if allowance(db, execution.lease.run_id) == 0:
                        raise LabError('resource_exhausted', 'interrupted retry cannot exceed original batch quota')
                execution.store.resume_interrupted(prior['jobId'])
                result = await wait_job(client, prior['jobId'], execution.tick)
            prior_complete = execution.load(stage + '-completed')
            if prior_complete is None:
                execution.save(stage + '-completed', result)
            elif prior_complete != result:
                raise LabError('artifact_corrupt', 'completed job changed after checkpoint')
            refs = []
            if result['executionStatus'] == 'succeeded':
                for artifact_id in result['artifactIds']:
                    page = await call(client, 'get_artifact', {'jobId': prior['jobId'], 'artifactId': artifact_id,
                        'offset': 0, 'limit': 1})
                    reference = {'artifactId': artifact_id, 'sha256': page['sha256']}
                    if page['mediaType'] == 'text/csv':
                        refs.insert(0, reference)
                    else:
                        refs.append(reference)
            jobs.append({**prior, **result, 'artifactRefs': refs})
            execution.observe_fault(result)
    return {'jobs': jobs, 'generationSealHashes': {role: request_hash(value) for role, value in sealed.items()},
        'scientificStatus': 'unvalidated', 'predictions': None, 'predictionReason': 'models propose inputs only; predictions not supplied',
        'executionAllocation': {'A': (execution.batch['maxCases'] + 1) // 2, 'B': execution.batch['maxCases'] // 2},
        'unexecutedProposals': [{'role': 'B', 'callId': sealed['B']['callId'],
            'proposals': sealed['B']['response']['challenges'], 'reason': 'N=1 frozen B execution quota is zero; proposal retained'}]
            if execution.batch['maxCases'] == 1 else []}


async def assess(execution, sealed, bundle, role: str):
    from .client import call, connected
    stage = 'assess-' + role
    context = assessment_context(execution.batch['campaignId'], execution.batch['batchNo'], role, bundle,
        {key: request_hash(value) for key, value in sealed.items()})
    receipt = execution.model(stage, context, execution.batch['maxCases'])
    async with connected(execution.descriptor, role) as client:
        for index, item in enumerate(bundle['jobs']):
            if item['executionStatus'] == 'succeeded':
                submission_stage = stage + '-submit-' + str(index)
                if execution.load(submission_stage) is None:
                    execution.tick()
                    result = await call(client, 'submit_assessment', {'jobId': item['jobId'], 'role': role,
                        'assessment': receipt['response']})
                    execution.save(submission_stage, result)
    return receipt
