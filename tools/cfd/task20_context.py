"""Original live coordinator transaction; no deserialization or authority factory."""
from __future__ import annotations

from enum import StrEnum
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid

from tools.cfd.contracts import ContractError, Record, digest, encoded, read_bytes, strict_json
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_caller import CallerLink
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_configuration import load_configuration, require_accounted_unit_clients
from tools.cfd.task20_protocol import (Deadline, Owner, TighteningDeadline, check_inspector_identity,
                                       check_seal_reply, conservative_guest_end, guest_deadline,
                                       inspector_cgroup_path, seal_request)
from tools.cfd.task20_writer import PinnedDirectory


class SealState(StrEnum):
    UNCHECKED = 'unchecked'
    REQUEST_OUTSTANDING = 'request_outstanding'
    NATIVE_CHECKED = 'native_checked'
    SEAL_ONLY = 'seal_only'
    CONSUMED = 'consumed'
    INVALID = 'invalid'


class RunContext:
    """Live original caller/claim/writer and directly owned child chain.

    A JSON object, reader-origin sentinel or callback cannot establish this
    state. Constructor requires the actual original inherited caller link and
    actual held claim/root objects. Native authorization is performed only by
    inspect_seal_authority's fixed child and is never returned as a token.
    """
    def __init__(self, writer, job_path: Path, binding: Record, caller: CallerLink):
        from tools.cfd import job
        if not isinstance(caller, CallerLink) or not isinstance(writer, job.LogicalWriter):
            raise ContractError('RuntimeBlocked', '', 'Original live caller and same bounded writer required')
        caller.check()
        caller.deadline.remaining(time.monotonic())
        self.pid = os.getpid()
        self.self_owner = job.native_owner()
        caller.deadline.remaining(time.monotonic())
        from tools.cfd.task20_observer import current_identity
        self.self_identity = current_identity()
        caller.deadline.remaining(time.monotonic())
        self.caller, self.writer = caller, writer
        self.job_path = job_path
        self.original_raw = read_bytes(job_path.parent, job_path.name)
        caller.deadline.remaining(time.monotonic())
        self.value = strict_json(self.original_raw)
        self.binding = strict_json(encoded(binding))
        self.owner = Owner(self.value['jobId'], self.value['runId'], self.value['generation'], binding['nonce'])
        if caller.owner != self.owner or (writer.run_id, writer.generation, writer.nonce) != (
                self.owner.run_id, self.owner.generation, self.owner.nonce):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Caller, claim and original writer tuple differ')
        claim = writer.service_handles.get('service-control/active.claim')
        if claim is None or claim.closed:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original exclusive claim handle missing')
        claim.seek(0)
        caller.deadline.remaining(time.monotonic())
        self.claim_raw = claim.read(65537)
        caller.deadline.remaining(time.monotonic())
        self.owner.require(strict_json(self.claim_raw))
        claim_info = os.fstat(claim.fileno())
        caller.deadline.remaining(time.monotonic())
        self.claim_id = (claim_info.st_dev, claim_info.st_ino)
        if Path(binding['windowsRoot']) / self.owner.run_id != writer.root:
            raise ContractError('UnsafePath', '', 'Original writer is not the fixed registered run root')
        self.configuration = load_configuration(self.value, job_path.parent)
        caller.deadline.remaining(time.monotonic())
        if binding['lease_s'] + self.configuration.stop_bound_s > self.value['budget']['cancelGrace_s']:
            raise ContractError('RuntimeBlocked', '', 'Lease detection plus actual stop/proof bound exceeds original cancellation grace')
        self.deadline = Deadline(caller.deadline.end, binding['stopSealReserve_s'])
        self.read_deadline = TighteningDeadline(self.deadline)
        self.started = caller.started
        self.roots: list[PinnedDirectory] = []
        try:
            for path in (writer.root, *writer.root.parents):
                self.roots.append(PinnedDirectory(path))
                caller.deadline.remaining(time.monotonic())
            self.logs = SharedLogs(writer, self.value['budget']['log_bytes'], deadline=self.read_deadline)
        except BaseException:
            self.close()
            raise
        self.exchanges: list[OwnedExchange] = []
        self.threads = caller._read_threads
        self._drained_threads: tuple[threading.Thread, ...] | None = None
        self._drained_thread_identities: tuple[tuple[str, int, int], ...] | None = None
        self.native_owner: Record | None = None
        self.native_clock: Record | None = None
        self.native_actors: dict[str, Record] = {}
        self.native_payload_identity: Record | None = None
        self.root_binding_hash: str | None = None
        self.sequence = 0
        self.state = SealState.UNCHECKED
        self._request: Record | None = None
        self._authority_transcript: Record | None = None
        self._authority_exchange: OwnedExchange | None = None
        self.native_originals: Record | None = None
        self._payload_refs: Record | None = None
        self._cancel = threading.Event()
        self.cancel_deadline: Deadline | None = None
        self.commit_lock = threading.Lock()
        self._closed = False
        self._start_admitted = False
        self.receipt_temp = 'service-control/' + self.owner.run_id + '.seal.tmp'
        self.receipt_final = 'service-control/' + self.owner.run_id + '.seal.json'
        self._readonly_receipt = None
        self.manager_started = False
        self.native_finished = False
        self.solver_slots = 0
        self.solver_launches = 0
        self.cancel_endpoint = None

    def check(self) -> None:
        self._check_live(allow_cancelled=False)

    def check_cancel_cleanup(self) -> None:
        """Check the original owner while only bounded cancellation cleanup is allowed."""
        self._check_live(allow_cancelled=True)

    def _check_live(self, *, allow_cancelled: bool) -> None:
        from tools.cfd.job import native_owner
        if self._closed or self.pid != os.getpid() or native_owner() != self.self_owner:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original coordinator context/process was replaced or closed')
        cutoff = self.read_deadline if allow_cancelled else self.deadline
        cutoff.remaining(time.monotonic())
        if allow_cancelled and (not self._cancel.is_set() or self.cancel_deadline is None):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cancellation deadline is unavailable')
        if self.state in (SealState.SEAL_ONLY, SealState.CONSUMED):
            self.drained_threads()
        endpoint = getattr(self, 'cancel_endpoint', None)
        if endpoint is not None:
            endpoint.poll()
            cutoff.remaining(time.monotonic())
        if self._cancel.is_set() and not allow_cancelled:
            raise ContractError('Cancelled', '', 'Original cancellation observed before commit')
        self.caller.check()
        cutoff.remaining(time.monotonic())
        if allow_cancelled:
            self.caller.check_job()
            cutoff.remaining(time.monotonic())
        original_raw = read_bytes(self.job_path.parent, self.job_path.name)
        cutoff.remaining(time.monotonic())
        if original_raw != self.original_raw:
            self.state = SealState.INVALID
            raise ContractError('HashMismatch', '', 'Original admitted request bytes changed')
        for root in self.roots:
            root.identity()
            cutoff.remaining(time.monotonic())
        stream = self.writer.service_handles.get('service-control/active.claim')
        if stream is None or stream.closed:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original exclusive claim identity was lost')
        info = os.fstat(stream.fileno())
        cutoff.remaining(time.monotonic())
        if (info.st_dev, info.st_ino) != self.claim_id:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original exclusive claim identity was lost')
        stream.seek(0)
        cutoff.remaining(time.monotonic())
        claim_raw = stream.read(65537)
        cutoff.remaining(time.monotonic())
        while not self.writer.mutex.acquire(timeout=min(.05, cutoff.remaining(time.monotonic()))):
            if endpoint is not None:
                endpoint.poll()
                cutoff.remaining(time.monotonic())
            if self._cancel.is_set() and not allow_cancelled:
                raise ContractError('Cancelled', '', 'Original cancellation observed before commit')
        try:
            poisoned = self.writer.poisoned
        finally:
            self.writer.mutex.release()
        if claim_raw != self.claim_raw or poisoned:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Claim changed or original journal has pending uncertainty')
        if self._cancel.is_set() and not allow_cancelled:
            raise ContractError('Cancelled', '', 'Original cancellation observed before commit')
        cutoff.remaining(time.monotonic())

    def __reduce__(self):
        raise ContractError('RuntimeBlocked', '', 'Live coordinator context cannot be serialized')

    def __copy__(self):
        raise ContractError('RuntimeBlocked', '', 'Live coordinator context cannot be copied')

    def synchronize(self, path: Path) -> None:
        """Actual finite owned-directory flush; unsupported/error is not durability."""
        import ctypes
        from ctypes import wintypes
        self.check()
        if path not in (self.writer.root, self.writer.root.parent,
                        self.writer.root / 'package.partial', self.writer.root / 'sealed'):
            raise ContractError('UnsafePath', '', 'Directory flush escaped fixed sealing roots')
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        api.CreateFileW.restype = wintypes.HANDLE
        api.FlushFileBuffers.argtypes = (wintypes.HANDLE,)
        api.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = api.CreateFileW(str(path), 0xC0000000, 3, None, 3, 0x02200000, None)
        if handle == wintypes.HANDLE(-1).value:
            raise ContractError('StorageFailure', '', 'Actual target directory flush handle is unavailable: ' + str(ctypes.get_last_error()))
        try:
            if not api.FlushFileBuffers(handle):
                raise ContractError('StorageFailure', '', 'Actual target directory flush failed: ' + str(ctypes.get_last_error()))
        finally:
            if not api.CloseHandle(handle):
                raise ctypes.WinError(ctypes.get_last_error())
        self.check()

    def cancel(self, observed_at: float | None = None) -> Deadline | None:
        received = time.monotonic() if observed_at is None else observed_at
        if self.state == SealState.CONSUMED:
            self.late_cancel_s = received
            return None
        if self.cancel_deadline is None:
            self.cancel_deadline = self.deadline.cancel(received, self.value['budget']['cancelGrace_s'])
        self.read_deadline.shorten(self.cancel_deadline)
        self._cancel.set()
        self.state = SealState.INVALID
        return self.cancel_deadline

    def _registered_threads(self) -> list[threading.Thread]:
        return self.threads + [thread for channel in self.exchanges for thread in channel.threads]

    def drained_threads(self) -> list[threading.Thread]:
        threads = self._registered_threads()
        if (self.state not in (SealState.SEAL_ONLY, SealState.CONSUMED)
                or self._drained_threads is None or self._drained_thread_identities is None
                or len(threads) != len(self._drained_threads)
                or len(threads) != len(self._drained_thread_identities)
                or any(thread is not original for thread, original in zip(threads, self._drained_threads))
                or any(thread.is_alive() or type(thread.ident) is not int or type(thread.native_id) is not int
                       or (thread.name, thread.ident, thread.native_id) != identity
                       for thread, identity in zip(threads, self._drained_thread_identities))):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original joined thread set changed after S3 drain')
        return threads

    def register_thread(self, thread: threading.Thread) -> None:
        if self.state in (SealState.SEAL_ONLY, SealState.CONSUMED, SealState.INVALID):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'No new auxiliary actor after payload drain')
        if not isinstance(thread, threading.Thread) or any(thread is original for original in self._registered_threads()):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original actual thread registration required once')
        self.threads.append(thread)

    def exchange(self, action: str, prefix: str, *, seal: bool = False) -> OwnedExchange:
        self.check()
        if self.state in (SealState.SEAL_ONLY, SealState.CONSUMED, SealState.INVALID):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'No new helper after S3')
        if action == 'execute' and not self._start_admitted:
            raise ContractError('RuntimeBlocked', '', 'A fresh original owned protected-registration read must precede privileged runtime activation')
        if action == 'execute' and self.cancel_endpoint is None:
            raise ContractError('RuntimeBlocked', '', 'Original cancellation endpoint and S3 nonblocking handoff are not yet source-wired; no privileged manager may start')
        if action == 'execute':
            require_accounted_unit_clients(self.configuration)
        from tools.cfd.job import _bridge_argv
        runtime = dict(self.binding, _budget=self.value['budget'], _remaining_s=self.deadline.remaining(time.monotonic()))
        argv = _bridge_argv(runtime, self.job_path, action, seal_inspection=seal)
        child = subprocess.Popen(argv, cwd=Path(__file__).resolve().parents[2],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)
        try:
            channel = OwnedExchange(child, self.deadline, self.logs, prefix, read_deadline=self.read_deadline)
            expected_bridge = Path(os.environ['SystemRoot']) / 'System32/wsl.exe'
            if Path(channel.identity['imagePath']).resolve() != expected_bridge.resolve():
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual private child image differs from fixed bridge')
            self.exchanges.append(channel)
            return channel
        except BaseException:
            if child.stdin and not child.stdin.closed:
                child.stdin.close()
            raise

    def inspect_start_registration(self) -> None:
        """One owned read-only query before manager activation; not runtime ready.

        The public diagnostic Record cannot be passed here. Actual manager and
        native stages independently reread protected registration/capabilities.
        """
        self.check()
        if self._start_admitted or self.exchanges:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original start registration query replay')
        channel = self.exchange('inspect', 'control/start-registration')
        facts = channel.receive(pulse=self.check)
        channel.finish(pulse=self.check)
        if facts.get('status') != 'authority_only' or facts.get('runtimeReady') is not False:
            raise ContractError('RuntimeBlocked', '', 'Original protected registration response missing')
        from tools.cfd.task20_authority import match_entry
        proof = facts.get('authority')
        if not isinstance(proof, dict):
            raise ContractError('RuntimeBlocked', '', 'Actual protected registration data missing')
        binding_art = next(a for a in self.value['inputArtifacts'] if a['role'] == 'service_runtime_binding')
        approval = next(a for a in self.value['inputArtifacts'] if a['id'] == self.binding['approvalRef'])
        entry = {k: proof[k] for k in ('configId', 'jobId', 'runId', 'generation', 'bindingSha256', 'approvalSha256', 'evidence')}
        match_entry(encoded({'entries': [entry]}), self.value, (binding_art, approval))
        self.check()
        self._start_admitted = True

    def root_bindings(self) -> Record:
        if self.native_owner is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual original native owner has not been received')
        native_identity = {k: self.native_owner[k] for k in
            ('uid', 'sessionId', 'pid', 'startTicks', 'pgid', 'bootId', 'cgroupPath', 'cgroupInode', 'unitName', 'unitInvocationId')}
        return {'windowsRoots': [r.identity() for r in self.roots], 'storage': self.binding['storage'],
                'nativeOwner': native_identity, **self.owner.frame()}

    def inspect_seal_authority(self) -> None:
        """No supplied reply/callback: fixed owned inspection, actual wait and join."""
        self.check()
        if self.state != SealState.UNCHECKED or self.native_clock is None or self.root_binding_hash is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original ready/root/clock context missing or seal operation replayed')
        self.sequence += 1
        policy = next(a for a in self.value['outputArtifacts'] if a['role'] == 'budget_policy')
        inputs = self.value['inputArtifacts']
        binding_art = next(a for a in inputs if a['role'] == 'service_runtime_binding')
        approval = next(a for a in inputs if a['id'] == self.binding['approvalRef'])
        policy_value = strict_json(read_bytes(self.job_path.parent, policy['path']))
        bindings = {'requestSha256': digest(self.original_raw), 'bindingSha256': binding_art['sha256'],
            'approvalSha256': approval['sha256'], 'policySnapshotHash': policy['sha256'],
            'inputInventoryHash': policy_value['inputInventoryHash'],
            'sourceManifestSha256': digest(encoded([{'path': p, 'sha256': h} for p, h in self.configuration.dependencies])),
            'rootBindingSha256': self.root_binding_hash}
        request = seal_request(self.owner, bindings, str(uuid.uuid4()), self.sequence, str(uuid.uuid4()))
        self._request, self.state = request, SealState.REQUEST_OUTSTANDING
        request_sent, finish_started = False, False
        try:
            channel = self.exchange('inspect', 'control/seal-authority-' + request['operationId'], seal=True)

            def send(frame: Record) -> None:
                channel.send(frame, pulse=self.check, stop_deadline=lambda: self.cancel_deadline)

            def reject_error(frame: Record) -> None:
                if frame.get('event') == 'error':
                    code, reason = frame.get('code'), frame.get('reason')
                    if type(code) is not str or not code or type(reason) is not str or not reason:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Malformed native inspector error')
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                                        'Native inspector reported ' + code + ': ' + reason
                                        + '; inspector cleanup remains unconfirmed')

            h0, sample_nonce = time.monotonic(), str(uuid.uuid4())
            send({'action': 'deadline_sample_request', **self.owner.frame(), 'sampleNonce': sample_nonce})
            sample = channel.receive(pulse=self.check)
            reject_error(sample)
            self.owner.require(sample)
            if (sample.get('event') != 'deadline_sample' or sample.get('sampleNonce') != sample_nonce
                    or type(self.native_clock.get('timeNamespaceInode')) is not int
                    or any(type(sample.get(k)) is not type(self.native_clock[k])
                           or sample.get(k) != self.native_clock[k] for k in ('bootId', 'timeNamespaceInode'))):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original seal inspector clock/nonce changed')
            try:
                sampled_identity = dict(check_inspector_identity(
                    self.owner.run_id, sample.get('readerIdentity'), self.native_clock))
            except ContractError as error:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Native inspector sample rejected (' + error.code + ': ' + error.reason
                    + '); inspector cleanup remains unconfirmed') from error
            sample_h1 = time.monotonic()
            end = guest_deadline(sample, self.deadline, (h0, sample_h1, self.configuration.clock_error_s)).end
            end = min(end, self.native_clock['guestDeadline_s'])
            send({'action': 'deadline_grant', **self.owner.frame(), 'sampleNonce': sample_nonce, 'guestDeadline_s': end})
            send(request)
            request_sent = True
            helper_ledger = None
            while True:
                originals = channel.receive(pulse=self.check)
                reject_error(originals)
                if originals.get('event') not in ('manager_helper_precharge', 'manager_helper_commit'):
                    break
                if helper_ledger is None:
                    helper = self.configuration.manager_helper
                    if helper is None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '',
                            'Original inspector helper pin is missing; inspector cleanup remains unconfirmed')
                    from tools.cfd.task20_helper_protocol import InspectorHelperLedger
                    helper_ledger = InspectorHelperLedger(self.owner, helper.sha256, self.native_clock,
                                                          self.configuration.file_bytes, sampled_identity)
                complete = False
                try:
                    if originals['event'] == 'manager_helper_precharge':
                        acknowledgement = helper_ledger.precharge(originals, self.logs, self.read_deadline)
                    else:
                        acknowledgement = helper_ledger.commit(originals, self.read_deadline)
                    self.check()
                    path = 'control/seal-authority-' + request['operationId'] + '/helper-events.jsonl'
                    self.logs.append('manager', path, encoded(originals), deadline=self.read_deadline)
                    self.check()
                    try:
                        send(acknowledgement)
                    except (ContractError, OSError) as error:
                        raise ContractError('OwnershipOrRecoveryUnknown', '',
                            'Inspector helper ACK delivery is unconfirmed; inspector cleanup remains unconfirmed') from error
                    complete = True
                finally:
                    if not complete:
                        helper_ledger.invalidate()
            from tools.cfd.task20_helper_protocol import INSPECTOR_QUERY_LIMIT
            if helper_ledger is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Inspector helper accounting is missing; inspector cleanup remains unconfirmed')
            try:
                helper_ledger.require_complete()
            except ContractError as error:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Inspector helper accounting is incomplete (' + error.reason
                    + '); inspector cleanup remains unconfirmed') from error
            if (len(helper_ledger.receipts) != INSPECTOR_QUERY_LIMIT
                    or any(receipt['exit'] != 0 for receipt in helper_ledger.receipts)):
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Both original inspector helper queries must finish successfully; inspector cleanup remains unconfirmed')
            self.owner.require(originals)
            if (originals.get('event') != 'seal_native_originals' or any(
                    type(originals.get(k)) is not type(request[k]) or originals.get(k) != request[k]
                    for k in ('operationId', 'sequence', 'challenge'))):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native originals are not from this owned operation')
            reply_data = channel.receive(pulse=self.check)
            reject_error(reply_data)
            try:
                reply = check_seal_reply(request, reply_data, self.native_clock)
            except ContractError as error:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Native inspector reply rejected (' + error.code + ': ' + error.reason
                    + '); inspector cleanup remains unconfirmed') from error
            pending = originals.get('nativeInspectorPending')
            identity = reply['readerIdentity']
            if (type(pending) is not dict or pending.keys() != identity.keys()
                    or any(type(pending[key]) is not type(identity[key]) or pending[key] != identity[key]
                           for key in identity)):
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Native originals and reply differ in inspector identity; inspector cleanup remains unconfirmed')
            if any(type(sampled_identity[key]) is not type(identity[key]) or sampled_identity[key] != identity[key]
                   for key in identity):
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Native sample and reply differ in inspector identity; inspector cleanup remains unconfirmed')
            target = originals.get('finalCounterTarget')
            if (type(target) is not dict
                    or target.keys() != {'group', 'inode', 'bootId', 'timeNamespaceInode'}
                    or target['group'] != inspector_cgroup_path(self.owner.run_id).rsplit('/', 1)[0]
                    or type(target['inode']) is not int or target['inode'] <= 0
                    or any(type(target[key]) is not type(identity[key]) or target[key] != identity[key]
                           for key in ('bootId', 'timeNamespaceInode'))):
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Native counter target differs from the original inspector; inspector cleanup remains unconfirmed')
            finish_started = True
            channel.finish(pulse=self.check)
            self.check()
            # Proof rows are matched to original artifacts as evidence, not cast
            # into a host ReaderAuthority. The owned admitted endpoint is essential.
            from tools.cfd.task20_authority import match_entry
            proof = reply['authority']
            entry = {k: proof[k] for k in ('configId', 'jobId', 'runId', 'generation', 'bindingSha256', 'approvalSha256', 'evidence')}
            match_entry(encoded({'entries': [entry]}), self.value, (binding_art, approval))
            self._authority_transcript, self._authority_exchange = reply, channel
            self.native_originals = originals
            self.state = SealState.NATIVE_CHECKED
        except ContractError as error:
            self.state = SealState.INVALID
            if error.code == 'Cancelled' and request_sent:
                if finish_started:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Inspector cancellation interrupted transport completion; cleanup remains unconfirmed') from error
                try:
                    cutoff = self.cancel_deadline
                    if cutoff is None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cancellation deadline is unavailable')
                    self.check_cancel_cleanup()
                    cutoff.remaining(time.monotonic())
                    guest_end = min(end, conservative_guest_end(
                        sample['guestMonotonic_s'], cutoff.end, sample_h1, self.configuration.clock_error_s))
                    channel.send({'action': 'cancel_deadline', **self.owner.frame(), 'guestDeadline_s': guest_end},
                                 deadline=cutoff, pulse=self.check_cancel_cleanup,
                                 stop_deadline=lambda: self.cancel_deadline)
                    self.check_cancel_cleanup()
                    cutoff.remaining(time.monotonic())
                except (ContractError, OSError) as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Inspector cancellation delivery or original cleanup state is unconfirmed') from exc
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Inspector cancellation requested; helper, ledger and unit cleanup remain unconfirmed') from error
            raise
        except BaseException:
            self.state = SealState.INVALID
            raise

    def drain_payload(self) -> Record:
        self.check()
        if self.state != SealState.NATIVE_CHECKED or self._authority_exchange is None:
            raise ContractError('RuntimeBlocked', '', 'Fresh actual owned native seal check is missing')
        processes = []
        for channel in self.exchanges:
            if channel.observation is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'A registered child has no actual final wait')
            processes.append(channel.observation.read())
        threads = self._registered_threads()
        if (len({id(thread) for thread in threads}) != len(threads)
                or any(not isinstance(thread, threading.Thread) or thread.is_alive()
                       or type(thread.ident) is not int or thread.ident <= 0
                       or type(thread.native_id) is not int or thread.native_id <= 0 for thread in threads)):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Registered auxiliary threads must be unique, started and stopped')
        for thread in threads:
            self.deadline.remaining(time.monotonic())
            try:
                threading.Thread.join(thread, timeout=0)
            except RuntimeError as exc:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Registered auxiliary thread could not be joined') from exc
            if thread.is_alive():
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Registered auxiliary thread is still running after join')
        if self.caller.check_job()['activeProcesses'] != [os.getpid()]:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Windows job retains an unregistered payload/helper process')
        if digest(encoded(self.root_bindings())) != self.root_binding_hash:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root binding changed before S3')
        self.check()
        current_threads = self._registered_threads()
        if (len(current_threads) != len(threads)
                or any(current is not original for current, original in zip(current_threads, threads))):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Registered auxiliary thread set changed during S3 drain')
        self._drained_threads = tuple(threads)
        self._drained_thread_identities = tuple((thread.name, thread.ident, thread.native_id) for thread in threads)
        self.state = SealState.SEAL_ONLY
        return {'processes': processes, 'threads': [{'name': t.name, 'nativeId': t.native_id, 'joined': True} for t in threads],
                'coordinator': self.self_owner, 'phase': 'live_sealer', 'nativeActors': self.native_actors}

    def open_receipt_temp(self) -> None:
        self.check()
        if self.state not in (SealState.UNCHECKED, SealState.NATIVE_CHECKED):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Receipt temp must be part of the pre-S3 retained set')
        from tools.cfd.task20_writer import exclusive_claim
        target = self.writer.root.parent / (self.owner.run_id + '.seal.tmp')
        if self.receipt_temp in self.writer.service_handles:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Receipt temporary handle replay')
        stream = exclusive_claim(target)
        self.writer.service_handles[self.receipt_temp] = stream
        try:
            self.writer.write(self.receipt_temp, b'', deadline=self.read_deadline)
        except BaseException:
            stream.close()
            raise

    def retained_handles(self) -> list[Record]:
        import msvcrt
        from tools.cfd.task20_writer import audit_handle
        self.check()
        result = [audit_handle(root.handle, 'root-pin-' + str(i)) for i, root in enumerate(self.roots)]
        for relative in ('service-control/active.claim', self.receipt_temp):
            stream = self.writer.service_handles.get(relative)
            if stream is None or stream.closed:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Enumerated original claim/receipt-temp handle missing')
            row = audit_handle(msvcrt.get_osfhandle(stream.fileno()), relative)
            if row['inheritable']:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Job write handle can be inherited by an unregistered actor')
            result.append(row)
        result += [audit_handle(self.caller._stdin, 'original-observer-control'),
                   audit_handle(self.caller._stdout, 'bounded-candidate-output')]
        if self.cancel_endpoint is None or self.cancel_endpoint.handle is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cancel endpoint missing at S3')
        result.append(audit_handle(self.cancel_endpoint.handle, 'original-cancel-endpoint'))
        return result

    def windows_payload_receipt(self, process_refs: list[str], thread_refs: list[str]) -> Record:
        if self.state != SealState.SEAL_ONLY or self.writer.sealing_paths is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Payload receipt requires actual S3 drain')
        identity = self.roots[0].identity()
        return {**self.owner.frame(), 'phase': 'live_sealer', 'root': str(self.writer.root),
            'rootFileId': identity['fileId'], 'volumeId': identity['volumeId'],
            'executableSha256': self.self_owner['exeSha256'], **self.self_identity,
            'expectedProcessRefs': process_refs, 'expectedThreadRefs': thread_refs,
            'payloadWritableHandles': 0, 'retainedHandles': self.retained_handles(),
            'exclusiveWriterScope': True, 'aliasFree': True,
            'ledgerSeq': self.writer.seq, 'ledgerHash': self.writer.last_hash}

    def consume(self) -> None:
        self.check()
        if self.state != SealState.SEAL_ONLY or self._authority_exchange is None or self._authority_exchange.observation is None:
            raise ContractError('RuntimeBlocked', '', 'Only the original native-checked live sealing transaction may commit once')
        self._authority_exchange.observation.read()
        if not self.cancel_endpoint.idle:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unresolved original cancel traffic precedes commit')
        self.state = SealState.CONSUMED

    def close(self) -> None:
        self._closed = True
        endpoint = getattr(self, 'cancel_endpoint', None)
        if endpoint is not None:
            endpoint.close()
        for exchange in getattr(self, 'exchanges', []):
            exchange.close(stop_deadline=getattr(self, 'cancel_deadline', None))
        for root in getattr(self, 'roots', []):
            root.close()
        receipt_context = getattr(self, '_receipt_read_context', None)
        if receipt_context is not None:
            receipt_context.__exit__(None, None, None)


def require_context(context: RunContext) -> RunContext:
    if (not isinstance(context, RunContext) or not isinstance(getattr(context, 'caller', None), CallerLink)
            or not hasattr(context, 'claim_id') or not hasattr(context, 'self_identity')):
        raise ContractError('RuntimeBlocked', '', 'A dictionary/reader origin is not the original live coordinator context')
    context.check()
    return context
