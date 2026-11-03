"""Seal-operation data and native-reader tests; no runtime authority is forged."""
from __future__ import annotations

import copy
from pathlib import Path
import time
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, task20_protocol as protocol
from tools.cfd.tests.test_job_contract import preserved_root


class SealProtocolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = preserved_root('seal-protocol')
        self.owner = protocol.Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.bindings = dict(zip(('requestSha256', 'bindingSha256', 'approvalSha256',
            'policySnapshotHash', 'inputInventoryHash', 'sourceManifestSha256', 'rootBindingSha256'),
            (str(i) * 64 for i in range(1, 8)), strict=True))
        self.operation, self.challenge = str(uuid.uuid4()), str(uuid.uuid4())
        self.identity = {'bootId': 'software-boot', 'pid': 42, 'startTicks': 123, 'uid': 0,
            'gid': 0, 'sessionId': 42, 'pgid': 42, 'cgroupPath': '/fixture/inspect',
            'cgroupInode': 1234, 'timeNamespaceInode': 4321}

    def request(self):
        return protocol.seal_request(self.owner, self.bindings, self.operation, 1, self.challenge)

    def reply(self, request):
        return {**{k: v for k, v in request.items() if k != 'action'},
            'event': 'seal_authority_checked', 'readerIdentity': self.identity,
            'authority': {'configId': 'software-entry', 'registrySha256': 'a' * 64, 'entryIndex': 0,
                **{k: request[k] for k in ('jobId', 'runId', 'generation', 'bindingSha256', 'approvalSha256')},
                'evidence': []}}

    def test_reply_is_data_and_does_not_return_reader_authority(self) -> None:
        # Given: an exact data reply; the actual channel still must establish provenance.
        request = self.request()
        raw = contracts.encoded(self.reply(request))
        # When: the data-only matcher checks a decoded frame.
        result = protocol.check_seal_reply(request, contracts.strict_json(raw), self.identity)
        # Then: the return is unchanged evidence, not ReaderAuthority or admission.
        self.assertEqual(result, contracts.strict_json(raw))
        self.assertIsInstance(result, dict)
        from tools.cfd.task20_authority import require_reader_authority
        with self.assertRaises(contracts.ContractError):
            require_reader_authority(result)
        (self.root / 'data-only.json').write_bytes(contracts.encoded(result))

    def test_wrong_or_replayed_operation_fields_refuse(self) -> None:
        # Given: one outstanding request and a response for another operation.
        request = self.request()
        for key, value in [('challenge', str(uuid.uuid4())), ('sequence', 2),
                ('operationId', str(uuid.uuid4())), ('runId', str(uuid.uuid4())),
                ('requestSha256', 'f' * 64), ('rootBindingSha256', 'f' * 64)]:
            with self.subTest(key=key):
                reply = self.reply(request)
                reply[key] = value
                # When / Then: no matching data result can be consumed.
                with self.assertRaises(contracts.ContractError):
                    protocol.check_seal_reply(request, reply, self.identity)

    def test_wrong_reader_clock_or_extra_keys_refuse(self) -> None:
        # Given: a response with unknown keys, replaced boot or namespace.
        request = self.request()
        variants = [dict(self.reply(request), approved=True)]
        for key, value in [('bootId', 'other'), ('timeNamespaceInode', 4322)]:
            reply = copy.deepcopy(self.reply(request))
            reply['readerIdentity'][key] = value
            variants.append(reply)
        # When / Then: the closed data matcher refuses each variant.
        for reply in variants:
            with self.assertRaises(contracts.ContractError):
                protocol.check_seal_reply(request, reply, self.identity)

    def test_bad_hash_sequence_and_uuid_refuse_before_request(self) -> None:
        # Given / When / Then: an invalid binding cannot even form a request.
        for bindings, operation, seq in [(dict(self.bindings, requestSha256='not-hash'), self.operation, 1),
                (self.bindings, 'not-uuid', 1), (self.bindings, self.operation, True)]:
            with self.assertRaises(contracts.ContractError):
                protocol.seal_request(self.owner, bindings, operation, seq, self.challenge)

    def test_observer_bind_preserves_original_start_and_rejects_extension(self) -> None:
        # Given: parsing/spawn consumed 12s of the original 30s request.
        frame = {'action': 'observer_bind', **self.owner.frame(), 'requestId': 7,
                 'hostStarted_s': 100.0, 'hostDeadline_s': 130.0}
        # When: the existing caller frame is parsed (data only, no parent capability).
        result = protocol.check_observer_bind(frame, self.owner, 30, 112.0)
        # Then: exact original time is retained; a widened end is rejected.
        self.assertEqual(result.end, 130.0)
        with self.assertRaises(contracts.ContractError):
            protocol.check_observer_bind(dict(frame, hostDeadline_s=131.0), self.owner, 30, 112.0)


class NativeProtectedReaderTests(unittest.TestCase):
    """Actual parser/hash/registry matching; Linux ownership/cleanup boundary fake."""
    def setUp(self) -> None:
        from tools.cfd.tests.test_job import ConfiguredPreparationTests
        from tools.cfd.tests.test_job_contract import artifact
        from tools.cfd.tests.test_task20_runtime import config_fixture
        from tools.cfd import task20_authority as authority
        self.fixture = ConfiguredPreparationTests()
        self.fixture.setUp()
        self.root, self.value, self.path = self.fixture.root, self.fixture.value, self.fixture.path
        self.binding, binding_art = self.fixture.binding()
        self.binding['linuxJobPath'] = str(self.path)
        self.fixture.save(self.binding, binding_art)
        approval = next(a for a in self.value['inputArtifacts'] if a['id'] == self.binding['approvalRef'])
        data = contracts.strict_json((self.root / approval['path']).read_bytes())
        data.update(decision='approved', runtimeBindingSha256=binding_art['sha256'])
        raw = contracts.encoded(data)
        (self.root / approval['path']).write_bytes(raw)
        approval.update(bytes=len(raw), sha256=contracts.digest(raw))
        configuration = config_fixture(self.value['runId'])
        configuration.update(linuxPartition_bytes=1207959552, windowsPartition_bytes=134217728)
        self.value['budget']['output_bytes'] = 53687091200
        for role in sorted(authority.REQUIRED_ROLES - {'installed_adapter_evidence'}):
            payload = configuration if role == 'runtime_configuration' else {'classification': 'synthetic Linux boundary; no actual kernel proof'}
            self.value['inputArtifacts'].append(artifact(self.root, role + '.json', contracts.encoded(payload), role))
        self.path.write_bytes(contracts.encoded(self.value))
        entry = {'configId': 'synthetic-reader-component', **{k: self.value[k] for k in ('jobId', 'runId', 'generation')},
            'bindingSha256': binding_art['sha256'], 'approvalSha256': approval['sha256'],
            'evidence': [{'id': a['id'], 'sha256': a['sha256']} for a in self.value['inputArtifacts'] if a['role'] in authority.REQUIRED_ROLES]}
        self.registry = self.root / 'synthetic-root-registry.json'
        self.registry.write_bytes(contracts.encoded({'entries': [entry]}))
        policy = next(a for a in self.value['outputArtifacts'] if a['role'] == 'budget_policy')
        self.clock = {'bootId': 'software-boot', 'timeNamespaceInode': 1234}
        self.original = {**self.clock, 'sourceManifestSha256': '6' * 64, 'rootBindingSha256': '7' * 64, 'nativeOwner': {}}
        self.owner = protocol.Owner(self.value['jobId'], self.value['runId'], self.value['generation'], self.binding['nonce'])
        self.request = protocol.seal_request(self.owner, {'requestSha256': contracts.digest(self.path.read_bytes()),
            'bindingSha256': binding_art['sha256'], 'approvalSha256': approval['sha256'],
            'policySnapshotHash': policy['sha256'], 'inputInventoryHash': contracts.strict_json((self.root / policy['path']).read_bytes())['inputInventoryHash'],
            'sourceManifestSha256': '6' * 64, 'rootBindingSha256': '7' * 64}, str(uuid.uuid4()), 1, str(uuid.uuid4()))

    def invoke(self):
        from tools.cfd import task20_authority as authority, task20_native_seal as native, linux_job
        identity = {**self.clock, 'pid': 42, 'startTicks': 123, 'uid': 0, 'gid': 0,
                    'sessionId': 42, 'pgid': 42, 'cgroupPath': '/software/inspect', 'cgroupInode': 4321}
        def protected(path):
            self.assertEqual(path, authority.REGISTRY)
            return self.registry.read_bytes()
        with patch.object(authority, 'protected_bytes', side_effect=protected), \
                patch.object(linux_job, 'inspect_native_cleanup', return_value={'controlledEmpty': True}), \
                patch.object(native, 'reader_identity', return_value=identity):
            return native.native_seal_reply(self.value, self.binding, self.root, self.request, self.original,
                                           protocol.Deadline(time.monotonic() + 10, 0))

    def test_native_uses_real_reader_factory_and_returns_evidence_only(self) -> None:
        # Given: exact real local artifact/registry bytes at a synthetic kernel boundary.
        # When: the actual native function obtains/consumes ReaderAuthority itself.
        reply = self.invoke()
        # Then: host receives exact evidence only; no capability or runtime proof.
        from tools.cfd.task20_authority import require_reader_authority
        self.assertEqual(reply['authority']['registrySha256'], contracts.digest(self.registry.read_bytes()))
        with self.assertRaises(contracts.ContractError):
            require_reader_authority(contracts.strict_json(contracts.encoded(reply)))
        (self.root / 'native-reply-software-only.json').write_bytes(contracts.encoded(reply))

    def test_changed_real_artifact_cannot_be_reapproved_by_its_json(self) -> None:
        # Given: a registered exact input whose actual bytes then change.
        artifact = self.value['inputArtifacts'][0]
        (self.root / artifact['path']).write_bytes(b'changed actual original')
        # When / Then: reader factory detects tampering before an admitted reply.
        with self.assertRaises(contracts.ContractError) as caught:
            self.invoke()
        self.assertEqual(caught.exception.code, 'HashMismatch')


if __name__ == '__main__':
    unittest.main()
