"""Actual configured host pipeline; real capabilities and original observer required."""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import time
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, safe_relative, strict_json
from tools.cfd.task20_authority import REQUIRED_ROLES
from tools.cfd.task20_caller import CallerLink
from tools.cfd.task20_context import RunContext
from tools.cfd.task20_protocol import conservative_guest_end, guest_deadline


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
        caller.deadline.remaining(time.monotonic())
        owner = {**job.native_owner(), 'jobId': value['jobId'], 'runId': value['runId'],
                 'generation': value['generation'], 'nonce': binding['nonce']}
        caller.deadline.remaining(time.monotonic())
        with job.claim(global_root, owner, preserve_record=True, deadline=caller.deadline,
                release_check=lambda: caller.deadline.remaining(time.monotonic()),
                writer_factory=lambda stream: job.LogicalWriter(run_root if continuation is None else run_root.with_name(run_root.name + '.partial'), binding['windowsPartition_bytes'],
                    binding['diagnosticReserve_bytes'], value['runId'], value['generation'], binding['nonce'],
                    service_handles={'service-control/active.claim': stream}, deadline=caller.deadline)) as writer:
            caller.deadline.remaining(time.monotonic())
            if continuation is not None:
                from tools.cfd.task20_transactions import publish_prepared
                from tools.cfd.task20_writer import flush_owned_directory
                parent, intent, response = continuation
                # The new request's original deadline includes preparation/copies.
                for path, data in (
                        ('prepared-request.json', value),
                        ('control/parent-final-usage.json', response['finalUsage']),
                        ('control/parent-live-observation.json', response)):
                    caller.deadline.remaining(time.monotonic())
                    writer.write(path, encoded(data), deadline=caller.deadline)
                published = False

                def rename(source: Path, target: Path) -> None:
                    nonlocal published
                    caller.deadline.remaining(time.monotonic())
                    job.rename_no_replace(source, target)
                    published = True

                def synchronize(path: Path) -> None:
                    caller.deadline.remaining(time.monotonic())
                    flush_owned_directory(path)
                    caller.deadline.remaining(time.monotonic())

                try:
                    caller.deadline.remaining(time.monotonic())
                    publish_prepared(writer, intent, (run_root, rename, synchronize), deadline=caller.deadline)
                    caller.deadline.remaining(time.monotonic())
                except (ContractError, OSError, job.ServiceFailure) as error:
                    if published:
                        raise ContractError('OwnershipOrRecoveryUnknown', '',
                            'Child published but its post-publication state is uncertain; preserve original claim and data: '
                            + str(error)) from error
                    raise
            context = RunContext(writer, job_path, binding, caller)
            context.parent_usage = continuation[2]['finalUsage'] if continuation is not None else None
            try:
                context.check()
                context.read_deadline.remaining(time.monotonic())
                context.logs.allocate(context.configuration.manager_log_bytes, deadline=context.read_deadline)
                context.check()
                context.read_deadline.remaining(time.monotonic())
                context.logs.append('manager', 'control/original-observer-bind.raw', b''.join(caller.control_frames),
                                    deadline=context.read_deadline)
                context.check()
                context.read_deadline.remaining(time.monotonic())
                from tools.cfd.task20_cancel import CancelEndpoint
                context.cancel_endpoint = CancelEndpoint(context.owner, context.deadline, context.logs, context.cancel)
                context.check()
                context.read_deadline.remaining(time.monotonic())
                writer.write('owner.json', encoded(owner), deadline=context.read_deadline)
                context.check()
                context.read_deadline.remaining(time.monotonic())
                writer.write('request.json', context.original_raw, deadline=context.read_deadline)
                context.check()
                context.read_deadline.remaining(time.monotonic())
                context.inspect_start_registration()
                return run_started(context)
            finally:
                context.close()
    except ContractError as error:
        code = job.contract_exit_code(error)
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
        context.logs.append('manager', journal, encoded(event), deadline=context.read_deadline)
    budget = BlockBudget(wall_s=value['budget']['wall_s'], solver_s=value['budget']['solverWall_s'],
        log_bytes=value['budget']['log_bytes'], grace_s=value['budget']['cancelGrace_s'],
        reserve_s=binding['stopSealReserve_s'], cumulative_wall_s=value['budget']['cumulativeWall_s'],
        cumulative_slots=value['budget']['cumulativeSolverCalls'], record=record,
        started=context.started, deadline=context.deadline.end)
    channel = context.exchange('execute', 'control/native-manager')
    context.manager_started = True
    def send(frame: Record) -> None:
        try:
            channel.send(frame, pulse=context.check, stop_deadline=lambda: context.cancel_deadline)
        except (ContractError, OSError) as exc:
            if context._cancel.is_set():
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Cancellation interrupted a private control write; delivery and cleanup remain unconfirmed') from exc
            raise
    sample_nonce = str(uuid.uuid4())
    h0 = time.monotonic()
    grant = {'manager_bytes': context.configuration.manager_log_bytes,
             'native_bytes': value['budget']['log_bytes'] - context.configuration.manager_log_bytes,
             'log_bytes': value['budget']['log_bytes']}
    send({'action': 'deadline_sample_request', **context.owner.frame(), 'sampleNonce': sample_nonce, 'logGrant': grant})
    sample = channel.receive(pulse=context.check)
    context.owner.require(sample)
    if sample.get('event') != 'deadline_sample' or sample.get('sampleNonce') != sample_nonce:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager sample differs')
    sample_h1 = time.monotonic()
    dg = guest_deadline(sample, context.deadline, (h0, sample_h1, context.configuration.clock_error_s))
    context.native_clock = {k: sample[k] for k in ('bootId', 'timeNamespaceInode')}
    context.native_clock['guestDeadline_s'] = dg.end
    send({'action': 'deadline_grant', **context.owner.frame(), 'sampleNonce': sample_nonce, 'guestDeadline_s': dg.end})
    exports, event_count, native_finished, root_saved = {}, 0, None, False
    native_owner_confirmed, manager_finished = False, False
    seal_origin_precharge = payload_precharge = None
    stderr_ledger = None
    helper_ledger = None
    from tools.cfd.task20_native_protocol import NativeLogLedger, decode_export_chunk, is_native_log_export
    native_ledger = NativeLogLedger(context.owner)
    payload_identity = unit_wait_exit = None
    next_lease = 0.0
    in_event = False

    def stderr_reply(event: Record, cutoff) -> Record:
        nonlocal stderr_ledger
        if stderr_ledger is None:
            from tools.cfd.task20_helper_protocol import StderrLedger
            stderr_ledger = StderrLedger(context.owner, context.configuration.file_bytes)
        if event['event'] == 'manager_log_precharge':
            return stderr_ledger.precharge(event, context.logs, cutoff)
        return stderr_ledger.commit(event, cutoff)

    def helper_reply(event: Record, cutoff) -> Record:
        nonlocal helper_ledger
        if helper_ledger is None:
            from tools.cfd.task20_helper_protocol import HelperLedger
            helper = context.configuration.manager_helper
            if helper is None:
                raise ContractError('RuntimeBlocked', '', 'Original manager helper pin is missing')
            helper_ledger = HelperLedger(context.owner, helper.sha256, sample['bootId'],
                                         context.configuration.file_bytes)
        if event['event'] == 'manager_helper_precharge':
            return helper_ledger.precharge(event, context.logs, cutoff)
        return helper_ledger.commit(event, cutoff)

    def drain_cancel() -> None:
        nonlocal event_count
        cutoff = context.cancel_deadline
        if cutoff is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cancellation deadline is unavailable')
        end = conservative_guest_end(sample['guestMonotonic_s'], cutoff.end, sample_h1,
                                     context.configuration.clock_error_s)
        guest_end = min(end, dg.end)
        if not math.isfinite(guest_end) or guest_end <= 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original guest cancellation deadline is unavailable')

        def cleanup_check() -> None:
            context.check_cancel_cleanup()
            cutoff.remaining(time.monotonic())

        def cleanup_send(frame: Record) -> None:
            try:
                channel.send(frame, deadline=cutoff, pulse=cleanup_check, stop_deadline=lambda: cutoff)
            except (ContractError, OSError) as exc:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Cleanup control delivery or acknowledgement is unconfirmed') from exc

        cleanup_check()
        suspended_stderr = (stderr_ledger is not None and stderr_ledger.usable
                            and stderr_ledger.pending is not None)
        if ((not native_ledger.usable or native_ledger.pending is not None)
                or (stderr_ledger is not None and not stderr_ledger.usable)
                or (helper_ledger is not None and
                    (not helper_ledger.usable or helper_ledger.pending is not None
                     or suspended_stderr and helper_ledger.active is not None))):
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                'Cancellation interrupted an unconfirmed manager spool transaction')
        cleanup_send({'action': 'cancel_deadline', **context.owner.frame(), 'guestDeadline_s': guest_end})
        if not suspended_stderr:
            cleanup_send({'action': 'cancel', **context.owner.frame()})
        cleanup_started = False
        while True:
            cleanup_check()
            try:
                event = channel.receive(pulse=cleanup_check)
            except ContractError as exc:
                if suspended_stderr and exc.code == 'OwnershipOrRecoveryUnknown':
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Cancellation deadline sent, but an unconfirmed manager spool transaction remains; '
                        'cleanup handoff was not confirmed') from exc
                raise
            name = event.get('event')
            if name == 'error':
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Manager error retained; original unit, descendant and transport cleanup remain unproved')
            if not cleanup_started:
                if not suspended_stderr and name == 'manager_log_precharge':
                    if helper_ledger is not None and helper_ledger.active is not None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '',
                            'Queued stderr cannot be suspended while a helper is active')
                    complete = False
                    try:
                        cleanup_check()
                        acknowledgement = stderr_reply(event, context.read_deadline)
                        event_count += 1
                        context.logs.append('manager', 'control/native-event-' + str(event_count) + '.json',
                                            encoded(event), deadline=context.read_deadline)
                        cleanup_check()
                        cleanup_send(acknowledgement)
                        complete = True
                    finally:
                        if not complete and stderr_ledger is not None:
                            stderr_ledger.invalidate()
                    suspended_stderr = True
                    continue
                if name != 'manager_cleanup_begin':
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'An unacknowledged pre-cancellation event prevents safe cleanup accounting')
                keys = 'event jobId runId generation nonce guestDeadline_s'
                if suspended_stderr:
                    keys += ' stderrPrecharge'
                closed(event, keys)
                context.owner.require(event)
                reported = event['guestDeadline_s']
                if (type(reported) not in (int, float) or not math.isfinite(reported)
                        or not 0 < reported <= guest_end):
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Manager cleanup did not retain the original cancellation deadline')
                if suspended_stderr:
                    from tools.cfd.task20_helper_protocol import require_stderr_precharge
                    require_stderr_precharge(event['stderrPrecharge'], stderr_ledger.pending[0])
                event_count += 1
                context.logs.append('manager', 'control/native-event-' + str(event_count) + '.json',
                                    encoded(event), deadline=context.read_deadline)
                cleanup_check()
                if suspended_stderr:
                    cleanup_send({'action': 'manager_cleanup_begin_ack', **context.owner.frame(),
                                  'guestDeadline_s': reported, 'stderrPrecharge': stderr_ledger.pending[0]})
                cleanup_started = True
                continue
            if suspended_stderr and name not in ('manager_helper_precharge', 'manager_helper_commit'):
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Suspended stderr may not be resumed during cleanup')
            if name not in ('manager_log_precharge', 'manager_log_commit',
                            'manager_helper_precharge', 'manager_helper_commit'):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected event during cancellation cleanup')
            if (not suspended_stderr and stderr_ledger is not None
                    and stderr_ledger.pending is not None and name != 'manager_log_commit'):
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'An original manager stderr precharge remains uncommitted')
            is_helper = name in ('manager_helper_precharge', 'manager_helper_commit')
            is_stderr = name in ('manager_log_precharge', 'manager_log_commit')
            complete = False
            try:
                cleanup_check()
                acknowledgement = (helper_reply(event, context.read_deadline) if is_helper
                                   else stderr_reply(event, context.read_deadline))
                event_count += 1
                context.logs.append('manager', 'control/native-event-' + str(event_count) + '.json',
                                    encoded(event), deadline=context.read_deadline)
                cleanup_check()
                cleanup_send(acknowledgement)
                complete = True
            finally:
                if is_helper and not complete and helper_ledger is not None:
                    helper_ledger.invalidate()
                if is_stderr and not complete and stderr_ledger is not None:
                    stderr_ledger.invalidate()

    def pulse() -> None:
        nonlocal next_lease
        now = time.monotonic()
        context.deadline.remaining(now)
        context.cancel_endpoint.poll()
        if context._cancel.is_set():
            if in_event:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Cancellation interrupted an unacknowledged manager event; preserve its original transaction')
            drain_cancel()
        if root_saved and now >= next_lease:
            context.caller.check_job()
            try:
                send({'action': 'lease', **context.owner.frame()})
            except OSError as exc:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager control closed before finish') from exc
            next_lease = now + min(.5, binding['lease_s'] / 2)
    while not manager_finished:
        pulse()
        event = channel.receive(pulse=pulse)
        in_event = True
        name = event.get('event')
        acknowledgement = None
        if stderr_ledger is not None and stderr_ledger.pending is not None and name != 'manager_log_commit':
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                'An original manager stderr precharge remains uncommitted')
        if payload_precharge is not None and name != 'manager_finished':
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected event after payload precharge')
        if native_finished is not None and name not in ('payload_exit_precharge', 'manager_finished'):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected native or manager event after native finish')
        if name == 'ownership_ready':
            context.owner.require(event)
            if helper_ledger is not None:
                helper_ledger.require_complete()
            if context.native_owner is not None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Ownership-ready replay')
            context.native_owner = event['nativeOwner']
            context.root_binding_hash = digest(encoded(context.root_bindings()))
            acknowledgement = {'action': 'root_binding', **context.owner.frame(),
                               'rootBindingSha256': context.root_binding_hash}
        elif name == 'seal_origin_precharge':
            closed(event, 'event jobId runId generation nonce rootBindingSha256 bytes sha256')
            context.owner.require(event)
            if (context.native_owner is None or root_saved or seal_origin_precharge is not None
                    or event['rootBindingSha256'] != context.root_binding_hash
                    or type(event['bytes']) is not int or event['bytes'] <= 0
                    or not isinstance(event['sha256'], str)
                    or re.fullmatch('[0-9a-f]{64}', event['sha256']) is None):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Invalid, stale or repeated seal origin precharge')
            context.logs.charge('manager', event['bytes'], deadline=context.read_deadline)
            seal_origin_precharge = {'bytes': event['bytes'], 'sha256': event['sha256']}
            acknowledgement = {'action': 'seal_origin_precharge_ack', **context.owner.frame(),
                               'rootBindingSha256': context.root_binding_hash, **seal_origin_precharge}
        elif name == 'root_binding_saved':
            closed(event, 'event jobId runId generation nonce rootBindingSha256 originBytes originSha256')
            context.owner.require(event)
            if (root_saved or seal_origin_precharge is None or event['rootBindingSha256'] != context.root_binding_hash
                    or type(event['originBytes']) is not int
                    or event['originBytes'] != seal_origin_precharge['bytes']
                    or event['originSha256'] != seal_origin_precharge['sha256']):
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
        elif name in ('manager_log_precharge', 'manager_log_commit'):
            acknowledgement = stderr_reply(event, context.read_deadline)
        elif name in ('manager_helper_precharge', 'manager_helper_commit'):
            acknowledgement = helper_reply(event, context.read_deadline)
        elif name == 'log_precharge':
            if (not native_owner_confirmed or
                    (event.get('stream') != 'native.events.jsonl' and not context.native_actors)):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log precharge preceded its original stage')
            stage = next(reversed(context.native_actors.values()))['name'] if context.native_actors else ''
            acknowledgement = native_ledger.precharge(event, stage, context.logs, context.read_deadline)
        elif name == 'payload_exit_precharge':
            closed(event, 'event jobId runId generation nonce rootBindingSha256 bytes sha256')
            context.owner.require(event)
            if (not root_saved or payload_precharge is not None
                    or event['rootBindingSha256'] != context.root_binding_hash
                    or type(event['bytes']) is not int or event['bytes'] <= 0
                    or not isinstance(event['sha256'], str)
                    or re.fullmatch('[0-9a-f]{64}', event['sha256']) is None):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Invalid, stale or repeated native payload precharge')
            context.logs.charge('manager', event['bytes'], deadline=context.read_deadline)
            payload_precharge = {'bytes': event['bytes'], 'sha256': event['sha256']}
            acknowledgement = {'action': 'payload_exit_precharge_ack', **context.owner.frame(),
                               'rootBindingSha256': context.root_binding_hash, **payload_precharge}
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
            raw = decode_export_chunk(event)
            if path in exports or writer.paths.get(path, (0, ''))[0] != event['offset']:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native export offset/replay/chunk bound differs')
            if is_native_log_export(event['path']):
                context.logs.append('manager', path, raw, deadline=context.read_deadline)
            else:
                writer.write(path, raw, append=path in writer.paths, deadline=context.read_deadline)
        elif name == 'artifact_end':
            path = 'native/' + event['path']
            safe_relative(path)
            if path in exports:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Duplicate native export end')
            if path not in writer.paths:
                writer.write(path, b'', deadline=context.read_deadline)
            if writer.paths[path] != (event['bytes'], event['sha256']):
                raise ContractError('HashMismatch', '', 'Actual complete native export bytes differ')
            exports[path] = {'path': path, 'bytes': event['bytes'], 'sha256': event['sha256']}
        elif name == 'finished':
            if (not root_saved or not native_owner_confirmed
                    or any(type(event.get(k)) is not int for k in ('contractExit', 'solverCalls', 'log_bytes'))
                    or event['solverCalls'] != budget.solver_calls
                    or event['log_bytes'] != context.logs.snapshot(deadline=context.read_deadline)[1]['native']
                    or (event['contractExit'] == 0 and (type(event.get('nativeStageCount')) is not int
                        or event['nativeStageCount'] != 3 or len(context.native_actors) != 3))):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native final count differs from original shared journal')
            if event['contractExit'] == 0:
                native_ledger.verify_exports(writer, exports, context.configuration.file_bytes,
                                             context.read_deadline, pulse)
            native_finished = event
            context.native_finished = True
        elif name == 'manager_finished':
            closed(event, 'event jobId runId generation nonce nativeUnitWaitExit managerContractExit payloadExitBytes payloadExitSha256')
            context.owner.require(event)
            if helper_ledger is not None:
                helper_ledger.require_complete()
            if (native_finished is None or payload_precharge is None
                    or any(type(event[k]) is not int for k in ('nativeUnitWaitExit', 'managerContractExit', 'payloadExitBytes'))
                    or (native_finished['contractExit'] == 0 and event['nativeUnitWaitExit'] != 0)
                    or event['managerContractExit'] != native_finished['contractExit']
                    or event['payloadExitBytes'] != payload_precharge['bytes']
                    or event['payloadExitSha256'] != payload_precharge['sha256']):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager finish differs from original native finish or payload precharge')
            payload_identity = dict(payload_precharge)
            unit_wait_exit = event['nativeUnitWaitExit']
            acknowledgement = {'action': 'manager_finish_ack', **context.owner.frame(),
                               'payloadExitBytes': payload_precharge['bytes'],
                               'payloadExitSha256': payload_precharge['sha256']}
            manager_finished = True
        event_count += 1
        is_helper = name in ('manager_helper_precharge', 'manager_helper_commit')
        is_stderr = name in ('manager_log_precharge', 'manager_log_commit')
        is_native_log = name == 'log_precharge'
        complete = False
        try:
            if name != 'artifact_chunk':
                pulse()
                path = 'control/native-event-' + str(event_count) + '.json'
                context.logs.append('manager', path, encoded(event), deadline=context.read_deadline)
                pulse()
            if acknowledgement is not None:
                try:
                    send(acknowledgement)
                except OSError as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager control closed before acknowledgement') from exc
            if is_native_log:
                native_ledger.complete()
            complete = True
        finally:
            if is_helper and not complete:
                helper_ledger.invalidate()
            if is_stderr and not complete:
                stderr_ledger.invalidate()
            if is_native_log and not complete:
                native_ledger.invalidate()
        in_event = False
    channel.finish(pulse=context.check)
    context.native_payload_identity = payload_identity
    record({'event': 'block_native_return', **budget.history(), 'nativeExit': native_finished['contractExit'],
            'nativeUnitWaitExit': unit_wait_exit, 'runFinal': False, 'coordinatorExitPending': True})
    context.logs.append('manager', 'control/native-export-inventory.json', encoded({'artifacts': list(exports.values()),
        'originalOwner': context.native_owner, 'nativeFinished': native_finished,
        'nativeUnitWaitExit': unit_wait_exit}), deadline=context.read_deadline)
    if native_finished['contractExit'] != 0:
        raise ContractError('StageFailure', '', 'Original native failure retained; no full seal')
    context.inspect_seal_authority()
    # The final inspection is now source-wired. Full publication additionally
    # consumes actual per-actor FD/namespace and final-usage originals; no default
    # zero or boolean can supply absent runtime/G2 observations.
    from tools.cfd.task20_sealing import seal_run
    return seal_run(context, exports, native_finished, budget)
