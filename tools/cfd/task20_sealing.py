"""Original sole-sealer assembly/publication; no self-exit completion receipt."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import time

from tools.cfd.contracts import ContractError, Record, digest, encoded, read_bytes, strict_json
from tools.cfd.task20_context import RunContext
from tools.cfd.task20_native_view import final_native_usage
from tools.cfd.task20_transactions import freeze_seal, publish_seal, finalize_receipt


def _artifact(writer, path: str, raw: bytes, role: str, identity: str) -> Record:
    writer.write('package.partial/' + path, raw)
    return {'id': identity, 'path': path, 'inlineUtf8': None, 'bytes': len(raw), 'sha256': digest(raw), 'role': role}


def _copy(writer, source_root: Path, source: str, destination: str, length: int, sha256: str) -> None:
    count, hasher = 0, hashlib.sha256()
    with (source_root / source).open('rb') as stream:
        original = os.fstat(stream.fileno())
        while count < length:
            raw = stream.read(min(32768, length - count))
            if not raw:
                raise ContractError('HashMismatch', '', 'Original copy source ended early')
            writer.write(destination, raw, append=count > 0)
            hasher.update(raw); count += len(raw)
        after = os.fstat(stream.fileno())
    if count == 0:
        writer.write(destination, b'')
    if (count, hasher.hexdigest()) != (length, sha256) or (original.st_dev, original.st_ino, original.st_size, original.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ContractError('HashMismatch', '', 'Frozen source bytes/identity changed during charged copy')


def _prefix(context: RunContext) -> Record:
    writer = context.writer
    source = writer.root / 'journal.jsonl'
    length, sequence, chain_hash = source.stat().st_size, writer.seq, writer.last_hash
    identity, offset, hasher = source.stat().st_ino, 0, hashlib.sha256()
    # Reopen bounded slices and close before the same writer appends its copy
    # reservation. Never chase the growing live tail or hold conflicting handles.
    while offset < length:
        context.check()
        with source.open('rb') as stream:
            if os.fstat(stream.fileno()).st_ino != identity:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original journal inode replaced')
            stream.seek(offset)
            raw = stream.read(min(32768, length - offset))
        if not raw:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Frozen prefix source was truncated')
        writer.write('package.partial/runtime/journal-prefix.jsonl', raw, append=offset > 0)
        offset += len(raw); hasher.update(raw)
    return {'id': 'runtime-journal-prefix', 'path': 'runtime/journal-prefix.jsonl', 'inlineUtf8': None,
        'role': 'journal', 'bytes': length, 'sha256': hasher.hexdigest(), '_cutoffSeq': sequence, '_cutoffHash': chain_hash}


def _require_native_originals(context: RunContext, originals: Record) -> None:
    payload = originals.get('protectedPayload')
    identity = originals.get('protectedPayloadIdentity')
    if not isinstance(payload, dict):
        raise ContractError('OwnershipOrRecoveryUnknown', '/cleanup', 'Protected native payload original is missing')
    raw = encoded(payload)
    if (encoded(identity) != encoded({'bytes': len(raw), 'sha256': digest(raw)})
            or encoded(identity) != encoded(context.native_payload_identity)):
        raise ContractError('OwnershipOrRecoveryUnknown', '/cleanup', 'Protected payload bytes differ from original manager completion')
    context.owner.require(payload)
    if (type(payload.get('nativeUnitWaitExit')) is not int or payload['nativeUnitWaitExit'] != 0
            or payload.get('managerExitPending') is not True or payload.get('runFinal') is not False
            or not isinstance(context.native_owner, dict)
            or encoded(payload.get('nativeOwner')) != encoded(context.native_owner)):
        raise ContractError('OwnershipOrRecoveryUnknown', '/cleanup', 'Protected payload native owner or completion differs')
    identity_keys = ('uid', 'sessionId', 'pid', 'startTicks', 'pgid', 'bootId',
                     'cgroupPath', 'cgroupInode', 'unitName', 'unitInvocationId')
    enrichment_keys = ('bootId', 'uid', 'cgroupPath', 'unitInvocationId')
    if any(key not in context.native_owner for key in identity_keys):
        raise ContractError('OwnershipOrRecoveryUnknown', '/cleanup', 'Original native owner identity is incomplete')
    enrichment = {key: context.native_owner[key] for key in enrichment_keys}
    expected_actors = [{**actor, **enrichment} for actor in context.native_actors.values()]
    if (not isinstance(payload.get('nativeActors'), list)
            or encoded(payload['nativeActors']) != encoded(expected_actors)
            or not isinstance(payload.get('manager'), dict)):
        raise ContractError('OwnershipOrRecoveryUnknown', '/cleanup', 'Protected native actor inventory differs from host observations')
    exits = originals.get('actorExits')
    if (not isinstance(exits, list) or len(exits) != len(expected_actors) + 2
            or any(not isinstance(row, dict) or row.get('originalBirthAlive') is not False for row in exits)):
        raise ContractError('OwnershipOrRecoveryUnknown', '/cleanup', 'Original native actor exits are incomplete or still alive')
    initial = exits[0].get('original')
    if (not isinstance(initial, dict) or not context.owner.matches(initial)
            or any(key not in initial for key in identity_keys)
            or encoded({key: initial[key] for key in identity_keys})
               != encoded({key: context.native_owner[key] for key in identity_keys})
            or any(encoded(row.get('original')) != encoded(expected)
                   for row, expected in zip(exits[1:], [*expected_actors, payload['manager']]))):
        raise ContractError('OwnershipOrRecoveryUnknown', '/cleanup', 'Native exit originals differ from observed actors')


def seal_run(context: RunContext, exports: dict[str, Record], native_finished: Record, budget) -> tuple[int, Record]:
    context.check()
    originals = context.native_originals
    if originals is None or originals['missing']:
        raise ContractError('OwnershipOrRecoveryUnknown', '/cleanup', 'Original native actor/namespace evidence incomplete: ' +
            ', '.join(originals['missing'] if originals else ['owned inspection originals']))
    _require_native_originals(context, originals)
    native_usage = final_native_usage(originals, context.deadline)
    context.open_receipt_temp()
    snapshot = context.drain_payload()
    writer, value = context.writer, strict_json(encoded(context.value))
    control_art = next(a for a in value['outputArtifacts'] if a['role'] == 'job_control')
    original_journals = {a['id'] for a in value['outputArtifacts'] if a['role'] == 'journal'}
    fixed = {'control/publications.jsonl', 'control/final-tail.jsonl', context.receipt_temp, context.receipt_final,
             context.cancel_endpoint.log_path, 'control/candidate-output.raw'}
    copy_paths = {'package.partial/' + a['path'] for a in value['inputArtifacts'] + value['outputArtifacts']}
    copy_paths |= {'package.partial/' + path for path in exports}
    runtime_paths = {'runtime/native-usage.json', 'runtime/native-cleanup.json', 'runtime/native-fd-namespace.json',
        'runtime/windows.json', 'runtime/resources.json', 'runtime/inventory.json', 'runtime/cleanup.json',
        'runtime/authority-transcript.json', 'runtime/observer-identity.json', 'runtime/journal-prefix.jsonl'}
    runtime_paths |= {'runtime/process-' + str(i) + '.json' for i in range(len(snapshot['processes']))}
    runtime_paths |= {'runtime/thread-' + str(i) + '.json' for i in range(len(snapshot['threads']))}
    writer.restrict_to_sealing(copy_paths | {'package.partial/' + p for p in runtime_paths} | fixed |
        {'package.partial/manifest.tmp', 'package.partial/manifest.json'})
    for art in value['inputArtifacts'] + value['outputArtifacts']:
        if art['id'] == control_art['id'] or art['id'] in original_journals:
            continue
        _copy(writer, context.job_path.parent, art['path'], 'package.partial/' + art['path'], art['bytes'], art['sha256'])
    outputs = [a for a in value['outputArtifacts'] if a['id'] != control_art['id'] and a['id'] not in original_journals]
    for index, captured in enumerate(exports.values()):
        _copy(writer, writer.root, captured['path'], 'package.partial/' + captured['path'], captured['bytes'], captured['sha256'])
        outputs.append({'id': 'native-export-' + str(index), 'path': captured['path'], 'inlineUtf8': None,
            'bytes': captured['bytes'], 'sha256': captured['sha256'],
            'role': 'stdout' if captured['bytes'] == 0 else 'native_raw'})
    def document(path: str, body: Record, role: str, identity: str) -> str:
        outputs.append(_artifact(writer, path, encoded(body), role, identity))
        return identity
    process_refs, thread_refs = [], []
    for i, item in enumerate(snapshot['processes']):
        process_refs.append(document('runtime/process-' + str(i) + '.json', {**context.owner.frame(),
            'platform': 'Windows', 'pid': item['pid'], 'creationTime_100ns': item['creationTime_100ns'],
            'exitConfirmed': True, 'kernel': item}, 'process_exit', 'runtime-process-' + str(i)))
    for i, item in enumerate(snapshot['threads']):
        thread_refs.append(document('runtime/thread-' + str(i) + '.json', item, 'thread_exit', 'runtime-thread-' + str(i)))
    windows_ref = document('runtime/windows.json', context.windows_payload_receipt(process_refs, thread_refs),
                           'windows_writer_proof', 'runtime-windows')
    fd = originals.get('fdNamespaceClosure')
    if not isinstance(fd, dict) or fd.get('allOriginalWritersAndNamespacesClosed') is not True:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual native FD/namespace original is missing')
    fd_ref = document('runtime/native-fd-namespace.json', fd, 'fd_namespace_closure', 'runtime-native-fd')
    cleanup_native = {**originals['nativeCleanup'], 'nativeActors': context.native_actors, 'fdNamespaceClosureRef': fd_ref}
    native_ref = document('runtime/native-cleanup.json', cleanup_native, 'native_cleanup', 'runtime-native-cleanup')
    resource_ref = document('runtime/resources.json', {'phase': 'payload_final', 'coordinatorExitPending': True,
        'pending_bytes': writer.pending, 'payloadComplete': True, 'runFinal': False,
        'windowsProcesses': snapshot['processes'], 'native': native_usage, 'wallPrefix': budget.history()},
        'resource_cutoff', 'runtime-resources')
    native_usage_ref = document('runtime/native-usage.json', native_usage, 'native_usage', 'runtime-native-usage')
    inventory_ref = document('runtime/inventory.json', {'artifacts': list(exports.values()),
        'inputInventoryHash': strict_json(read_bytes(context.job_path.parent,
            next(a for a in value['outputArtifacts'] if a['role'] == 'budget_policy')['path']))['inputInventoryHash']},
        'native_inventory', 'runtime-inventory')
    observer_ref = document('runtime/observer-identity.json', context.caller.check(), 'observer_identity', 'runtime-observer')
    document('runtime/authority-transcript.json', context._authority_transcript, 'native_authority_transcript', 'runtime-authority')
    cleanup_ref = document('runtime/cleanup.json', {**context.owner.frame(), 'nativeProofRef': native_ref,
        'windowsOwnerRef': windows_ref, 'processReceiptsRefs': process_refs, 'threadReceiptsRefs': thread_refs,
        'resourceRefs': [resource_ref], 'inventoryRef': inventory_ref,
        'reason': 'Exact exited payload/helper set; original coordinator remains the live sole sealer'},
        'cleanup_receipt', 'runtime-cleanup')
    prefix = _prefix(context)
    prefix.pop('_cutoffSeq'); prefix.pop('_cutoffHash')
    outputs.append(prefix)
    control = strict_json(read_bytes(context.job_path.parent, control_art['path']))
    control.update(lifecycleState='sealing', sealRef=None, completeness='full', cleanupRef=cleanup_ref,
                   journalRef=prefix['id'], usageRef=resource_ref)
    outputs.append(_artifact(writer, control_art['path'], encoded(control), 'job_control', control_art['id']))
    value.update(outputArtifacts=sorted(outputs, key=lambda a: a['path']), execution='running', recording='sealed')
    raw = freeze_seal(writer, value, writer.root / 'package.partial')
    from tools.cfd.job import rename_no_replace
    publish_seal(writer, raw, (rename_no_replace, context.synchronize), (context.deadline, time.monotonic))
    receipt = finalize_receipt(context, (context.deadline, time.monotonic))
    tail = 'control/final-tail.jsonl'
    writer.write(tail, encoded({'phase': 'write_closed', 'nativeUsageRef': native_usage_ref,
        'coordinatorExitPending': True, 'firstCause': control['firstCause']}), append=tail in writer.paths)
    candidate = {'event': 'sealed_candidate', **context.owner.frame(), 'requestSha256': digest(context.original_raw),
        'manifestSha256': digest(raw), 'receiptSha256': digest(encoded(receipt)),
        'nativeUsageRef': native_usage_ref, 'observerIdentityRef': observer_ref,
        'reason': 'Immutable full-payload commitment; actual original caller must observe coordinator exit and final accounting',
        'executionVerified': False}
    # The private output does not contain its own tail hash, avoiding a cycle.
    candidate.update(ledgerSeq=writer.seq, ledgerHash=writer.last_hash)
    context.check()
    # Candidate binds the preceding live cutoff. Its exact canonical bytes and
    # grant charge follow in the same WAL, so no self-referential tail hash.
    context.logs.append('manager', 'control/candidate-output.raw', encoded(candidate))
    writer.close_writes()
    return 0, candidate
