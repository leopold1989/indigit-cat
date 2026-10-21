import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

from .errors import LabError
from .guard_wire import strict
from .json_types import JsonObject


@dataclass(frozen=True, slots=True)
class AppendWitness:
    path: Path
    device: int
    inode: int
    offset: int

    @classmethod
    def capture(cls, path: Path) -> 'AppendWitness':
        with path.open('rb') as stream:
            stat = os.fstat(stream.fileno())
            if stat.st_size:
                stream.seek(-1, os.SEEK_END)
                if stream.read(1) != b'\n':
                    raise LabError('billing_unknown', 'canonical append boundary is incomplete')
        return cls(path, stat.st_dev, stat.st_ino, stat.st_size)

    def collect(self, request_id: str, check: Callable[[], None], *, seconds: float = 5) -> tuple[bytes, JsonObject]:
        if re.fullmatch(r'ocx-[0-9a-f]{32}', request_id) is None:
            raise LabError('billing_unknown', 'canonical request identifier invalid')
        marker = re.compile(rb'"requestId"\s*:\s*"' + request_id.encode() + rb'"')
        stop = time.monotonic() + seconds
        position, pending, found = self.offset, b'', []
        while True:
            check()
            with self.path.open('rb') as stream:
                stat = os.fstat(stream.fileno())
                if (stat.st_dev, stat.st_ino) != (self.device, self.inode) or stat.st_size < position:
                    raise LabError('billing_unknown', 'canonical log rotated or truncated')
                if stat.st_size - self.offset > 16777216:
                    raise LabError('resource_exhausted', 'canonical append observation exceeds bound')
                stream.seek(position)
                while block := stream.read(65536):
                    position += len(block)
                    pending += block
                    lines = pending.split(b'\n')
                    pending = lines.pop()
                    for line in lines:
                        if len(line) > 1048576:
                            raise LabError('resource_exhausted', 'canonical row exceeds bound')
                        if marker.search(line):
                            row = strict(line)
                            if row.get('requestId') == request_id:
                                found.append((line + b'\n', row))
                    if len(pending) > 1048576:
                        raise LabError('resource_exhausted', 'canonical partial row exceeds bound')
            if len(found) > 1:
                raise LabError('billing_unknown', 'duplicate canonical request rows')
            if found:
                return found[0]
            if time.monotonic() >= stop:
                raise LabError('billing_unknown', 'own canonical request row not observed')
            time.sleep(.05)


def integer(value) -> bool:
    return type(value) is int and value >= 0


def physical_spend(row: JsonObject) -> JsonObject:
    attempts, spend = row.get('attempts'), row.get('spend')
    if not isinstance(attempts, list) or not attempts or not isinstance(spend, dict):
        raise LabError('billing_unknown', 'canonical attempt or spend scope missing')
    sends = settled = 0
    for attempt in attempts:
        if not isinstance(attempt, dict) or not integer(attempt.get('sendCount')) or not integer(attempt.get('status')):
            raise LabError('billing_unknown', 'canonical physical attempt count unavailable')
        sends += attempt['sendCount']
        settled += attempt['sendCount'] if attempt['status'] >= 100 else 0
    reservation_present = 'reserved' in spend or 'policyVersion' in spend
    if reservation_present and (not integer(spend.get('reserved')) or
            not isinstance(spend.get('policyVersion'), str) or not spend['policyVersion']):
        raise LabError('billing_unknown', 'canonical optional reservation pair is malformed or incomplete')
    charged = max(sends, spend['reserved']) if reservation_present else sends
    if (not all(integer(spend.get(key)) for key in ('sends', 'settled', 'unresolved')) or
            spend['sends'] != sends or spend['settled'] != settled or spend['unresolved'] != max(0, charged - settled)):
        raise LabError('billing_unknown', 'canonical physical spend is incomplete or inconsistent')
    return {'physicalSends': sends, 'settled': settled, 'unresolved': spend['unresolved'], 'spend': spend}


def validate(row: JsonObject, *, role: str, selected_model: str) -> JsonObject:
    provider = {'A': 'openai', 'B': 'deepseek'}[role]
    slug = {'A': 'gpt-6.1-sol', 'B': 'deepseek/deepseek-v4-pro'}[role]
    attempts, spend = row.get('attempts'), row.get('spend')
    if (row.get('provider') != provider or row.get('requestedModel') != slug or
            row.get('status') != 200 or ('logicalRequestId' in row and (not isinstance(row['logicalRequestId'], str) or
            not re.fullmatch(r'[A-Za-z0-9_.:-]{1,64}', row['logicalRequestId']))) or
            not isinstance(attempts, list) or not attempts or not isinstance(spend, dict)):
        raise LabError('identity_unknown', 'canonical route or attempt scope missing or different')
    physical = physical_spend(row)
    sends, settled = physical['physicalSends'], physical['settled']
    for index, attempt in enumerate(attempts):
        if (not isinstance(attempt, dict) or attempt.get('ordinal') != index + 1 or
                attempt.get('provider') != provider or attempt.get('model') != selected_model or
                attempt.get('adapter') != 'openai-responses' or not integer(attempt.get('sendCount')) or
                attempt.get('status') != 200 or attempt.get('recoveryKinds') != [] or
                attempt.get('requestedEffort') != 'high' or attempt.get('effectiveEffort') != 'high' or
                not isinstance(attempt.get('reasoningWireField'), str) or attempt.get('reasoningWireValue') != 'high' or
                attempt.get('locallyAnswered') is True or attempt.get('streamAborted') is True):
            raise LabError('identity_unknown', 'canonical physical attempt identity or effort unavailable')
    reservation_present = 'reserved' in spend or 'policyVersion' in spend
    if sends != 1 or settled != 1 or spend['unresolved'] != 0 or (reservation_present and spend['reserved'] != 1) or len(attempts) != 1:
        raise LabError('billing_unknown', 'additional or unresolved physical generation sends')
    if (row.get('effectiveEffort') != 'high' or row.get('requestedEffort') != 'high' or
            row.get('reasoningWireValue') != 'high' or not isinstance(row.get('reasoningWireField'), str) or
            row.get('model') != selected_model or row.get('resolvedModel', row.get('model')) != selected_model or
            row.get('servedModel') not in (None, selected_model)):
        raise LabError('identity_unknown', 'canonical selected returned model or effort differs')
    usage = row.get('usage')
    if (row.get('usageStatus') != 'reported' or not isinstance(usage, dict) or usage.get('estimated') is True or
            not all(integer(usage.get(key)) for key in ('inputTokens', 'outputTokens', 'totalTokens')) or
            usage['totalTokens'] != usage['inputTokens'] + usage['outputTokens']):
        raise LabError('billing_unknown', 'canonical reported token usage unavailable or inconsistent')
    observed = {key: usage[key] for key in ('inputTokens', 'outputTokens', 'totalTokens')}
    if row.get('cacheProvenance') == 'observed' and integer(usage.get('cachedInputTokens')):
        observed['cachedInputTokens'] = usage['cachedInputTokens']
    return {'provider': provider, 'selectedModel': selected_model, 'returnedModel': row.get('servedModel'),
        'effectiveEffort': 'high', 'effortEvidence': 'gateway adapter-normalized outbound parameter',
        'providerReportedEffort': None, 'physicalSends': sends, 'spend': spend,
        'usage': observed, 'logicalRequestId': row.get('logicalRequestId'), 'requestId': row['requestId'],
        'logicalScopeReason': None if 'logicalRequestId' in row else 'canonical row omits cross-request logical identifier; scope is this observed requestId and its complete attempts',
        'reservationEvidence': 'reported' if reservation_present else 'not present in canonical row; not synthesized'}
