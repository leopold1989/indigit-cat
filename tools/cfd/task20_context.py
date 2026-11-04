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
from tools.cfd.task20_configuration import load_configuration
from tools.cfd.task20_protocol import Deadline, Owner, check_seal_reply, guest_deadline, seal_request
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
        self.pid = os.getpid()
        self.self_owner = job.native_owner()
        from tools.cfd.task20_observer import current_identity
        self.self_identity = current_identity()
        self.caller, self.writer = caller, writer
        self.job_path = job_path
        self.original_raw = read_bytes(job_path.parent, job_path.name)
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
        self.claim_raw = claim.read(65537)
        self.owner.require(strict_json(self.claim_raw))
        self.claim_id = (os.fstat(claim.fileno()).st_dev, os.fstat(claim.fileno()).st_ino)
        if Path(binding['windowsRoot']) / self.owner.run_id != writer.root:
            raise ContractError('UnsafePath', '', 'Original writer is not the fixed registered run root')
        self.configuration = load_configuration(self.value, job_path.parent)
        if binding['lease_s'] + self.configuration.stop_bound_s > self.value['budget']['cancelGrace_s']:
            raise ContractError('RuntimeBlocked', '', 'Lease detection plus actual stop/proof bound exceeds original cancellation grace')
        self.deadline = Deadline(caller.deadline.end, binding['stopSealReserve_s'])
        self.started = caller.started
        self.roots: list[PinnedDirectory] = []
        try:
            for path in (writer.root, *writer.root.parents):
                self.roots.append(PinnedDirectory(path))
        except BaseException:
            self.close()
            raise
        self.logs = SharedLogs(writer, self.value['budget']['log_bytes'])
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
        from tools.cfd.job import native_owner
        if self._closed or self.pid != os.getpid() or native_owner() != self.self_owner:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original coordinator context/process was replaced or closed')
        self.deadline.remaining(time.monotonic())
        if self.state in (SealState.SEAL_ONLY, SealState.CONSUMED):
            self.drained_threads()
        endpoint = getattr(self, 'cancel_endpoint', None)
        if endpoint is not None:
            endpoint.poll()
        self.caller.check()
        if read_bytes(self.job_path.parent, self.job_path.name) != self.original_raw:
            self.state = SealState.INVALID
            raise ContractError('HashMismatch', '', 'Original admitted request bytes changed')
        for root in self.roots:
            root.identity()
        stream = self.writer.service_handles.get('service-control/active.claim')
        if stream is None or stream.closed or (os.fstat(stream.fileno()).st_dev, os.fstat(stream.fileno()).st_ino) != self.claim_id:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original exclusive claim identity was lost')
        stream.seek(0)
        if stream.read(65537) != self.claim_raw or self.writer.poisoned:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Claim changed or original journal has pending uncertainty')
        if self._cancel.is_set():
            raise ContractError('Cancelled', '', 'Original cancellation observed before commit')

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

    def cancel(self) -> None:
        if self.state == SealState.CONSUMED:
            self.late_cancel_s = time.monotonic()
            return
        if self.cancel_deadline is None:
            self.cancel_deadline = self.deadline.cancel(time.monotonic(), self.value['budget']['cancelGrace_s'])
        self._cancel.set()
        self.state = SealState.INVALID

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
        from tools.cfd.job import _bridge_argv
        runtime = dict(self.binding, _budget=self.value['budget'], _remaining_s=self.deadline.remaining(time.monotonic()))
        argv = _bridge_argv(runtime, self.job_path, action, seal_inspection=seal)
        child = subprocess.Popen(argv, cwd=Path(__file__).resolve().parents[2],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)
        try:
            channel = OwnedExchange(child, self.deadline, self.logs, prefix)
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
        facts = channel.receive()
        channel.finish()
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
        try:
            channel = self.exchange('inspect', 'control/seal-authority-' + request['operationId'], seal=True)
            h0, sample_nonce = time.monotonic(), str(uuid.uuid4())
            channel.send({'action': 'deadline_sample_request', **self.owner.frame(), 'sampleNonce': sample_nonce})
            sample = channel.receive()
            self.owner.require(sample)
            if (sample.get('event') != 'deadline_sample' or sample.get('sampleNonce') != sample_nonce
                    or type(self.native_clock.get('timeNamespaceInode')) is not int
                    or any(type(sample.get(k)) is not type(self.native_clock[k])
                           or sample.get(k) != self.native_clock[k] for k in ('bootId', 'timeNamespaceInode'))):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original seal inspector clock/nonce changed')
            end = guest_deadline(sample, self.deadline, (h0, time.monotonic(), self.configuration.clock_error_s)).end
            end = min(end, self.native_clock['guestDeadline_s'])
            channel.send({'action': 'deadline_grant', **self.owner.frame(), 'sampleNonce': sample_nonce, 'guestDeadline_s': end})
            channel.send(request)
            originals = channel.receive(pulse=self.check)
            self.owner.require(originals)
            if (originals.get('event') != 'seal_native_originals' or any(
                    type(originals.get(k)) is not type(request[k]) or originals.get(k) != request[k]
                    for k in ('operationId', 'sequence', 'challenge'))):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native originals are not from this owned operation')
            reply_data = channel.receive(pulse=self.check)
            if reply_data.get('event') == 'error':
                raise ContractError(reply_data.get('code', 'OwnershipOrRecoveryUnknown'), '', reply_data.get('reason', 'Native inspection failed'))
            reply = check_seal_reply(request, reply_data, self.native_clock)
            channel.finish()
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
            self.writer.write(self.receipt_temp, b'')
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
            exchange.close()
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
