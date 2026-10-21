import hashlib

from .errors import LabError

KNOWN = frozenset('''error thread/started thread/status/changed thread/readState/changed
thread/archived thread/deleted thread/unarchived thread/closed thread/reverted skills/changed
thread/name/updated thread/attachment/updated thread/goal/updated thread/prediction/updated
thread/goal/cleared thread/queue/changed project/changed thread/project/updated
thread/environment/connected thread/environment/disconnected thread/settings/updated
thread/tokenUsage/updated turn/started hook/started turn/completed hook/completed
turn/diff/updated turn/plan/updated item/started item/autoApprovalReview/started
item/autoApprovalReview/completed autoApprovalReview/strictReviewRequired item/completed
item/agentMessage/delta item/plan/delta command/exec/outputDelta process/outputDelta
process/exited item/commandExecution/outputDelta item/commandExecution/terminalInteraction
item/fileChange/outputDelta item/fileChange/patchUpdated serverRequest/resolved
item/mcpToolCall/progress mcpServer/oauthLogin/completed mcpServer/startupStatus/updated
mcpServer/event/stream/notification account/updated account/gatewayOAuth/changed
account/rateLimits/updated app/list/updated remoteControl/status/changed
externalAgentConfig/import/progress externalAgentConfig/import/completed fs/changed
item/reasoning/summaryTextDelta item/reasoning/summaryPartAdded item/reasoning/textDelta
thread/compacted model/rerouted model/verification modelProvider/authRecoveryStarted
modelProvider/authRecoveryCompleted turn/moderationMetadata model/safetyBuffering/updated
warning guardianWarning deprecationNotice configWarning fuzzyFileSearch/sessionUpdated
fuzzyFileSearch/sessionCompleted thread/realtime/started thread/realtime/itemAdded
thread/realtime/item/started thread/realtime/item/transcript/delta thread/realtime/item/completed
thread/realtime/transcript/delta thread/realtime/transcript/done thread/realtime/outputAudio/delta
thread/realtime/sdp thread/realtime/error thread/realtime/closed windows/worldWritableWarning
windowsSandbox/setupCompleted account/login/completed'''.split())


def projection(message):
    method = message['method']
    result = {'method': method if isinstance(method, str) and method in KNOWN else None,
        'methodType': type(method).__name__, 'methodLength': len(method) if isinstance(method, str) else None,
        'methodSha256': hashlib.sha256(method.encode('utf8')).hexdigest() if isinstance(method, str) else None,
        'registeredName': isinstance(method, str) and method in KNOWN,
        'serverRequest': 'id' in message, 'paramsRetained': False}
    if method == 'remoteControl/status/changed':
        params = message.get('params')
        result['remoteControlDisabled'] = (isinstance(params, dict) and params.get('status') == 'disabled'
            and {'installationId', 'serverName', 'status'} <= params.keys()
            and params.keys() <= {'installationId', 'serverName', 'status', 'environmentId'}
            and all(isinstance(params[key], str) for key in ('installationId', 'serverName'))
            and (params.get('environmentId') is None or isinstance(params['environmentId'], str)))
    return result


def require_control(record) -> None:
    if record.get('method') == 'remoteControl/status/changed' and record.get('remoteControlDisabled') is not True:
        raise LabError('host_incompatible', 'native remote-control status is not closed and disabled')
