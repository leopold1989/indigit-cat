"""Non-root child/pipe test for an unbound configured-manager startup."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import select
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, linux_job, task20_execution as execution
from tools.cfd.task20_protocol import FdChannel, Owner


@unittest.skipUnless(sys.platform == 'linux' and hasattr(os, 'getuid') and os.getuid() != 0
                     and hasattr(os, 'waitid') and hasattr(os, 'WNOWAIT'),
                     'requires non-root Linux pidfd, wait4 and waitid')
class UnownedStartupTests(unittest.TestCase):
    def test_real_exited_launcher_does_not_prove_unobserved_unit_cleanup(self):
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        grant = {'manager_bytes': 4096, 'native_bytes': 4096, 'log_bytes': 8192}
        end = time.monotonic() + 5
        requests = iter([
            {'action': 'deadline_sample_request', **owner.frame(), 'sampleNonce': 'sample', 'logGrant': grant},
            {'action': 'deadline_grant', **owner.frame(), 'sampleNonce': 'sample', 'guestDeadline_s': end},
        ])
        sent = []
        bootstrap = SimpleNamespace(receive=lambda: next(requests), send=sent.append, pending=b'', read_fd=0)
        config = SimpleNamespace(stop_bound_s=.1, manager_log_bytes=grant['manager_bytes'])
        value = {**owner.frame(), 'budget': {'cancelGrace_s': 5, 'log_bytes': grant['log_bytes']}}
        executable = Path(sys.executable).resolve()
        binding = {'nonce': owner.nonce, 'lease_s': 1, 'stopSealReserve_s': 0,
                   'managerSha256': hashlib.sha256(executable.read_bytes()).hexdigest()}
        hello = {'event': 'HELLO', **owner.frame(), 'unitInvocationId': 'fixture',
                 'pid': 1, 'startTicks': 1, 'uid': 61234, 'gid': 61234}
        script = ('import time; time.sleep(.1); print(' + repr(json.dumps(hello)) +
                  ', flush=True); time.sleep(.05)')
        command = [str(executable), '-B', '-c', script]
        original_launcher = execution.bounded_launcher
        real_select = select.select
        observed = {}

        @contextmanager
        def launcher(*args, **kwargs):
            try:
                with original_launcher(*args, **kwargs) as child:
                    observed['child'] = child
                    yield child
            finally:
                if 'child' in observed:
                    observed['returncode'] = observed['child'].returncode

        def channel(read_fd, write_fd, deadline):
            return bootstrap if read_fd == 0 else FdChannel(read_fd, write_fd, deadline)

        def select_without_test_stdin(reads, writes, errors, timeout=None):
            return real_select([fd for fd in reads if fd != 0], writes, errors, timeout)

        def identity_failure(*_args, query):
            self.assertTrue(callable(query))
            end_wait = time.monotonic() + 2
            while os.waitid(os.P_PID, observed['child'].pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
                if time.monotonic() >= end_wait:
                    raise AssertionError('fixture launcher did not exit within its original bound')
                time.sleep(.005)
            raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture identity read failed')

        with patch.object(execution, 'load_configuration', return_value=config), \
                patch.object(execution, 'require_accounted_unit_clients'), \
                patch.object(execution, 'verify_dependencies'), \
                patch.object(execution, 'verify_loaded_closure'), \
                patch.object(linux_job, 'installed_adapter'), \
                patch.object(execution, 'aggregate_scope', return_value={}), \
                patch.object(execution, 'clock_identity', return_value={'bootId': 'fixture', 'timeNamespaceInode': 1}), \
                patch.object(execution, 'unit_argv', return_value=command), \
                patch.object(execution, 'bounded_launcher', side_effect=launcher), \
                patch.object(execution, 'FdChannel', side_effect=channel), \
                patch.object(execution.select, 'select', side_effect=select_without_test_stdin), \
                patch.object(execution, 'unit_identity', side_effect=identity_failure) as identity, \
                patch.object(execution, 'stop_original') as stop:
            with self.assertRaises(contracts.ContractError) as caught:
                execution.enter_configured_manager(value, binding, Path('.'))
        identity.assert_called_once()
        stop.assert_not_called()
        self.assertEqual(observed['returncode'], 0)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(caught.exception.__cause__.code, 'BlockBudgetExceeded')
        self.assertEqual([frame['event'] for frame in sent], ['deadline_sample'])


if __name__ == '__main__':
    unittest.main()
