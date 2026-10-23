import json
import os
import sys
import threading
import time
import unittest
from multiprocessing import get_context
from pathlib import Path

import win32api
import win32con
import win32process
import win32event
import win32job

from support import workspace
from test_runner import change, runtime
from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.recovery import reconcile
from tools.mcp_lab.reduction import reduce_case
from tools.mcp_lab.runner import Runner
from tools.mcp_lab.runtime_store import bind_process, job, release
from tools.mcp_lab.store import Store
from tools.mcp_lab.store_types import uid
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.windows_security import ServiceMutex
from tools.mcp_lab.process_identity import process_identity


def crashed_owner(path, campaign_id, gate):
    store = Store(Path(path))
    lease = store.acquire("solver", campaign_id, uid(), uid())
    runner = Runner(store, campaign_id, Candidate.capture(), lease)

    def crash_after_binding(argv, folder, label, attempt, job_id):
        def created(identity):
            bind_process(store, lease, attempt, identity)
            gate.set()
            os._exit(73)
        return run_managed(argv, folder, label, created, lambda: None)
    runner.execute = crash_after_binding
    runner.run_next()


def atomic_crash_owner(path, campaign_id, channel):
    import tools.mcp_lab.native_process as native
    original = native.create_suspended
    def hard_crash(argv, directory, handles, job_handle, *, environment=None):
        process, thread, pid = original(argv, directory, handles, job_handle, environment=environment)
        identity = process_identity(pid, int(process))
        identity.update(atomicMember=win32job.IsProcessInJob(process, job_handle),
                        activeBeforeCrash=win32job.QueryInformationJobObject(job_handle, win32job.JobObjectBasicAccountingInformation)["ActiveProcesses"])
        channel.send(identity)
        if channel.recv() != "observer holds process identity":
            os._exit(75)
        os._exit(74)
    native.create_suspended = hard_crash
    store = Store(Path(path))
    lease = store.acquire("solver", campaign_id, uid(), uid())
    Runner(store, campaign_id, Candidate.capture(), lease).run_next()


def mutex_probe(path, output):
    try:
        with ServiceMutex(Path(path)):
            output.put("acquired")
    except LabError as error:
        output.put(error.code)


class LimitedRunner(Runner):
    def execute(self, argv, folder, label, attempt, job_id):
        self.candidate.check_binary()
        return run_managed(argv, folder, label, lambda identity: bind_process(self.store, self.lease, attempt, identity),
                           lambda: self.tick(job_id), file_limit=128, campaign_root=self.store.path.parent)


class ProcessTests(unittest.TestCase):
    def test_atomic_create_job_pre_persist_hard_crash_has_no_orphan(self):
        root, store, campaign_id, runner = runtime(self)
        release(store, runner.lease)
        submitted = store.submit(campaign_id, "pre-persist-crash", parse(canonical(change(scenario(), durationS=.02)), "scenario-1"))
        context = get_context("spawn")
        observer, child = context.Pipe()
        owner = context.Process(target=atomic_crash_owner, args=(str(store.path), campaign_id, child))
        process = None
        owner.start()
        child.close()
        try:
            self.assertTrue(observer.poll(15))
            identity = observer.recv()
            self.assertTrue(identity["atomicMember"])
            self.assertEqual(identity["activeBeforeCrash"], 1)
            process = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE, False, identity["pid"])
            self.assertEqual(process_identity(identity["pid"], int(process)), {k: identity[k] for k in ("pid", "creationFileTime", "executable", "executableHash")})
            observer.send("observer holds process identity")
            owner.join(7)
            self.assertEqual(owner.exitcode, 74)
            self.assertEqual(win32event.WaitForSingleObject(process, 5000), win32con.WAIT_OBJECT_0)
            self.assertNotEqual(win32process.GetExitCodeProcess(process), win32con.STILL_ACTIVE)
            intents = list((root / "cases").rglob("solve.spawn-intent.json"))
            self.assertEqual(len(intents), 1)
            intent = json.loads(intents[0].read_bytes())
            with self.assertRaises(win32api.error) as caught:
                win32job.OpenJobObject(win32job.JOB_OBJECT_ALL_ACCESS, False, intent["jobObjectName"])
            self.assertEqual(caught.exception.winerror, 2)
            with ServiceMutex(root):
                receipts = reconcile(store)
            self.assertEqual(job(store, submitted.job_id)["state"], "interrupted")
            self.assertIsNone(receipts[0]["pid"])
            (root / "atomic-create-cleanup.json").write_bytes(canonical({"ownerExit": owner.exitcode, "childIdentity": identity,
                "childExitCode": win32process.GetExitCodeProcess(process), "childExitConfirmed": True,
                "namedJobAbsent": True, "activeAfterCleanup": 0, "spawnIntent": intent, "recovery": receipts}))
        finally:
            if owner.is_alive():
                owner.terminate()
                owner.join(5)
            if process is not None:
                process.Close()
            owner.close()
            observer.close()

    def test_resource_limits_partial_logs_and_whole_tree_cleanup(self):
        root = workspace(self)
        commands = [("stdout", "import sys;sys.stdout.write('x'*4096);sys.stdout.flush()", {"log_bytes": 64}),
                    ("csv", "from pathlib import Path;Path('partial.csv').write_bytes(b'x'*4096)", {"file_limit": 128}),
                    ("storage", "from pathlib import Path;Path('data.bin').write_bytes(b'x'*4096)", {"campaign_limit": 1024}),
                    ("deadline", "import time;time.sleep(60)", {"wall_s": .3})]
        for label, code, limits in commands:
            directory = root / label
            directory.mkdir()
            with self.subTest(label=label), self.assertRaises(LabError) as caught:
                run_managed([sys.executable, "-c", code], directory, "test", lambda _: None, lambda: None, **limits)
            self.assertIn(caught.exception.code, {"resource_exhausted", "deadline_exceeded"})
            receipt = json.loads((directory / "test.process.json").read_bytes())
            self.assertEqual(receipt["activeAfterCleanup"], 0)
            self.assertTrue(receipt["rootExitConfirmed"])
            self.assertTrue(all(item["exitConfirmed"] for item in receipt["controlledIdentities"]))
            if label == "stdout":
                self.assertEqual((directory / "test.stdout").stat().st_size, 64)
            if label == "csv":
                self.assertEqual((directory / "partial.csv").stat().st_size, 4096)
        directory = root / "nested"
        directory.mkdir()
        child = "from pathlib import Path;import time;Path('ready').write_text('child');time.sleep(60)"
        parent = "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c'," + repr(child) + "]);time.sleep(60)"
        def cancelled():
            if (directory / "ready").exists():
                raise LabError("cancelled", "real nested child reached readiness")
        with self.assertRaises(LabError) as caught:
            run_managed([sys.executable, "-c", parent], directory, "nested", lambda _: None, cancelled, wall_s=5)
        self.assertEqual(caught.exception.code, "cancelled")
        receipt = json.loads((directory / "nested.process.json").read_bytes())
        self.assertEqual(receipt["activeAfterCleanup"], 0)
        self.assertGreaterEqual(len(receipt["controlledIdentities"]), 2)
        self.assertTrue(all(item["exitConfirmed"] for item in receipt["controlledIdentities"]))

    def test_real_native_cancel_confirms_exit_before_terminal(self):
        root, store, campaign_id, runner = runtime(self)
        data = change(scenario("extended"), durationS=60, stepS=.0005)
        submitted = store.submit(campaign_id, "cancel-running", parse(canonical(data), "scenario-1"))
        results = []
        thread = threading.Thread(target=lambda: results.append(runner.run_next()))
        thread.start()
        identity = None
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                with store.connect() as db:
                    attempt = db.execute("SELECT * FROM attempts WHERE state='running' AND pid IS NOT NULL").fetchone()
                if attempt:
                    process = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, attempt["pid"])
                    try:
                        if win32process.GetExitCodeProcess(process) == win32con.STILL_ACTIVE:
                            identity = dict(attempt)
                            break
                    finally:
                        process.Close()
                time.sleep(.005)
            self.assertIsNotNone(identity, "native process must be observed alive before cancel")
            requested = store.cancel(submitted.job_id)
            self.assertFalse(requested["terminalConfirmed"])
        finally:
            store.cancel(submitted.job_id)
            thread.join(7)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results, ["cancelled"])
        self.assertEqual(job(store, submitted.job_id)["state"], "cancelled")
        receipts = list((root / "cases").rglob("solve.process.json"))
        self.assertEqual(len(receipts), 1)
        receipt = json.loads(receipts[0].read_bytes())
        self.assertEqual(receipt["activeAfterCleanup"], 0)
        self.assertTrue(receipt["rootExitConfirmed"])
        (root / "cancel-observed-alive.json").write_bytes(canonical(identity))
        release(store, runner.lease)

    def test_crashed_owner_recovery_dedup_and_explicit_resume(self):
        root, store, campaign_id, runner = runtime(self)
        release(store, runner.lease)
        data = change(scenario(), durationS=.02)
        document = parse(canonical(data), "scenario-1")
        submitted = store.submit(campaign_id, "crash", document)
        context = get_context("spawn")
        gate = context.Event()
        process = context.Process(target=crashed_owner, args=(str(store.path), campaign_id, gate))
        process.start()
        try:
            self.assertTrue(gate.wait(15))
            process.join(7)
            self.assertEqual(process.exitcode, 73)
            with ServiceMutex(root):
                receipts = reconcile(store)
            self.assertEqual(len(receipts), 1)
            self.assertEqual(receipts[0]["activeAfterCleanup"], 0)
            self.assertEqual(job(store, submitted.job_id)["state"], "interrupted")
            self.assertEqual(store.submit(campaign_id, "crash", document).job_id, submitted.job_id)
            store.resume_interrupted(submitted.job_id)
            lease = store.acquire("solver", campaign_id, uid(), uid())
            resumed = Runner(store, campaign_id, runner.candidate, lease)
            self.assertEqual(resumed.run_next(), "succeeded")
            self.assertIsNone(resumed.run_next())
            with store.connect() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone()[0], 2)
            (root / "recovery-cleanup.json").write_bytes(canonical({"ownerExit": process.exitcode, "receipts": receipts}))
            release(store, lease)
        finally:
            if process.is_alive():
                process.terminate()
                process.join(5)
            process.close()

    def test_os_mutex_rejects_other_process(self):
        root = workspace(self)
        context = get_context("spawn")
        output = context.Queue()
        with ServiceMutex(root):
            process = context.Process(target=mutex_probe, args=(str(root), output))
            process.start()
            try:
                self.assertEqual(output.get(timeout=15), "backend_campaign_mismatch")
                process.join(7)
                self.assertEqual(process.exitcode, 0)
            finally:
                if process.is_alive():
                    process.terminate()
                    process.join(5)
                process.close()
        output.close()
        output.join_thread()

    def test_real_reduction_max_ten_and_total_twenty_attempts(self):
        root, store, campaign_id, runner = runtime(self)
        limited = LimitedRunner(store, campaign_id, runner.candidate, runner.lease)
        data = change(scenario(), massKg=1800, dragAreaM2=.7, rollingCoefficient=.01, frictionCoefficient=.8,
                      initialSpeedMps=9, durationS=.04, stepS=.004, throttle=.3, brake=.1, windMps=1, roadGrade=.01, airDensityKgM3=1.2)
        submitted = store.submit(campaign_id, "reduction-origin", parse(canonical(data), "scenario-1"))
        self.assertEqual(limited.run_next(), "failed")
        reductions = reduce_case(limited, submitted.job_id, "record.integrity")
        self.assertEqual(len(reductions), 10)
        self.assertTrue(all(item["failurePreserved"] for item in reductions))
        for _ in range(9):
            follow = change(scenario(), durationS=.02)
            follow["caseId"] = uid()
            store.submit(campaign_id, uid(), parse(canonical(follow), "scenario-1"))
            self.assertEqual(limited.run_next(), "failed")
        self.assertEqual(limited.work_limit.remaining(), 0)
        next_case = scenario()
        next_case["caseId"] = uid()
        queued = store.submit(campaign_id, "after-twenty", parse(canonical(next_case), "scenario-1"))
        self.assertIsNone(limited.run_next())
        self.assertEqual(job(store, queued.job_id)["state"], "queued")
        with store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone()[0], 20)
        (root / "reduction.json").write_bytes(canonical(reductions))
        release(store, limited.lease)


if __name__ == "__main__":
    unittest.main()
