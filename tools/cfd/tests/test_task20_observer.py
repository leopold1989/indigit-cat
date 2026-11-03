"""Real nonprivileged local Python children; no native CFD proof or fake context."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import time
import unittest

from tools.cfd import contracts
from tools.cfd.task20_observer import HeldChild, HeldExit, require_exit
from tools.cfd.task20_protocol import Deadline
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd import job
from tools.cfd.tests.test_job_contract import preserved_root


class OriginalHandleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = preserved_root('original-handle')
        self.argv = [sys.executable, '-I', '-S', '-B', '-c',
            'import sys;print("ready",flush=True);sys.stdin.buffer.read();print("closed",flush=True)']
        self.child = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(self.child.stdout.readline(), b'ready\r\n')
        self.held = HeldChild(self.child, Deadline(time.monotonic() + 15, 0))

    def tearDown(self) -> None:
        out, err = self.child.communicate(timeout=10)
        (self.root / 'stdout.bin').write_bytes(out)
        (self.root / 'stderr.bin').write_bytes(err)
        (self.root / 'process.json').write_bytes(contracts.encoded({'argv': self.argv, 'cwd': str(Path.cwd()),
            'pid': self.child.pid, 'exit': self.child.returncode, 'joined': True, 'actualRuntimeProof': False}))
        self.held.close()

    def test_live_process_self_exit_dictionary_cannot_prove_exit(self) -> None:
        # Given: a held original process is still waiting on its private stdin.
        identity = self.held.identity()
        # When / Then: self-reported JSON and even a live handle cannot certify exit.
        with self.assertRaises(contracts.ContractError):
            require_exit(dict(identity, exitConfirmed=True, signalled=True))
        with self.assertRaises(contracts.ContractError):
            HeldExit(self.held)
        self.assertIsNone(self.child.poll())

    def test_actual_original_signalled_handle_has_final_kernel_resources(self) -> None:
        # Given: the original held process exits normally after private EOF.
        original = self.held.identity()
        out, err = self.child.communicate(timeout=10)
        self.assertEqual((self.child.returncode, out.strip(), err), (0, b'closed', b''))
        # When: the original observer waits and reads the same retained handle.
        result = require_exit(self.held.wait())
        # Then: actual birth/CPU/memory/I/O and signalled exit are retained.
        self.assertEqual(result['creationTime_100ns'], original['creationTime_100ns'])
        self.assertEqual(result['pid'], self.child.pid)
        self.assertEqual(result['exitCodeUnsigned'], 0)
        self.assertTrue(result['signalled'])
        self.assertGreater(result['peakMemory_bytes'], 0)
        self.assertGreaterEqual(result['cpu_s'], 0)
        self.assertIn('WriteTransferCount', result['io'])
        (self.root / 'actual-exit.json').write_bytes(contracts.encoded(result))

    def test_closed_original_handle_cannot_be_recreated_by_pid_or_json(self) -> None:
        # Given: real original exit, then loss of the observer's retained handle.
        self.child.communicate(timeout=10)
        observation = self.held.wait()
        self.held.close()
        # When / Then: retaining data or the old object cannot reopen a PID.
        with self.assertRaises(contracts.ContractError):
            require_exit(observation)

    def test_forced_transport_history_stays_unknown_even_after_normal_child_exit(self) -> None:
        # Given: a transport abort was recorded before eventual process exit.
        self.held.mark_forced()
        self.child.communicate(timeout=10)
        # When / Then: later exit does not erase that cause.
        with self.assertRaises(contracts.ContractError):
            self.held.wait()


class OwnedChannelTests(unittest.TestCase):
    def test_actual_private_peer_wait_join_and_original_log_charges(self) -> None:
        # Given: real inherited private pipes and one original journal/grant.
        root = preserved_root('private-exchange')
        import uuid
        writer = job.LogicalWriter(root / 'run', 200000, 1000, str(uuid.uuid4()), 0, str(uuid.uuid4()))
        logs = SharedLogs(writer, 16000)
        logs.allocate(12000)
        argv = [sys.executable, '-I', '-S', '-B', '-c',
            'import json,sys;v=json.loads(sys.stdin.buffer.readline());print(json.dumps(dict(event="reply",value=v)),flush=True);sys.stdin.buffer.read()']
        child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            # When: the directly owned child exchanges one frame and truly exits.
            with OwnedExchange(child, Deadline(time.monotonic() + 15, 0), logs, 'control/private') as exchange:
                exchange.send({'operation': 'software-only'})
                self.assertEqual(exchange.receive(), {'event': 'reply', 'value': {'operation': 'software-only'}})
                closure = exchange.finish()
            # Then: actual handle wait, started threads/join, and one monotone meter.
            self.assertEqual(closure['process']['exitCodeUnsigned'], 0)
            self.assertTrue(all(t['joined'] and t['nativeId'] for t in closure['threads']))
            reopened = job.LogicalWriter(writer.root, 200000, 1000, writer.run_id, writer.generation, writer.nonce, create=False)
            self.assertEqual(SharedLogs(reopened, 16000).charged, logs.charged)
            self.assertGreater(logs.charged['manager'], 0)
            (root / 'invocation.json').write_bytes(contracts.encoded({'argv': argv, 'exit': child.returncode,
                'charges': logs.charged, 'closure': closure, 'actualRuntimeProof': False}))
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=10)


if __name__ == '__main__':
    unittest.main()
