import time

import win32api

from .candidate import ROOT, Candidate
from .contracts import canonical
from .errors import LabError
from .examples_build import scenario
from .files import seal, sha256
from .host_auth import credential
from .host_config import NAME, TOOLS, verify_configuration
from .host_origin import isolation_overrides, require_project
from .host_list import configuration_list
from .live_launch import environment
from .model_isolation import fixed_cli
from .native_rpc import NativeRpc
from .service_host import endpoint
from .store_types import uid


def arguments():
    cli, identity = fixed_cli()
    values = isolation_overrides() | {'features.apps': 'false',
        'features.plugins': 'false', 'features.respect_system_proxy': 'false',
        'features.system_proxy_fallback': 'false', 'features.mcp_2026_07_28': 'true'}
    argv = [str(cli), '-C', str(ROOT)]
    for key, value in values.items():
        argv += ['-c', key + '=' + value]
    return argv, identity


def tool(rpc, thread_id: str, name: str, arguments):
    if name not in TOOLS:
        raise LabError('auth_forbidden', 'host tool is outside registered seven-tool catalog')
    result = rpc.request('mcpServer/tool/call', {'server': NAME, 'threadId': thread_id,
                        'tool': name, 'arguments': arguments})
    value = result.get('structuredContent')
    if result.get('isError') or not isinstance(value, dict) or value.get('ok') is not True:
        raise LabError('host_incompatible', 'native MCP tool returned an error; RPC original retained')
    return value['result']


def wait_job(rpc, thread_id: str, job_id: str):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        value = tool(rpc, thread_id, 'get_job', {'jobId': job_id})
        if value['executionStatus'] not in {'queued', 'running'}:
            if value['executionStatus'] != 'succeeded':
                raise LabError('solver_failed', 'host native solver/replay did not succeed')
            return value
        time.sleep(.05)
    raise LabError('deadline_exceeded', 'host MCP job did not finish within 30 seconds')


def verify(store, campaign_id: str):
    config_receipt = verify_configuration(store, campaign_id)
    candidate = Candidate.capture()
    receipt_id = uid()
    directory = store.path.parent / 'host-verification' / receipt_id
    directory.mkdir(parents=True, exist_ok=False)
    argv, identity = arguments()
    with store.connect(transaction=True) as db:
        store._event(db, campaign_id, 'host_verify_intent', {'receiptId': receipt_id,
            'candidateId': candidate.digest, 'configHash': config_receipt['afterHash'],
            'fixedCliSha256': identity['sha256'], 'generationRequested': False})
    result = {'receiptId': receipt_id, 'candidateId': candidate.digest, 'host': 'codex',
              'configReceiptId': config_receipt['receiptId'], 'directory': str(directory)}
    try:
        with endpoint(store, campaign_id, required_port=8765) as descriptor:
            token, acl = credential(descriptor)
            env = environment() | {'VEHICLE_LAB_MCP_TOKEN': token}
            result['nativeConfigList'] = configuration_list(argv, directory)
            def tick():
                with store.connect() as db:
                    store._runnable(store._campaign(db, campaign_id))
            with NativeRpc(argv + ['app-server'], directory / 'stdio', env, tick,
                           private=(token.encode(),), wall_s=75) as rpc:
                rpc.request('initialize', {'clientInfo': {'name': 'vehicle_lab_req029_host', 'version': '1'},
                                          'capabilities': {'experimentalApi': True}})
                rpc.send({'method': 'initialized'})
                proof = rpc.request('config/read', {'cwd': str(ROOT), 'includeLayers': True})
                seal(directory / 'project-origin.json', canonical(proof))
                require_project(proof)
                started = rpc.request('thread/start', {'cwd': str(ROOT), 'ephemeral': True,
                    'approvalPolicy': 'never', 'sandbox': 'read-only'})
                thread_id = started['thread']['id']
                startup_deadline = time.monotonic() + 20
                while True:
                    listed = rpc.request('mcpServerStatus/list', {'serverName': NAME, 'threadId': thread_id})
                    servers = listed['data']
                    pending = (len(servers) == 1 and servers[0]['name'] == NAME and
                               servers[0].get('runtimeStatus') in {'notStarted', 'starting'})
                    if not pending or time.monotonic() >= startup_deadline:
                        break
                    time.sleep(.05)
                if (len(servers) != 1 or servers[0]['name'] != NAME or
                        set(servers[0]['tools']) != set(TOOLS) or servers[0].get('toolsError') or
                        servers[0].get('runtimeStatus') != 'connected'):
                    raise LabError('host_incompatible', 'native thread has not connected the exact seven tools')
                capabilities = tool(rpc, thread_id, 'capabilities', {})
                if (capabilities['backendId'] != descriptor['backendId'] or
                        capabilities['activeCampaignId'] != campaign_id or capabilities['candidateId'] != candidate.digest):
                    raise LabError('backend_campaign_mismatch', 'native host capabilities do not match active Backend')
                data = scenario('extended')
                data.update(caseId=uid(), campaignId=campaign_id)
                data['parameters']['durationS'].update(value=.02, range=[.02, .02])
                data['parameters']['durationS']['sensitivity']['levels'] = [.02]
                submitted = tool(rpc, thread_id, 'submit_case', {'campaignId': campaign_id,
                    'idempotencyKey': 'host-verify/' + receipt_id, 'scenario': data})
                completed = wait_job(rpc, thread_id, submitted['jobId'])
                replay = tool(rpc, thread_id, 'replay_case', {'jobId': submitted['jobId'],
                    'idempotencyKey': 'host-replay/' + receipt_id})
                replayed = wait_job(rpc, thread_id, replay['jobId'])
                result.update(threadId=thread_id, backendId=descriptor['backendId'],
                    actualProtocolVersion=capabilities['actualProtocolVersion'], exactTools=list(TOOLS),
                    submit=submitted, completed=completed, replay=replay, replayed=replayed, acl=acl,
                    modelTurnsRequested=0, cloudPhysicalSends=None, scientificStatus='unvalidated')
            if not rpc.receipt['complete']:
                raise LabError('process_exit_unconfirmed', 'native host evidence did not close completely')
            result.update(verified=True, projectOrigin=proof, nativeProcessComplete=True)
        result['artifacts'] = {p.relative_to(directory).as_posix(): sha256(p)
                               for p in directory.rglob('*') if p.is_file()}
        seal(directory / 'host-result.json', canonical(result))
        with store.connect(transaction=True) as db:
            store._event(db, campaign_id, 'host_mcp_verified', result)
        return result
    except (LabError, OSError, KeyError, ValueError, win32api.error) as error:
        result.update(verified=False, error={'code': error.code if isinstance(error, LabError) else 'host_incompatible',
                      'message': error.message if isinstance(error, LabError) else 'host control artifact shape failed'})
        seal(directory / 'host-result.json', canonical(result))
        raise LabError(result['error']['code'], result['error']['message']) from None
