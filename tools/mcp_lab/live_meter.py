import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

from .errors import LabError
from .current_routes import adapter as route_adapter, effort as route_effort
from .current_routes import effort_contract, provider as route_provider
from .current_routes import resolved_models, slug as route_slug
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


def _effort_ok(scope: JsonObject, role: str, contract: str) -> bool:
    expected = route_effort(role)
    if scope.get('requestedEffort') != expected:
        return False
    if contract == 'requested-only':
        for key in ('effectiveEffort', 'reasoningWireValue'):
            if scope.get(key) is not None and scope[key] != expected:
                return False
        return True
    return (scope.get('effectiveEffort') == expected and
            isinstance(scope.get('reasoningWireField'), str) and
            scope.get('reasoningWireValue') == expected)


def validate(row: JsonObject, *, role: str, selected_model: str) -> JsonObject:
    provider = route_provider(role)
    slug = route_slug(role)
    adapter = route_adapter(role)
    contract = effort_contract(role)
    allowed_models = resolved_models(role)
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
                attempt.get('adapter') != adapter or not integer(attempt.get('sendCount')) or
                attempt.get('status') != 200 or attempt.get('recoveryKinds') != [] or
                not _effort_ok(attempt, role, contract) or
                attempt.get('locallyAnswered') is True or attempt.get('streamAborted') is True):
            raise LabError('identity_unknown', 'canonical physical attempt identity or effort unavailable')
    reservation_present = 'reserved' in spend or 'policyVersion' in spend
    if sends != 1 or settled != 1 or spend['unresolved'] != 0 or (reservation_present and spend['reserved'] != 1) or len(attempts) != 1:
        raise LabError('billing_unknown', 'additional or unresolved physical generation sends')
    if (not _effort_ok(row, role, contract) or
            row.get('model') != selected_model or
            row.get('resolvedModel', row.get('model')) not in allowed_models or
            row.get('servedModel') not in (None, *allowed_models)):
        raise LabError('identity_unknown', 'canonical selected returned model or effort differs')
    usage = row.get('usage')
    if (row.get('usageStatus') != 'reported' or not isinstance(usage, dict) or usage.get('estimated') is True or
            not all(integer(usage.get(key)) for key in ('inputTokens', 'outputTokens'))):
        raise LabError('billing_unknown', 'canonical reported token usage unavailable or inconsistent')
    total = usage.get('totalTokens')
    if total is None:
        total = row.get('totalTokens')
    if total is None:
        for attempt in attempts:
            if isinstance(attempt, dict) and integer(attempt.get('totalTokens')):
                total = attempt['totalTokens']
                break
    if not integer(total) or total != usage['inputTokens'] + usage['outputTokens']:
        raise LabError('billing_unknown', 'canonical reported token usage unavailable or inconsistent')
    observed = {'inputTokens': usage['inputTokens'], 'outputTokens': usage['outputTokens'], 'totalTokens': total}
    if row.get('cacheProvenance') == 'observed' and integer(usage.get('cachedInputTokens')):
        observed['cachedInputTokens'] = usage['cachedInputTokens']
    effective = row.get('effectiveEffort') if contract == 'requested-and-effective' else None
    evidence = ('gateway adapter-normalized outbound parameter' if contract == 'requested-and-effective'
                else 'provider reports no effective or wire effort; only the requested effort is observable')
    return {'provider': provider, 'selectedModel': selected_model, 'returnedModel': row.get('servedModel'),
        'effectiveEffort': effective, 'effortEvidence': evidence,
        'providerReportedEffort': None, 'physicalSends': sends, 'spend': spend,
        'usage': observed, 'logicalRequestId': row.get('logicalRequestId'), 'requestId': row['requestId'],
        'logicalScopeReason': None if 'logicalRequestId' in row else 'canonical row omits cross-request logical identifier; scope is this observed requestId and its complete attempts',
        'reservationEvidence': 'reported' if reservation_present else 'not present in canonical row; not synthesized'}
