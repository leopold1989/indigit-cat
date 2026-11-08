"""Synthetic checks of the Task20 original actor and payload binding."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, task20_native_seal, task20_sealing
from tools.cfd.task20_protocol import Deadline, Owner


class ReachedNativeUsage(Exception):
    pass


def fixture():
    owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
    native_owner = {'event': 'owner', **owner.frame(), 'uid': 61234, 'sessionId': 42,
        'pid': 42, 'startTicks': 123, 'pgid': 42, 'bootId': 'fixture-boot',
        'cgroupPath': '/fixture/supervisor', 'cgroupInode': 456,
        'unitName': 'fixture.service', 'unitInvocationId': 'fixture-invocation',
        'storage': {'phase': 'after-ready'}, 'confinement': {'phase': 'actual'}}
    stages = [{'event': 'stage_started', 'name': name, 'pid': 50 + index,
        'startTicks': 500 + index, 'pgid': 50 + index,
        'argv': ['/fixture/' + name, '-case', '/job/case']}
        for index, name in enumerate(('blockMesh', 'checkMesh', 'simpleFoam'))]
    enrichment = {key: native_owner[key] for key in ('bootId', 'uid', 'cgroupPath', 'unitInvocationId')}
    actors = [{**stage, **enrichment} for stage in stages]
    manager = {'pid': 77, 'startTicks': 88, 'bootId': 'fixture-boot', 'uid': 0,
               'cgroupPath': '/fixture/manager'}
    payload = {**owner.frame(), 'nativeOwner': native_owner, 'nativeActors': actors,
        'nativeUnitWaitExit': 0, 'manager': manager, 'managerExitPending': True, 'runFinal': False}
    origin_owner = {**native_owner, 'storage': {'phase': 'before-ready'},
                    'confinement': {'phase': 'before-ready'}}
    exits = [{'original': item, 'originalBirthAlive': False}
             for item in (origin_owner, *actors, manager)]
    raw = contracts.encoded(payload)
    identity = {'bytes': len(raw), 'sha256': contracts.digest(raw)}
    originals = {'missing': [], 'protectedPayload': deepcopy(payload),
        'protectedPayloadIdentity': dict(identity), 'actorExits': deepcopy(exits)}
    context = SimpleNamespace(check=lambda: None, owner=owner, native_owner=deepcopy(native_owner),
        native_actors={str(s['pid']) + ':' + str(s['startTicks']): deepcopy(s) for s in stages},
        native_payload_identity=dict(identity), native_originals=originals,
        deadline=Deadline(time.monotonic() + 10, 0))
    return context


def reseal_fixture_identity(context):
    raw = contracts.encoded(context.native_originals['protectedPayload'])
    identity = {'bytes': len(raw), 'sha256': contracts.digest(raw)}
    context.native_originals['protectedPayloadIdentity'] = dict(identity)
    context.native_payload_identity = dict(identity)


class PayloadOriginalsTests(unittest.TestCase):
    def assert_rejected_before_native_usage(self, context):
        with patch.object(task20_sealing, 'final_native_usage', side_effect=ReachedNativeUsage) as usage:
            with self.assertRaises(contracts.ContractError):
                task20_sealing.seal_run(context, {}, {}, None)
            usage.assert_not_called()

    def test_matching_inventory_and_protected_bytes_reach_existing_native_scope_gate(self):
        context = fixture()
        with patch.object(task20_sealing, 'final_native_usage', side_effect=ReachedNativeUsage) as usage:
            with self.assertRaises(ReachedNativeUsage):
                task20_sealing.seal_run(context, {}, {}, None)
            usage.assert_called_once_with(context.native_originals, context.deadline)

    def test_actor_inventory_and_exit_observations_must_match_host_events(self):
        for mode in ('omitted', 'reordered', 'extra', 'changed-argv', 'missing-exit',
                     'wrong-exit-original', 'alive', 'aliased-exit', 'wrong-origin', 'aliased-origin',
                     'wrong-manager-exit'):
            with self.subTest(mode=mode):
                context = fixture()
                payload = context.native_originals['protectedPayload']
                exits = context.native_originals['actorExits']
                if mode == 'omitted':
                    payload['nativeActors'].pop(1)
                    exits.pop(2)
                elif mode == 'reordered':
                    payload['nativeActors'].reverse()
                    exits[1:-1] = reversed(exits[1:-1])
                elif mode == 'extra':
                    actor = dict(payload['nativeActors'][-1], pid=99, startTicks=999)
                    payload['nativeActors'].append(actor)
                    exits.insert(-1, {'original': actor, 'originalBirthAlive': False})
                elif mode == 'changed-argv':
                    payload['nativeActors'][0]['argv'][0] = '/fixture/other'
                    exits[1]['original']['argv'][0] = '/fixture/other'
                elif mode == 'missing-exit':
                    exits.pop(2)
                elif mode == 'wrong-exit-original':
                    exits[1]['original']['pid'] = 999
                elif mode == 'alive':
                    exits[1]['originalBirthAlive'] = True
                elif mode == 'aliased-exit':
                    exits[1]['originalBirthAlive'] = 0
                elif mode == 'wrong-origin':
                    exits[0]['original']['unitInvocationId'] = 'another-invocation'
                elif mode == 'aliased-origin':
                    exits[0]['original']['pid'] = 42.0
                else:
                    exits[-1]['original']['startTicks'] = 999
                reseal_fixture_identity(context)
                self.assert_rejected_before_native_usage(context)

    def test_payload_owner_and_completion_are_not_numeric_or_cross_run_aliases(self):
        for mode in ('owner', 'native-owner', 'native-owner-alias', 'native-exit-alias', 'native-exit-bool',
                     'pending-manager', 'run-final'):
            with self.subTest(mode=mode):
                context = fixture()
                payload = context.native_originals['protectedPayload']
                if mode == 'owner':
                    payload['generation'] = False
                elif mode == 'native-owner':
                    payload['nativeOwner']['pid'] = 999
                elif mode == 'native-owner-alias':
                    payload['nativeOwner']['pid'] = 42.0
                elif mode == 'native-exit-alias':
                    payload['nativeUnitWaitExit'] = 0.0
                elif mode == 'native-exit-bool':
                    payload['nativeUnitWaitExit'] = False
                elif mode == 'pending-manager':
                    payload['managerExitPending'] = False
                else:
                    payload['runFinal'] = True
                reseal_fixture_identity(context)
                self.assert_rejected_before_native_usage(context)

    def test_same_size_payload_replacement_and_forged_inspector_identity_are_rejected(self):
        for forge_reader in (False, True):
            with self.subTest(forge_reader=forge_reader):
                context = fixture()
                payload = context.native_originals['protectedPayload']
                original_size = len(contracts.encoded(payload))
                payload['manager']['startTicks'] = 89
                modified_raw = contracts.encoded(payload)
                self.assertEqual(len(modified_raw), original_size)
                if not forge_reader:
                    context.native_originals['protectedPayloadIdentity'] = {
                        'bytes': len(modified_raw), 'sha256': contracts.digest(modified_raw)}
                self.assert_rejected_before_native_usage(context)

    def test_missing_or_aliased_payload_identity_is_rejected(self):
        for mode in ('missing-manager', 'missing-reader', 'alias-size', 'wrong-hash'):
            with self.subTest(mode=mode):
                context = fixture()
                if mode == 'missing-manager':
                    context.native_payload_identity = None
                elif mode == 'missing-reader':
                    context.native_originals['protectedPayloadIdentity'] = None
                elif mode == 'alias-size':
                    context.native_originals['protectedPayloadIdentity']['bytes'] = float(
                        context.native_payload_identity['bytes'])
                else:
                    context.native_originals['protectedPayloadIdentity']['sha256'] = '0' * 64
                self.assert_rejected_before_native_usage(context)

    def test_matching_originals_do_not_bypass_missing_native_transport_scope(self):
        context = fixture()
        context.native_originals['protectedPayload']['scopeCoverage'] = {
            'nativePayloadMonotone': True, 'allNativeTransportAndUnitActors': False,
            'missing': ['actual final CPU scope for native transport']}
        reseal_fixture_identity(context)
        with patch.object(Path, 'open', side_effect=AssertionError('No platform IO permitted')) as opened:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_sealing.seal_run(context, {}, {}, None)
        self.assertEqual(caught.exception.code, 'QualityOrResourceIncomplete')
        opened.assert_not_called()

    def test_protected_reader_reports_hash_and_size_of_actual_same_handle_bytes(self):
        context = fixture()
        raw = contracts.encoded(context.native_originals['protectedPayload']).replace(b'{', b'{ ', 1)
        value = {'runId': context.owner.run_id}
        request = {**context.owner.frame(), 'operationId': str(uuid.uuid4()),
                   'sequence': 1, 'challenge': str(uuid.uuid4())}
        clock = {'bootId': 'fixture-boot', 'timeNamespaceInode': 1}
        nonce = uuid.UUID(context.owner.run_id).hex
        reader = {**clock, 'pid': 100, 'startTicks': 200, 'uid': 0, 'gid': 0,
                  'sessionId': 100, 'pgid': 100,
                  'cgroupPath': f'/sys/fs/cgroup/cfdr2{nonce}.slice/cfdinspect{nonce}.service',
                  'cgroupInode': 300}
        original = {'nativeOwner': context.native_originals['actorExits'][0]['original'], **clock}
        with patch('tools.cfd.linux_job.inspect_native_cleanup', return_value={'controlledEmpty': True}), \
                patch('tools.cfd.linux_job.process_identity', side_effect=ProcessLookupError), \
                patch.object(task20_native_seal, 'load_configuration', return_value=SimpleNamespace(parent='/fixture')), \
                patch.object(task20_native_seal, 'protected_bytes', return_value=raw), \
                patch.object(task20_native_seal, 'fd_namespace_closure',
                    return_value={'allOriginalWritersAndNamespacesClosed': True}), \
                patch.object(task20_native_seal, 'clock_identity', return_value=clock), \
                patch.object(task20_native_seal, 'reader_identity', return_value=reader), \
                patch.object(Path, 'exists', return_value=True), \
                patch.object(Path, 'stat', return_value=SimpleNamespace(st_ino=456)), \
                patch.object(Path, 'read_text', return_value='fixture'):
            result = task20_native_seal.native_payload_originals(
                value, {}, Path('/fixture'), original, request, context.deadline)
            with patch.object(Path, 'exists', return_value=False):
                absent = task20_native_seal.native_payload_originals(
                    value, {}, Path('/fixture'), original, request, context.deadline)
        self.assertEqual(result['protectedPayload'], context.native_originals['protectedPayload'])
        self.assertEqual(result['protectedPayloadIdentity'],
                         {'bytes': len(raw), 'sha256': contracts.digest(raw)})
        self.assertEqual(result['nativeInspectorPending'], reader)
        self.assertEqual(result['actorExits'], context.native_originals['actorExits'])
        self.assertIsNone(absent['protectedPayload'])
        self.assertIsNone(absent['protectedPayloadIdentity'])
        self.assertIn('root manager protected final actor inventory', absent['missing'])


if __name__ == '__main__':
    unittest.main()
