"""Actual configured host pipeline; real capabilities and original observer required."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import re
import time
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, safe_relative, strict_json
from tools.cfd.task20_authority import REQUIRED_ROLES
from tools.cfd.task20_caller import CallerLink
from tools.cfd.task20_context import RunContext
from tools.cfd.task20_protocol import guest_deadline


def start(value: Record, binding: Record, job_path: Path, started: float, *, caller=None, continuation=None) -> tuple[int, Record]:
    """No caller/proof defaults, fallback, root setup or JSON permission path."""
    from tools.cfd import job
    missing = REQUIRED_ROLES - {a['role'] for a in value['inputArtifacts']}
    if missing:
        return 3, {'action': 'start', 'status': 'blocked', 'contractExit': 3, 'contractValid': True,
            'jobId': value['jobId'], 'runId': value['runId'], 'generation': value['generation'],
            'solverLaunches': 0, 'reason': 'Missing admitted capability originals: ' + ', '.join(sorted(missing))}
    supplied_caller, context = caller is not None, None
    try:
        if caller is None:
            caller = CallerLink(value, binding, job_path, started)
        if not isinstance(caller, CallerLink):
            raise ContractError('RuntimeBlocked', '', 'Only the actual original live caller is accepted')
        if value['parentRunId'] is not None and continuation is None:
            raise ContractError('RuntimeBlocked', '', 'Child execution requires the explicit checked continuation transaction')
        global_root = Path(binding['windowsRoot'])
        if global_root != Path(os.environ['LOCALAPPDATA']) / 'vehicle-cfd-offline-service' or not global_root.is_dir():
            raise ContractError('RuntimeBlocked', '', 'Exact preconfigured fixed global Windows service root missing')
        run_root = global_root / value['runId']
        if run_root.exists():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Existing run cannot be overwritten or automatically resumed')
        owner = {**job.native_owner(), 'jobId': value['jobId'], 'runId': value['runId'],
                 'generation': value['generation'], 'nonce': binding['nonce']}
        with job.claim(global_root, owner, preserve_record=True,
                release_check=lambda: caller.deadline.remaining(time.monotonic()),
                writer_factory=lambda stream: job.LogicalWriter(run_root if continuation is None else run_root.with_name(run_root.name + '.partial'), binding['windowsPartition_bytes'],
                    binding['diagnosticReserve_bytes'], value['runId'], value['generation'], binding['nonce'],
                    service_handles={'service-control/active.claim': stream})) as writer:
            if continuation is not None:
                from tools.cfd.task20_transactions import publish_prepared
                from tools.cfd.task20_writer import flush_owned_directory
                parent, intent, response = continuation
                # The new request's original deadline includes preparation/copies.
                writer.write('prepared-request.json', encoded(value))
                writer.write('control/parent-final-usage.json', encoded(response['finalUsage']))
                writer.write('control/parent-live-observation.json', encoded(response))
                caller.deadline.remaining(time.monotonic())
                publish_prepared(writer, intent, (run_root, job.rename_no_replace,
                    lambda path: (caller.deadline.remaining(time.monotonic()), flush_owned_directory(path))))
            context = RunContext(writer, job_path, binding, caller)
            context.parent_usage = continuation[2]['finalUsage'] if continuation is not None else None
            try:
                context.logs.allocate(context.configuration.manager_log_bytes)
                context.logs.append('manager', 'control/original-observer-bind.raw', b''.join(caller.control_frames))
                from tools.cfd.task20_cancel import CancelEndpoint
                context.cancel_endpoint = CancelEndpoint(context.owner, context.deadline, context.logs, context.cancel)
                writer.write('owner.json', encoded(owner))
                writer.write('request.json', context.original_raw)
                context.inspect_start_registration()
                return run_started(context)
            finally:
                context.close()
    except ContractError as error:
        code = {'RuntimeBlocked': 3, 'OwnershipOrRecoveryUnknown': 8, 'Cancelled': 4,
                'BlockBudgetExceeded': 124, 'LogBudgetExceeded': 124, 'StorageFailure': 5,
                'StageFailure': 6, 'QualityOrResourceIncomplete': 7}.get(error.code, 2)
        return code, {'action': 'start', 'status': 'blocked' if code == 3 else 'unknown',
            'contractExit': code, 'reason': error.reason, 'jobId': value['jobId'], 'runId': value['runId'],
            'generation': value['generation'],
            'solverLaunches': (None if context is not None and context.manager_started and not context.native_finished
                               else context.solver_launches if context is not None else 0),
            'solverSlotsReserved': context.solver_slots if context is not None else 0,
            'executionVerified': False}
    finally:
        if caller is not None and not supplied_caller:
            caller.close()


def run_started(context: RunContext) -> tuple[int, Record]:
    from tools.cfd.job import BlockBudget
    context.check()
    value, binding, writer = context.value, context.binding, context.writer
    journal = 'control/block-history.jsonl'
    def record(event: Record) -> None:
        writer.write(journal, encoded(event), append=journal in writer.paths)
    budget = BlockBudget(wall_s=value['budget']['wall_s'], solver_s=value['budget']['solverWall_s'],
        log_bytes=value['budget']['log_bytes'], grace_s=value['budget']['cancelGrace_s'],
        reserve_s=binding['stopSealReserve_s'], cumulative_wall_s=value['budget']['cumulativeWall_s'],
        cumulative_slots=value['budget']['cumulativeSolverCalls'], record=record,
        started=context.started, deadline=context.deadline.end)
    channel = context.exchange('execute', 'control/native-manager')
    context.manager_started = True
    sample_nonce = str(uuid.uuid4())
    h0 = time.monotonic()
    grant = {'manager_bytes': context.configuration.manager_log_bytes,
             'native_bytes': value['budget']['log_bytes'] - context.configuration.manager_log_bytes,
             'log_bytes': value['budget']['log_bytes']}
    channel.send({'action': 'deadline_sample_request', **context.owner.frame(), 'sampleNonce': sample_nonce, 'logGrant': grant})
    sample = channel.receive()
    context.owner.require(sample)
    if sample.get('event') != 'deadline_sample' or sample.get('sampleNonce') != sample_nonce:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager sample differs')
    sample_h1 = time.monotonic()
    dg = guest_deadline(sample, context.deadline, (h0, sample_h1, context.configuration.clock_error_s))
    context.native_clock = {k: sample[k] for k in ('bootId', 'timeNamespaceInode')}
    context.native_clock['guestDeadline_s'] = dg.end
    channel.send({'action': 'deadline_grant', **context.owner.frame(), 'sampleNonce': sample_nonce, 'guestDeadline_s': dg.end})
    exports, event_count, native_finished, root_saved = {}, 0, None, False
    native_owner_confirmed, manager_finished, tail_precharge = False, False, None
    payload_identity = unit_wait_exit = None
    next_lease = 0.0
    def pulse() -> None:
        nonlocal next_lease
        now = time.monotonic()
        context.deadline.remaining(now)
        context.cancel_endpoint.poll()
        if context._cancel.is_set():
            end = sample['guestMonotonic_s'] + context.cancel_deadline.end - sample_h1 - context.configuration.clock_error_s
            channel.send({'action': 'cancel_deadline', **context.owner.frame(), 'guestDeadline_s': min(end, dg.end)})
            channel.send({'action': 'cancel', **context.owner.frame()})
            raise ContractError('Cancelled', '', 'Original cancellation propagated without restarting its grace')
        if root_saved and now >= next_lease:
            context.caller.check_job()
            if native_finished is None:
                try:
                    channel.send({'action': 'lease', **context.owner.frame()})
                except OSError as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager control closed before finish') from exc
            next_lease = now + min(.5, binding['lease_s'] / 2)
    while not manager_finished:
        event = channel.receive(pulse=pulse)
        name = event.get('event')
        if native_finished is not None and name not in ('manager_log_precharge', 'manager_finished'):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected native or manager event after native finish')
        if name == 'ownership_ready':
            context.owner.require(event)
            if context.native_owner is not None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Ownership-ready replay')
            context.native_owner = event['nativeOwner']
            context.root_binding_hash = digest(encoded(context.root_bindings()))
            channel.send({'action': 'root_binding', **context.owner.frame(), 'rootBindingSha256': context.root_binding_hash})
        elif name == 'root_binding_saved':
            context.owner.require(event)
            if root_saved or event.get('rootBindingSha256') != context.root_binding_hash:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root binding acknowledgement differs')
            root_saved = True
        elif name == 'owner':
            context.owner.require(event)
            if (native_owner_confirmed or not root_saved or context.native_owner is None
                    or any(type(event[k]) is not type(context.native_owner[k]) or event[k] != context.native_owner[k]
                           for k in ('pid', 'startTicks', 'uid', 'bootId', 'cgroupPath', 'cgroupInode', 'unitInvocationId'))):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual native owner differs from manager HELLO binding')
            context.native_owner = event
            native_owner_confirmed = True
        elif name == 'solver_slot_reserved':
            budget.reserve_solver()
            context.solver_slots = budget.solver_calls
        elif name in ('manager_log_precharge', 'log_precharge'):
            if name == 'manager_log_precharge':
                context.owner.require(event)
                if native_finished is not None:
                    if tail_precharge is not None or type(event['bytes']) is not int or event['bytes'] <= 0:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Invalid or repeated manager payload precharge')
                    tail_precharge = event['bytes']
            context.logs.charge('manager' if name == 'manager_log_precharge' else 'native', event['bytes'])
        elif name == 'stage_started':
            stage_order = ('blockMesh', 'checkMesh', 'simpleFoam')
            index = len(context.native_actors)
            if (not native_owner_confirmed or index >= len(stage_order)
                    or event.get('name') != stage_order[index]
                    or any(type(event.get(k)) is not int or event[k] <= 0 for k in ('pid', 'startTicks', 'pgid'))
                    or (event['name'] == 'simpleFoam' and budget.solver_calls != 1)):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native stage identity, order or solver reservation differs')
            identity = str(event['pid']) + ':' + str(event['startTicks'])
            if identity in context.native_actors:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native stage birth replay')
            context.native_actors[identity] = strict_json(encoded(event))
            if event['name'] == 'simpleFoam':
                context.solver_launches += 1
        elif name == 'artifact_chunk':
            path = 'native/' + event['path']
            safe_relative(path)
            raw = b''.join(base64.b64decode(part, validate=True) for part in event['base64'])
            if len(raw) > 32768 or path in exports or writer.paths.get(path, (0, ''))[0] != event['offset']:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native export offset/replay/chunk bound differs')
            writer.write(path, raw, append=path in writer.paths)
        elif name == 'artifact_end':
            path = 'native/' + event['path']
            safe_relative(path)
            if path in exports:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Duplicate native export end')
            if path not in writer.paths:
                writer.write(path, b'')
            if writer.paths[path] != (event['bytes'], event['sha256']):
                raise ContractError('HashMismatch', '', 'Actual complete native export bytes differ')
            exports[path] = {'path': path, 'bytes': event['bytes'], 'sha256': event['sha256']}
        elif name == 'finished':
            if (not root_saved or not native_owner_confirmed
                    or any(type(event.get(k)) is not int for k in ('contractExit', 'solverCalls', 'log_bytes'))
                    or event['solverCalls'] != budget.solver_calls or event['log_bytes'] != context.logs.charged['native']
                    or (event['contractExit'] == 0 and (type(event.get('nativeStageCount')) is not int
                        or event['nativeStageCount'] != 3 or len(context.native_actors) != 3))):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native final count differs from original shared journal')
            native_finished = event
            context.native_finished = True
        elif name == 'manager_finished':
            closed(event, 'event jobId runId generation nonce nativeUnitWaitExit managerContractExit payloadExitBytes payloadExitSha256')
            context.owner.require(event)
            if (native_finished is None or tail_precharge is None
                    or any(type(event[k]) is not int for k in ('nativeUnitWaitExit', 'managerContractExit', 'payloadExitBytes'))
                    or (native_finished['contractExit'] == 0 and event['nativeUnitWaitExit'] != 0)
                    or event['managerContractExit'] != native_finished['contractExit']
                    or event['payloadExitBytes'] != tail_precharge
                    or not isinstance(event['payloadExitSha256'], str)
                    or re.fullmatch('[0-9a-f]{64}', event['payloadExitSha256']) is None):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager finish differs from original native finish or payload precharge')
            payload_identity = {'bytes': tail_precharge, 'sha256': event['payloadExitSha256']}
            unit_wait_exit = event['nativeUnitWaitExit']
            try:
                channel.send({'action': 'manager_finish_ack', **context.owner.frame(),
                              'payloadExitBytes': tail_precharge, 'payloadExitSha256': event['payloadExitSha256']})
            except OSError as exc:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager control closed before finish acknowledgement') from exc
            manager_finished = True
        event_count += 1
        if name != 'artifact_chunk':
            writer.write('control/native-event-' + str(event_count) + '.json', encoded(event))
    channel.finish()
    context.native_payload_identity = payload_identity
    record({'event': 'block_native_return', **budget.history(), 'nativeExit': native_finished['contractExit'],
            'nativeUnitWaitExit': unit_wait_exit, 'runFinal': False, 'coordinatorExitPending': True})
    writer.write('control/native-export-inventory.json', encoded({'artifacts': list(exports.values()),
        'originalOwner': context.native_owner, 'nativeFinished': native_finished,
        'nativeUnitWaitExit': unit_wait_exit}))
    if native_finished['contractExit'] != 0:
        raise ContractError('StageFailure', '', 'Original native failure retained; no full seal')
    context.inspect_seal_authority()
    # The final inspection is now source-wired. Full publication additionally
    # consumes actual per-actor FD/namespace and final-usage originals; no default
    # zero or boolean can supply absent runtime/G2 observations.
    from tools.cfd.task20_sealing import seal_run
    return seal_run(context, exports, native_finished, budget)
