"""Byte-bound continue/seal operations over the existing bounded writer."""
from __future__ import annotations

import math
import os
import stat
import time
from pathlib import Path
from typing import Callable
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, parse_document, read_bytes, safe_relative, strict_json
from tools.cfd.task20_accounting import Writer
from tools.cfd.task20_protocol import Deadline, DeadlineGuard, MAX_SAFE_INTEGER, Owner


def checked_payload_cleanup(receipt: Record, artifacts: dict[str, Record], root: Path,
                            context) -> Record:
    """S3 exact exited subset plus the original actual live sealing coordinator."""
    from tools.cfd.task20_context import require_context, SealState
    context = require_context(context)
    if context.state != SealState.SEAL_ONLY:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original payload was not drained into live sealing')
    closed(receipt, 'jobId runId generation nonce nativeProofRef windowsOwnerRef processReceiptsRefs threadReceiptsRefs resourceRefs inventoryRef reason')
    context.owner.require(receipt)
    references = [receipt['nativeProofRef'], receipt['windowsOwnerRef'], receipt['inventoryRef']]
    for key in ('processReceiptsRefs', 'threadReceiptsRefs', 'resourceRefs'):
        if not isinstance(receipt[key], list) or len(set(receipt[key])) != len(receipt[key]):
            raise ContractError('IdentityMismatch', '', 'Cleanup refs are not an exact unique actor/resource set')
        references += receipt[key]
    originals = {}
    for reference in references:
        artifact = artifacts.get(reference)
        if artifact is None:
            raise ContractError('IdentityMismatch', '', 'Required original cleanup/resource ref missing')
        raw = read_bytes(root, artifact['path'])
        if len(raw) != artifact['bytes'] or digest(raw) != artifact['sha256']:
            raise ContractError('HashMismatch', '', 'Payload original changed')
        originals[reference] = strict_json(raw)
    windows = closed(originals[receipt['windowsOwnerRef']],
        'jobId runId generation nonce phase root rootFileId volumeId executableSha256 pid creationTime_100ns expectedProcessRefs expectedThreadRefs payloadWritableHandles retainedHandles exclusiveWriterScope aliasFree ledgerSeq ledgerHash')
    context.owner.require(windows)
    actual = context.windows_payload_receipt(receipt['processReceiptsRefs'], receipt['threadReceiptsRefs'])
    # The writer progresses after the Windows cutoff; its original cutoff is
    # checked against a real frozen prefix rather than relabelled run-final.
    if (any(encoded(windows[k]) != encoded(actual[k]) for k in windows if k not in ('ledgerSeq', 'ledgerHash'))
            or type(windows['ledgerSeq']) is not int or windows['ledgerSeq'] > context.writer.seq
            or windows['phase'] != 'live_sealer' or windows['payloadWritableHandles'] != 0):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Live sealer identity/retained rights differ from actual context')
    for handle in windows['retainedHandles']:
        closed(handle, 'role volumeId fileId access inheritable')
    process_facts = [channel.observation.read() for channel in context.exchanges if channel.observation is not None]
    if len(process_facts) != len(context.exchanges) or len(process_facts) != len(receipt['processReceiptsRefs']):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Process originals omit registered launched helpers')
    observed = {(item['pid'], item['creationTime_100ns']) for item in process_facts}
    recorded = set()
    for reference in receipt['processReceiptsRefs']:
        record = originals[reference]
        context.owner.require(record)
        identity = (record.get('pid'), record.get('creationTime_100ns'))
        if (any(type(record.get(key)) is not int for key in ('pid', 'creationTime_100ns'))
                or identity not in observed or record.get('exitConfirmed') is not True or identity in recorded):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Process exit original does not match held-handle wait')
        recorded.add(identity)
        source = next(item for item in process_facts if (item['pid'], item['creationTime_100ns']) == identity)
        if encoded(record.get('kernel')) != encoded(source):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Process counters differ from actual final kernel observation')
    threads = context.drained_threads()
    if len(threads) != len(receipt['threadReceiptsRefs']):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Thread originals omit registered auxiliary actors')
    for reference, thread in zip(receipt['threadReceiptsRefs'], threads):
        record = closed(originals[reference], 'name nativeId joined')
        if (type(record['nativeId']) is not int or record['nativeId'] != thread.native_id
                or record['name'] != thread.name or record['joined'] is not True):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Thread joins differ from original live objects')
    native = originals[receipt['nativeProofRef']]
    if (native.get('controlledEmpty') is not True or native.get('originalBirthAlive') is not False
            or encoded(native.get('nativeActors')) != encoded(context.native_actors) or not native.get('fdNamespaceClosureRef')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Complete original native actor/FD/namespace proof is missing')
    if not receipt['resourceRefs']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Payload resource cutoff originals are missing')
    for reference in receipt['resourceRefs']:
        resource = originals[reference]
        if (resource.get('phase') != 'payload_final' or resource.get('coordinatorExitPending') is not True
                or type(resource.get('pending_bytes')) is not int or resource['pending_bytes'] != 0
                or resource.get('payloadComplete') is not True
                or resource.get('runFinal') is not False):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Payload prefix is incomplete or falsely declared whole-run final')
    return originals


def verify_inventory(root: Path, inventory: list[Record]) -> None:
    expected = set()
    for art in inventory:
        closed(art, 'path bytes sha256')
        safe_relative(art['path'])
        if art['path'].casefold() in expected:
            raise ContractError('IdentityMismatch', '', 'Duplicate inventory path')
        expected.add(art['path'].casefold())
        raw = read_bytes(root, art['path'])
        if len(raw) != art['bytes'] or digest(raw) != art['sha256']:
            raise ContractError('HashMismatch', '', 'Frozen inventory bytes missing or replaced')
    actual = set()
    for path in root.rglob('*'):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400:
            continue
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, 'st_file_attributes', 0) & 0x400):
            raise ContractError('UnsafePath', '', 'Inventory contains an alias or unsupported inode type')
        actual.add(path.relative_to(root).as_posix().casefold())
    if expected != actual:
        raise ContractError('IdentityMismatch', '', 'Full receipt inventory omits or adds files')


def checked_cleanup(receipt: Record, artifacts: dict[str, Record], root: Path) -> Record:
    """Resolve real proof references, rejecting a self-certified Boolean receipt."""
    closed(receipt, 'jobId runId generation nonce nativeProofRef windowsOwnerRef processReceiptsRefs threadReceiptsRefs resourceRefs inventoryRef reason')
    owner = Owner(receipt['jobId'], receipt['runId'], receipt['generation'], receipt['nonce'])
    refs = [receipt['nativeProofRef'], receipt['windowsOwnerRef'], receipt['inventoryRef']]
    for key in ('processReceiptsRefs', 'threadReceiptsRefs', 'resourceRefs'):
        if not isinstance(receipt[key], list) or not receipt[key]:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Full cleanup lacks real process/thread/resource originals')
        refs += receipt[key]
    documents = {}
    for reference in refs:
        if reference not in artifacts:
            raise ContractError('IdentityMismatch', '', 'Cleanup proof reference missing')
        art = artifacts[reference]
        raw = read_bytes(root, art['path'])
        if len(raw) != art['bytes'] or digest(raw) != art['sha256']:
            raise ContractError('HashMismatch', '', 'Cleanup proof bytes changed')
        documents[reference] = strict_json(raw)
    native = documents[receipt['nativeProofRef']]
    windows = documents[receipt['windowsOwnerRef']]
    owner.require(windows)
    if (artifacts[receipt['windowsOwnerRef']]['role'] != 'windows_writer_proof'
            or windows.get('writersStopped') is not True or type(windows.get('openWritableHandles')) is not int
            or windows['openWritableHandles'] != 0
            or windows.get('exclusiveWriterScope') is not True or windows.get('aliasFree') is not True
            or windows.get('root') != str(root.parent)
            or not all(windows.get(k) for k in ('rootFileId', 'volumeId', 'executableSha256'))
            or type(windows.get('pid')) is not int or windows['pid'] <= 0
            or type(windows.get('creationTime_100ns')) is not int or windows['creationTime_100ns'] <= 0
            or not any(all(type(documents[r].get(k)) is int and documents[r][k] == windows[k]
                           for k in ('pid', 'creationTime_100ns'))
                       for r in receipt['processReceiptsRefs'])):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Windows cleanup lacks bound writer/root/handle and original process-exit proof')
    if (native.get('controlledEmpty') is not True or native.get('originalBirthAlive') is not False
            or native.get('signalsSent', 0) < 0 or not native.get('unitReadback')
            or any(documents[r].get('exitConfirmed') is not True for r in receipt['processReceiptsRefs'])
            or any(documents[r].get('joined') is not True for r in receipt['threadReceiptsRefs'])
            or any(documents[r].get('complete') is not True for r in receipt['resourceRefs'])):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cleanup originals do not prove stopped writers and final resource accounting')
    return documents


def prepare_continue(parent: Record, child: Record, facts: Record) -> Record:
    """C0-C2 validation; no parent mutation, new launch, refund or implicit resume."""
    closed(facts, 'opId nonce parentJournalHash parentUsageRef parentCleanupRef inputInventoryHash policySnapshotHash finalUsage cleanupConfirmed pending_bytes')
    usage = facts['finalUsage']
    metric_types = {'cumulativeWall_s': (int, float), 'cumulativeSolverCalls': (int,),
                    'cumulativeCpu_s': (int, float), 'cumulativeOutput_bytes': (int,)}
    if (not isinstance(usage, dict) or any(type(usage.get(key)) not in allowed
            or not math.isfinite(usage[key]) or usage[key] < 0 for key, allowed in metric_types.items())):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Continuation requires every actual final usage metric; no omitted or guessed counters')
    if (facts['cleanupConfirmed'] is not True or type(facts['pending_bytes']) is not int or facts['pending_bytes'] != 0
            or any(type(item['generation']) is not int or not 0 <= item['generation'] <= MAX_SAFE_INTEGER
                   for item in (parent, child))
            or child['parentRunId'] != parent['runId'] or child['runId'] == parent['runId']
            or child['generation'] != parent['generation'] + 1
            or any(child[k] != parent[k] for k in ('jobId', 'studyId'))):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Continue lacks clean parent chain and fresh child identity')
    if str(uuid.UUID(child['runId'])) != child['runId'] or str(uuid.UUID(facts['opId'])) != facts['opId']:
        raise ContractError('IdentityMismatch', '', 'Fresh child and operation UUID required')
    for key in ('cumulativeWall_s', 'cumulativeSolverCalls'):
        if key not in usage or child['budget'][key] != usage[key] or usage[key] < parent['budget'][key]:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown or reset cumulative parent usage')
    for key in ('wall_s', 'solverWall_s', 'solverCalls', 'cpuWorkers', 'memory_bytes', 'output_bytes', 'log_bytes', 'cancelGrace_s', 'modelCalls'):
        if child['budget'][key] != parent['budget'][key]:
            raise ContractError('IdentityMismatch', '', 'Continuation cannot change frozen maxima/requested policy')
    return {'opId': facts['opId'], **{k: child[k] for k in ('jobId', 'parentRunId', 'runId', 'generation', 'studyId')},
            **{k: facts[k] for k in ('parentJournalHash', 'parentUsageRef', 'parentCleanupRef', 'inputInventoryHash', 'policySnapshotHash')}}


def publish_prepared(writer: Writer, operation: Record, publication: tuple[Path, Callable[[Path, Path], None], Callable[[Path], None]], *, deadline: DeadlineGuard | None = None) -> None:
    """One same-FS no-replace commit; caller holds the original exclusive claim."""
    def check() -> None:
        if deadline is not None:
            deadline.remaining(time.monotonic())

    target, rename, synchronize = publication
    check()
    if target.exists():
        check()
        existing=strict_json(read_bytes(target,'continue-intent.json'))
        check()
        if encoded(existing)==encoded(operation):return
        raise ContractError('OwnershipOrRecoveryUnknown','','Another child publication already exists')
    check()
    if writer.poisoned or writer.root.parent != target.parent:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Conflicting/uncertain prepared publication')
    if deadline is None:
        writer.write('continue-intent.json', encoded(operation))
    else:
        writer.write('continue-intent.json', encoded(operation), deadline=deadline)
    check()
    for path in writer.root.rglob('*'):
        check()
        if path.is_symlink():
            raise ContractError('UnsafePath', '', 'Prepared publication contains alias')
        check()
    check()
    synchronize(writer.root)
    check()
    rename(writer.root, target)
    writer.root=target
    check()
    synchronize(target.parent)
    check()


def freeze_seal(writer: Writer, manifest: Record, artifacts_root: Path) -> bytes:
    """S4 exact precommit manifest; no self/receipt/journal-tail hash cycle."""
    controls = [a for a in manifest['outputArtifacts'] if a['role'] == 'job_control']
    if len(controls) != 1:
        raise ContractError('IdentityMismatch', '', 'One precommit control required')
    control = strict_json(read_bytes(artifacts_root, controls[0]['path']))
    if control['lifecycleState'] != 'sealing' or control['sealRef'] is not None:
        raise ContractError('IdentityMismatch', '', 'Seal requires immutable sealing/null precommit control')
    if any(a['path'] in ('manifest.json', 'external.seal.json') for a in manifest['inputArtifacts'] + manifest['outputArtifacts']):
        raise ContractError('IdentityMismatch', '', 'Manifest/receipt hash cycle')
    if artifacts_root.absolute()!=(writer.root/'package.partial').absolute():
        raise ContractError('UnsafePath','','Seal payload must use the fixed same-writer package.partial layout')
    inventory=[{k:a[k] for k in ('path','bytes','sha256')} for a in manifest['inputArtifacts']+manifest['outputArtifacts']]
    verify_inventory(artifacts_root,inventory)
    raw = encoded(manifest)
    parse_document(raw, artifacts_root)
    writer.write('package.partial/manifest.tmp', raw)
    return raw


def publish_seal(writer, manifest: bytes, publication: tuple[Callable[[Path,Path],None],Callable[[Path],None]], deadline: tuple[Deadline,Callable[[],float]]) -> Record:
    """S5/S6 exact no-replace directory commit; final cancel/deadline check stays live."""
    rename,synchronize=publication
    budget,clock=deadline
    budget.remaining(clock())
    source,target=writer.root/'package.partial',writer.root/'sealed'
    if writer.poisoned or target.exists():
        raise ContractError('OwnershipOrRecoveryUnknown','','Existing or uncertain seal is not overwritten')
    if read_bytes(source,'manifest.tmp')!=manifest:
        raise ContractError('HashMismatch','','Frozen manifest bytes changed before publication')
    publish_owned(writer, 'package.partial/manifest.tmp', 'package.partial/manifest.json',
                  source/'manifest.tmp', source/'manifest.json', publication, deadline)
    operation={'opId':str(uuid.uuid4()),'outcome':'intent','source':'package.partial','target':'sealed'}
    log='control/publications.jsonl'
    writer.write(log,encoded(operation),append=log in writer.paths)
    synchronize(source)
    budget.remaining(clock())
    rename(source,target)
    writer.relocate_paths('package.partial','sealed')
    synchronize(target.parent)
    budget.remaining(clock())
    writer.write(log,encoded(dict(operation,outcome='committed')),append=True)
    return {'manifestBytes':len(manifest),'manifestSha256':digest(manifest),'package':'sealed',
            'executionVerified':False,'reason':'Publication bytes only; registered cleanup and full-chain capability still required'}


def publish_owned(writer, source_name: str, target_name: str, source: Path, target: Path,
                  publication: tuple[Callable[[Path, Path], None], Callable[[Path], None]],
                  deadline: tuple[Deadline, Callable[[], float]]) -> None:
    """Same-writer intent/commit for a fixed owned no-replace file publication."""
    rename, synchronize = publication
    budget, clock = deadline
    budget.remaining(clock())
    if source_name not in writer.paths or target_name in writer.paths or target.exists() or source.parent != target.parent:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Publication source/target is stale, unmetered or cross-root')
    original = writer.paths[source_name]
    operation = {'opId': str(uuid.uuid4()), 'outcome': 'intent', 'source': source_name, 'target': target_name}
    log = 'control/publications.jsonl'
    writer.write(log, encoded(operation), append=log in writer.paths)
    synchronize(source.parent)
    budget.remaining(clock())
    rename(source, target)
    writer.relocate_paths(source_name, target_name)
    writer.service_handles.pop(source_name, None)
    synchronize(target.parent)
    budget.remaining(clock())
    actual = read_bytes(target.parent, target.name)
    if (len(actual), digest(actual)) != original:
        raise ContractError('HashMismatch', '', 'Published file differs from exact precharged bytes')
    writer.write(log, encoded(dict(operation, outcome='committed')), append=True)


def external_receipt(manifest: bytes, value: Record, inventory_hash: str, policy_hash: str) -> Record:
    """S6 receipt fields are derived from frozen bytes, never a full-execution flag."""
    return {'runId': value['runId'], 'generation': value['generation'], 'completeness': 'partial',
            'manifestPath': 'manifest.json', 'manifestBytes': len(manifest), 'manifestSha256': digest(manifest),
            'inputInventoryHash': inventory_hash, 'policySnapshotHash': policy_hash, 'verified': False,
            'reason': 'Byte receipt only; full requires registered live authority, cleanup and publication capability'}


def finalize_receipt(context, deadline=None, legacy_deadline=None) -> Record:
    """S6 original live transaction -> immutable byte commitment, not self-exit.

    The old (writer, decoded/native authority, deadline) call is deliberately
    refused. A pre-existing read-only caller must subsequently observe C's real
    exit and actual final resources before deriving public COMPLETE.
    """
    from tools.cfd.task20_context import require_context, SealState
    from tools.cfd import job
    context = require_context(context)
    if legacy_deadline is not None or context.state != SealState.SEAL_ONLY:
        raise ContractError('RuntimeBlocked', '', 'Only the original native-checked live sealer can commit')
    writer, budget = context.writer, context.deadline
    if deadline is not None:
        supplied, _ = deadline
        if supplied.end > budget.end:
            raise ContractError('BlockBudgetExceeded', '', 'Receipt cannot extend original deadline')
        budget = Deadline(min(budget.end, supplied.end), 0)
    root = writer.root / 'sealed'
    raw = read_bytes(root, 'manifest.json')
    value = parse_document(raw, root)
    for key in ('jobId', 'runId', 'generation', 'studyId', 'parentRunId'):
        if value[key] != context.value[key]:
            raise ContractError('IdentityMismatch', '', 'Frozen manifest changed original run identity')
    if value['inputArtifacts'] != context.value['inputArtifacts']:
        raise ContractError('IdentityMismatch', '', 'Frozen seal does not contain the exact original admitted inputs')
    artifacts = {a['id']: a for a in value['inputArtifacts'] + value['outputArtifacts']}
    control_art = next(a for a in value['outputArtifacts'] if a['role'] == 'job_control')
    control = strict_json(read_bytes(root, control_art['path']))
    if control['lifecycleState'] != 'sealing' or control['sealRef'] is not None or control['completeness'] != 'full':
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Exact immutable full-payload precommit is required')
    cleanup_art = artifacts.get(control['cleanupRef'])
    if cleanup_art is None:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original payload-drain proof missing')
    cleanup = strict_json(read_bytes(root, cleanup_art['path']))
    originals = checked_payload_cleanup(cleanup, artifacts, root, context)
    inventory = originals[cleanup['inventoryRef']]
    for captured in inventory['artifacts']:
        matches = [a for a in artifacts.values() if a['path'] == captured['path']]
        if len(matches) != 1 or any(matches[0][k] != captured[k] for k in ('bytes', 'sha256')):
            raise ContractError('HashMismatch', '', 'Native export inventory differs from frozen received bytes')
    verify_inventory(root, [{k: a[k] for k in ('path', 'bytes', 'sha256')} for a in artifacts.values()]
        + [{'path': 'manifest.json', 'bytes': len(raw), 'sha256': digest(raw)}])
    receipt = {'runId': value['runId'], 'generation': value['generation'], 'completeness': 'full',
        'manifestPath': 'manifest.json', 'manifestBytes': len(raw), 'manifestSha256': digest(raw),
        'inputInventoryHash': inventory['inputInventoryHash'], 'policySnapshotHash': control['policySnapshotHash'],
        'verified': False, 'reason': 'Full payload byte commitment; original coordinator exit and final resources pending readonly caller observation'}
    temporary = writer.root.parent / (value['runId'] + '.seal.tmp')
    target = writer.root.parent / (value['runId'] + '.seal.json')
    stream = writer.service_handles.get(context.receipt_temp)
    if stream is None or stream.closed or target.exists():
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original fixed temp missing or final receipt already exists')
    with context.commit_lock:
        context.check()
        budget.remaining(time.monotonic())
        context.consume()
        writer.write(context.receipt_temp, encoded(receipt), append=True)
        captured_id = writer.file_ids[context.receipt_temp]
        stream.close()
        publish_owned(writer, context.receipt_temp, context.receipt_final, temporary, target,
            (job.rename_no_replace, context.synchronize), (budget, time.monotonic))
        from tools.cfd.contracts import locked_open
        context._receipt_read_context = locked_open(target)
        context._readonly_receipt = context._receipt_read_context.__enter__()
        info = os.fstat(context._readonly_receipt.fileno())
        if (info.st_dev, info.st_ino) != captured_id:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Final receipt did not retain original precharged inode')
        writer.service_handles[context.receipt_final] = context._readonly_receipt
        context.check()
    return receipt
