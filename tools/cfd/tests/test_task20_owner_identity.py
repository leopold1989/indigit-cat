"""Task20 owner identity comparisons; all artifacts are local software fixtures."""
from __future__ import annotations

import base64
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_context, task20_continue
from tools.cfd.task20_authority import REQUIRED_ROLES, match_entry
from tools.cfd.task20_caller import CallerLink
from tools.cfd.task20_ledger import inspect_journal
from tools.cfd.task20_observer import ObserverContext
from tools.cfd.task20_protocol import Deadline, MAX_SAFE_INTEGER, Owner, check_seal_reply, seal_request
from tools.cfd.task20_transactions import checked_cleanup, checked_payload_cleanup, prepare_continue, publish_prepared
from tools.cfd.task20_writer import reconcile_claim
from tools.cfd.tests.test_job_contract import fixture


class OwnerIdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix='task20-owner-')
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))

    def test_owner_generation_and_frames_require_the_exact_integer_type(self) -> None:
        self.owner.require(self.owner.frame())
        one = Owner(self.owner.job_id, self.owner.run_id, 1, self.owner.nonce)
        schema = json.loads((Path(contracts.__file__).parent / 'schemas' / 'cfd-job-2.schema.json').read_bytes())
        self.assertEqual(MAX_SAFE_INTEGER, schema['properties']['generation']['maximum'])
        maximum = Owner(self.owner.job_id, self.owner.run_id, MAX_SAFE_INTEGER, self.owner.nonce)
        maximum.require(maximum.frame())
        for owner, alternatives in ((self.owner, (False, 0.0)), (one, (True, 1.0))):
            for value in alternatives:
                with self.subTest(generation=value):
                    with self.assertRaises(contracts.ContractError):
                        owner.require(dict(owner.frame(), generation=value))
                    with self.assertRaises(contracts.ContractError):
                        Owner(owner.job_id, owner.run_id, value, owner.nonce)
        for value in (-1, MAX_SAFE_INTEGER + 1):
            with self.subTest(out_of_range=value), self.assertRaises(contracts.ContractError):
                Owner(self.owner.job_id, self.owner.run_id, value, self.owner.nonce)

    def test_registry_generation_cannot_alias_the_registered_run(self) -> None:
        value = {**{k: self.owner.frame()[k] for k in ('jobId', 'runId', 'generation')},
                 'inputArtifacts': [{'id': role, 'role': role, 'sha256': contracts.digest(role.encode())}
                                    for role in sorted(REQUIRED_ROLES)],
                 'outputArtifacts': []}
        artifacts = ({'sha256': 'a' * 64}, {'sha256': 'b' * 64})
        entry = {'configId': 'software-fixture', **{k: value[k] for k in ('jobId', 'runId', 'generation')},
                 'bindingSha256': 'a' * 64, 'approvalSha256': 'b' * 64,
                 'evidence': [{'id': item['id'], 'sha256': item['sha256']} for item in value['inputArtifacts']]}
        match_entry(contracts.encoded({'entries': [entry]}), value, artifacts)
        for alias in (False, 0.0):
            with self.subTest(generation=alias), self.assertRaises(contracts.ContractError):
                match_entry(contracts.encoded({'entries': [dict(entry, generation=alias)]}), value, artifacts)

    def test_seal_proof_generation_matches_the_original_request_type(self) -> None:
        keys = ('requestSha256', 'bindingSha256', 'approvalSha256', 'policySnapshotHash',
                'inputInventoryHash', 'sourceManifestSha256', 'rootBindingSha256')
        bindings = dict(zip(keys, (str(i) * 64 for i in range(1, 8)), strict=True))
        request = seal_request(self.owner, bindings, str(uuid.uuid4()), 1, str(uuid.uuid4()))
        nonce = uuid.UUID(self.owner.run_id).hex
        identity = {'bootId': 'fixture', 'pid': 42, 'startTicks': 123, 'uid': 0, 'gid': 0,
                    'sessionId': 42, 'pgid': 42,
                    'cgroupPath': f'/sys/fs/cgroup/cfdr2{nonce}.slice/cfdinspect{nonce}.service',
                    'cgroupInode': 1234, 'timeNamespaceInode': 4321}
        reply = {**{k: value for k, value in request.items() if k != 'action'},
                 'event': 'seal_authority_checked', 'readerIdentity': identity,
                 'authority': {'configId': 'fixture', 'registrySha256': 'a' * 64, 'entryIndex': 0,
                               **{k: request[k] for k in ('jobId', 'runId', 'generation',
                                                         'bindingSha256', 'approvalSha256')},
                               'evidence': []}}
        check_seal_reply(request, reply, identity)
        for alias in (False, 0.0):
            changed = deepcopy(reply)
            changed['authority']['generation'] = alias
            with self.subTest(generation=alias), self.assertRaises(contracts.ContractError):
                check_seal_reply(request, changed, identity)

    def test_original_journal_cannot_be_reopened_with_an_alias_generation(self) -> None:
        for index, alias in enumerate((False, 0.0)):
            with self.subTest(generation=alias):
                root = self.root / str(index)
                job.LogicalWriter(root, 200000, 1000, self.owner.run_id, 0, self.owner.nonce)
                deadline = Deadline(time.monotonic() + 15, 0)
                inspect_journal(root, self.owner, deadline, 200000, 1000)
                journal = root / 'journal.jsonl'
                header = contracts.strict_json(journal.read_bytes())
                header['generation'] = alias
                journal.write_bytes(contracts.encoded(header))
                with self.assertRaises(contracts.ContractError):
                    inspect_journal(root, self.owner, deadline, 200000, 1000)
                with self.assertRaises(job.ServiceFailure):
                    job.LogicalWriter(root, 200000, 1000, self.owner.run_id, 0, self.owner.nonce, create=False)

    def test_journal_sequence_and_rows_cannot_alias_integer_identity(self) -> None:
        cases = (('header', 'seq', False), ('header', 'seq', 0.0),
                 ('row', 'seq', True), ('row', 'seq', 1.0),
                 ('row', 'generation', False), ('row', 'generation', 0.0))
        for index, (part, key, alias) in enumerate(cases):
            with self.subTest(part=part, key=key, alias=alias):
                root = self.root / str(index)
                writer = job.LogicalWriter(root, 200000, 1000, self.owner.run_id, 0, self.owner.nonce)
                writer.write('raw', b'original')
                deadline = Deadline(time.monotonic() + 15, 0)
                inspect_journal(root, self.owner, deadline, 200000, 1000)
                journal = root / 'journal.jsonl'
                lines = journal.read_bytes().splitlines(keepends=True)
                position = 0 if part == 'header' else 1
                row = contracts.strict_json(lines[position])
                row[key] = alias
                lines[position] = contracts.encoded(row)
                journal.write_bytes(b''.join(lines))
                with self.assertRaises(contracts.ContractError):
                    inspect_journal(root, self.owner, deadline, 200000, 1000)
                with self.assertRaises(job.ServiceFailure):
                    job.LogicalWriter(root, 200000, 1000, self.owner.run_id, 0, self.owner.nonce, create=False)

    def test_journal_budget_cannot_alias_integer_partition(self) -> None:
        cases = (('limit_bytes', 200000.0), ('diagnosticReserve_bytes', False),
                 ('diagnosticReserve_bytes', 0.0))
        for index, (key, alias) in enumerate(cases):
            with self.subTest(key=key, alias=alias):
                root = self.root / str(index)
                job.LogicalWriter(root, 200000, 0, self.owner.run_id, 0, self.owner.nonce)
                deadline = Deadline(time.monotonic() + 15, 0)
                inspect_journal(root, self.owner, deadline, 200000, 0)
                journal = root / 'journal.jsonl'
                header = contracts.strict_json(journal.read_bytes())
                header[key] = alias
                journal.write_bytes(contracts.encoded(header))
                with self.assertRaises(contracts.ContractError):
                    inspect_journal(root, self.owner, deadline, 200000, 0)
                with self.assertRaises(job.ServiceFailure):
                    job.LogicalWriter(root, 200000, 0, self.owner.run_id, 0, self.owner.nonce, create=False)

    def test_writer_cannot_start_with_invalid_generation(self) -> None:
        for value in (False, 0.0, -1, MAX_SAFE_INTEGER + 1):
            with self.subTest(generation=value), self.assertRaises(job.ServiceFailure):
                job.LogicalWriter(self.root / 'invalid', 200000, 1000, self.owner.run_id, value, self.owner.nonce)
        self.assertFalse((self.root / 'invalid').exists())

    def test_external_receipt_cannot_alias_the_manifest_generation(self) -> None:
        path, value = fixture(self.root)
        art = next(item for item in value['outputArtifacts'] if item['role'] == 'job_control')
        control_path = self.root / art['path']
        control = contracts.strict_json(control_path.read_bytes())
        control.update(lifecycleState='sealing', completeness='partial', sealRef=None)
        control_raw = contracts.encoded(control)
        control_path.write_bytes(control_raw)
        art.update(bytes=len(control_raw), sha256=contracts.digest(control_raw))
        value.update(execution='failed', recording='sealed')
        manifest = contracts.encoded(value)
        path.write_bytes(manifest)
        receipt = {'runId': value['runId'], 'generation': 0, 'completeness': 'partial',
                   'manifestPath': path.name, 'manifestBytes': len(manifest), 'manifestSha256': contracts.digest(manifest),
                   'inputInventoryHash': 'a' * 64, 'policySnapshotHash': control['policySnapshotHash'],
                   'verified': True, 'reason': 'software fixture only'}
        receipt_path = self.root / 'external.seal.json'
        receipt_path.write_bytes(contracts.encoded(receipt))
        self.assertTrue(job.verify_external_seal(path, receipt_path)['bytesVerified'])
        for alias in (False, 0.0):
            receipt_path.write_bytes(contracts.encoded(dict(receipt, generation=alias)))
            with self.subTest(generation=alias), self.assertRaises(job.ServiceFailure):
                job.verify_external_seal(path, receipt_path)
        receipt_path.write_bytes(contracts.encoded(dict(receipt, manifestBytes=float(len(manifest)))))
        with self.assertRaises(job.ServiceFailure):
            job.verify_external_seal(path, receipt_path)

    def test_continue_rejects_non_integer_child_generation(self) -> None:
        _, parent = fixture(self.root)
        child = deepcopy(parent)
        child.update(parentRunId=parent['runId'], runId=str(uuid.uuid4()), generation=1)
        child['budget'].update(cumulativeWall_s=150, cumulativeSolverCalls=3)
        facts = {'opId': str(uuid.uuid4()), 'nonce': str(uuid.uuid4()), 'parentJournalHash': 'a' * 64,
                 'parentUsageRef': 'usage', 'parentCleanupRef': 'cleanup',
                 'inputInventoryHash': 'b' * 64, 'policySnapshotHash': 'c' * 64,
                 'finalUsage': {'cumulativeWall_s': 150, 'cumulativeSolverCalls': 3,
                                'cumulativeCpu_s': 33, 'cumulativeOutput_bytes': 940},
                 'cleanupConfirmed': True, 'pending_bytes': 0}
        prepare_continue(parent, child, facts)
        for alias in (True, 1.0):
            with self.subTest(generation=alias), self.assertRaises(contracts.ContractError):
                prepare_continue(parent, dict(child, generation=alias), facts)
        for alias in (False, 0.0):
            with self.subTest(pending_bytes=alias), self.assertRaises(contracts.ContractError):
                prepare_continue(parent, child, dict(facts, pending_bytes=alias))

    def test_published_continue_intent_cannot_alias_generation(self) -> None:
        writer = job.LogicalWriter(self.root / 'partial', 200000, 1000, self.owner.run_id, 1, self.owner.nonce)
        target = self.root / 'child'
        target.mkdir()
        intent_path = target / 'continue-intent.json'
        intent = {'runId': self.owner.run_id, 'generation': 1}
        intent_path.write_bytes(contracts.encoded(intent))
        publication = (target, lambda *_: self.fail('unexpected rename'), lambda *_: self.fail('unexpected sync'))
        publish_prepared(writer, intent, publication)
        for alias in (True, 1.0):
            intent_path.write_bytes(contracts.encoded(dict(intent, generation=alias)))
            with self.subTest(generation=alias), self.assertRaises(contracts.ContractError):
                publish_prepared(writer, intent, publication)

    def test_prepared_intent_cannot_alias_child_generation(self) -> None:
        parent_id, child_id = str(uuid.uuid4()), str(uuid.uuid4())
        usage = {'cumulativeWall_s': 10, 'cumulativeSolverCalls': 1,
                 'cumulativeCpu_s': 2, 'cumulativeOutput_bytes': 3}
        intent = {'opId': str(uuid.uuid4()), 'jobId': self.owner.job_id, 'parentRunId': parent_id,
                  'runId': child_id, 'generation': 1, 'studyId': 'fixture', 'parentJournalHash': 'f' * 64,
                  'parentUsageRef': 'usage', 'parentCleanupRef': 'cleanup-copy',
                  'inputInventoryHash': 'b' * 64, 'policySnapshotHash': 'c' * 64}
        parent = {'jobId': self.owner.job_id, 'runId': parent_id, 'generation': 0,
                  'inputArtifacts': [{'id': 'binding', 'role': 'service_runtime_binding', 'path': 'binding.json'},
                                     {'id': 'parent-case', 'role': 'case_table', 'path': 'parent-case.dat'}],
                  'outputArtifacts': [{'id': 'control', 'role': 'job_control', 'path': 'control.json'},
                                      {'id': 'cleanup', 'role': 'cleanup_receipt', 'path': 'cleanup.json'},
                                      {'id': 'windows', 'role': 'windows_writer_proof', 'path': 'windows.json'},
                                      {'id': 'observer', 'role': 'observer_identity', 'path': 'observer.json'}]}
        child = {'parentRunId': parent_id,
                 'inputArtifacts': [{'id': 'intent', 'role': 'continue_intent', 'path': 'intent.json'},
                                    {'id': 'usage', 'role': 'fixture', 'path': 'usage.json'},
                                    {'id': 'cleanup-copy', 'role': 'fixture', 'path': 'cleanup-copy.json'},
                                    {'id': 'child-case', 'role': 'case_table', 'path': 'child-case.dat'}],
                 'outputArtifacts': []}
        cleanup = contracts.encoded({'windowsOwnerRef': 'windows'})
        observer_identity = {'pid': 42}
        data = {'manifest.json': b'parent manifest', 'control.json': contracts.encoded({'cleanupRef': 'cleanup'}),
                'cleanup.json': cleanup, 'cleanup-copy.json': cleanup,
                'windows.json': contracts.encoded({'nonce': self.owner.nonce, 'pid': 42, 'creationTime_100ns': 123}),
                'binding.json': contracts.encoded({'windowsPartition_bytes': 200000, 'diagnosticReserve_bytes': 1000}),
                'intent.json': contracts.encoded(intent), 'usage.json': contracts.encoded(usage),
                'parent-case.dat': b'same case', 'child-case.dat': b'same case',
                'observer.json': contracts.encoded(observer_identity)}

        class FakeCaller:
            deadline = Deadline(time.monotonic() + 15, 0)
            exit = {'signalled': True, 'exitCodeUnsigned': 0, 'pid': 42, 'creationTime_100ns': 123}

            def parent_observation(self, _run_id, _digest):
                return {'finalUsage': usage, 'coordinatorExit': self.exit}

            def check(self):
                return observer_identity

        history = {'ledgerHash': 'f' * 64, 'pending_bytes': 0}
        with patch.object(task20_continue, 'CallerLink', FakeCaller), \
                patch.object(task20_continue, 'read_bytes', side_effect=lambda _root, name: data[name]), \
                patch.object(task20_continue, 'parse_document', return_value=parent), \
                patch.object(task20_continue, 'inspect_journal', return_value=history), \
                patch.object(task20_continue, 'prepare_continue', return_value=intent):
            binding = {'windowsRoot': str(self.root), 'nonce': self.owner.nonce}
            result = task20_continue.checked_parent(child, binding, self.root, FakeCaller())
            self.assertEqual(result[1], intent)
            for alias in (True, 1.0):
                data['intent.json'] = contracts.encoded(dict(intent, generation=alias))
                with self.subTest(generation=alias), self.assertRaises(contracts.ContractError):
                    task20_continue.checked_parent(child, binding, self.root, FakeCaller())
            data['intent.json'] = contracts.encoded(intent)
            data['usage.json'] = contracts.encoded(dict(usage, cumulativeSolverCalls=True))
            with self.assertRaises(contracts.ContractError):
                task20_continue.checked_parent(child, binding, self.root, FakeCaller())
            data['usage.json'] = contracts.encoded(usage)
            data['observer.json'] = contracts.encoded({'pid': 42.0})
            with self.assertRaises(contracts.ContractError):
                task20_continue.checked_parent(child, binding, self.root, FakeCaller())
            data['observer.json'] = contracts.encoded(observer_identity)
            original_exit = FakeCaller.exit
            for key, alias in (('exitCodeUnsigned', False), ('pid', 42.0), ('creationTime_100ns', 123.0)):
                FakeCaller.exit = dict(original_exit, **{key: alias})
                with self.subTest(exit_key=key), self.assertRaises(contracts.ContractError):
                    task20_continue.checked_parent(child, binding, self.root, FakeCaller())
            FakeCaller.exit = original_exit

    def test_cleanup_proof_generation_matches_receipt_type(self) -> None:
        receipt = {**self.owner.frame(), 'nativeProofRef': 'native', 'windowsOwnerRef': 'windows',
                   'processReceiptsRefs': ['process'], 'threadReceiptsRefs': ['thread'],
                   'resourceRefs': ['resource'], 'inventoryRef': 'inventory', 'reason': 'fixture'}
        windows = {**self.owner.frame(), 'writersStopped': True, 'openWritableHandles': 0,
                   'exclusiveWriterScope': True, 'aliasFree': True, 'root': str(self.root.parent),
                   'rootFileId': 'fixture', 'volumeId': 'fixture', 'executableSha256': 'a' * 64,
                   'pid': 42, 'creationTime_100ns': 123}
        documents = {'native': {'controlledEmpty': True, 'originalBirthAlive': False, 'unitReadback': {'ok': True}},
                     'windows': windows, 'process': {'pid': 42, 'creationTime_100ns': 123, 'exitConfirmed': True},
                     'thread': {'joined': True}, 'resource': {'complete': True}, 'inventory': {}}
        artifacts = {}
        for name, document in documents.items():
            raw = contracts.encoded(document)
            (self.root / (name + '.json')).write_bytes(raw)
            artifacts[name] = {'path': name + '.json', 'bytes': len(raw), 'sha256': contracts.digest(raw),
                               'role': 'windows_writer_proof' if name == 'windows' else 'fixture'}
        checked_cleanup(receipt, artifacts, self.root)
        for alias in (False, 0.0):
            raw = contracts.encoded(dict(windows, generation=alias))
            (self.root / 'windows.json').write_bytes(raw)
            artifacts['windows'].update(bytes=len(raw), sha256=contracts.digest(raw))
            with self.subTest(generation=alias), self.assertRaises(contracts.ContractError):
                checked_cleanup(receipt, artifacts, self.root)
        original = contracts.encoded(windows)
        (self.root / 'windows.json').write_bytes(original)
        artifacts['windows'].update(bytes=len(original), sha256=contracts.digest(original))
        for alias in (False, 0.0):
            with self.subTest(receipt_generation=alias), self.assertRaises(contracts.ContractError):
                checked_cleanup(dict(receipt, generation=alias), artifacts, self.root)
        for key, alias in (('pid', 42.0), ('creationTime_100ns', 123.0)):
            raw = contracts.encoded(dict(documents['process'], **{key: alias}))
            (self.root / 'process.json').write_bytes(raw)
            artifacts['process'].update(bytes=len(raw), sha256=contracts.digest(raw))
            with self.subTest(process_key=key), self.assertRaises(contracts.ContractError):
                checked_cleanup(receipt, artifacts, self.root)
        raw = contracts.encoded(documents['process'])
        (self.root / 'process.json').write_bytes(raw)
        artifacts['process'].update(bytes=len(raw), sha256=contracts.digest(raw))
        for alias in (False, 0.0):
            raw = contracts.encoded(dict(windows, openWritableHandles=alias))
            (self.root / 'windows.json').write_bytes(raw)
            artifacts['windows'].update(bytes=len(raw), sha256=contracts.digest(raw))
            with self.subTest(open_handles=alias), self.assertRaises(contracts.ContractError):
                checked_cleanup(receipt, artifacts, self.root)

    def test_payload_cleanup_rejects_aliased_actors_and_unjoined_threads(self) -> None:
        receipt = {**self.owner.frame(), 'nativeProofRef': 'native', 'windowsOwnerRef': 'windows',
                   'processReceiptsRefs': ['process'], 'threadReceiptsRefs': ['thread', 'thread2'],
                   'resourceRefs': ['resource'], 'inventoryRef': 'inventory', 'reason': 'fixture'}
        windows = {**self.owner.frame(), 'phase': 'live_sealer', 'root': 'fixture',
                   'rootFileId': 'fixture', 'volumeId': 'fixture', 'executableSha256': 'a' * 64,
                   'pid': 99, 'creationTime_100ns': 300, 'expectedProcessRefs': ['process'],
                   'expectedThreadRefs': ['thread', 'thread2'], 'payloadWritableHandles': 0, 'retainedHandles': [],
                   'exclusiveWriterScope': True, 'aliasFree': True, 'ledgerSeq': 0, 'ledgerHash': 'b' * 64}
        kernel = {'pid': 42, 'creationTime_100ns': 123, 'exitCodeUnsigned': 0}
        documents = {
            'native': {'controlledEmpty': True, 'originalBirthAlive': False,
                       'nativeActors': {'rank': {'pid': 41}}, 'fdNamespaceClosureRef': 'fixture'},
            'windows': windows,
            'process': {**self.owner.frame(), 'pid': 42, 'creationTime_100ns': 123,
                        'exitConfirmed': True, 'kernel': kernel},
            'thread': {'name': 'first', 'nativeId': 7, 'joined': True},
            'thread2': {'name': 'second', 'nativeId': 8, 'joined': True},
            'resource': {'phase': 'payload_final', 'coordinatorExitPending': True, 'pending_bytes': 0,
                         'payloadComplete': True, 'runFinal': False},
            'inventory': {},
        }
        artifacts = {}

        def write_document(name, document):
            raw = contracts.encoded(document)
            (self.root / (name + '.json')).write_bytes(raw)
            artifacts[name] = {'path': name + '.json', 'bytes': len(raw), 'sha256': contracts.digest(raw)}

        for name, document in documents.items():
            write_document(name, document)
        thread = SimpleNamespace(name='first', ident=101, native_id=7, alive=False)
        thread.is_alive = lambda: thread.alive
        second = SimpleNamespace(name='second', ident=102, native_id=8, alive=False)
        second.is_alive = lambda: second.alive
        exchange = SimpleNamespace(observation=SimpleNamespace(read=lambda: kernel), threads=[])
        context = task20_context.RunContext.__new__(task20_context.RunContext)
        context.state = task20_context.SealState.SEAL_ONLY
        context.owner = self.owner
        context.windows_payload_receipt = lambda _p, _t: windows
        context.writer = SimpleNamespace(seq=1)
        context.exchanges, context.threads = [exchange], [thread, second]
        context._drained_threads = (thread, second)
        context._drained_thread_identities = (('first', 101, 7), ('second', 102, 8))
        context.native_actors = {'rank': {'pid': 41}}
        variants = [
            ('windows', dict(windows, pid=99.0)),
            ('process', dict(documents['process'], pid=42.0)),
            ('process', dict(documents['process'], kernel=dict(kernel, exitCodeUnsigned=0.0))),
            ('thread', dict(documents['thread'], nativeId=7.0)),
            ('thread', dict(documents['thread'], name='incorrect')),
            ('native', dict(documents['native'], nativeActors={'rank': {'pid': 41.0}})),
            ('resource', dict(documents['resource'], pending_bytes=False)),
        ]
        with patch.object(task20_context, 'require_context', return_value=context):
            checked_payload_cleanup(receipt, artifacts, self.root, context)
            for name, changed in variants:
                write_document(name, changed)
                with self.subTest(document=name, changed=changed), self.assertRaises(contracts.ContractError):
                    checked_payload_cleanup(receipt, artifacts, self.root, context)
                write_document(name, documents[name])
            second.native_id = 7
            context._drained_thread_identities = (('first', 101, 7), ('second', 102, 7))
            write_document('thread2', dict(documents['thread2'], nativeId=7))
            checked_payload_cleanup(receipt, artifacts, self.root, context)
            second.native_id = 8
            context._drained_thread_identities = (('first', 101, 7), ('second', 102, 8))
            write_document('thread2', documents['thread2'])
            write_document('thread', documents['thread2'])
            write_document('thread2', documents['thread'])
            with self.assertRaises(contracts.ContractError):
                checked_payload_cleanup(receipt, artifacts, self.root, context)
            write_document('thread', documents['thread'])
            write_document('thread2', documents['thread2'])
            context.threads.reverse()
            with self.assertRaises(contracts.ContractError):
                checked_payload_cleanup(receipt, artifacts, self.root, context)
            context.threads.reverse()
            thread.alive = True
            write_document('thread', dict(documents['thread'], joined=False))
            with self.assertRaises(contracts.ContractError):
                checked_payload_cleanup(receipt, artifacts, self.root, context)

    def test_caller_parent_reply_rejects_numeric_identity_aliases(self) -> None:
        identity = {'pid': 1, 'creationTime_100ns': 123, 'imagePath': 'fixture-observer.exe'}
        variants = ((None, None), ('generation', False), ('generation', 0.0),
                    ('requestId', True), ('requestId', 1.0),
                    ('observerPid', True), ('observerPid', 1.0), ('observerCreation', 123.0))
        for field, alias in variants:
            with self.subTest(field=field, alias=alias):
                caller = CallerLink.__new__(CallerLink)
                caller.owner = self.owner
                caller.request_id = 1
                caller.deadline = Deadline(time.monotonic() + 15, 0)
                caller.control_frames = []
                caller._read_threads = []
                caller.bind_raw = b'original bind'
                caller.check = lambda: dict(identity)

                def read_reply():
                    request = contracts.strict_json(caller.control_frames[-1])
                    reply = {'action': 'parent_observation',
                        **{key: request[key] for key in ('jobId', 'runId', 'generation', 'nonce',
                            'requestId', 'parentRunId', 'parentManifestSha256', 'challenge')},
                        'available': True, 'finalUsage': {}, 'coordinatorExit': {},
                        'observerIdentity': dict(identity), 'reason': 'software fixture'}
                    if field in ('observerPid', 'observerCreation'):
                        key = 'pid' if field == 'observerPid' else 'creationTime_100ns'
                        reply['observerIdentity'][key] = alias
                    elif field is not None:
                        reply[field] = alias
                    return reply

                caller._read_bind = read_reply
                with patch('tools.cfd.task20_io.bounded_write') as write:
                    if field is None:
                        self.assertTrue(caller.parent_observation(str(uuid.uuid4()), 'a' * 64)['available'])
                    else:
                        with self.assertRaises(contracts.ContractError):
                            caller.parent_observation(str(uuid.uuid4()), 'a' * 64)
                    write.assert_called_once()
                self.assertEqual(caller.bind_raw, b'original bind')

    def test_seal_originals_reject_numeric_operation_aliases(self) -> None:
        policy_path = self.root / 'policy.json'
        policy_path.write_bytes(contracts.encoded({'inputInventoryHash': '5' * 64}))
        variants = ((None, None), ('generation', False), ('generation', 0.0),
                    ('sequence', True), ('sequence', 1.0),
                    ('sampleClock', 4321.0), ('bothClocks', 4321.0),
                    ('inspectorPid', 43), ('inspectorBirth', 124),
                    ('inspectorCgroupInode', 1235), ('inspectorUidAlias', False),
                    ('inspectorMissing', None), ('inspectorExtraField', None),
                    ('inspectorMissingField', None),
                    ('targetGroup', '/sys/fs/cgroup/cfdr2other.slice'),
                    ('targetInodeAlias', True), ('targetBoot', 'other-boot'),
                    ('targetClockAlias', 4321.0), ('targetMissing', None),
                    ('targetExtraField', None),
                    ('sampleInspectorMissing', None), ('sampleInspectorExtra', None),
                    ('sampleInspectorUid', 1000), ('sampleInspectorAlias', False),
                    ('sampleInspectorPid', 43),
                    ('replyIdentityMissing', None), ('replyIdentityExtra', None),
                    ('replyIdentityUid', 1000), ('replyIdentityAlias', False),
                    ('sampleError', None), ('originalsError', None),
                    ('replyError', None), ('malformedError', None))
        for field, alias in variants:
            with self.subTest(field=field, alias=alias):
                context = task20_context.RunContext.__new__(task20_context.RunContext)
                context.check = lambda: None
                context.state = task20_context.SealState.UNCHECKED
                context.native_clock = {'bootId': 'fixture-boot', 'timeNamespaceInode': 4321,
                                        'guestDeadline_s': 120.0}
                if field == 'bothClocks':
                    context.native_clock['timeNamespaceInode'] = alias
                context.root_binding_hash = '7' * 64
                context.owner = self.owner
                context.sequence = 0
                context.original_raw = b'fixture request'
                context.job_path = self.root / 'job.json'
                context.binding = {'approvalRef': 'approval'}
                context.value = {'outputArtifacts': [{'role': 'budget_policy', 'path': 'policy.json',
                                                       'sha256': '4' * 64}],
                    'inputArtifacts': [{'id': 'binding', 'role': 'service_runtime_binding', 'sha256': '2' * 64},
                                       {'id': 'approval', 'sha256': '3' * 64}]}
                context.configuration = SimpleNamespace(dependencies=[], clock_error_s=0.0,
                    file_bytes=65536, manager_helper=SimpleNamespace(sha256='a' * 64))
                context.deadline = Deadline(time.monotonic() + 15, 0)
                context.read_deadline = context.deadline
                context.cancel_deadline = None
                context.logs = SimpleNamespace(charge=lambda *_args, **_kwargs: None,
                                               append=lambda *_args, **_kwargs: None)
                nonce = uuid.UUID(self.owner.run_id).hex
                identity = {'bootId': 'fixture-boot', 'pid': 42, 'startTicks': 123, 'uid': 0,
                    'gid': 0, 'sessionId': 42, 'pgid': 42,
                    'cgroupPath': f'/sys/fs/cgroup/cfdr2{nonce}.slice/cfdinspect{nonce}.service',
                    'cgroupInode': 1234, 'timeNamespaceInode': 4321}

                class Channel:
                    def __init__(self):
                        self.frames = []
                        self.reads = 0
                        self.finished = False
                        self.request = None
                        self.helpers = []
                        unit = 'cfdjob' + nonce + '.service'
                        argv = ['/usr/bin/systemctl', 'show', unit,
                                '--property=InvocationID', '--property=ActiveState',
                                '--property=ControlGroup', '--property=LoadState']
                        size = 0
                        sequence = 0
                        for index in range(2):
                            pid, ticks = 321 + index, 654 + index
                            birth = {'event': 'created', 'argv': argv, 'pid': pid, 'startTicks': ticks,
                                     'bootId': identity['bootId'], 'cgroupPath': identity['cgroupPath'],
                                     'cgroupInode': identity['cgroupInode'], 'programSha256': 'a' * 64}
                            receipt = {'kind': 'linux-wait4-direct-child', 'pid': pid, 'startTicks': ticks,
                                       'bootId': identity['bootId'], 'uid': 0,
                                       'parentPid': 43 if field == 'sampleInspectorPid' else identity['pid'],
                                       'cgroupPath': identity['cgroupPath'], 'cgroupInode': identity['cgroupInode'],
                                       'cgroupScope': 'sampled-at-bind', 'executableSha256': 'a' * 64,
                                       'executableScope': 'sampled-at-bind', 'exit': 0,
                                       'user_s': .125, 'system_s': .25, 'total_s': .375,
                                       'cpuScope': 'child-and-waited-descendants'}
                            exited = {'event': 'exited', 'argv': argv, 'pid': pid, 'startTicks': ticks,
                                      'bootId': identity['bootId'], 'exit': 0, 'wait4': receipt}
                            for row in (birth, exited):
                                raw = contracts.encoded(row)
                                sequence += 1
                                frame = {'event': 'manager_helper_precharge', **self_owner.frame(),
                                         'sequence': sequence, 'stream': 'events', 'bytes': len(raw),
                                         'sha256': contracts.digest(raw),
                                         'data': [base64.b64encode(raw).decode('ascii')]}
                                size += len(raw)
                                commit = {'event': 'manager_helper_commit', **self_owner.frame(),
                                          **{key: frame[key] for key in ('sequence', 'stream', 'bytes', 'sha256')},
                                          'segmentIndex': 0, 'device': 10, 'inode': 20, 'spoolBytes': size}
                                self.helpers.extend((frame, commit))

                    def send(self, frame, *, pulse=None, stop_deadline=None, deadline=None):
                        if pulse is not None:
                            pulse()
                        self.frames.append(frame)
                        if frame['action'] == 'seal_authority_check':
                            self.request = frame

                    def receive(self, *, pulse=None):
                        self.reads += 1
                        error_at = {'sampleError': 1, 'originalsError': 2,
                                    'replyError': len(self.helpers) + 3, 'malformedError': 2}.get(field)
                        if self.reads == error_at:
                            return {'event': 'error', 'code': 42 if field == 'malformedError' else 'RuntimeBlocked',
                                    'reason': 'Original accounted query unavailable'}
                        if self.reads == 1:
                            sample = {'event': 'deadline_sample', **self_owner.frame(),
                                'sampleNonce': self.frames[0]['sampleNonce'], 'guestMonotonic_s': 100.0,
                                'bootId': 'fixture-boot', 'timeNamespaceInode':
                                    alias if field in ('sampleClock', 'bothClocks') else 4321,
                                'readerIdentity': dict(identity)}
                            if field == 'sampleInspectorMissing':
                                del sample['readerIdentity']
                            elif field == 'sampleInspectorExtra':
                                sample['readerIdentity']['extra'] = 1
                            elif field in ('sampleInspectorUid', 'sampleInspectorAlias', 'sampleInspectorPid'):
                                sample['readerIdentity']['pid' if field == 'sampleInspectorPid' else 'uid'] = alias
                            return sample
                        if 2 <= self.reads <= len(self.helpers) + 1:
                            return self.helpers[self.reads - 2]
                        request = self.request
                        if self.reads == len(self.helpers) + 2:
                            originals = {'event': 'seal_native_originals',
                                **{key: request[key] for key in ('jobId', 'runId', 'generation', 'nonce',
                                    'operationId', 'sequence', 'challenge')},
                                'nativeInspectorPending': dict(identity),
                                'finalCounterTarget': {'group': identity['cgroupPath'].rsplit('/', 1)[0],
                                    'inode': 123, 'bootId': identity['bootId'],
                                    'timeNamespaceInode': identity['timeNamespaceInode']}}
                            if field in ('generation', 'sequence'):
                                originals[field] = alias
                            elif field == 'inspectorMissing':
                                del originals['nativeInspectorPending']
                            elif field == 'inspectorExtraField':
                                originals['nativeInspectorPending']['extra'] = 1
                            elif field == 'inspectorMissingField':
                                del originals['nativeInspectorPending']['startTicks']
                            elif field in ('inspectorPid', 'inspectorBirth', 'inspectorCgroupInode', 'inspectorUidAlias'):
                                key = {'inspectorPid': 'pid', 'inspectorBirth': 'startTicks',
                                       'inspectorCgroupInode': 'cgroupInode', 'inspectorUidAlias': 'uid'}[field]
                                originals['nativeInspectorPending'][key] = alias
                            elif field == 'targetMissing':
                                del originals['finalCounterTarget']
                            elif field == 'targetExtraField':
                                originals['finalCounterTarget']['extra'] = 1
                            elif field in ('targetGroup', 'targetInodeAlias', 'targetBoot', 'targetClockAlias'):
                                key = {'targetGroup': 'group', 'targetInodeAlias': 'inode',
                                       'targetBoot': 'bootId', 'targetClockAlias': 'timeNamespaceInode'}[field]
                                originals['finalCounterTarget'][key] = alias
                            return originals
                        reply = {**{key: value for key, value in request.items() if key != 'action'},
                            'event': 'seal_authority_checked', 'readerIdentity': dict(identity),
                            'authority': {'configId': 'fixture', 'registrySha256': 'a' * 64,
                                'entryIndex': 0, **{key: request[key] for key in ('jobId', 'runId',
                                    'generation', 'bindingSha256', 'approvalSha256')}, 'evidence': []}}
                        if field == 'replyIdentityMissing':
                            del reply['readerIdentity']['pid']
                        elif field == 'replyIdentityExtra':
                            reply['readerIdentity']['extra'] = 1
                        elif field in ('replyIdentityUid', 'replyIdentityAlias'):
                            reply['readerIdentity']['uid'] = alias
                        return reply

                    def finish(self, *, pulse=None):
                        if pulse is not None:
                            pulse()
                        self.finished = True

                self_owner = self.owner
                channel = Channel()
                context.exchange = lambda *_args, **_kwargs: channel
                with patch('tools.cfd.task20_authority.match_entry') as match:
                    if field is None:
                        context.inspect_seal_authority()
                        self.assertEqual(context.state, task20_context.SealState.NATIVE_CHECKED)
                        self.assertTrue(channel.finished)
                        match.assert_called_once()
                    else:
                        with self.assertRaises(contracts.ContractError) as caught:
                            context.inspect_seal_authority()
                        if field in ('sampleError', 'originalsError', 'replyError'):
                            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                            self.assertIn('RuntimeBlocked: Original accounted query unavailable', caught.exception.reason)
                            self.assertIn('inspector cleanup remains unconfirmed', caught.exception.reason)
                        elif field.startswith('replyIdentity'):
                            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                            self.assertIn('inspector cleanup remains unconfirmed', caught.exception.reason)
                        elif field.startswith('sampleInspector'):
                            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                            self.assertIn('inspector cleanup remains unconfirmed', caught.exception.reason)
                        elif field == 'malformedError':
                            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                        self.assertEqual(context.state, task20_context.SealState.INVALID)
                        expected_reads = 1 if field in ('sampleClock', 'bothClocks', 'sampleError',
                            'sampleInspectorMissing', 'sampleInspectorExtra', 'sampleInspectorUid',
                            'sampleInspectorAlias') else (
                            2 if field in ('originalsError', 'malformedError') else (
                            len(channel.helpers) + 2 if field in ('generation', 'sequence') else
                            len(channel.helpers) + 3))
                        self.assertEqual(channel.reads, expected_reads)
                        self.assertFalse(channel.finished)
                        match.assert_not_called()

    def test_observer_rejects_aliased_generation_or_request_id_before_io(self) -> None:
        observer = ObserverContext.__new__(ObserverContext)
        observer.value = {k: self.owner.frame()[k] for k in ('jobId', 'runId', 'generation')}
        observer.binding = {'nonce': self.owner.nonce}
        observer.request_id = 1
        observer.parent = None
        frame = {'event': 'parent_observation_request', **self.owner.frame(), 'requestId': 1,
                 'parentRunId': str(uuid.uuid4()), 'parentManifestSha256': 'a' * 64,
                 'challenge': str(uuid.uuid4())}
        for key, alias in (('generation', False), ('generation', 0.0), ('requestId', True), ('requestId', 1.0)):
            with self.subTest(key=key, alias=alias), \
                    patch('tools.cfd.task20_observer.caller_usage', side_effect=AssertionError('unexpected IO')) as usage:
                with self.assertRaises(contracts.ContractError):
                    observer._parent_reply(dict(frame, **{key: alias}))
                usage.assert_not_called()

    def test_observer_bind_refuses_non_integer_request_ids_before_io(self) -> None:
        observer = ObserverContext.__new__(ObserverContext)
        with patch('tools.cfd.task20_io.bounded_write') as write:
            for value in (True, 1.0, 0, -1):
                with self.subTest(request_id=value), self.assertRaises(contracts.ContractError):
                    observer.bind(value)
            write.assert_not_called()
            observer.deadline = Deadline(time.monotonic() + 15, 0)
            observer.value = {k: self.owner.frame()[k] for k in ('jobId', 'runId', 'generation')}
            observer.binding = {'nonce': self.owner.nonce}
            observer.started = time.monotonic()
            observer.child = SimpleNamespace(stdin=object())
            observer.bind(2)
            self.assertEqual(contracts.strict_json(write.call_args.args[1])['requestId'], 2)

    @unittest.skipUnless(os.name == 'nt', 'Windows retained claim boundary')
    def test_claim_reconciliation_refuses_aliased_identity_before_rename(self) -> None:
        for index, (key, alias) in enumerate((('generation', False), ('generation', 0.0),
                                               ('pid', True), ('pid', 1.0))):
            with self.subTest(key=key, alias=alias):
                root = self.root / str(index)
                root.mkdir()
                parent = root / 'parent'
                parent.mkdir()
                expected = {**self.owner.frame(), 'pid': 1}
                raw = contracts.encoded(dict(expected, **{key: alias}))
                claim = root / 'active.claim'
                claim.write_bytes(raw)
                info = claim.stat()
                history = {'fileIds': {'service-control/active.claim': [info.st_dev, info.st_ino]},
                           'paths': {'service-control/active.claim':
                                     {'bytes': len(raw), 'sha256': contracts.digest(raw)}}}
                with patch('tools.cfd.task20_writer.flush_owned_directory'):
                    with self.assertRaises(contracts.ContractError):
                        reconcile_claim(root, parent, expected, history, check=lambda: 1.0)
                self.assertEqual(claim.read_bytes(), raw)
                self.assertFalse((parent / 'service-control' / 'active.claim').exists())


if __name__ == '__main__':
    unittest.main()
