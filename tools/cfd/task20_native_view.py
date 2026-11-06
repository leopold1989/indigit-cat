"""Final native kernel counters through the original host's read-only WSL view.

No helper is launched after S3. Unsupported proxy identity/scope coverage stays
unknown; file contents alone never manufacture authorization or historical exit.
"""
from __future__ import annotations

import os
import math
from pathlib import Path
import time

from tools.cfd.contracts import ContractError, Record, strict_json
from tools.cfd.task20_protocol import Deadline


def _counter(raw: str, name: str) -> int:
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 20:
        raise ContractError('QualityOrResourceIncomplete', '', 'Invalid native kernel counter: ' + name)
    value = int(raw)
    if value > 0xffffffffffffffff:
        raise ContractError('QualityOrResourceIncomplete', '', 'Native kernel counter exceeds uint64: ' + name)
    return value


def _counters(raw: str, name: str, required: tuple[str, ...]) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) != 2 or fields[0] in result:
            raise ContractError('QualityOrResourceIncomplete', '', 'Malformed or duplicate native kernel counter: ' + name)
        _counter(fields[1], name + '/' + fields[0])
        result[fields[0]] = fields[1]
    if any(key not in result for key in required):
        raise ContractError('QualityOrResourceIncomplete', '', 'Missing required native kernel counter: ' + name)
    return result


def checked_final_metrics(native: Record) -> Record:
    """Validate resource evidence only; this does not establish its provenance."""
    scope = native.get('scopeCoverage')
    if (native.get('allActorsFinal') is not True or not isinstance(scope, dict)
            or scope.get('allNativeTransportAndUnitActors') is not True
            or scope.get('nativePayloadMonotone') is not True or scope.get('missing')):
        raise ContractError('QualityOrResourceIncomplete', '', 'Actual final native actor scope coverage incomplete')
    for key, kinds in {'cpu_s': (int, float), 'positiveOutput_bytes': (int,),
                       'peakMemory_bytes': (int,), 'solverCalls': (int,)}.items():
        metric = native.get(key)
        try:
            valid = type(metric) in kinds and math.isfinite(metric) and metric >= 0
        except OverflowError:
            valid = False
        if not valid:
            raise ContractError('QualityOrResourceIncomplete', '', 'Unknown final native metric: ' + key)
    if native['solverCalls'] > 1:
        raise ContractError('QualityOrResourceIncomplete', '', 'Native single solver slot exceeded')
    return native


def final_native_usage(originals: Record, deadline: Deadline) -> Record:
    payload = originals.get('protectedPayload')
    if not isinstance(payload, dict) or not isinstance(payload.get('scopeCoverage'), dict):
        raise ContractError('QualityOrResourceIncomplete', '', 'Actual all-native scope/positive history originals unavailable')
    scope = payload['scopeCoverage']
    if (scope.get('allNativeTransportAndUnitActors') is not True
            or scope.get('nativePayloadMonotone') is not True or scope.get('missing')):
        raise ContractError('QualityOrResourceIncomplete', '', 'Native actor or all-writer positive-history coverage is incomplete')
    target = originals['finalCounterTarget']
    group = target['group']
    if os.name != 'nt' or not group.startswith('/sys/fs/cgroup/cfdr2') or not group.endswith('.slice'):
        raise ContractError('RuntimeBlocked', '', 'Registered original native kernel observation view unavailable')
    base = Path(r'\\wsl.localhost\Ubuntu-24.04')
    def read(relative: str) -> str:
        deadline.remaining(time.monotonic())
        path = base / relative.lstrip('/')
        try:
            with path.open('rb') as stream:
                raw = stream.read(65537)
        except FileNotFoundError as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native kernel original missing: ' + relative) from exc
        if len(raw) > 65536:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native kernel original exceeds bounded read')
        try:
            return raw.decode('ascii').strip()
        except UnicodeDecodeError as exc:
            raise ContractError('QualityOrResourceIncomplete', '', 'Native kernel original is not ASCII') from exc
    directory = base / group.lstrip('/')

    def require_original() -> None:
        if read('/proc/sys/kernel/random/boot_id') != target['bootId']:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native boot changed during final observation')
        try:
            inode = directory.stat().st_ino
        except FileNotFoundError as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native cgroup disappeared') from exc
        if inode != target['inode']:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native proxy does not preserve original cgroup identity')

    def require_empty() -> None:
        events = _counters(read(group + '/cgroup.events'), 'cgroup.events', ('populated',))
        populated = _counter(events['populated'], 'cgroup.events/populated')
        if populated not in (0, 1):
            raise ContractError('QualityOrResourceIncomplete', '', 'Invalid native populated state')
        if populated != 0 or read(group + '/cgroup.procs'):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native aggregate still has actors')

    require_original()
    require_empty()
    cpu = _counters(read(group + '/cpu.stat'), 'cpu.stat', ('usage_usec',))
    memory_events = _counters(read(group + '/memory.events'), 'memory.events', ('oom', 'oom_kill'))
    if any(_counter(memory_events[key], 'memory.events/' + key) for key in ('oom', 'oom_kill')):
        raise ContractError('StageFailure', '', 'Actual native OOM counters forbid completion')
    cpu_s = _counter(cpu['usage_usec'], 'cpu.stat/usage_usec') / 1_000_000
    peak = _counter(read(group + '/memory.peak'), 'memory.peak')
    require_empty()
    require_original()
    return checked_final_metrics({'cpu_s': cpu_s, 'peakMemory_bytes': peak,
        'positiveOutput_bytes': payload['positiveOutput_bytes'], 'solverCalls': payload['solverCalls'],
        'scopeCoverage': payload['scopeCoverage'], 'allActorsFinal': True,
        'kernelOriginals': {'cpu': cpu, 'memoryEvents': memory_events, 'target': target},
        'readAt_s': time.monotonic()})
