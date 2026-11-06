"""Task25 finite protected-runtime probe tests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import task25_runtime


def _registered_root_guest() -> bool:
    return (sys.platform == 'linux' and os.geteuid() == 0
            and task25_runtime._is_registered_linux_guest())


def _entry(config_id: str = 'owned') -> dict:
    return {
        'configId': config_id,
        'jobId': 'job-' + config_id,
        'runId': 'run-' + config_id,
        'generation': 1,
        'bindingSha256': 'a' * 64,
        'approvalSha256': 'b' * 64,
        'evidence': [],
        'authorityKind': 'synthetic-capability-probe',
    }


def _temporary_directory():
    if sys.platform == 'linux' and Path('/tmp').is_dir():
        return tempfile.TemporaryDirectory(dir='/tmp')
    return tempfile.TemporaryDirectory()


class RuntimeBoundaryTests(unittest.TestCase):
    def test_all_writer_command_requires_exact_file_limit_refusal(self) -> None:
        limits = task25_runtime.all_writer_limits(8388608)
        self.assertEqual(limits, {'withinBytes': 8388608, 'overBytes': 8388609})
        command = task25_runtime.all_writer_command('/owned/mnt', 8388608)
        args = shlex.split(command)
        self.assertEqual(args[:3], [sys.executable, '-B', '-c'])
        self.assertEqual(args[-2:], ['/owned/mnt/all-writer-probe.bin', '8388608'])
        self.assertIn('errno.EFBIG', args[3])
        self.assertIn('resource.getrlimit(resource.RLIMIT_FSIZE)', args[3])
        self.assertIn('os.fstat(fd).st_size != limit', args[3])
        self.assertEqual(shlex.split(task25_runtime.all_writer_command("/owned/quote's/mnt", 4096))[-2],
                         "/owned/quote's/mnt/all-writer-probe.bin")
        with self.assertRaises(task25_runtime.Task25Error):
            task25_runtime.all_writer_limits(0)

    def test_non_linux_root_is_refused_before_guest_probe(self) -> None:
        with patch.object(task25_runtime.sys, 'platform', 'darwin'), \
                patch.object(task25_runtime.os, 'geteuid', return_value=0, create=True), \
                patch.object(task25_runtime, '_is_registered_linux_guest') as guest:
            with self.assertRaises(task25_runtime.Task25Error):
                task25_runtime._require_root()
        guest.assert_not_called()

    def test_unprivileged_linux_is_refused(self) -> None:
        with patch.object(task25_runtime.sys, 'platform', 'linux'), \
                patch.object(task25_runtime.os, 'geteuid', return_value=1000, create=True), \
                patch.object(task25_runtime, '_is_registered_linux_guest') as guest:
            with self.assertRaises(task25_runtime.Task25Error):
                task25_runtime._require_root()
        guest.assert_not_called()

    def test_root_outside_registered_guest_is_refused(self) -> None:
        with patch.object(task25_runtime.sys, 'platform', 'linux'), \
                patch.object(task25_runtime.os, 'geteuid', return_value=0, create=True), \
                patch.object(task25_runtime, '_is_registered_linux_guest', return_value=False):
            with self.assertRaises(task25_runtime.Task25Error):
                task25_runtime._require_root()

    def test_service_grace_must_fit_the_fixed_timeout(self) -> None:
        limits = dict(task25_runtime.TASK25_LIMITS, cancel_grace_s=task25_runtime.SERVICE_TIMEOUT_S)
        with patch.object(task25_runtime, '_require_root'):
            with self.assertRaisesRegex(task25_runtime.Task25Error, 'grace must fit'):
                task25_runtime.RuntimeProbe(limits=limits)


@unittest.skipUnless(sys.platform == 'linux', 'live RLIMIT_FSIZE test requires Linux; no root required')
class FileLimitProcessTests(unittest.TestCase):
    """Real unprivileged child/file tests, not DynamicUser or ext4 evidence."""

    def _run(self, root: Path, *, expected: int = 4096, actual: int = 4096):
        launcher = (
            'import os, resource, sys; '
            'limit = int(sys.argv[2]); '
            'resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit)); '
            'os.execl("/bin/sh", "sh", "-c", sys.argv[1])'
        )
        return subprocess.run(
            [sys.executable, '-B', '-c', launcher,
             task25_runtime.all_writer_command(str(root), expected), str(actual)],
            capture_output=True, text=True, timeout=10, check=False)

    def test_live_file_limit_refusal_preserves_exact_size_and_quoted_path(self) -> None:
        with _temporary_directory() as root:
            directory = Path(root) / "quote's directory"
            directory.mkdir()
            result = self._run(directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('all_writer=enforced', result.stdout)
            self.assertIn('file_limit_bytes=4096', result.stdout)
            self.assertIn('file_limit_errno=27', result.stdout)
            self.assertIn(f'file_owner_uid={os.geteuid()}', result.stdout)
            self.assertEqual((directory / 'all-writer-probe.bin').read_bytes(), bytes(4096))

    def test_live_wrong_limit_is_not_enforcement_evidence(self) -> None:
        with _temporary_directory() as root:
            directory = Path(root)
            result = self._run(directory, actual=8192)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('actual soft/hard file-size limits differ', result.stderr)
            self.assertNotIn('all_writer=enforced', result.stdout)
            self.assertFalse((directory / 'all-writer-probe.bin').exists())

    def test_live_existing_probe_is_refused_without_truncation(self) -> None:
        with _temporary_directory() as root:
            directory = Path(root)
            probe = directory / 'all-writer-probe.bin'
            probe.write_bytes(b'preserved')
            result = self._run(directory)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('FileExistsError', result.stderr)
            self.assertNotIn('all_writer=enforced', result.stdout)
            self.assertEqual(probe.read_bytes(), b'preserved')


class ServiceObservationTests(unittest.TestCase):
    """Mocked systemd output parsing only; not live unit/UID evidence."""

    def _service(self, root: Path, *, size: str = '8388608', refused_errno: str = '27',
                 file_owner: str = '62001'):
        with patch.object(task25_runtime, '_require_root'):
            probe = task25_runtime.RuntimeProbe(base=root, registry=root / 'registry.json')
        user = f'vehicle-cfd-task25-{probe.run_id[:12]}'
        output = (
            f'uid=62001({user})\nall_writer=enforced\n'
            f'file_limit_bytes={size}\nfile_limit_errno={refused_errno}\n'
            f'file_owner_uid={file_owner}\n'
            'ulimit_f=16384\nnofile=64\ncgroup=/synthetic\n'
            'memory_max=268435456\ncpu_max=100000 100000\npids_max=16\nprobe-ok\n'
        )

        def fake_run(argv, **kwargs):
            if argv[0] == 'getent':
                return subprocess.CompletedProcess(argv, 2, '', '')
            if argv[:2] == ['systemctl', 'show']:
                return subprocess.CompletedProcess(argv, 0,
                    'LoadState=not-found\nActiveState=inactive\nInvocationID=\nControlGroup=\n', '')
            return subprocess.CompletedProcess(argv, 0, output, '')

        with patch.object(task25_runtime, 'run', side_effect=fake_run) as command, \
                patch.object(probe, '_grant_service_traversal', return_value=(1, 2)), \
                patch.object(probe, '_revoke_service_traversal') as revoke, \
                patch.object(probe, '_verify_service_file', return_value=8388608):
            result = probe._service()
        revoke.assert_called_once_with((1, 2))
        return result, command.call_args_list, probe

    def test_service_reports_scoped_file_limit_observation(self) -> None:
        with _temporary_directory() as root:
            result, commands, probe = self._service(Path(root))
            self.assertEqual(result['fileLimitProof'], {
                'limitBytes': 8388608, 'refusedErrno': 27, 'fileOwnerUid': 62001,
                'postExitBytes': 8388608,
                'scope': 'One file under the unit file-size limit; not all-writer storage accounting'})
            argv = commands[-1].args[0]
            user = f'vehicle-cfd-task25-{probe.run_id[:12]}'
            self.assertIn(f'--property=User={user}', argv)
            self.assertIn('--property=ExecStartPre=+:/usr/bin/chown --no-dereference -- '
                          f'{task25_runtime._systemd_word(user)} '
                          f'{task25_runtime._systemd_word(str(probe.mountpoint))}', argv)
            self.assertIn(f'--property=ReadWritePaths={task25_runtime._systemd_word(str(probe.mountpoint))}', argv)
            self.assertIn('--property=RuntimeMaxSec=25s', argv)
            self.assertIn('--property=TimeoutStopSec=5s', argv)
            self.assertTrue(probe._unit_completed)

    def test_service_refuses_wrong_or_missing_file_limit_observation(self) -> None:
        with _temporary_directory() as root:
            for size, refused_errno, file_owner in [
                    ('4096', '27', '62001'), ('8388608', '13', '62001'),
                    ('8388608', '', '62001'), ('8388608', '27', '62002')]:
                with self.subTest(size=size, refused_errno=refused_errno, file_owner=file_owner):
                    with self.assertRaises(task25_runtime.Task25Error):
                        self._service(Path(root), size=size, refused_errno=refused_errno,
                                      file_owner=file_owner)

    def test_existing_user_is_refused_before_service_or_access(self) -> None:
        with _temporary_directory() as root:
            with patch.object(task25_runtime, '_require_root'):
                probe = task25_runtime.RuntimeProbe(base=Path(root), registry=Path(root) / 'registry.json')
            with patch.object(task25_runtime, 'run',
                              return_value=subprocess.CompletedProcess([], 0, 'existing', '')) as command, \
                    patch.object(probe, '_grant_service_traversal') as grant:
                with self.assertRaisesRegex(task25_runtime.Task25Error, 'already exists'):
                    probe._service()
            self.assertEqual(command.call_count, 1)
            grant.assert_not_called()

    def test_existing_user_never_authorizes_unit_cleanup(self) -> None:
        with _temporary_directory() as root:
            with patch.object(task25_runtime, '_require_root'):
                probe = task25_runtime.RuntimeProbe(base=Path(root), registry=Path(root) / 'registry.json')

            def fake_run(argv, **kwargs):
                if argv[0] == 'getent':
                    return subprocess.CompletedProcess(argv, 0, 'existing', '')
                if argv[:2] == ['systemctl', 'is-active']:
                    return subprocess.CompletedProcess(argv, 0, 'active\n', '')
                if argv[:2] == ['systemctl', 'stop']:
                    return subprocess.CompletedProcess(argv, 0, '', '')
                self.fail(f'unexpected command: {argv}')

            with patch.object(task25_runtime, 'run', side_effect=fake_run) as command:
                with self.assertRaises(task25_runtime.Task25Error):
                    probe._service()
                probe._cleanup(preserve_evidence=True)
            self.assertIsNone(probe.unit)
            self.assertEqual([call.args[0][0] for call in command.call_args_list], ['getent'])

    def test_existing_unit_is_not_started_or_stopped(self) -> None:
        with _temporary_directory() as root:
            with patch.object(task25_runtime, '_require_root'):
                probe = task25_runtime.RuntimeProbe(base=Path(root), registry=Path(root) / 'registry.json')

            def fake_run(argv, **kwargs):
                if argv[0] == 'getent':
                    return subprocess.CompletedProcess(argv, 2, '', '')
                if argv[:2] == ['systemctl', 'show']:
                    return subprocess.CompletedProcess(argv, 0,
                        'LoadState=loaded\nActiveState=active\nInvocationID=foreign\nControlGroup=/foreign\n', '')
                if argv[0] == 'systemd-run':
                    return subprocess.CompletedProcess(argv, 1, '', 'unit already exists')
                if argv[:2] == ['systemctl', 'stop']:
                    return subprocess.CompletedProcess(argv, 0, '', '')
                if argv[:2] == ['systemctl', 'is-active']:
                    return subprocess.CompletedProcess(argv, 0, 'active\n', '')
                self.fail(f'unexpected command: {argv}')

            with patch.object(task25_runtime, 'run', side_effect=fake_run) as command, \
                    patch.object(probe, '_grant_service_traversal', return_value=(1, 2)), \
                    patch.object(probe, '_revoke_service_traversal'):
                with self.assertRaises(task25_runtime.Task25Error):
                    probe._service()
                probe._cleanup(preserve_evidence=True)
            calls = [call.args[0][:2] for call in command.call_args_list]
            self.assertIn(['systemctl', 'show'], calls)
            self.assertNotIn(['systemctl', 'stop'], calls)
            self.assertFalse(any(argv[0] == 'systemd-run' for argv in calls))
            self.assertIsNone(probe.unit)

    def test_unit_preflight_requires_unambiguous_unused_properties(self) -> None:
        with _temporary_directory() as root:
            with patch.object(task25_runtime, '_require_root'):
                probe = task25_runtime.RuntimeProbe(base=Path(root), registry=Path(root) / 'registry.json')
            valid = 'LoadState=not-found\nActiveState=inactive\nInvocationID=\nControlGroup=\n'
            variants = [
                (1, valid),
                (0, ''),
                (0, valid + 'LoadState=not-found\n'),
                (0, valid.replace('LoadState=not-found', 'LoadState=loaded')),
                (0, valid.replace('ActiveState=inactive', 'ActiveState=active')),
                (0, valid.replace('InvocationID=', 'InvocationID=foreign')),
                (0, valid.replace('ControlGroup=', 'ControlGroup=/foreign')),
            ]
            for code, output in variants:
                with self.subTest(code=code, output=output), \
                        patch.object(task25_runtime, 'run',
                                     return_value=subprocess.CompletedProcess([], code, output, '')):
                    with self.assertRaises(task25_runtime.Task25Error):
                        probe._require_unused_unit('vehicle-cfd-task25-collision.service')
            with patch.object(task25_runtime, 'run',
                              return_value=subprocess.CompletedProcess([], 0, valid, '')):
                probe._require_unused_unit('vehicle-cfd-task25-unused.service')

    def test_unit_collision_after_preflight_preserves_owned_resources(self) -> None:
        with _temporary_directory() as root:
            with patch.object(task25_runtime, '_require_root'):
                probe = task25_runtime.RuntimeProbe(base=Path(root), registry=Path(root) / 'registry.json')
            probe.base.mkdir()
            probe.image.write_bytes(b'owned')
            probe.mountpoint.mkdir()

            def fake_run(argv, **kwargs):
                if argv[0] == 'getent':
                    return subprocess.CompletedProcess(argv, 2, '', '')
                if argv[:2] == ['systemctl', 'show']:
                    return subprocess.CompletedProcess(argv, 0,
                        'LoadState=not-found\nActiveState=inactive\nInvocationID=\nControlGroup=\n', '')
                if argv[0] == 'systemd-run':
                    return subprocess.CompletedProcess(argv, 1, '', 'unit already exists')
                if argv[:2] == ['systemctl', 'is-active']:
                    return subprocess.CompletedProcess(argv, 0, 'active\n', '')
                self.fail(f'unexpected command: {argv}')

            with patch.object(task25_runtime, 'run', side_effect=fake_run) as command, \
                    patch.object(probe, '_grant_service_traversal', return_value=(1, 2)), \
                    patch.object(probe, '_revoke_service_traversal'):
                with self.assertRaises(task25_runtime.Task25Error):
                    probe._service()
                result = probe._cleanup(preserve_evidence=True)
            self.assertTrue(any(call.args[0][0] == 'systemd-run' for call in command.call_args_list))
            self.assertFalse(any(call.args[0][:2] == ['systemctl', 'stop'] for call in command.call_args_list))
            self.assertFalse(result['clean'])
            self.assertTrue(probe.image.exists())
            self.assertTrue(probe.mountpoint.exists())

    def test_service_timeout_revokes_traversal(self) -> None:
        with _temporary_directory() as root:
            with patch.object(task25_runtime, '_require_root'):
                probe = task25_runtime.RuntimeProbe(base=Path(root), registry=Path(root) / 'registry.json')
            probe.base.mkdir()
            probe.image.write_bytes(b'owned')
            probe.mountpoint.mkdir()

            def fake_run(argv, **kwargs):
                if argv[0] == 'getent':
                    return subprocess.CompletedProcess(argv, 2, '', '')
                if argv[:2] == ['systemctl', 'show']:
                    return subprocess.CompletedProcess(argv, 0,
                        'LoadState=not-found\nActiveState=inactive\nInvocationID=\nControlGroup=\n', '')
                if argv[:2] == ['systemctl', 'is-active']:
                    return subprocess.CompletedProcess(argv, 4, 'inactive\n', '')
                raise task25_runtime.Task25Error('injected timeout')

            with patch.object(task25_runtime, 'run', side_effect=fake_run) as command, \
                    patch.object(probe, '_grant_service_traversal', return_value=(1, 2)), \
                    patch.object(probe, '_revoke_service_traversal') as revoke:
                with self.assertRaisesRegex(task25_runtime.Task25Error, 'injected timeout'):
                    probe._service()
                result = probe._cleanup(preserve_evidence=True)
            revoke.assert_called_once_with((1, 2))
            self.assertFalse(probe._unit_completed)
            self.assertFalse(result['clean'])
            self.assertTrue(result['evidencePreserved'])
            self.assertTrue(any('start completion not verified' in error for error in result['errors']))
            self.assertTrue(probe.image.exists())
            self.assertTrue(probe.mountpoint.exists())
            self.assertFalse(any(call.args[0][:2] == ['systemctl', 'stop'] for call in command.call_args_list))

    def test_systemd_argument_escaping_preserves_path_as_one_word(self) -> None:
        self.assertEqual(task25_runtime._systemd_word('/owned/a "$HOME" %n'),
                         '"/owned/a \\"$HOME\\" %%n"')
        with self.assertRaises(task25_runtime.Task25Error):
            task25_runtime._systemd_word('/owned/\0path')


@unittest.skipUnless(sys.platform == 'linux', 'owned traversal modes require Linux')
class TraversalLeaseTests(unittest.TestCase):
    def _probe(self, root: Path) -> task25_runtime.RuntimeProbe:
        with patch.object(task25_runtime, '_require_root'):
            probe = task25_runtime.RuntimeProbe(base=root, registry=root / 'registry.json')
        probe.base.mkdir(mode=0o700)
        return probe

    def test_traversal_grant_is_revoked_on_exact_owned_directory(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            identity = probe._grant_service_traversal()
            self.assertEqual(stat.S_IMODE(probe.base.stat().st_mode), 0o711)
            probe._revoke_service_traversal(identity)
            self.assertEqual(stat.S_IMODE(probe.base.stat().st_mode), 0o700)

    def test_replaced_directory_is_not_modified_on_revoke(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            identity = probe._grant_service_traversal()
            probe.base.rename(Path(root) / 'displaced')
            probe.base.mkdir(mode=0o755)
            with self.assertRaisesRegex(task25_runtime.Task25Error, 'changed'):
                probe._revoke_service_traversal(identity)
            self.assertEqual(stat.S_IMODE(probe.base.stat().st_mode), 0o755)

    def test_service_file_recheck_rejects_wrong_owner_or_size(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            probe.mountpoint.mkdir()
            probe.limits['file_bytes'] = 4
            output = probe.mountpoint / 'all-writer-probe.bin'
            output.write_bytes(b'1234')
            self.assertEqual(probe._verify_service_file(os.geteuid()), 4)
            with self.assertRaisesRegex(task25_runtime.Task25Error, 'identity or size'):
                probe._verify_service_file(os.geteuid() + 1)
            output.write_bytes(b'123')
            with self.assertRaisesRegex(task25_runtime.Task25Error, 'identity or size'):
                probe._verify_service_file(os.geteuid())


class ProtectedRegistryTests(unittest.TestCase):
    def _registry(self, path: Path) -> task25_runtime.ProtectedRegistry:
        registry = task25_runtime.ProtectedRegistry(path)
        validate = patch.object(registry, '_validate_parent', return_value=[])

        def fake_stat(file_path: Path):
            actual = file_path.stat()
            return SimpleNamespace(
                st_mode=stat.S_IFREG | (actual.st_mode & 0o777),
                st_uid=0, st_gid=0, st_nlink=1, st_dev=actual.st_dev,
                st_ino=actual.st_ino, st_size=actual.st_size,
                st_mtime_ns=actual.st_mtime_ns, st_ctime_ns=actual.st_ctime_ns)

        real_fstat = os.fstat

        def fake_fstat(fd: int):
            actual = real_fstat(fd)
            mode = actual.st_mode & 0o777
            if os.name == 'nt':
                mode &= ~0o022
            return SimpleNamespace(
                st_mode=stat.S_IFREG | mode, st_uid=0, st_gid=0, st_nlink=1,
                st_dev=actual.st_dev, st_ino=actual.st_ino, st_size=actual.st_size,
                st_mtime_ns=actual.st_mtime_ns, st_ctime_ns=actual.st_ctime_ns)

        regular = patch.object(
            registry, '_stat_regular', side_effect=fake_stat)
        sync = patch.object(task25_runtime, '_fsync_dir')
        fstat = patch.object(task25_runtime.os, 'fstat', side_effect=fake_fstat)
        nofollow = patch.object(task25_runtime.os, 'O_NOFOLLOW', 0, create=True)
        for item in (validate, regular, sync, fstat, nofollow):
            item.start()
            self.addCleanup(item.stop)
        return registry

    def test_install_and_remove_owned_entry(self) -> None:
        with _temporary_directory() as root:
            path = Path(root) / 'runtime-policy.json'
            registry = self._registry(path)
            info = registry.install(_entry())
            self.assertEqual(info['sha256'], task25_runtime.digest_bytes(path.read_bytes()))
            self.assertEqual(json.loads(path.read_text())['entries'], [_entry()])
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            rolled = registry.rollback()
            self.assertTrue(rolled['rolledBack'])
            self.assertFalse(path.exists())

    def test_prior_bytes_are_restored_exactly(self) -> None:
        with _temporary_directory() as root:
            path = Path(root) / 'runtime-policy.json'
            prior = (json.dumps({'entries': [_entry('unrelated')]}, sort_keys=True,
                                separators=(',', ':')) + '\n').encode()
            path.write_bytes(prior)
            os.chmod(path, 0o640)
            registry = self._registry(path)
            registry.install(_entry())
            rolled = registry.rollback()
            self.assertTrue(rolled['priorPresent'])
            self.assertEqual(path.read_bytes(), prior)
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_install_preserves_unrelated_entries(self) -> None:
        with _temporary_directory() as root:
            path = Path(root) / 'runtime-policy.json'
            prior = {'entries': [_entry('first'), _entry('second')]}
            path.write_text(json.dumps(prior), encoding='utf-8')
            registry = self._registry(path)
            registry.install(_entry())
            actual = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(actual['entries'], prior['entries'] + [_entry()])

    def test_changed_entry_refuses_blind_rollback(self) -> None:
        with _temporary_directory() as root:
            path = Path(root) / 'runtime-policy.json'
            registry = self._registry(path)
            registry.install(_entry())
            path.write_bytes(path.read_bytes() + b' ')
            with self.assertRaises(task25_runtime.Task25Error):
                registry.rollback()
            self.assertTrue(path.exists())

    @unittest.skipUnless(os.name == 'posix', 'atomic rename inode semantics require POSIX')
    def test_post_replace_failure_keeps_rollback_armed(self) -> None:
        with _temporary_directory() as root:
            path = Path(root) / 'runtime-policy.json'
            prior = (json.dumps({'entries': [_entry('prior')]}, sort_keys=True,
                                separators=(',', ':')) + '\n').encode()
            path.write_bytes(prior)
            registry = self._registry(path)
            with patch.object(task25_runtime, '_fsync_dir',
                              side_effect=[OSError('injected directory sync failure'), None]):
                with self.assertRaises(OSError):
                    registry.install(_entry())
                self.assertTrue(registry.installed)
                self.assertTrue(registry.rollback()['rolledBack'])
            self.assertEqual(path.read_bytes(), prior)


@unittest.skipUnless(_registered_root_guest() and os.environ.get('TASK25_RUN_REAL_ROOT_PROBE') == '1',
                     'Task25 probe requires explicit opt-in and root inside the registered Ubuntu-24.04 WSL guest')
class RuntimeProbeTests(unittest.TestCase):
    def test_owned_runtime_probe_is_reversible(self) -> None:
        with _temporary_directory() as root:
            base = Path(root) / 'owned'
            registry_path = Path('/etc/vehicle-cfd') / f'.task25-runtime-test-{uuid.uuid4().hex}.json'
            probe = task25_runtime.RuntimeProbe(base=base, registry=registry_path)
            result = probe.run()
            self.assertEqual(result['sourceBinding']['runtimeSha256'],
                             task25_runtime.digest_file(Path(task25_runtime.__file__)))
            self.assertEqual(result['status'], 'PASS')
            self.assertTrue(result['cleanup']['clean'])
            self.assertTrue(result['registryRollback']['rolledBack'])
            self.assertFalse(registry_path.exists())
            self.assertFalse(base.exists())
            self.assertNotEqual(result['service']['uid'], 0)
            self.assertEqual(result['service']['cgroupLimits'], {
                'memory.max': str(task25_runtime.TASK25_LIMITS['memory_bytes']),
                'cpu.max': '100000 100000',
                'pids.max': str(task25_runtime.TASK25_LIMITS['tasks']),
            })
            self.assertFalse(result['runtimeReady'])
            self.assertFalse(result['fullTask25'])
            self.assertFalse(result['sourceReady'])
            self.assertEqual(result['limits'], task25_runtime.TASK25_LIMITS)
            self.assertFalse(result['registryAuthority']['task20Authority'])


class RuntimeOrchestrationTests(unittest.TestCase):
    """Mocked orchestration regressions, not live runtime evidence."""

    def _probe(self, root: Path) -> task25_runtime.RuntimeProbe:
        with patch.object(task25_runtime, '_require_root'):
            probe = task25_runtime.RuntimeProbe(base=root / 'base',
                                                registry=root / 'registry' / 'policy.json')
        probe.registry = Mock(installed=False, _created_parents=[])
        probe.registry.install.return_value = {'path': str(root / 'policy.json')}
        probe.registry.rollback.return_value = {'rolledBack': True}
        probe._mkimage = Mock(return_value={'image': str(probe.image)})
        probe._mount = Mock(return_value={'mountPoint': str(probe.mountpoint)})
        probe._service = Mock(return_value={'uid': 1000})
        probe._cleanup = Mock(return_value={'clean': True, 'errors': [],
                                           'evidencePreserved': False})
        return probe

    def test_success_reports_limits_without_registry_limits_key(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            result = probe.run()
            record = probe.registry.install.call_args.args[0]
            self.assertNotIn('limits', record)
            self.assertEqual(record['authorityKind'], 'synthetic-capability-probe')
            self.assertEqual(result['limits'], task25_runtime.TASK25_LIMITS)
            self.assertIsNot(result['limits'], probe.limits)
            self.assertEqual(result['status'], 'PASS')
            for flag in ('sourceReady', 'runtimeReady', 'fullTask25'):
                self.assertFalse(result[flag])
            self.assertEqual(result['registryAuthority'], {
                'kind': 'synthetic-capability-probe', 'task20Authority': False,
                'productionPackageBound': False, 'productionApprovalBound': False})
            probe.registry.rollback.assert_called_once()
            probe._cleanup.assert_called_once_with()

    def test_service_failure_restores_registry_parent_and_preserves_base(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            probe.base.mkdir(parents=True)
            registry_parent = Path(root) / 'registry'
            registry_parent.mkdir()
            probe.registry._created_parents = [registry_parent]
            probe.registry.installed = True
            probe.registry.rollback.side_effect = lambda: (
                setattr(probe.registry, 'installed', False) or {'rolledBack': True})
            probe._service.side_effect = task25_runtime.Task25Error('injected service failure')
            with self.assertRaisesRegex(task25_runtime.Task25Error, 'injected service failure'):
                probe.run()
            self.assertTrue(probe.base.exists())
            self.assertFalse(registry_parent.exists())
            self.assertEqual(probe.result['status'], 'FAIL')
            self.assertEqual(probe.result['sourceBinding']['runtimeSha256'],
                             task25_runtime.digest_file(Path(task25_runtime.__file__)))
            probe.registry.rollback.assert_called_once()
            probe._cleanup.assert_called_once_with(preserve_evidence=True)

    def test_rollback_failure_still_removes_empty_owned_registry_parent(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            probe.base.mkdir(parents=True)
            registry_parent = Path(root) / 'registry'
            registry_parent.mkdir()
            occupied = Path(root) / 'occupied'
            occupied.mkdir()
            (occupied / 'keep.txt').write_text('preserve', encoding='ascii')
            probe.registry._created_parents = [registry_parent, occupied]
            probe.registry.installed = True
            probe.registry.rollback.side_effect = task25_runtime.Task25Error(
                'injected rollback failure')
            probe._service.side_effect = task25_runtime.Task25Error('injected service failure')
            with self.assertRaisesRegex(task25_runtime.Task25Error, 'injected service failure'):
                probe.run()
            self.assertTrue(probe.base.exists())
            self.assertFalse(registry_parent.exists())
            self.assertTrue((occupied / 'keep.txt').exists())
            self.assertEqual(probe.result['status'], 'FAIL')
            self.assertFalse(probe.result.get('fullTask25', False))
            self.assertFalse(probe.result['registryRollback']['rolledBack'])
            probe._cleanup.assert_called_once_with(preserve_evidence=True)

    def test_parent_cleanup_does_not_remove_preexisting_or_nonempty_directory(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            prior = Path(root) / 'prior'
            prior.mkdir()
            owned = Path(root) / 'owned'
            owned.mkdir()
            (owned / 'external.txt').write_text('preserve', encoding='ascii')
            probe.registry._created_parents = [owned]
            self.assertEqual(probe._remove_empty_parents(registry_only=True), [])
            self.assertTrue(prior.exists())
            self.assertTrue((owned / 'external.txt').exists())


class CleanupOwnershipTests(unittest.TestCase):
    def _probe(self, root: Path) -> task25_runtime.RuntimeProbe:
        probe = task25_runtime.RuntimeProbe.__new__(task25_runtime.RuntimeProbe)
        probe.base = root / 'owned'
        probe.image = probe.base / 'owned.ext4'
        probe.mountpoint = probe.base / 'mnt'
        probe.base.mkdir()
        probe.image.write_bytes(b'owned image')
        probe.mountpoint.mkdir()
        probe.unit = None
        probe._unit_completed = False
        probe.loop = '/dev/loop7'
        probe._created_base_parents = []
        probe.registry = SimpleNamespace(_created_parents=[])
        return probe

    def test_unowned_mount_source_is_not_unmounted_or_detached(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            with patch.object(task25_runtime.os.path, 'ismount', return_value=True), \
                    patch.object(probe, '_mount_source', return_value='/dev/loop99'), \
                    patch.object(task25_runtime, 'run') as command:
                result = probe._cleanup()
            command.assert_not_called()
            self.assertTrue(result['evidencePreserved'])
            self.assertFalse(result['clean'])

    def test_unmount_failure_preserves_base_and_does_not_detach_loop(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            unmount = subprocess.CompletedProcess(['umount'], 1, '', 'device busy')
            with patch.object(task25_runtime.os.path, 'ismount', return_value=True), \
                    patch.object(probe, '_mount_source', return_value=probe.loop), \
                    patch.object(task25_runtime, 'run', return_value=unmount) as command:
                result = probe._cleanup()
            self.assertEqual(command.call_args.args[0], ['umount', str(probe.mountpoint)])
            self.assertTrue(probe.base.exists())
            self.assertTrue(result['evidencePreserved'])
            self.assertFalse(result['clean'])

    def test_stale_loop_path_is_not_detached(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            with patch.object(task25_runtime.os.path, 'ismount', return_value=False), \
                    patch.object(probe, '_loop_backing_is_owned', return_value=False), \
                    patch.object(task25_runtime, 'run') as command:
                result = probe._cleanup()
            command.assert_not_called()
            self.assertTrue(probe.base.exists())
            self.assertTrue(result['evidencePreserved'])
            self.assertFalse(result['clean'])

    def test_active_unit_preserves_mount_and_loop(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            probe.unit = 'vehicle-cfd-task25-owned.service'

            def fake_run(argv, **kwargs):
                if argv[1] == 'is-active':
                    return subprocess.CompletedProcess(argv, 0, 'active\n', '')
                self.fail(f'unexpected cleanup command: {argv}')

            with patch.object(task25_runtime.os.path, 'ismount', return_value=True), \
                    patch.object(task25_runtime, 'run', side_effect=fake_run) as command:
                result = probe._cleanup()
            self.assertEqual([call.args[0][1] for call in command.call_args_list], ['is-active'])
            self.assertTrue(result['evidencePreserved'])
            self.assertFalse(result['clean'])
            self.assertTrue(any('unit inactivity not verified' in error for error in result['errors']))

    def test_unverified_active_unit_is_not_stopped(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            probe.unit = 'vehicle-cfd-task25-collision.service'

            def fake_run(argv, **kwargs):
                if argv[:2] == ['systemctl', 'is-active']:
                    return subprocess.CompletedProcess(argv, 0, 'active\n', '')
                if argv[:2] == ['systemctl', 'stop']:
                    return subprocess.CompletedProcess(argv, 0, '', '')
                self.fail(f'unexpected cleanup command: {argv}')

            with patch.object(task25_runtime.os.path, 'ismount', return_value=True), \
                    patch.object(task25_runtime, 'run', side_effect=fake_run) as command:
                result = probe._cleanup()
            self.assertEqual([call.args[0][1] for call in command.call_args_list], ['is-active'])
            self.assertFalse(result['clean'])
            self.assertTrue(result['evidencePreserved'])

    def test_failed_unit_is_preserved_without_reset(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            probe.unit = 'vehicle-cfd-task25-collision.service'
            status = subprocess.CompletedProcess(['systemctl', 'is-active'], 3, 'failed\n', '')
            with patch.object(task25_runtime.os.path, 'ismount', return_value=True), \
                    patch.object(task25_runtime, 'run', return_value=status) as command:
                result = probe._cleanup()
            self.assertEqual([call.args[0][1] for call in command.call_args_list], ['is-active'])
            self.assertFalse(result['clean'])
            self.assertTrue(result['evidencePreserved'])

    def test_inactive_unit_needs_no_stop(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            probe.unit = 'vehicle-cfd-task25-owned.service'
            probe._unit_completed = True
            probe.loop = None
            status = subprocess.CompletedProcess(['systemctl', 'is-active'], 3, 'inactive\n', '')
            with patch.object(task25_runtime.os.path, 'ismount', return_value=False), \
                    patch.object(task25_runtime, 'run', return_value=status) as command:
                result = probe._cleanup(preserve_evidence=True)
            self.assertEqual([call.args[0][1] for call in command.call_args_list], ['is-active'])
            self.assertTrue(result['clean'])
            self.assertTrue(result['evidencePreserved'])

    def test_unknown_unit_status_does_not_authorize_detach(self) -> None:
        with _temporary_directory() as root:
            probe = self._probe(Path(root))
            probe.unit = 'vehicle-cfd-task25-owned.service'

            def fake_run(argv, **kwargs):
                if argv[1] == 'is-active':
                    return subprocess.CompletedProcess(argv, 1, '', 'bus unavailable')
                self.fail(f'unexpected cleanup command: {argv}')

            with patch.object(task25_runtime.os.path, 'ismount', return_value=False), \
                    patch.object(task25_runtime, 'run', side_effect=fake_run) as command:
                result = probe._cleanup()
            self.assertEqual([call.args[0][1] for call in command.call_args_list], ['is-active'])
            self.assertTrue(probe.mountpoint.exists())
            self.assertTrue(result['evidencePreserved'])
            self.assertFalse(result['clean'])


if __name__ == '__main__':
    unittest.main()
