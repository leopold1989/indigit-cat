"""Configured unit-client admission; no test launches a system service."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, linux_job
from tools.cfd import task20_context, task20_execution, task20_manager
from tools.cfd.task20_configuration import DENIED, load_configuration, parse_configuration, review_bundle, unit_argv
from tools.cfd.task20_protocol import Deadline
from tools.cfd.tests.test_task20_runtime import config_fixture
from tools.cfd.tests.test_task20_seal_origin import origin


class ManagerHelperAdmissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run_id = str(uuid.uuid4())
        self.budget = dict(job.MAXIMA)
        self.raw = config_fixture(self.run_id)
        self.helper = {'path': '/usr/bin/systemctl', 'resolved': '/usr/bin/systemctl',
                       'bytes': 123456, 'sha256': 'a' * 64}

    def config(self, *, helper: bool):
        raw = deepcopy(self.raw)
        if helper:
            raw['managerHelper'] = dict(self.helper)
        return parse_configuration(contracts.encoded(raw), self.budget)

    def test_forwarded_control_frames_charge_transport_and_host_copy(self) -> None:
        for event in ('ownership_ready', 'log_precharge', 'manager_helper_commit',
                      'manager_cleanup_begin', 'artifact_end'):
            with self.subTest(event=event):
                frame = {'event': event, 'fixture': 'payload'}
                count = len(contracts.encoded(frame))
                self.assertEqual(task20_execution._advance_manager_frame_budget(7, 7 + 2 * count, frame),
                                 7 + 2 * count)
        chunk = {'event': 'artifact_chunk', 'fixture': 'payload'}
        count = len(contracts.encoded(chunk))
        self.assertEqual(task20_execution._advance_manager_frame_budget(7, 7 + count, chunk), 7 + count)

    def test_forwarded_frame_budget_rejects_before_send(self) -> None:
        for event, copies in (('ownership_ready', 2), ('log_precharge', 2),
                              ('artifact_chunk', 1)):
            with self.subTest(event=event):
                frame = {'event': event, 'fixture': 'payload'}
                count = len(contracts.encoded(frame))
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_execution._advance_manager_frame_budget(7, 7 + copies * count - 1, frame)
                self.assertEqual(caught.exception.code, 'LogBudgetExceeded')

    def test_native_log_exports_charge_manager_transport_and_decoded_copy(self) -> None:
        import base64
        raw = b'log copy'
        for path in ('native-logs/blockMesh.stdout', 'native-logs/checkMesh.stderr.00000001',
                     'native.events.jsonl', 'native.events.jsonl.00000001'):
            with self.subTest(path=path):
                frame = {'event': 'artifact_chunk', 'path': path, 'offset': 0,
                         'base64': [base64.b64encode(raw).decode('ascii')]}
                cost = len(contracts.encoded(frame)) + len(raw)
                self.assertEqual(task20_execution._advance_manager_frame_budget(7, 7 + cost, frame),
                                 7 + cost)
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_execution._advance_manager_frame_budget(7, 7 + cost - 1, frame)
                self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        other = {'event': 'artifact_chunk', 'path': 'case/output.bin', 'offset': 0,
                 'base64': [base64.b64encode(raw).decode('ascii')]}
        count = len(contracts.encoded(other))
        self.assertEqual(task20_execution._advance_manager_frame_budget(7, 7 + count, other), 7 + count)

    def test_invalid_native_log_export_encoding_is_rejected_before_send(self) -> None:
        import base64
        for parts in (None, 'not-a-list', [1], ['not base64!'], ['é'],
                      [base64.b64encode(b'x' * 32769).decode('ascii')]):
            with self.subTest(parts=type(parts).__name__), self.assertRaises(contracts.ContractError):
                task20_execution._advance_manager_frame_budget(0, 100000,
                    {'event': 'artifact_chunk', 'path': 'native.events.jsonl', 'offset': 0, 'base64': parts})

    def test_declared_helper_descriptor_is_separate_from_native_mounts(self) -> None:
        config = self.config(helper=True)
        binding = {'linuxSourceRoot': '/frozen', 'linuxJobPath': '/frozen/job.json', '_budget': self.budget,
                   'programs': {name: {'path': '/frozen/' + name} for name in
                                ('blockMesh', 'checkMesh', 'simpleFoam')}}
        argv = unit_argv(config, binding, 50)
        self.assertFalse(any('BindReadOnlyPaths=/usr/bin/systemctl:' in item for item in argv))
        root = Path(__file__).resolve().parents[3]
        bundle = review_bundle(config, binding, root)
        self.assertEqual(bundle['managerHelper'], self.helper)
        self.assertFalse(bundle['runtimeReady'])
        self.assertNotIn(self.helper['path'], dict(config.dependencies))

    def test_old_configuration_remains_inspectable_without_inventing_a_pin(self) -> None:
        config = self.config(helper=False)
        self.assertIsNone(config.manager_helper)
        with self.assertRaises(contracts.ContractError) as caught:
            task20_execution.require_accounted_unit_clients(config)
        self.assertEqual(caught.exception.code, 'RuntimeBlocked')
        self.assertEqual(caught.exception.pointer, '/configuration/managerHelper')

    def test_helper_descriptor_is_bound_to_runtime_configuration_artifact(self) -> None:
        raw = dict(self.raw, managerHelper=self.helper)
        document = contracts.encoded(raw)
        with tempfile.TemporaryDirectory(prefix='task20-helper-config-') as directory:
            root = Path(directory)
            path = root / 'configuration.json'
            path.write_bytes(document)
            value = {'runId': self.run_id, 'budget': self.budget,
                     'inputArtifacts': [{'role': 'runtime_configuration', 'path': path.name,
                                         'bytes': len(document), 'sha256': contracts.digest(document)}]}
            config = load_configuration(value, root)
            self.assertEqual(config.manager_helper.sha256, self.helper['sha256'])
            changed = dict(raw, managerHelper=dict(self.helper, sha256='b' * 64))
            path.write_bytes(contracts.encoded(changed))
            with self.assertRaises(contracts.ContractError) as caught:
                load_configuration(value, root)
        self.assertEqual(caught.exception.code, 'HashMismatch')

    def test_malformed_or_unreviewable_helper_descriptors_are_rejected(self) -> None:
        for field, invalid in (
                ('path', '/bin/systemctl'), ('resolved', '/'), ('resolved', '//usr/bin/systemctl'),
                ('resolved', '/usr/bin/../systemctl'), ('resolved', '/usr/bin/system ctl'),
                ('resolved', '/usr/bin/system\x00ctl'), ('resolved', '/usr/bin/system\\ctl'),
                ('bytes', 0), ('bytes', True), ('bytes', 1.0), ('sha256', 'A' * 64),
                ('sha256', 'a' * 63), ('sha256', None)):
            with self.subTest(field=field, invalid=invalid):
                raw = deepcopy(self.raw)
                raw['managerHelper'] = dict(self.helper, **{field: invalid})
                with self.assertRaises(contracts.ContractError):
                    parse_configuration(contracts.encoded(raw), self.budget)
        for change in ('missing', 'extra'):
            with self.subTest(change=change):
                raw = deepcopy(self.raw)
                raw['managerHelper'] = dict(self.helper)
                if change == 'missing':
                    del raw['managerHelper']['sha256']
                else:
                    raw['managerHelper']['unexpected'] = True
                with self.assertRaises(contracts.ContractError):
                    parse_configuration(contracts.encoded(raw), self.budget)

    def test_manager_blocks_before_dependency_checks_or_launch_even_with_pin(self) -> None:
        for present in (False, True):
            with self.subTest(helper_present=present), \
                    patch.object(task20_execution, 'load_configuration', return_value=self.config(helper=present)), \
                    patch.object(task20_execution, 'verify_dependencies') as verify, \
                    patch.object(task20_execution, 'bounded_launcher') as launch:
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_execution.enter_configured_manager({}, {}, Path('.'))
                self.assertEqual(caught.exception.code, 'RuntimeBlocked')
                self.assertEqual(caught.exception.pointer, '/configuration/managerHelper')
                verify.assert_not_called()
                launch.assert_not_called()

    def test_host_blocks_before_bridge_launch_even_with_pin(self) -> None:
        for present in (False, True):
            context = SimpleNamespace(check=lambda: None, state=task20_context.SealState.UNCHECKED,
                                      _start_admitted=True, cancel_endpoint=object(),
                                      configuration=self.config(helper=present))
            with self.subTest(helper_present=present), patch.object(subprocess, 'Popen') as launch:
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_context.RunContext.exchange(context, 'execute', 'control/fixture')
                self.assertEqual(caught.exception.code, 'RuntimeBlocked')
                launch.assert_not_called()

    def test_unit_query_without_accounted_callback_never_starts_subprocess(self) -> None:
        with patch.object(subprocess, 'run') as launch:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_manager.unit_identity(None, Deadline(time.monotonic() + 5, 0))
        self.assertEqual(caught.exception.code, 'RuntimeBlocked')
        launch.assert_not_called()

    def test_owned_stop_without_accounted_callback_never_reads_or_signals_cgroup(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        identity = {'unitName': unit,
                    'cgroupPath': '/sys/fs/cgroup/cfdr2' + nonce + '.slice/' + unit + '/supervisor'}
        with patch.object(Path, 'stat', side_effect=AssertionError('cgroup was read')), \
                patch.object(subprocess, 'run') as launch:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_execution.stop_original(SimpleNamespace(run_id=self.run_id), identity,
                                               Deadline(time.monotonic() + 5, 0))
        self.assertEqual(caught.exception.code, 'RuntimeBlocked')
        launch.assert_not_called()

    def test_injected_unit_query_uses_callback_without_subprocess(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        group = '/cfdr2' + nonce + '.slice/' + unit
        uid, pid = 61234, 42
        values = {'MainPID': str(pid), 'InvocationID': 'fixture-invocation', 'ControlGroup': group,
                  'DynamicUser': 'yes', 'User': str(uid), 'SystemCallFilter': '~' + ' '.join(DENIED),
                  'NoNewPrivileges': 'yes', 'CapabilityBoundingSet': '', 'AmbientCapabilities': '',
                  'LimitFSIZE': '8192', 'LimitFSIZESoft': '8192', 'LimitNPROC': '3', 'LimitNPROCSoft': '3'}
        raw = ''.join(key + '=' + value + '\n' for key, value in values.items()).encode()
        observed = SimpleNamespace(uid=uid, cgroup_path='/sys/fs/cgroup' + group + '/supervisor',
                                   start_ticks=99, boot_id='fixture-boot', pgid=42, session_id=42,
                                   cgroup_inode=123)
        calls = []

        def query(argv):
            calls.append(argv)
            return raw

        def read_text(path, *_args, **_kwargs):
            if str(path).replace('\\', '/').endswith('/status'):
                return f'Uid:\t{uid} {uid} {uid} {uid}\nGid:\t{uid} {uid} {uid} {uid}\n'
            return 'root:x:0:0:root:/root:/bin/sh\n'

        with patch.object(linux_job, 'process_identity', return_value=observed), \
                patch.object(Path, 'read_text', autospec=True, side_effect=read_text), \
                patch.object(subprocess, 'run') as launch:
            result = task20_manager.unit_identity(SimpleNamespace(run_id=self.run_id, file_bytes=8192),
                                                  Deadline(time.monotonic() + 5, 0), query=query)
        self.assertEqual(result['unitName'], unit)
        self.assertEqual(result['pid'], pid)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][:3], ['/usr/bin/systemctl', 'show', unit])
        launch.assert_not_called()

    def test_unit_query_rejects_malformed_or_ambiguous_properties_before_pid_read(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        values = {'MainPID': '42', 'InvocationID': 'fixture-invocation',
                  'ControlGroup': '/cfdr2' + nonce + '.slice/' + unit,
                  'DynamicUser': 'yes', 'User': '61234', 'SystemCallFilter': '~' + ' '.join(DENIED),
                  'NoNewPrivileges': 'yes', 'CapabilityBoundingSet': '', 'AmbientCapabilities': '',
                  'LimitFSIZE': '8192', 'LimitFSIZESoft': '8192', 'LimitNPROC': '3', 'LimitNPROCSoft': '3'}
        valid = ''.join(key + '=' + value + '\n' for key, value in values.items()).encode()
        cases = (valid + b'MainPID=42\n', valid.replace(b'InvocationID=fixture-invocation\n', b''),
                 valid.replace(b'InvocationID=fixture-invocation\n', b'InvocationID=\n'),
                 valid + b'not-a-property\n', valid + b'Unexpected=value\n', valid + b'\xff\n',
                 valid.replace(b'MainPID=42\n', b'MainPID=invalid\n'),
                 valid.replace(b'MainPID=42\n', b'MainPID=0\n'),
                 valid.replace(b'LimitFSIZE=8192\n', b'LimitFSIZE=-1\n'))
        for raw in cases:
            with self.subTest(raw=raw[-40:]), patch.object(linux_job, 'process_identity') as process:
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_manager.unit_identity(SimpleNamespace(run_id=self.run_id, file_bytes=8192),
                                                 Deadline(time.monotonic() + 5, 0), query=lambda _args: raw)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                process.assert_not_called()

    def test_unit_query_rejects_incomplete_ambiguous_credentials_and_reused_birth(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        uid = 61234
        values = {'MainPID': '42', 'InvocationID': 'fixture-invocation',
                  'ControlGroup': '/cfdr2' + nonce + '.slice/' + unit,
                  'DynamicUser': 'yes', 'User': str(uid), 'SystemCallFilter': '~' + ' '.join(DENIED),
                  'NoNewPrivileges': 'yes', 'CapabilityBoundingSet': '', 'AmbientCapabilities': '',
                  'LimitFSIZE': '8192', 'LimitFSIZESoft': '8192', 'LimitNPROC': '3', 'LimitNPROCSoft': '3'}
        raw = ''.join(key + '=' + value + '\n' for key, value in values.items()).encode()
        identity = SimpleNamespace(uid=uid, cgroup_path='/sys/fs/cgroup' + values['ControlGroup'] + '/supervisor',
                                   start_ticks=99, boot_id='fixture-boot', pgid=42, session_id=42,
                                   cgroup_inode=123)
        valid_status = f'Uid:\t{uid} {uid} {uid} {uid}\nGid:\t{uid} {uid} {uid} {uid}\n'
        cases = (f'Uid:\t{uid}\nGid:\t{uid} {uid} {uid} {uid}\n',
                 valid_status + f'Uid:\t{uid} {uid} {uid} {uid}\n',
                 valid_status.replace(f'Gid:\t{uid} {uid} {uid} {uid}', 'Gid:\tinvalid'),
                 valid_status.split('Gid:')[0])

        def verify(status, identities):
            def read_text(path, *_args, **_kwargs):
                if str(path).replace('\\', '/').endswith('/status'):
                    return status
                return 'root:x:0:0:root:/root:/bin/sh\n'
            with patch.object(linux_job, 'process_identity', side_effect=identities), \
                    patch.object(Path, 'read_text', autospec=True, side_effect=read_text):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_manager.unit_identity(SimpleNamespace(run_id=self.run_id, file_bytes=8192),
                                                 Deadline(time.monotonic() + 5, 0), query=lambda _args: raw)
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

        for status in cases:
            with self.subTest(status=status):
                verify(status, [identity, identity])
        replaced = SimpleNamespace(**{**vars(identity), 'start_ticks': identity.start_ticks + 1})
        verify(valid_status, [identity, replaced])

    def test_unit_query_rejects_allow_list_containing_denied_calls(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        uid = 61234
        group = '/cfdr2' + nonce + '.slice/' + unit
        values = {'MainPID': '42', 'InvocationID': 'fixture-invocation', 'ControlGroup': group,
                  'DynamicUser': 'yes', 'User': str(uid), 'SystemCallFilter': ' '.join(DENIED),
                  'NoNewPrivileges': 'yes', 'CapabilityBoundingSet': '', 'AmbientCapabilities': '',
                  'LimitFSIZE': '8192', 'LimitFSIZESoft': '8192', 'LimitNPROC': '3', 'LimitNPROCSoft': '3'}
        raw = ''.join(key + '=' + value + '\n' for key, value in values.items()).encode()
        identity = SimpleNamespace(uid=uid, cgroup_path='/sys/fs/cgroup' + group + '/supervisor',
                                   start_ticks=99, boot_id='fixture-boot', pgid=42, session_id=42,
                                   cgroup_inode=123)

        def read_text(path, *_args, **_kwargs):
            if str(path).replace('\\', '/').endswith('/status'):
                return f'Uid:\t{uid} {uid} {uid} {uid}\nGid:\t{uid} {uid} {uid} {uid}\n'
            return 'root:x:0:0:root:/root:/bin/sh\n'

        with patch.object(linux_job, 'process_identity', return_value=identity), \
                patch.object(Path, 'read_text', autospec=True, side_effect=read_text):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_manager.unit_identity(SimpleNamespace(run_id=self.run_id, file_bytes=8192),
                                             Deadline(time.monotonic() + 5, 0), query=lambda _args: raw)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_expired_unit_query_does_not_read_process_identity(self) -> None:
        config = SimpleNamespace(run_id=self.run_id)
        with patch.object(task20_manager.time, 'monotonic', side_effect=[10.0, 12.0]), \
                patch.object(linux_job, 'process_identity') as process:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_manager.unit_identity(config, Deadline(11.0, 0), query=lambda _argv: b'')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        process.assert_not_called()

    def test_seal_origin_recheck_receives_the_injected_query(self) -> None:
        query = lambda _argv: b''
        deadline = Deadline(time.monotonic() + 5, 0)
        with patch.object(task20_manager, 'unit_identity', return_value={'pid': 1}) as identity:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_manager.seal_origin_bytes(None, {}, {}, {'pid': 2}, 'b' * 64,
                                                 deadline, query=query)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        identity.assert_called_once_with(None, deadline, query=query)

    def test_persisted_origin_recheck_receives_the_accounted_query(self) -> None:
        query = lambda _argv: b''
        deadline = Deadline(time.monotonic() + 5, 0)
        prepared = origin(10.0)
        config = SimpleNamespace(external_bytes=100000)
        with patch.object(task20_manager, 'unit_identity', return_value={'pid': 1}) as identity:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_manager.persist_seal_origin(config, {}, {}, {'pid': 2}, 'b' * 64,
                                                   deadline, precharged_origin=prepared, query=query)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        identity.assert_called_once_with(config, deadline, query=query)

    def test_late_owned_stop_cannot_continue_or_claim_empty(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        with tempfile.TemporaryDirectory(prefix='task20-stop-deadline-') as directory:
            root = Path(directory) / ('cfdr2' + nonce + '.slice') / unit
            root.mkdir(parents=True)
            identity = {'unitName': unit, 'cgroupPath': str(root / 'supervisor'), 'bootId': 'fixture',
                        'startTicks': 1, 'pid': 42, 'unitInvocationId': 'fixture', 'cgroupInode': 123}
            real_path = Path
            calls = []
            now = 10.0

            def path(value):
                return real_path(directory) if str(value) == '/sys/fs/cgroup' else real_path(value)

            def query(argv):
                nonlocal now
                calls.append(argv)
                now = 12.0

            with patch.object(task20_execution, 'Path', side_effect=path), \
                    patch.object(task20_execution, 'unit_identity', return_value=identity), \
                    patch.object(task20_execution.time, 'monotonic', side_effect=lambda: now):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_execution.stop_original(SimpleNamespace(run_id=self.run_id), identity,
                                                  Deadline(11.0, 0), query=query)
            self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
            self.assertEqual(len(calls), 1)
            self.assertIn('--signal=SIGTERM', calls[0])

    def test_owned_stop_rejects_cgroup_replaced_during_signal_or_readback(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        original_read = Path.read_text
        for phase in ('signal', 'readback'):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory(prefix='task20-stop-replace-') as directory:
                root = Path(directory) / ('cfdr2' + nonce + '.slice') / unit
                root.mkdir(parents=True)
                (root / 'cgroup.procs').write_text('123\n' if phase == 'signal' else '')
                (root / 'cgroup.events').write_text('populated 1\n' if phase == 'signal' else 'populated 0\n')
                identity = {'unitName': unit, 'cgroupPath': str(root / 'supervisor'), 'bootId': 'fixture',
                            'startTicks': 1, 'pid': 42, 'unitInvocationId': 'fixture', 'cgroupInode': 123}
                displaced = root.with_name(unit + '-original')
                calls = []

                def replace_root() -> None:
                    root.rename(displaced)
                    root.mkdir()
                    (root / 'cgroup.procs').write_text('' if phase == 'signal' else '123\n')
                    (root / 'cgroup.events').write_text('populated 0\n' if phase == 'signal' else 'populated 1\n')

                def query(argv):
                    calls.append(argv)
                    if phase == 'signal':
                        replace_root()
                    return b''

                def read_text(path, *args, **kwargs):
                    result = original_read(path, *args, **kwargs)
                    if phase == 'readback' and path == root / 'cgroup.events':
                        replace_root()
                    return result

                def path(value):
                    return Path(directory) if str(value) == '/sys/fs/cgroup' else Path(value)

                with patch.object(task20_execution, 'Path', side_effect=path), \
                        patch.object(task20_execution, 'unit_identity', return_value=identity), \
                        patch.object(Path, 'read_text', autospec=True, side_effect=read_text):
                    with self.assertRaises(contracts.ContractError) as caught:
                        task20_execution.stop_original(SimpleNamespace(run_id=self.run_id), identity,
                                                      Deadline(time.monotonic() + 5, 0), query=query)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertEqual(len(calls), 1)
                self.assertTrue(displaced.is_dir())

    def test_owned_stop_rejects_ambiguous_cgroup_populated_counter(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        for raw in ('populated 1\npopulated 0\n', 'populated 2\n', 'populated invalid\n'):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory(prefix='task20-stop-counter-') as directory:
                root = Path(directory) / ('cfdr2' + nonce + '.slice') / unit
                root.mkdir(parents=True)
                (root / 'cgroup.procs').write_text('')
                (root / 'cgroup.events').write_text(raw)
                identity = {'unitName': unit, 'cgroupPath': str(root / 'supervisor'), 'bootId': 'fixture',
                            'startTicks': 1, 'pid': 42, 'unitInvocationId': 'fixture', 'cgroupInode': 123}
                calls = []

                def path(value):
                    return Path(directory) if str(value) == '/sys/fs/cgroup' else Path(value)

                with patch.object(task20_execution, 'Path', side_effect=path), \
                        patch.object(task20_execution, 'unit_identity', return_value=identity):
                    with self.assertRaises(contracts.ContractError) as caught:
                        task20_execution.stop_original(SimpleNamespace(run_id=self.run_id), identity,
                                                      Deadline(time.monotonic() + 5, 0), query=calls.append)
                self.assertIn(caught.exception.code, ('OwnershipOrRecoveryUnknown', 'QualityOrResourceIncomplete'))
                self.assertEqual(len(calls), 1)

    def test_owned_stop_checks_nested_original_groups_before_confirming_empty(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        with tempfile.TemporaryDirectory(prefix='task20-stop-empty-') as directory:
            root = Path(directory) / ('cfdr2' + nonce + '.slice') / unit
            child = root / 'supervisor'
            child.mkdir(parents=True)
            (root / 'cgroup.procs').write_text('')
            (root / 'cgroup.events').write_text('populated 1\nfrozen 0\n')
            (child / 'cgroup.procs').write_text('123\n')
            identity = {'unitName': unit, 'cgroupPath': str(child), 'bootId': 'fixture',
                        'startTicks': 1, 'pid': 42, 'unitInvocationId': 'fixture', 'cgroupInode': 123}
            calls = []

            def path(value):
                return Path(directory) if str(value) == '/sys/fs/cgroup' else Path(value)

            def query(argv):
                calls.append(argv)
                if '--signal=SIGKILL' in argv:
                    (child / 'cgroup.procs').write_text('')
                    (root / 'cgroup.events').write_text('populated 0\nfrozen 0\n')

            with patch.object(task20_execution, 'Path', side_effect=path), \
                    patch.object(task20_execution, 'unit_identity', return_value=identity):
                receipt = task20_execution.stop_original(SimpleNamespace(run_id=self.run_id), identity,
                                                        Deadline(time.monotonic() + 5, 0), query=query)
            self.assertTrue(receipt['controlledEmpty'])
            self.assertEqual(receipt['originalCgroupInode'], root.stat().st_ino)
            self.assertEqual([item['signal'] for item in receipt['signals']], ['SIGTERM', 'SIGKILL'])
            self.assertEqual(len(calls), 2)

    def test_owned_stop_readback_crossing_deadline_cannot_claim_empty(self) -> None:
        nonce = uuid.UUID(self.run_id).hex
        unit = 'cfdjob' + nonce + '.service'
        original_read = Path.read_text
        for late_name in ('cgroup.procs', 'cgroup.events'):
            with self.subTest(late_name=late_name), tempfile.TemporaryDirectory(prefix='task20-stop-late-') as directory:
                root = Path(directory) / ('cfdr2' + nonce + '.slice') / unit
                root.mkdir(parents=True)
                (root / 'cgroup.procs').write_text('')
                (root / 'cgroup.events').write_text('populated 0\n')
                identity = {'unitName': unit, 'cgroupPath': str(root / 'supervisor'), 'bootId': 'fixture',
                            'startTicks': 1, 'pid': 42, 'unitInvocationId': 'fixture', 'cgroupInode': 123}
                calls, reads = [], []
                now = 10.0

                def path(value):
                    return Path(directory) if str(value) == '/sys/fs/cgroup' else Path(value)

                def read_text(path, *args, **kwargs):
                    nonlocal now
                    result = original_read(path, *args, **kwargs)
                    reads.append(path.name)
                    if path.name == late_name:
                        now = 12.0
                    return result

                with patch.object(task20_execution, 'Path', side_effect=path), \
                        patch.object(task20_execution, 'unit_identity', return_value=identity), \
                        patch.object(Path, 'read_text', autospec=True, side_effect=read_text), \
                        patch.object(task20_execution.time, 'monotonic', side_effect=lambda: now):
                    with self.assertRaises(contracts.ContractError) as caught:
                        task20_execution.stop_original(SimpleNamespace(run_id=self.run_id), identity,
                                                      Deadline(11.0, 0), query=calls.append)
                self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                self.assertEqual(reads[-1], late_name)
                self.assertEqual(len(calls), 1)


if __name__ == '__main__':
    unittest.main()
