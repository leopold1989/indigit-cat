"""Actual Linux helper cancellation; uses an owned sleeping child, no CFD solver."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


def signal_worker(root):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from tools.simulation_data import cfd_run
    popen = subprocess.Popen

    def sleeper(command, **kwargs):
        code = "import os,time; print(os.getpid(), flush=True); time.sleep(60)"
        return popen([sys.executable, "-c", code], **kwargs)

    with patch.object(cfd_run.subprocess, "run", return_value=type("Result", (), {"stdout": "1912.200626-1"})()), \
         patch.object(cfd_run.subprocess, "Popen", side_effect=sleeper), \
         patch.object(cfd_run, "sha", return_value="test-only"):
        cfd_run.run_case(root)


@unittest.skipUnless(sys.platform == "linux", "Linux-only process-group semantics; run in registered WSL")
class RunnerTests(unittest.TestCase):
    def test_sigterm_stops_owned_child_and_writes_failed_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            child_pid = None
            worker = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--signal-worker", td],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic()+10
                while time.monotonic() < deadline:
                    log = root/"log.blockMesh"
                    if log.exists() and log.read_text().strip():
                        child_pid = int(log.read_text().strip())
                        break
                    self.assertIsNone(worker.poll(), "worker exited before child readiness")
                    time.sleep(.02)
                self.assertIsNotNone(child_pid, "owned child did not start")
                worker.terminate()
                self.assertNotEqual(worker.wait(timeout=10), 0)
                self.assertTrue((root/"receipt.json").is_file(), "SIGTERM lost failed receipt")
                receipt = json.loads((root/"receipt.json").read_text())
                self.assertEqual(receipt["status"], "failed")
                self.assertIn("SIGTERM", receipt["error"])
                with self.assertRaises(ProcessLookupError):
                    os.kill(child_pid, 0)
            finally:
                if worker.poll() is None:
                    worker.kill()
                    worker.wait(timeout=5)
                if child_pid is not None:
                    try:
                        os.killpg(child_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--signal-worker":
        signal_worker(sys.argv[2])
    else:
        unittest.main()
