"""Explicit prepared-child continuation with an original live read-only parent O."""
from __future__ import annotations

import math
from pathlib import Path
import time
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, parse_document, read_bytes, strict_json
from tools.cfd.task20_caller import CallerLink
from tools.cfd.task20_ledger import inspect_journal
from tools.cfd.task20_protocol import Owner
from tools.cfd.task20_transactions import prepare_continue


def checked_parent(value: Record, binding: Record, child_root: Path, caller: CallerLink) -> tuple[Record, Record, Record, Record, Record]:
    """C0 only; no release, parent write, fresh deadline or reconstructed capability."""
    if not isinstance(caller, CallerLink) or value['parentRunId'] is None:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Explicit child and original live caller required')
    try:
        if str(uuid.UUID(value['parentRunId'])) != value['parentRunId']:
            raise ValueError('noncanonical parent')
    except ValueError as exc:
        raise ContractError('IdentityMismatch', '', 'Canonical parent run UUID required') from exc
    parent_root = Path(binding['windowsRoot']) / value['parentRunId']
    raw = read_bytes(parent_root / 'sealed', 'manifest.json')
    parent = parse_document(raw, parent_root / 'sealed')
    response = caller.parent_observation(value['parentRunId'], digest(raw))
    usage = response['finalUsage']
    metric_types = {'cumulativeWall_s': (int, float), 'cumulativeSolverCalls': (int,),
                    'cumulativeCpu_s': (int, float), 'cumulativeOutput_bytes': (int,)}
    if any(type(usage.get(k)) not in kinds or not math.isfinite(usage[k]) or usage[k] < 0 for k, kinds in metric_types.items()):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual parent final metrics are incomplete')
    parent_controls = [a for a in parent['outputArtifacts'] if a['role'] == 'job_control']
    control = strict_json(read_bytes(parent_root / 'sealed', parent_controls[0]['path']))
    windows_art = next(a for a in parent['outputArtifacts'] if a['id'] ==
        strict_json(read_bytes(parent_root / 'sealed', next(a for a in parent['outputArtifacts'] if a['id'] == control['cleanupRef'])['path']))['windowsOwnerRef'])
    windows = strict_json(read_bytes(parent_root / 'sealed', windows_art['path']))
    actual_exit = response['coordinatorExit']
    if (actual_exit.get('signalled') is not True or type(actual_exit.get('exitCodeUnsigned')) is not int
            or actual_exit['exitCodeUnsigned'] != 0
            or any(type(actual_exit.get(k)) is not int or type(windows[k]) is not int
                   or actual_exit[k] != windows[k] for k in ('pid', 'creationTime_100ns'))):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original parent C exit does not match frozen actual sealer identity')
    parent_owner = Owner(parent['jobId'], parent['runId'], parent['generation'], windows['nonce'])
    parent_binding_art = next(a for a in parent['inputArtifacts'] if a['role'] == 'service_runtime_binding')
    parent_binding = strict_json(read_bytes(parent_root / 'sealed', parent_binding_art['path']))
    history = inspect_journal(parent_root, parent_owner, caller.deadline,
        parent_binding['windowsPartition_bytes'], parent_binding['diagnosticReserve_bytes'])
    if history['pending_bytes']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual parent journal has unresolved reservations')
    intents = [a for a in value['inputArtifacts'] if a['role'] == 'continue_intent']
    if len(intents) != 1:
        raise ContractError('RuntimeBlocked', '', 'One concrete frozen prepared-child continue_intent is required')
    intent = closed(strict_json(read_bytes(child_root, intents[0]['path'])),
        'opId jobId parentRunId runId generation studyId parentJournalHash parentUsageRef parentCleanupRef inputInventoryHash policySnapshotHash')
    if intent['parentJournalHash'] != history['ledgerHash']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Prepared continuation parent journal cutoff changed')
    copied = {a['id']: a for a in value['inputArtifacts'] + value['outputArtifacts']}
    usage_art = copied.get(intent['parentUsageRef'])
    cleanup_art = copied.get(intent['parentCleanupRef'])
    if (usage_art is None or cleanup_art is None
            or encoded(strict_json(read_bytes(child_root, usage_art['path']))) != encoded(usage)):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Prepared child lacks exact copied live parent usage/cleanup')
    parent_cleanup = next(a for a in parent['outputArtifacts'] if a['id'] == control['cleanupRef'])
    if read_bytes(child_root, cleanup_art['path']) != read_bytes(parent_root / 'sealed', parent_cleanup['path']):
        raise ContractError('HashMismatch', '', 'Parent cleanup original copy changed')
    facts = {'opId': intent['opId'], 'nonce': binding['nonce'], 'parentJournalHash': history['ledgerHash'],
        **{k: intent[k] for k in ('parentUsageRef', 'parentCleanupRef', 'inputInventoryHash', 'policySnapshotHash')},
        'finalUsage': usage, 'cleanupConfirmed': True, 'pending_bytes': 0}
    rebuilt = prepare_continue(parent, value, facts)
    if encoded(rebuilt) != encoded(intent):
        raise ContractError('IdentityMismatch', '', 'Prepared child intent changed original checked operation')
    parent_table = next(a for a in parent['inputArtifacts'] if a['role'] == 'case_table')
    child_table = next(a for a in value['inputArtifacts'] if a['role'] == 'case_table')
    if read_bytes(parent_root / 'sealed', parent_table['path']) != read_bytes(child_root, child_table['path']):
        raise ContractError('IdentityMismatch', '', 'Continue cannot silently change frozen case/geometry/config/input')
    observer_art = next((a for a in parent['outputArtifacts'] if a['role'] == 'observer_identity'), None)
    if (observer_art is None
            or encoded(strict_json(read_bytes(parent_root / 'sealed', observer_art['path']))) != encoded(caller.check())):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'The original parent observer lifetime was lost; copied files cannot restore it')
    return parent, intent, response, history, windows


def continue_prepared(value: Record, binding: Record, job_path: Path, started: float) -> tuple[int, Record]:
    """C0-C4 for an explicit concrete child proposal, same original live O.

    Unknown root IDs/registration/counters never receive placeholders. Parent-
    selected calls must first prepare a real child under the existing helpers;
    selecting a frozen child does not commit or execute it until this transaction.
    """
    from tools.cfd.task20_dispatch import start
    from tools.cfd.task20_writer import reconcile_claim
    caller = CallerLink(value, binding, job_path, started)
    try:
        parent, intent, response, history, windows = checked_parent(value, binding, job_path.parent, caller)
        root = Path(binding['windowsRoot'])
        parent_root = root / parent['runId']
        expected = {'jobId': parent['jobId'], 'runId': parent['runId'], 'generation': parent['generation'],
                    'nonce': windows['nonce'], 'pid': windows['pid']}
        check = lambda: caller.deadline.remaining(time.monotonic())
        check()
        reconcile_claim(root, parent_root, expected, history, check=check)
        try:
            check()
        except ContractError as error:
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                'Parent claim was released but child continuation exceeded its original deadline') from error
        return start(value, binding, job_path, started, caller=caller, continuation=(parent, intent, response))
    finally:
        caller.close()
