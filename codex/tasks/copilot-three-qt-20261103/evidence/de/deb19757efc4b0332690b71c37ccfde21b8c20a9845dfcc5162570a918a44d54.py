#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -s execute_packet.py --packet-sha256 SHA --new-grant-label LABEL --parent-grant NEW_GRANT.json
"""One owned native attempt; fresh parent grant/current lease required before side effects."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import site
from pathlib import Path
import shutil
import subprocess
import sys
from native_scope import LABEL, read_authorization

BASE = Path(__file__).resolve().parent
ROOT = Path('C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench')


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet-sha256', required=True)
    parser.add_argument('--new-grant-label', required=True)
    parser.add_argument('--parent-grant', required=True, type=Path)
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT or sys.version_info[:3] != (3,12,6) or not sys.dont_write_bytecode or site.ENABLE_USER_SITE:
        raise SystemExit('Explicit ROOT cwd and fixed Python3.12.6 -B -s required')
    packet_path = BASE / 'native-build-unit.packet.json'
    if digest(packet_path) != args.packet_sha256:
        raise SystemExit('Packet hash differs from the new grant')
    if args.new_grant_label != LABEL:
        raise SystemExit('Exact NEW native parent grant label required')
    packet, grant = read_authorization(packet_path, args.parent_grant)
    if digest(Path(__file__)) != packet['executorSha256']:
        raise SystemExit('Executor source changed after preflight')
    deadline = min(datetime.fromisoformat(packet['deadlineUtc'].replace('Z', '+00:00')),
                   datetime.fromisoformat(grant['deadlineUtc'].replace('Z', '+00:00')))
    if datetime.now(timezone.utc) >= deadline or not args.new_grant_label.strip():
        raise SystemExit('Retained deadline expired or fresh grant label absent')
    sys.path.insert(0,str(ROOT))
    from tools.workbench_service.__main__ import configure_runtime
    configure_runtime(Path(packet['runtimeSite']))
    from tools import three_qa as qa
    import win32job
    if qa.drive_mappings() != packet['driveMappings'] or Path(packet['buildRoot']).exists():
        raise SystemExit('Borrowed drive/build freshness precondition changed')
    for item in packet['bindings']:
        if (Path(item['path']).resolve(strict=True) != Path(item['canonicalPath'])
                or digest(Path(item['path'])) != item['sha256']):
            raise SystemExit('Native/tool/Python binding changed: ' + item['path'])
    for item in packet['nativeSourceBindings']:
        if digest(ROOT/item['path']) != item['sha256']:
            raise SystemExit('Native source changed before configure: ' + item['path'])
    temp_root = Path(packet['tempRoot'])
    temp_parent = (ROOT / '.omo/tmp').resolve()
    temp_resolved = temp_root.resolve()
    expected_temp = ROOT / '.omo/tmp/native-signed-zero-20261103T063030Z'
    if (not temp_root.is_absolute() or temp_root != expected_temp or
            temp_parent != ROOT.resolve() / '.omo/tmp' or
            temp_resolved.parent != temp_parent or not temp_resolved.is_relative_to(temp_parent) or
            os.path.lexists(temp_root)):
        raise SystemExit('Owned temporary path is redirected, outside ROOT/.omo/tmp, or already exists')
    if any(packet['environment'].get(key) != str(temp_root) for key in ('TEMP', 'TMP', 'TMPDIR')):
        raise SystemExit('All child temporary variables must bind the exact owned temp root')
    output = BASE / 'new-grant-attempt-001'
    output.mkdir()
    environment = dict(os.environ, **packet['environment'])
    temp_root.mkdir(parents=True, exist_ok=False)
    created_identity = (temp_root.stat().st_dev, temp_root.stat().st_ino)
    temp_receipt_path = output / 'temp-root.receipt.json'
    temp_receipt = {'path':str(temp_root),'resolvedPath':str(temp_resolved),'resolvedParent':str(temp_parent),
        'absentBeforeCreate':True,'created':True,'createdIdentity':created_identity,
        'childEnvironment':{key:environment[key] for key in ('TEMP','TMP','TMPDIR')},
        'allJobsConfirmedExited':False,'fixturesArchived':False,'removed':False,'cleanupConfirmed':False}
    temp_receipt_path.write_text(json.dumps(temp_receipt,indent=2),encoding='utf-8')
    records, failure = [], None
    started = datetime.now(timezone.utc).isoformat()
    try:
        for command in packet['commands']:
            label, argv, cap = command['label'], command['argv'], command['capS']
            remaining = (deadline - datetime.now(timezone.utc)).total_seconds() - packet['cleanupReserveS']
            if remaining <= 0:
                failure = {'step':label,'error':'Retained hard deadline expired; no command started'}
                break
            cap = min(cap, remaining)
            record = {'label':label,'argv':argv,'cwd':str(ROOT),'timeoutSeconds':cap,
                'grantLabel':args.new_grant_label,'packetSha256':args.packet_sha256,
                'startedUtc':datetime.now(timezone.utc).isoformat(),'pid':None,'creationFileTime':None}
            print(json.dumps({'starting':label,'capS':cap}),flush=True)
            try:
                with (output/(label+'.stdout')).open('xb') as out, (output/(label+'.stderr')).open('xb') as err:
                    with qa.OwnedJob() as job:
                        limits = win32job.QueryInformationJobObject(int(job.handle),win32job.JobObjectExtendedLimitInformation)
                        limits['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
                        limits['JobMemoryLimit'] = packet['jobMemoryBytes']
                        win32job.SetInformationJobObject(int(job.handle),win32job.JobObjectExtendedLimitInformation,limits)
                        observed = win32job.QueryInformationJobObject(int(job.handle),win32job.JobObjectExtendedLimitInformation)
                        record['jobMemoryBytes'] = observed['JobMemoryLimit']
                        if record['jobMemoryBytes'] != packet['jobMemoryBytes']:
                            raise qa.QaError('Required existing memory cap was not applied')
                        with subprocess.Popen(argv,cwd=ROOT,env=environment,stdout=out,stderr=err,
                                creationflags=subprocess.CREATE_NO_WINDOW | 0x4) as child:
                            record['pid'] = str(child.pid)
                            record['creationFileTime'] = qa.process_creation(int(child._handle))
                            job.attach(child)
                            record['assignedBeforeResume'] = True
                            try:
                                record['exitCode'] = child.wait(timeout=cap)
                            except subprocess.TimeoutExpired:
                                record['timedOut'] = True
                                job.stop()
                                record['exitCode'] = child.wait(timeout=5)
                            record['activeAtRootExit'] = job.active()
                            record['unexpectedActiveDescendants'] = job.settle()
                            if record['unexpectedActiveDescendants']:
                                job.stop()
                            record['ownedJobActiveAfterCleanup'] = job.active()
                            record['cleanupConfirmed'] = child.returncode is not None and job.active() == 0
                            record['birthFileTime100ns'] = job.birth(child)
                            record['peakJobMemoryBytes'] = win32job.QueryInformationJobObject(int(job.handle),win32job.JobObjectExtendedLimitInformation)['PeakJobMemoryUsed']
                if record['exitCode'] != 0 or record.get('timedOut') or record['unexpectedActiveDescendants']:
                    raise qa.QaError('One-attempt command failed: ' + label)
                if label == 'worker-signed-zero-v2':
                    worker_root = Path(packet['environment']['VEHICLE_WORKER_EVIDENCE'])
                    peer_receipts = sorted(worker_root.rglob('process.json'))
                    summaries = sorted(worker_root.rglob('snapshot-zero-sign.json'))
                    test_ids = sorted(worker_root.rglob('test-id.txt'))
                    if len(peer_receipts) != 3 or len(summaries) != 1 or len(test_ids) != 1:
                        raise qa.QaError('Expected exactly one selected test, three worker receipts and one signed-zero proof')
                    observed_peers = [json.loads(path.read_bytes()) for path in peer_receipts]
                    summary = json.loads(summaries[0].read_bytes())
                    worker_hash = digest(Path(packet['buildRoot'])/'vehicle_workbench_worker.exe')
                    if (test_ids[0].read_text().strip() != command['exactTest'] or
                            summary['nativeWorkers'] != 3 or summary['batchesAcknowledged'] != 6 or
                            any(p['exitCode'] != 0 or not p['rootExitConfirmed'] or not p['readerStopped'] or p['binarySha256'] != worker_hash for p in observed_peers)):
                        raise qa.QaError('Selected worker count, ACK or exit/hash qualification failed')
                    if any(len(list(worker_root.rglob(pattern))) != 6 for pattern in ('batch-*.NB','batch-*.S','batch-*.samples.json')):
                        raise qa.QaError('Six original native P/NB/S batch artifacts required')
                    record.update(observedNativeWorkers=3,batchesAcknowledged=6,workerProof=str(summaries[0]),
                        workerProofSha256=digest(summaries[0]),workerProcessReceipts=[str(path) for path in peer_receipts])
                for item in packet['nativeSourceBindings']:
                    if digest(ROOT/item['path']) != item['sha256']:
                        raise qa.QaError('Frozen native source changed: ' + item['path'])
            except (OSError, RuntimeError) as error:
                failure = {'step':label,'error':str(error)}
                record['failure'] = failure
            finally:
                record['endedUtc'] = datetime.now(timezone.utc).isoformat()
                (output/(label+'.receipt.json')).write_text(json.dumps(record,indent=2),encoding='utf-8')
                records.append(record)
            if failure:
                break
    finally:
        temp_receipt['allJobsConfirmedExited'] = all(r.get('cleanupConfirmed',False) and r.get('ownedJobActiveAfterCleanup') == 0 for r in records)
        try:
            if not temp_receipt['allJobsConfirmedExited']:
                raise qa.QaError('Owned temporary directory retained: job exit not confirmed')
            if (temp_root.resolve() != temp_resolved or temp_root.is_symlink() or temp_root.is_junction() or
                    (temp_root.stat().st_dev,temp_root.stat().st_ino) != created_identity):
                raise qa.QaError('Owned temporary directory identity changed; retain without copying or deleting')
            archive = output / 'temp-fixtures'
            shutil.copytree(temp_root,archive)
            preserved = []
            for source in sorted(temp_root.rglob('*')):
                if source.is_file():
                    saved = archive / source.relative_to(temp_root)
                    if digest(source) != digest(saved):
                        raise qa.QaError('Temporary fixture preservation mismatch: ' + str(source))
                    preserved.append({'path':str(saved.relative_to(output)),'sha256':digest(saved),'bytes':saved.stat().st_size})
            temp_receipt.update(fixturesArchived=True,archive=str(archive),files=preserved)
            resolved_delete = temp_root.resolve()
            if (resolved_delete.parent != temp_parent or resolved_delete != temp_resolved or
                    not resolved_delete.is_relative_to(temp_parent) or temp_root.is_symlink() or temp_root.is_junction() or
                    (temp_root.stat().st_dev,temp_root.stat().st_ino) != created_identity):
                raise qa.QaError('Resolved deletion target changed; preserve directory without deleting')
            shutil.rmtree(temp_root)
            temp_receipt['removed'] = not os.path.lexists(temp_root)
            temp_receipt['cleanupConfirmed'] = temp_receipt['removed']
        except (OSError, RuntimeError) as error:
            temp_receipt['error'] = str(error)
            if failure is None:
                failure = {'step':'owned-temp-cleanup','error':str(error)}
        temp_receipt['endedUtc'] = datetime.now(timezone.utc).isoformat()
        temp_receipt['existsAfterCleanup'] = os.path.lexists(temp_root)
        temp_receipt_path.write_text(json.dumps(temp_receipt,indent=2),encoding='utf-8')
        readback = json.loads(temp_receipt_path.read_bytes())
        cleanup_readback = {'receipt':str(temp_receipt_path),'sha256':digest(temp_receipt_path),
            'readbackMatches':readback == json.loads(json.dumps(temp_receipt)),
            'rootAbsentAtReadback':not os.path.lexists(temp_root),'cleanupConfirmed':readback['cleanupConfirmed']}
        (output/'temp-root.readback.json').write_text(json.dumps(cleanup_readback,indent=2),encoding='utf-8')
        if not (cleanup_readback['readbackMatches'] and cleanup_readback['rootAbsentAtReadback'] and cleanup_readback['cleanupConfirmed']):
            if failure is None:
                failure = {'step':'owned-temp-cleanup','error':'Owned temp cleanup/readback incomplete'}
    build = Path(packet['buildRoot'])
    binaries = [{'path':str(p),'sha256':digest(p),'bytes':p.stat().st_size} for p in build.glob('*.exe')]
    missing = [name for name in packet['qualification']['freshRequiredBinaries'] if not any(Path(b['path']).name == name and b['bytes'] > 0 for b in binaries)]
    if missing and failure is None:
        failure = {'step':'binary-qualification','error':'Required fresh binaries missing: ' + repr(missing)}
    (output/'binary-bindings.json').write_text(json.dumps(binaries,indent=2),encoding='utf-8')
    for artifact in list(build.glob('*.ctest.log')) + list(build.glob('*.junit.xml')):
        shutil.copy2(artifact, output / artifact.name)
    if (build/'proof').exists():
        shutil.copytree(build/'proof',output/'unit-proof')
    result = {'status':'LEASE_YIELD_READY','grantLabel':args.new_grant_label,'startedUtc':started,
        'finishedUtc':datetime.now(timezone.utc).isoformat(),'commandsRun':len(records),'failure':failure,
        'allCommandsPassed':len(records)==len(packet['commands']) and failure is None,'cleanupConfirmed':all(r.get('cleanupConfirmed',False) for r in records) and temp_receipt['cleanupConfirmed'] and cleanup_readback['readbackMatches'] and cleanup_readback['rootAbsentAtReadback'],
        'workerCheckRun':any(r['label']=='worker-signed-zero-v2' for r in records),
        'nativeWorkerExitReceiptPaths':[str(p) for p in Path(packet['environment']['VEHICLE_WORKER_EVIDENCE']).rglob('process.json')],
        'httpBrowserServiceRun':False,'scientificStatus':'unvalidated','evidence':str(output)}
    (BASE/'LEASE_YIELD_READY.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('LEASE_YIELD_READY '+json.dumps(result),flush=True)
    return 0 if result['allCommandsPassed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
