#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -s execute_http_packet.py NEW_PARENT_GRANT.json
"""Ten remaining cases; unchanged OwnedJob launch/cleanup, no retries."""
from __future__ import annotations
from pathlib import Path
import hashlib
import json
import os
import site
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from scope_preflight import UNITS, read_scope

ROOT = Path('C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench')
BASE = Path(__file__).resolve().parent
DEADLINE = datetime.fromisoformat('2026-11-03T13:14:37.158+00:00')


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if Path.cwd().resolve() != ROOT or sys.version_info[:3] != (3, 12, 6) or site.ENABLE_USER_SITE or not sys.dont_write_bytecode:
        raise SystemExit('Fixed Python -B -s and ROOT cwd required')
    if len(sys.argv) != 2:
        raise SystemExit('A NEW parent lease/binding receipt is required')
    packet_path = BASE / 'http-command-packet.json'
    packet, grant = read_scope(packet_path, Path(sys.argv[1]))
    unit = grant['nativeUnitProof']
    for label in UNITS:
        if digest(Path(unit[label]['path'])) != unit[label]['sha256']:
            raise SystemExit('Native unit evidence hash changed')
    formatter = json.loads(Path(unit['format']['path']).read_bytes())
    if (formatter.get('continuousFormatterParityPassed') is not True or formatter.get('formatCases') != 12
            or formatter.get('manifestCases') != 12 or formatter.get('replayCases') != 12
            or formatter.get('manualDynamicQtParity') is not True
            or not Path(unit['session']['path']).read_text(encoding='utf-8').startswith('PASS workbench.session\n')):
        raise SystemExit('Corrected native format/session proof is incomplete')
    for label in ('strict_json', 'canonical_optional', 'uint64_exact'):
        if not Path(unit[label]['path']).read_text(encoding='utf-8').startswith('[PASS] ' + label + ' '):
            raise SystemExit('Fresh focused native unit proof incomplete: ' + label)
    review = packet['sourceIndependentReview']
    if digest(Path(review['path'])) != review['sha256']:
        raise SystemExit('Independent source review bytes changed')
    # Parent binds exact reviewed source/build/unit/DLL bytes before a grant.
    for binding in [*packet['bindings'], *grant['qualifiedBindings'], *unit.values(), review, packet['qualifiedWorkerZeroPolicyProof']['binding']]:
        path = Path(binding['path'])
        if (str(path.resolve(strict=True)).casefold() != binding['canonicalPath'].casefold()
                or digest(path) != binding['sha256']):
            raise SystemExit('Canonical path/hash changed: ' + str(path))
    worker = Path(grant['qualifiedWorker']['path'])
    if digest(worker) != grant['qualifiedWorker']['sha256']:
        raise SystemExit('Qualified native worker changed')
    output = Path(grant['outputRoot']).resolve()
    if output != Path(packet['proposedOutputRoot']).resolve() or output.exists():
        raise SystemExit('Fresh explicitly registered short output root required')
    lease_deadline = min(DEADLINE, datetime.fromisoformat(grant['deadlineUtc'].replace('Z', '+00:00')),
                         datetime.now(timezone.utc) + timedelta(seconds=packet['batchWallS']))
    if (lease_deadline - datetime.now(timezone.utc)).total_seconds() <= 30:
        raise SystemExit('No remaining lease time after cleanup reserve')
    sys.path.insert(0, str(ROOT))
    os.environ['PYTHONNOUSERSITE'] = '1'
    from tools.workbench_service.__main__ import configure_runtime
    configure_runtime(Path(packet['runtimeSite']))
    from tools import three_qa as qa
    import win32job
    if qa.drive_mappings() != packet['driveMappings']:
        raise SystemExit('Registered borrowed aliases changed; never remap')
    output.mkdir(parents=True)
    environment = dict(os.environ, **packet['environment'], VEHICLE_WORKER_BINARY=str(worker),
                       WB_EXPORT_OWNED_RUNTIME='registered-owned-job',
                       WB_EXPORT_PACKET=str(packet_path), WB_EXPORT_GRANT=str(Path(sys.argv[1]).resolve()))
    records = []
    for command in packet['commands']:
        read_scope(packet_path, Path(sys.argv[1]))
        remaining = (lease_deadline - datetime.now(timezone.utc)).total_seconds() - 30
        if remaining <= 0:
            raise SystemExit('Lease exhausted; no next scenario or retry')
        case = output / command['outputTag']
        environment['WB_HTTP_EVIDENCE'] = str(case)
        record = {'scenario': command['scenario'], 'argv': command['argv'], 'cwd': str(ROOT),
            'leaseId': grant['leaseId'], 'startedUtc': datetime.now(timezone.utc).isoformat(),
            'nativeChildrenBudget': command['nativeChildren'], 'cleanupConfirmed': False}
        try:
          with (output / (command['scenario'] + '.stdout')).open('xb') as out, (output / (command['scenario'] + '.stderr')).open('xb') as err:
            with qa.OwnedJob() as job:
                limits = win32job.QueryInformationJobObject(int(job.handle), win32job.JobObjectExtendedLimitInformation)
                limits['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
                limits['JobMemoryLimit'] = 2147483648
                win32job.SetInformationJobObject(int(job.handle), win32job.JobObjectExtendedLimitInformation, limits)
                actual = win32job.QueryInformationJobObject(int(job.handle), win32job.JobObjectExtendedLimitInformation)
                if actual['JobMemoryLimit'] != 2147483648:
                    raise qa.QaError('Required 2GiB Job limit not applied')
                with subprocess.Popen(command['argv'], cwd=ROOT, env=environment, stdout=out, stderr=err,
                        creationflags=subprocess.CREATE_NO_WINDOW | 0x4) as child:
                    record.update(pid=child.pid, birthFileTime100ns=qa.process_creation(int(child._handle)))
                    job.attach(child)
                    record['assignedBeforeResume'] = True
                    try:
                        record['exitCode'] = child.wait(timeout=min(command['outerWallS'], remaining))
                    except subprocess.TimeoutExpired:
                        record['timedOut'] = True
                        job.stop()
                        record['exitCode'] = child.wait(timeout=5)
                    record['unexpectedDescendants'] = job.settle()
                    if record['unexpectedDescendants']:
                        job.stop()
                    record['activeAfterCleanup'] = job.active()
                    record['cleanupConfirmed'] = child.returncode is not None and job.active() == 0
                    record['peakJobMemoryBytes'] = win32job.QueryInformationJobObject(int(job.handle), win32job.JobObjectExtendedLimitInformation)['PeakJobMemoryUsed']
        except (OSError, RuntimeError) as failure:
            record['failure'] = str(failure)
        finally:
            record['endedUtc'] = datetime.now(timezone.utc).isoformat()
            (output / (command['scenario'] + '.process.json')).write_text(json.dumps(record, indent=2), encoding='utf-8')
            records.append(record)
            (output / 'batch.json').write_text(json.dumps({'commands': records, 'automaticRetry': False}, indent=2), encoding='utf-8')
        if record.get('exitCode') != 0 or record.get('timedOut') or not record['cleanupConfirmed'] or record.get('unexpectedDescendants'):
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
