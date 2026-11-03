"""Byte-bound continue/seal operations over the existing bounded writer."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Callable
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, parse_document, read_bytes, safe_relative, strict_json
from tools.cfd.task20_accounting import Writer
from tools.cfd.task20_protocol import Deadline
from tools.cfd.task20_authority import ReaderAuthority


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
    actual = {p.relative_to(root).as_posix().casefold() for p in root.rglob('*') if p.is_file()}
    if expected != actual:
        raise ContractError('IdentityMismatch', '', 'Full receipt inventory omits or adds files')


def checked_cleanup(receipt: Record, artifacts: dict[str, Record], root: Path) -> Record:
    """Resolve real proof references, rejecting a self-certified Boolean receipt."""
    closed(receipt, 'jobId runId generation nonce nativeProofRef windowsOwnerRef processReceiptsRefs threadReceiptsRefs resourceRefs inventoryRef reason')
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
    if (artifacts[receipt['windowsOwnerRef']]['role'] != 'windows_writer_proof'
            or any(windows.get(k) != receipt[k] for k in ('jobId', 'runId', 'generation', 'nonce'))
            or windows.get('writersStopped') is not True or windows.get('openWritableHandles') != 0
            or windows.get('exclusiveWriterScope') is not True or windows.get('aliasFree') is not True
            or windows.get('root') != str(root.parent)
            or not all(windows.get(k) for k in ('rootFileId', 'volumeId', 'executableSha256'))
            or type(windows.get('pid')) is not int or windows['pid'] <= 0
            or type(windows.get('creationTime_100ns')) is not int or windows['creationTime_100ns'] <= 0
            or not any(all(documents[r].get(k) == windows[k] for k in ('pid', 'creationTime_100ns'))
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
    if (facts['cleanupConfirmed'] is not True or facts['pending_bytes'] != 0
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


def publish_prepared(writer: Writer, operation: Record, publication: tuple[Path, Callable[[Path, Path], None], Callable[[Path], None]]) -> None:
    """One same-FS no-replace commit; caller holds the original exclusive claim."""
    target, rename, synchronize = publication
    if target.exists():
        existing=strict_json(read_bytes(target,'continue-intent.json'))
        if existing==operation:return
        raise ContractError('OwnershipOrRecoveryUnknown','','Another child publication already exists')
    if writer.poisoned or writer.root.parent != target.parent:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Conflicting/uncertain prepared publication')
    writer.write('continue-intent.json', encoded(operation))
    for path in writer.root.rglob('*'):
        if path.is_symlink():
            raise ContractError('UnsafePath', '', 'Prepared publication contains alias')
    synchronize(writer.root)
    rename(writer.root, target)
    writer.root=target
    synchronize(target.parent)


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
    writer.write('package.partial/manifest.json', raw)
    return raw


def publish_seal(writer, manifest: bytes, publication: tuple[Callable[[Path,Path],None],Callable[[Path],None]], deadline: tuple[Deadline,Callable[[],float]]) -> Record:
    """S5/S6 exact no-replace directory commit; final cancel/deadline check stays live."""
    rename,synchronize=publication
    budget,clock=deadline
    budget.remaining(clock())
    source,target=writer.root/'package.partial',writer.root/'sealed'
    if writer.poisoned or target.exists():
        raise ContractError('OwnershipOrRecoveryUnknown','','Existing or uncertain seal is not overwritten')
    if read_bytes(source,'manifest.json')!=manifest:
        raise ContractError('HashMismatch','','Frozen manifest bytes changed before publication')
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


def external_receipt(manifest: bytes, value: Record, inventory_hash: str, policy_hash: str) -> Record:
    """S6 receipt fields are derived from frozen bytes, never a full-execution flag."""
    return {'runId': value['runId'], 'generation': value['generation'], 'completeness': 'partial',
            'manifestPath': 'manifest.json', 'manifestBytes': len(manifest), 'manifestSha256': digest(manifest),
            'inputInventoryHash': inventory_hash, 'policySnapshotHash': policy_hash, 'verified': False,
            'reason': 'Byte receipt only; full requires registered live authority, cleanup and publication capability'}


def finalize_receipt(writer: Writer, authority: ReaderAuthority, deadline: tuple[Deadline,Callable[[],float]]) -> Record:
    """S6 full checker over registered authority and the same writer's originals.

    The host obtains authority directly from the fixed native registry bridge;
    this internal API is never populated from a supplied verified Boolean.
    """
    budget,clock=deadline
    budget.remaining(clock())
    root=writer.root/'sealed'
    raw=read_bytes(root,'manifest.json')
    value=parse_document(raw,root)
    from tools.cfd import job,linux_job
    binding=linux_job.runtime_binding(value,root)
    if binding is None:raise ContractError('RuntimeBlocked','','Full seal requires the original runtime binding')
    job.validate_runtime_authorization(value,binding,root/'manifest.json',native_authority=authority)
    artifacts={a['id']:a for a in value['inputArtifacts']+value['outputArtifacts']}
    control_art=next(a for a in value['outputArtifacts'] if a['role']=='job_control')
    control=strict_json(read_bytes(root,control_art['path']))
    if control['lifecycleState']!='sealing' or control['sealRef'] is not None or control['completeness']!='full':
        raise ContractError('OwnershipOrRecoveryUnknown','','Full receipt requires exact frozen full precommit control')
    cleanup_art=artifacts.get(control['cleanupRef'])
    if cleanup_art is None:raise ContractError('OwnershipOrRecoveryUnknown','','Full cleanup receipt missing')
    cleanup=strict_json(read_bytes(root,cleanup_art['path']))
    if any(cleanup[k]!=value[k] for k in ('jobId','runId','generation')) or cleanup['nonce']!=binding['nonce']:
        raise ContractError('OwnershipOrRecoveryUnknown','','Cleanup is stale or cross-run')
    originals=checked_cleanup(cleanup,artifacts,root)
    if Path(binding['windowsRoot']) / value['runId'] != writer.root:
        raise ContractError('OwnershipOrRecoveryUnknown','','Windows owner root is not the registered run root')
    inventory=originals[cleanup['inventoryRef']]
    expected={a['path'] for a in artifacts.values()}
    actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    if actual!=expected|{'manifest.json'}:
        raise ContractError('IdentityMismatch','','Sealed package has omitted or extra artifacts')
    for captured in inventory['artifacts']:
        matches=[a for a in artifacts.values() if a['path']==captured['path']]
        if len(matches)!=1 or any(matches[0][k]!=captured[k] for k in ('bytes','sha256')):
            raise ContractError('HashMismatch','','Complete native inventory differs from received package')
    for reference in cleanup['resourceRefs']:
        if originals[reference].get('pending_bytes')!=0:
            raise ContractError('OwnershipOrRecoveryUnknown','','Unresolved resource charge cannot become full')
    receipt={'runId':value['runId'],'generation':value['generation'],'completeness':'full',
             'manifestPath':'manifest.json','manifestBytes':len(raw),'manifestSha256':digest(raw),
             'inputInventoryHash':inventory['inputInventoryHash'],'policySnapshotHash':control['policySnapshotHash'],
             'verified':True,'reason':'Registered authority and complete frozen cleanup/resource/inventory originals checked'}
    budget.remaining(clock())
    relative='service-control/'+value['runId']+'.seal.json'
    if relative not in getattr(writer,'service_handles',{}):
        raise ContractError('RuntimeBlocked','','Full external receipt needs its already-held fixed service-control handle')
    writer.write(relative,encoded(receipt))
    return receipt
