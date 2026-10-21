from pathlib import Path
from contextlib import nullcontext

from .contracts import canonical
from .errors import LabError
from .files import seal
from .guard_frames import frames
from .guard_schema import MESSAGE, REASONING, RESPONSE, event_schema, validate
from .guard_secret import SecretScan
from .guard_wire import digest
from .json_types import JsonObject

CONTROL_KEYS = frozenset({'recipient', 'recipient_name', 'arguments', 'input',
                         'call_id', 'name', 'tool_calls'})


def plain_prelude(value) -> bool:
    match value:
        case dict():
            return not value.keys() & (CONTROL_KEYS | {'text', 'delta', 'content', 'summary', 'output'}) and all(
                plain_prelude(item) for item in value.values())
        case list():
            return all(plain_prelude(item) for item in value)
        case _:
            return True


def eligible(event: JsonObject) -> bool:
    kind = event.get('type')
    if not isinstance(kind, str):
        return False
    if kind in {'response.output_item.added', 'response.output_item.done'}:
        item = event.get('item')
        if not isinstance(item, dict) or item.keys() & CONTROL_KEYS:
            return False
        match item.get('type'):
            case 'message':
                fields = MESSAGE['properties']
            case 'reasoning':
                fields = REASONING['properties']
            case _:
                return False
        known = {key: value for key, value in item.items() if key in fields}
        try:
            validate(event | {'item': known}, event_schema(kind))
        except LabError:
            return False
        return True
    try:
        validate(event, event_schema(kind))
        return True
    except LabError:
        if kind in {'codex.rate_limits', 'codex.response.metadata'}:
            return plain_prelude(event)
        response = event.get('response')
        if kind != 'response.created' or not isinstance(response, dict) or response.get('output') != []:
            return False
        known = {key: value for key, value in response.items() if key in RESPONSE['properties']}
        try:
            validate(event | {'response': known}, event_schema(kind))
        except LabError:
            return False
        return True


def inspect(raw: bytes, private: tuple[bytes, ...], check=lambda: None) -> JsonObject:
    scanner = SecretScan(private, check=check)
    scanner.raw(raw)
    count = 0
    for value in frames(raw):
        check()
        if value.event is not None:
            scanner.event(value.event)
            count += 1
            if not eligible(value.event):
                raise LabError('isolation_failed', 'rejected_capture_protocol_ineligible')
    return {'completeForAlreadyReadBuffer': True, 'raw': True, 'decodedKeysAndValues': True,
        'separateWireOrderStreams': True, 'indexedTextChannels': True,
        'eventsChecked': count, 'decodedBytesAndState': scanner.decoded_bytes + scanner.state_bytes}


def capture(scanner, *, check, binding, eof_observed: bool, authority=None) -> None:
    observations = scanner.observations
    status = {'policyVersion': 'rejected-capture-1', 'status': 'suppressed', 'reason': 'ineligible_rejection'}
    if observations is not None:
        observations['rejectedCapture'] = status
    try:
        if (scanner.failure is None or scanner.trigger is None or scanner.rejected_directory is None or
                'firstRejectedEvent' not in observations):
            return
        if scanner.failure.message == 'secret_reflection' or not eligible(scanner.trigger):
            return
        raw = bytes(scanner.raw)
        checked = inspect(raw, scanner.private, check)
        check()
        end = scanner.offset
        prefix = raw[:end]
        trigger = observations['firstRejectedEvent']
        if digest(prefix[trigger['byteOffset']:end]) != trigger['eventBlockSha256']:
            raise LabError('artifact_corrupt', 'rejected prefix trigger offset/hash mismatch')
        manifest = {'policyVersion': 'rejected-capture-1', 'trigger': trigger,
            'firstError': {'code': scanner.failure.code, 'message': scanner.failure.message},
            'admissionRejected': True, 'releasedBodyBytes': 0, 'stopReason': 'admission_rejected',
            'prefixStart': 0, 'prefixEnd': end, 'prefixSha256': digest(prefix),
            'alreadyReadBytes': len(raw), 'alreadyReadSha256': digest(raw),
            'tailStart': end, 'tailEnd': len(raw), 'eofObserved': eof_observed, 'secretCheck': checked}
        inspect(prefix, scanner.private, check)
        publication = {}
        with authority(publication) if authority is not None else nullcontext(binding()) as identity:
            manifest['binding'] = identity
            manifest['completionRequiresLedgerEvent'] = 'guard_rejected_capture' if authority is not None else None
            encoded = canonical(manifest)
            publication.update(prefixSha256=digest(prefix), manifestSha256=digest(encoded))
            private_check = SecretScan(scanner.private, check=check)
            private_check.raw(encoded)
            private_check.event(manifest)
            check()
            directory = Path(scanner.rejected_directory)
            seal(directory / 'provider-rejected-prefix.sse', prefix)
            check()
            if authority is None and binding() != identity:
                raise LabError('stale_fence', 'rejected capture binding changed before manifest publication')
            seal(directory / 'rejected-capture.json', encoded)
        status.update(status='captured', reason=None, prefixSha256=digest(prefix))
    except (LabError, OSError) as error:
        status['reason'] = error.message if isinstance(error, LabError) and error.message in {
            'secret_reflection', 'rejected_capture_protocol_ineligible'} else (
                error.code if isinstance(error, LabError) else 'recording_failed')
        status['completeOriginalPublished'] = False
