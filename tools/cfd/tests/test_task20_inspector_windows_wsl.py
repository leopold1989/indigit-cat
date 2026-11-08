"""Windows-to-WSL inspector cancellation with simulated authority and real pipes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_context
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_protocol import Deadline, Owner, TighteningDeadline
from tools.cfd.tests.test_task20_inspector_live_helpers import INSPECTOR


@unittest.skipUnless(sys.platform == 'win32' and shutil.which('wsl.exe'),
                     'requires Windows retained handles and the non-root Ubuntu-24.04 WSL fixture')
class InspectorWindowsWslTests(unittest.TestCase):
    def test_real_transport_forwards_cancel_after_remote_precharge_without_ack(self) -> None:
        wsl = shutil.which('wsl.exe')
        repo = Path.cwd()
        with tempfile.TemporaryDirectory(prefix='.task20-inspector-cross-', dir=repo) as directory:
            root = Path(directory)
            guest = root / 'guest'
            guest.mkdir()
            probe = ("import hashlib,json,os,pathlib,sys,time;"
                     "p=pathlib.Path(sys.executable).resolve();"
                     "print(json.dumps({'uid':os.getuid(),'cwd':os.getcwd(),'now':time.monotonic(),"
                     "'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))")

            def sample(path: Path) -> dict:
                raw = subprocess.check_output([wsl, '-d', 'Ubuntu-24.04', '--cd', str(path),
                                               '--exec', '/usr/bin/python3', '-c', probe],
                                              timeout=20)
                return json.loads(raw)

            repo_sample, guest_sample = sample(repo), sample(guest)
            self.assertNotEqual(repo_sample['uid'], 0)
            self.assertEqual(repo_sample['uid'], guest_sample['uid'])
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
            guest_end = guest_sample['now'] + 30
            deadline = Deadline(time.monotonic() + 20, 0)
            writer = job.LogicalWriter(root / 'host', 2_000_000, 10_000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 200_000)
            logs.allocate(150_000)
            (root / 'policy.json').write_bytes(contracts.encoded({'inputInventoryHash': '5' * 64}))
            context = task20_context.RunContext.__new__(task20_context.RunContext)
            context.state = task20_context.SealState.UNCHECKED
            context.native_clock = {'bootId': 'fixture-boot', 'timeNamespaceInode': 1,
                                    'guestDeadline_s': guest_end}
            context.root_binding_hash, context.owner, context.sequence = '7' * 64, owner, 0
            context.original_raw, context.job_path = b'fixture request', root / 'job.json'
            context.binding = {'approvalRef': 'approval'}
            context.value = {'outputArtifacts': [{'role': 'budget_policy', 'path': 'policy.json',
                                                  'sha256': '4' * 64}],
                'inputArtifacts': [{'id': 'binding', 'role': 'service_runtime_binding', 'sha256': '2' * 64},
                                   {'id': 'approval', 'sha256': '3' * 64}]}
            context.configuration = SimpleNamespace(
                dependencies=[], clock_error_s=.5, file_bytes=65536,
                manager_helper=SimpleNamespace(sha256=guest_sample['sha256']))
            context.deadline, context.read_deadline = deadline, TighteningDeadline(deadline)
            context.cancel_deadline, context.logs = None, logs
            cancelled = threading.Event()

            def check() -> None:
                if cancelled.is_set():
                    raise contracts.ContractError('Cancelled', '', 'fixture original cancellation')

            def cleanup_check() -> None:
                if not cancelled.is_set() or context.cancel_deadline is None:
                    raise contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture cleanup unavailable')
                context.cancel_deadline.remaining(time.monotonic())

            context.check, context.check_cancel_cleanup = check, cleanup_check
            original_charge = logs.charge

            def cancel_after_precharge(stream, count, *, deadline=None) -> None:
                original_charge(stream, count, deadline=deadline)
                context.cancel_deadline = context.deadline.cancel(time.monotonic(), 3)
                context.read_deadline.shorten(context.cancel_deadline)
                cancelled.set()

            argv = [wsl, '-d', 'Ubuntu-24.04', '--cd', str(repo), '--exec', '/usr/bin/env',
                    'PYTHONDONTWRITEBYTECODE=1', 'TMPDIR=/dev/shm', '/usr/bin/python3', '-I', '-S', '-B',
                    '-c', INSPECTOR, repo_sample['cwd'],
                    json.dumps([owner.job_id, owner.run_id, owner.generation, owner.nonce]),
                    str(guest_end), guest_sample['cwd'], 'long']
            child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            channel = None
            try:
                channel = OwnedExchange(child, deadline, logs, 'control/cross-inspector',
                                        read_deadline=context.read_deadline)
                context.exchange = lambda *_args, **_kwargs: channel
                with patch.object(logs, 'charge', side_effect=cancel_after_precharge):
                    with self.assertRaises(contracts.ContractError) as caught:
                        context.inspect_seal_authority()
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertIn('cleanup remain', caught.exception.reason)
                self.assertIn('unconfirmed', caught.exception.reason)
                self.assertEqual(context.state, task20_context.SealState.INVALID)
                self.assertEqual(child.wait(timeout=5), 8)
                channel.close(stop_deadline=context.cancel_deadline)
                channel = None
                transport = writer.root / 'control' / 'cross-inspector'
                sent = [contracts.strict_json(line) for line in (transport / 'stdin.raw').read_bytes().splitlines()]
                received = [contracts.strict_json(line) for line in (transport / 'stdout.raw').read_bytes().splitlines()]
                stderr = (transport / 'stderr.raw').read_bytes()
                self.assertEqual([frame['action'] for frame in sent],
                                 ['deadline_sample_request', 'deadline_grant', 'seal_authority_check',
                                  'cancel_deadline'])
                self.assertLessEqual(sent[-1]['guestDeadline_s'], sent[1]['guestDeadline_s'])
                self.assertEqual([frame['event'] for frame in received],
                                 ['deadline_sample', 'manager_helper_precharge'])
                self.assertIn(('ACTUAL_UID=' + str(guest_sample['uid'])).encode(), stderr)
                self.assertIn(b'CONTROL_ERROR=OwnershipOrRecoveryUnknown', stderr)
            finally:
                if child.poll() is None:
                    if child.stdin is not None and not child.stdin.closed:
                        child.stdin.close()
                    try:
                        child.wait(timeout=6)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)
                if channel is not None:
                    channel.close(stop_deadline=Deadline(time.monotonic() + 5, 0))
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream is not None and not stream.closed:
                        stream.close()


if __name__ == '__main__':
    unittest.main()
