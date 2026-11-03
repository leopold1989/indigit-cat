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
        if type(metric) not in kinds or not math.isfinite(metric) or metric < 0:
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
        raise ContractError('QualityOrResourceIncomplete', '', 'Initial/inspection native transport actor coverage is incomplete')
    target = originals['finalCounterTarget']
    group = target['group']
    if os.name != 'nt' or not group.startswith('/sys/fs/cgroup/cfdr2') or not group.endswith('.slice'):
        raise ContractError('RuntimeBlocked', '', 'Registered original native kernel observation view unavailable')
    base = Path(r'\\wsl.localhost\Ubuntu-24.04')
    def read(relative: str) -> str:
        deadline.remaining(time.monotonic())
        path = base / relative.lstrip('/')
        with path.open('rb') as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native kernel original exceeds bounded read')
        return raw.decode('ascii').strip()
    if read('/proc/sys/kernel/random/boot_id') != target['bootId']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native boot changed before final observation')
    directory = base / group.lstrip('/')
    if directory.stat().st_ino != target['inode']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native proxy does not preserve original cgroup identity')
    events = dict(line.split() for line in read(group + '/cgroup.events').splitlines())
    if events.get('populated') != '0' or read(group + '/cgroup.procs'):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native aggregate still has actors')
    cpu = dict(line.split() for line in read(group + '/cpu.stat').splitlines())
    memory_events = dict(line.split() for line in read(group + '/memory.events').splitlines())
    if any(int(memory_events.get(key, '0')) for key in ('oom', 'oom_kill')):
        raise ContractError('StageFailure', '', 'Actual native OOM counters forbid completion')
    return checked_final_metrics({'cpu_s': int(cpu['usage_usec']) / 1_000_000,
        'peakMemory_bytes': int(read(group + '/memory.peak')),
        'positiveOutput_bytes': payload['positiveOutput_bytes'], 'solverCalls': payload['solverCalls'],
        'scopeCoverage': payload['scopeCoverage'], 'allActorsFinal': True,
        'kernelOriginals': {'cpu': cpu, 'memoryEvents': memory_events, 'target': target},
        'readAt_s': time.monotonic()})
