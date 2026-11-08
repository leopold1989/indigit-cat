"""Real non-root Linux checks for one direct-child wait4 observation."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import threading
import time
import unittest

from tools.cfd.contracts import ContractError
from tools.cfd.task20_io import bounded_launcher
from tools.cfd.task20_protocol import Deadline, FdChannel, TighteningDeadline
from tools.cfd.task20_wait4 import DirectChildWait4


CHILD = """
import sys, time
print('ready', flush=True)
if sys.stdin.readline() != 'go\\n':
    raise SystemExit(2)
start = time.process_time()
while time.process_time() - start < 0.02:
    pass
raise SystemExit(int(sys.argv[1]))
"""


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires non-root Linux wait4 and pidfd')
class DirectChildKernelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.deadline = Deadline(time.monotonic() + 10, 0)
        self.sha = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
        self.child: subprocess.Popen | None = None

    def spawn(self, exit_code: int = 0) -> subprocess.Popen:
        self.child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-u', '-c', CHILD, str(exit_code)],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        ready = select.select([self.child.stdout], [], [], 5)[0]
        self.assertTrue(ready, 'owned child did not reach readiness')
        self.assertEqual(self.child.stdout.readline(), b'ready\n')
        return self.child

    def release(self) -> None:
        self.child.stdin.write(b'go\n')
        self.child.stdin.flush()

    def tearDown(self) -> None:
        if self.child is None:
            return
        if self.child.returncode is None:
            self.child.kill()
            self.child.wait(timeout=5)
        for stream in (self.child.stdin, self.child.stdout, self.child.stderr):
            if stream is not None:
                stream.close()

    def test_observes_actual_identity_and_wait4_cpu(self) -> None:
        child = self.spawn()
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            identity = observed.identity()
            self.assertEqual(identity['pid'], child.pid)
            identity['pid'] = 0
            self.assertEqual(observed.identity()['pid'], child.pid)
            self.assertIsNone(observed.poll())
            with self.assertRaises(ContractError):
                observed.receipt()
            self.release()
            self.assertEqual(observed.wait(timeout=5), 0)
            receipt = observed.receipt()
            self.assertEqual(observed.poll(), 0)
            self.assertEqual(receipt['pid'], child.pid)
            self.assertEqual(receipt['parentPid'], os.getpid())
            self.assertEqual(receipt['uid'], os.geteuid())
            self.assertGreater(receipt['startTicks'], 0)
            self.assertGreater(receipt['cgroupInode'], 0)
            self.assertEqual(receipt['executableSha256'], self.sha)
            self.assertEqual(receipt['exit'], 0)
            self.assertGreater(receipt['total_s'], 0)
            self.assertEqual(receipt['total_s'], receipt['user_s'] + receipt['system_s'])
        self.assertEqual(child.returncode, 0)

    def test_wait4_scope_includes_waited_descendant_cpu(self) -> None:
        workload = "import time\nstart=time.process_time()\nwhile time.process_time()-start < 0.15: pass"
        program = ("import subprocess,sys,time; print('ready',flush=True); "
                   "assert sys.stdin.readline() == 'go\\n'; "
                   "subprocess.run([sys.executable,'-I','-S','-B','-c',sys.argv[1]],check=True,timeout=5); "
                   "print(time.process_time(),flush=True)")
        self.child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-u', '-c', program, workload],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child = self.child
        self.assertTrue(select.select([child.stdout], [], [], 5)[0])
        self.assertEqual(child.stdout.readline(), b'ready\n')
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            self.release()
            self.assertEqual(observed.wait(timeout=8), 0)
            receipt = observed.receipt()
        parent_cpu = float(child.stdout.readline())
        self.assertGreater(receipt['total_s'] - parent_cpu, 0.08)
        self.assertEqual(receipt['cpuScope'], 'child-and-waited-descendants')

    @unittest.skipUnless(Path('/usr/bin/cat').is_file(), 'requires an available alternate executable')
    def test_executable_and_cgroup_are_observations_at_bind(self) -> None:
        program = ("import os,sys; print('ready',flush=True); "
                   "assert sys.stdin.readline() == 'go\\n'; "
                   "os.execv('/usr/bin/cat',['cat'])")
        self.child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-u', '-c', program],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child = self.child
        self.assertTrue(select.select([child.stdout], [], [], 5)[0])
        self.assertEqual(child.stdout.readline(), b'ready\n')
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            self.release()
            executable = Path('/proc') / str(child.pid) / 'exe'
            until = time.monotonic() + 3
            while time.monotonic() < until and os.readlink(executable) != '/usr/bin/cat':
                time.sleep(0.005)
            self.assertEqual(os.readlink(executable), '/usr/bin/cat')
            self.assertNotEqual(hashlib.sha256(executable.read_bytes()).hexdigest(), self.sha)
            child.stdin.close()
            self.assertEqual(observed.wait(timeout=5), 0)
            receipt = observed.receipt()
        self.assertEqual(receipt['executableSha256'], self.sha)
        self.assertEqual(receipt['executableScope'], 'sampled-at-bind')
        self.assertEqual(receipt['cgroupScope'], 'sampled-at-bind')

    def test_timeout_does_not_consume_the_live_child(self) -> None:
        child = self.spawn()
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            with self.assertRaises(subprocess.TimeoutExpired):
                observed.wait(timeout=0.01)
            self.assertIsNone(child.returncode)
            self.release()
            self.assertEqual(observed.wait(timeout=5), 0)
            self.assertEqual(observed.receipt()['pid'], child.pid)

    def test_running_wait_observes_a_shortened_original_deadline(self) -> None:
        child = self.spawn()
        deadline = TighteningDeadline(self.deadline)
        started, finished = threading.Event(), threading.Event()
        errors: list[BaseException] = []
        results: list[int] = []
        with DirectChildWait4(child, self.sha, deadline) as observed:
            def wait() -> None:
                started.set()
                try:
                    results.append(observed.wait(timeout=5))
                except BaseException as error:
                    errors.append(error)
                finally:
                    finished.set()

            worker = threading.Thread(target=wait, name='fixture-wait4')
            worker.start()
            try:
                self.assertTrue(started.wait(1))
                time.sleep(.1)
                deadline.shorten(Deadline(time.monotonic() + .1, 0))
                prompt = finished.wait(1)
            finally:
                if worker.is_alive():
                    self.release()
                worker.join(timeout=3)
            self.assertFalse(worker.is_alive())
            self.assertTrue(prompt, 'original cancellation deadline was not observed')
            self.assertFalse(results)
            self.assertEqual(len(errors), 1)
            self.assertIsInstance(errors[0], ContractError)
            self.assertEqual(errors[0].code, 'BlockBudgetExceeded')
            self.assertIsNone(child.returncode)

    def test_pidfd_signal_reaps_original_direct_child_with_wait4(self) -> None:
        child = self.spawn()
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            with self.assertRaises(ContractError) as caught:
                observed.signal_owned(signal.SIGSTOP, self.deadline)
            self.assertEqual(caught.exception.code, 'InvalidType')
            self.assertTrue(observed.signal_owned(signal.SIGTERM, self.deadline))
            self.assertEqual(observed.wait(timeout=5), -signal.SIGTERM)
            self.assertEqual(observed.receipt()['exit'], -signal.SIGTERM)
            self.assertFalse(observed.signal_owned(signal.SIGKILL, self.deadline))
        with self.assertRaises(ContractError) as caught:
            observed.signal_owned(signal.SIGKILL, self.deadline)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_bounded_launcher_preserves_owned_wait4_and_closes_pidfd(self) -> None:
        argv = [sys.executable, '-I', '-S', '-B', '-u', '-c', CHILD, '0']
        with bounded_launcher(argv, self.deadline) as child:
            self.child = child
            self.assertTrue(select.select([child.stdout], [], [], 5)[0])
            self.assertEqual(child.stdout.readline(), b'ready\n')
            with DirectChildWait4(child, self.sha, self.deadline) as observed:
                pidfd = observed._pidfd
                self.release()
                self.assertEqual(observed.wait(timeout=5), 0)
                self.assertGreater(observed.receipt()['total_s'], 0)
            with self.assertRaises(OSError):
                os.fstat(pidfd)
        self.assertEqual(child.returncode, 0)
        self.assertTrue(all(stream.closed for stream in (child.stdin, child.stdout, child.stderr)))

    def test_bounded_launcher_forced_cleanup_is_not_success(self) -> None:
        argv = [sys.executable, '-I', '-S', '-B', '-u', '-c', CHILD, '0']
        with self.assertRaises(ContractError) as caught:
            with bounded_launcher(argv, self.deadline) as child:
                self.child = child
                self.assertTrue(select.select([child.stdout], [], [], 5)[0])
                self.assertEqual(child.stdout.readline(), b'ready\n')
                with DirectChildWait4(child, self.sha, self.deadline):
                    raise RuntimeError('injected interruption before wait4')
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIsNotNone(self.child.returncode)
        self.assertTrue(all(stream.closed for stream in
                            (self.child.stdin, self.child.stdout, self.child.stderr)))

    def test_bounded_launcher_does_not_extend_cancel_stop_deadline(self) -> None:
        program = ("import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                   "print('ready', flush=True); time.sleep(10)")
        argv = [sys.executable, '-I', '-S', '-B', '-u', '-c', program]
        cutoff: Deadline | None = None
        started = 0.0
        with self.assertRaises(ContractError) as caught:
            with bounded_launcher(argv, self.deadline, stop_deadline=lambda: cutoff) as child:
                self.child = child
                self.assertTrue(select.select([child.stdout], [], [], 5)[0])
                self.assertEqual(child.stdout.readline(), b'ready\n')
                started = time.monotonic()
                cutoff = Deadline(started + .4, 0)
                raise RuntimeError('injected cancellation')
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertLess(time.monotonic() - started, 2.5)
        self.assertTrue(all(stream.closed for stream in
                            (self.child.stdin, self.child.stdout, self.child.stderr)))

    def test_exited_launcher_can_leave_an_unread_complete_pipe_frame(self) -> None:
        program = ("import sys; print('ready', flush=True); "
                   "assert sys.stdin.readline() == 'go\\n'; "
                   "print('{\"event\":\"finished\"}', flush=True)")
        argv = [sys.executable, '-I', '-S', '-B', '-u', '-c', program]
        with bounded_launcher(argv, self.deadline) as child:
            self.child = child
            self.assertTrue(select.select([child.stdout], [], [], 5)[0])
            self.assertEqual(child.stdout.readline(), b'ready\n')
            channel = FdChannel(child.stdout.fileno(), child.stdin.fileno(), self.deadline)
            with DirectChildWait4(child, self.sha, self.deadline) as observed:
                self.release()
                self.assertEqual(observed.wait(timeout=5), 0)
                self.assertEqual(channel.pending, b'')
                self.assertTrue(select.select([channel.read_fd], [], [], 0)[0])
                self.assertEqual(channel.receive(), {'event': 'finished'})

    def test_exited_launcher_pipe_eof_is_not_a_complete_frame(self) -> None:
        child = self.spawn()
        channel = FdChannel(child.stdout.fileno(), child.stdin.fileno(), self.deadline)
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            self.release()
            self.assertEqual(observed.wait(timeout=5), 0)
            self.assertTrue(select.select([channel.read_fd], [], [], 0)[0])
            with self.assertRaises(ContractError) as caught:
                channel.receive()
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_closed_stderr_stays_selectable_while_child_is_alive(self) -> None:
        program = ("import os,sys; os.close(2); print('ready', flush=True); "
                   "assert sys.stdin.readline() == 'go\\n'")
        self.child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-u', '-c', program],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child = self.child
        self.assertTrue(select.select([child.stdout], [], [], 5)[0])
        self.assertEqual(child.stdout.readline(), b'ready\n')
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            for _ in range(2):
                self.assertTrue(select.select([child.stderr], [], [], 0)[0])
                self.assertEqual(os.read(child.stderr.fileno(), 1024), b'')
            self.assertIsNone(observed.poll())
            self.release()
            self.assertEqual(observed.wait(timeout=5), 0)

    def test_unread_stderr_can_block_exit_after_finished_frame(self) -> None:
        program = ("import sys; print('{\"event\":\"finished\"}', flush=True); "
                   "sys.stderr.buffer.write(b'x' * 262144); sys.stderr.flush()")
        self.child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-u', '-c', program],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child = self.child
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            self.assertTrue(select.select([child.stdout], [], [], 5)[0])
            self.assertEqual(child.stdout.readline(), b'{"event":"finished"}\n')
            with self.assertRaises(subprocess.TimeoutExpired):
                observed.wait(timeout=0.1)
            count = 0
            while True:
                self.assertTrue(select.select([child.stderr], [], [], 5)[0])
                chunk = os.read(child.stderr.fileno(), 32768)
                if not chunk:
                    break
                count += len(chunk)
            self.assertEqual(count, 262144)
            self.assertEqual(observed.wait(timeout=5), 0)

    def test_nonzero_exit_remains_nonzero(self) -> None:
        child = self.spawn(7)
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            self.release()
            self.assertEqual(observed.wait(timeout=5), 7)
            self.assertEqual(observed.receipt()['exit'], 7)

    def test_wrong_executable_hash_is_rejected(self) -> None:
        child = self.spawn()
        with self.assertRaises(ContractError) as caught:
            DirectChildWait4(child, '0' * 64, self.deadline)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_already_reaped_child_is_rejected(self) -> None:
        child = self.spawn()
        self.release()
        self.assertEqual(child.wait(timeout=5), 0)
        with self.assertRaises(ContractError) as caught:
            DirectChildWait4(child, self.sha, self.deadline)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_external_reap_cannot_become_zero_usage(self) -> None:
        child = self.spawn()
        with DirectChildWait4(child, self.sha, self.deadline) as observed:
            self.release()
            pid, status, _usage = os.wait4(child.pid, 0)
            try:
                with self.assertRaises(ContractError) as caught:
                    observed.poll()
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                with self.assertRaises(ContractError):
                    observed.receipt()
            finally:
                self.assertEqual(pid, child.pid)
                child.returncode = os.waitstatus_to_exitcode(status)


if __name__ == '__main__':
    unittest.main()
