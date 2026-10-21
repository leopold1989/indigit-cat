import json
import multiprocessing
import os
import sqlite3
import unittest
from dataclasses import replace
from pathlib import Path

from support import prepared, record_for, submitted
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.store import Store, uid


def submit_process(path, campaign_id, raw, gate, results):
    gate.wait(15)
    try:
        result = Store(Path(path)).submit(campaign_id, "concurrent-key", parse(raw, "scenario-1"))
        results.put({"pid": os.getpid(), "jobId": result.job_id, "deduplicated": result.deduplicated})
    except LabError as error:
        results.put({"pid": os.getpid(), "error": error.code})


def race_process(path, attempt_id, job_id, lease, record, action, gate, results):
    gate.wait(15)
    try:
        store = Store(Path(path))
        result = store.publish(attempt_id, lease, parse(record, "record-1"), now=101) if action == "publish" else store.cancel(job_id)
        results.put({"pid": os.getpid(), "action": action, "result": result})
    except LabError as error:
        results.put({"pid": os.getpid(), "action": action, "error": error.code})


def claim_process(path, campaign_id, lease, gate, results):
    gate.wait(15)
    results.put({"pid": os.getpid(), "attemptId": Store(Path(path)).claim(campaign_id, lease, now=101)})


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.root, self.store, self.campaign_id = prepared(self)

    def workers(self, target, args_list):
        context = multiprocessing.get_context("spawn")
        gate = context.Event()
        results = context.Queue()
        children = [context.Process(target=target, args=(*args, gate, results)) for args in args_list]
        try:
            for child in children:
                child.start()
            gate.set()
            receipts = [results.get(timeout=25) for _ in children]
            for child in children:
                child.join(10)
                self.assertEqual(child.exitcode, 0)
            (self.root / "process-receipts.json").write_text(json.dumps(receipts, indent=2), encoding="utf-8")
            return receipts
        finally:
            for child in children:
                if child.is_alive():
                    child.terminate()
                    child.join(5)
            (self.root / "cleanup.json").write_text(json.dumps({"ownedPids": [p.pid for p in children],
                "alive": [p.pid for p in children if p.is_alive()]}), encoding="utf-8")
            results.close()
            results.join_thread()

    def test_concurrent_same_key_two_os_processes_one_job(self):
        raw = canonical(scenario())
        receipts = self.workers(submit_process, [(str(self.store.path), self.campaign_id, raw)] * 2)
        self.assertEqual(len({r["pid"] for r in receipts}), 2)
        self.assertEqual(len({r["jobId"] for r in receipts}), 1)
        self.assertEqual(sorted(r["deduplicated"] for r in receipts), [False, True])
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 1)

    def test_concurrent_different_content_conflict(self):
        first, second = scenario(), scenario()
        second["seed"] = 40
        receipts = self.workers(submit_process, [(str(self.store.path), self.campaign_id, canonical(d)) for d in (first, second)])
        self.assertEqual(sum(r.get("error") == "idempotency_conflict" for r in receipts), 1)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 1)

    def test_recovery_restart_deduplicates(self):
        original = submitted(self.store, self.campaign_id)
        duplicate = submitted(Store(self.store.path), self.campaign_id)
        self.assertEqual(original.job_id, duplicate.job_id)
        self.assertTrue(duplicate.deduplicated)

    def test_only_one_claim_per_solver_slot(self):
        submitted(self.store, self.campaign_id)
        lease = self.store.acquire("solver", self.campaign_id, "worker", "boot", now=100)
        first = self.store.claim(self.campaign_id, lease, now=101)
        second = self.store.claim(self.campaign_id, lease, now=101)
        self.assertIsNotNone(first)
        self.assertIsNone(second)

    def test_concurrent_claim_two_os_processes_once(self):
        submitted(self.store, self.campaign_id)
        lease = self.store.acquire("solver", self.campaign_id, "worker", "boot", now=100)
        receipts = self.workers(claim_process, [(str(self.store.path), self.campaign_id, lease)] * 2)
        self.assertEqual(sum(row["attemptId"] is not None for row in receipts), 1)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone()[0], 1)

    def test_dispatched_retry_with_same_or_changed_prompt_is_rejected(self):
        lease = self.store.acquire("batch", self.campaign_id, "worker", "boot", now=100)
        intent = uid()
        self.store.dispatch(self.campaign_id, lease, 1, "A", "propose", "a" * 64, intent, now=101)
        for prompt in ("a" * 64, "b" * 64):
            with self.assertRaises(LabError) as caught:
                Store(self.store.path).dispatch(self.campaign_id, lease, 1, "A", "propose", prompt, intent, now=102)
            self.assertEqual(caught.exception.code, "billing_unknown")
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM model_calls").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM budget_ledger").fetchone()[0], 1)

    def test_reject_tampered_artifact_before_publication(self):
        submitted(self.store, self.campaign_id)
        lease = self.store.acquire("solver", self.campaign_id, "worker", "boot", now=100)
        attempt = self.store.claim(self.campaign_id, lease, now=101)
        record = record_for(self.store, attempt)
        artifact = self.store.path.parent / "cases" / record["caseId"] / attempt / "fixture.bin"
        artifact.write_bytes(b"def")
        with self.assertRaises(LabError) as caught:
            self.store.publish(attempt, lease, parse(canonical(record), "record-1"), now=102)
        self.assertEqual(caught.exception.code, "artifact_corrupt")
        self.assertEqual(self.store.status(self.campaign_id)["jobs"][0]["state"], "running")

    def test_recovery_stale_fence_cannot_publish(self):
        submitted(self.store, self.campaign_id)
        old = self.store.acquire("solver", self.campaign_id, "old", "boot", now=100)
        attempt = self.store.claim(self.campaign_id, old, now=101)
        record = parse(canonical(record_for(self.store, attempt)), "record-1")
        self.store.recover_unspawned(old, now=131)
        current = self.store.acquire("solver", self.campaign_id, "new", "boot", now=132)
        self.assertGreater(current.fence, old.fence)
        with self.assertRaises(LabError) as caught:
            self.store.publish(attempt, old, record, now=133)
        self.assertEqual(caught.exception.code, "stale_fence")

    def test_recovery_expired_clock_rollback_and_boot_mismatch_rejected(self):
        lease = self.store.acquire("solver", self.campaign_id, "worker", "boot", now=100)
        for stamp, candidate in ((131, lease), (99, lease), (101, replace(lease, boot_id="different"))):
            with self.subTest(stamp=stamp), self.assertRaises(LabError):
                self.store.heartbeat(candidate, now=stamp)
        with self.assertRaises(LabError):
            self.store.acquire("solver", self.campaign_id, "new", "boot", now=10000)

    def test_recovery_keeps_attempt_and_explicit_resume_creates_new_attempt(self):
        job = submitted(self.store, self.campaign_id)
        old = self.store.acquire("solver", self.campaign_id, "old", "boot", now=100)
        first = self.store.claim(self.campaign_id, old, now=101)
        self.store.recover_unspawned(old, now=132)
        self.store.resume_interrupted(job.job_id)
        current = self.store.acquire("solver", self.campaign_id, "new", "boot", now=133)
        second = self.store.claim(self.campaign_id, current, now=134)
        self.assertNotEqual(first, second)
        with self.store.connect() as db:
            self.assertEqual([row[0] for row in db.execute("SELECT state FROM attempts ORDER BY ordinal")], ["interrupted", "running"])

    def test_recovery_recorded_pid_requires_runner_identity(self):
        submitted(self.store, self.campaign_id)
        lease = self.store.acquire("solver", self.campaign_id, "old", "boot", now=100)
        attempt = self.store.claim(self.campaign_id, lease, now=101)
        with self.store.connect(transaction=True) as db:
            db.execute("UPDATE attempts SET pid=123 WHERE attemptId=?", (attempt,))
        with self.assertRaises(LabError):
            self.store.recover_unspawned(lease, now=200)

    def test_concurrent_cancel_publish_has_atomic_winner(self):
        job = submitted(self.store, self.campaign_id)
        lease = self.store.acquire("solver", self.campaign_id, "worker", "boot", now=100)
        attempt = self.store.claim(self.campaign_id, lease, now=100)
        raw = canonical(record_for(self.store, attempt))
        args = (str(self.store.path), attempt, job.job_id, lease, raw)
        receipts = self.workers(race_process, [(*args, "cancel"), (*args, "publish")])
        self.assertFalse(any("error" in r for r in receipts))
        with self.store.connect() as db:
            row = db.execute("SELECT * FROM jobs").fetchone()
            self.assertIn(row["state"], {"succeeded", "cancelled"})
            self.assertEqual(db.execute("SELECT count(*) FROM artifacts").fetchone()[0], 1 if row["state"] == "succeeded" else 0)

    def test_cancel_before_publish_does_not_succeed(self):
        job = submitted(self.store, self.campaign_id)
        lease = self.store.acquire("solver", self.campaign_id, "worker", "boot", now=100)
        attempt = self.store.claim(self.campaign_id, lease, now=100)
        self.store.cancel(job.job_id)
        state = self.store.publish(attempt, lease, parse(canonical(record_for(self.store, attempt)), "record-1"), now=101)
        self.assertEqual(state, "cancelled")

    def test_recovery_dispatched_unknown_never_resends_changed_prompt(self):
        lease = self.store.acquire("batch", self.campaign_id, "model-worker", "boot", now=100)
        intent = uid()
        call = self.store.dispatch(self.campaign_id, lease, 1, "A", "propose", "a" * 64, intent, now=101)
        self.store.recover_unspawned(lease, now=132)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT state FROM model_calls").fetchone()[0], "unknown")
            self.assertEqual(db.execute("SELECT count(*) FROM budget_ledger").fetchone()[0], 1)
        with self.assertRaises(LabError):
            self.store.dispatch(self.campaign_id, lease, 1, "A", "propose", "b" * 64, intent, now=133)

    def test_unlimited_settles_once_and_never_invents_price(self):
        lease = self.store.acquire("batch", self.campaign_id, "model-worker", "boot", now=100)
        call = self.store.dispatch(self.campaign_id, lease, 1, "A", "propose", "a" * 64, uid(), now=101)
        self.assertTrue(self.store.settle(call, lease, "c" * 64, {"inputTokens": 17, "outputTokens": 5}, None, now=102))
        self.assertFalse(self.store.settle(call, lease, "c" * 64, {"inputTokens": 17, "outputTokens": 5}, None, now=103))
        with self.store.connect() as db:
            rows = db.execute("SELECT * FROM budget_ledger ORDER BY rowid").fetchall()
            self.assertEqual([r["kind"] for r in rows], ["reservation", "settlement"])
            self.assertIsNone(json.loads(rows[1]["unitsJson"])["currency"])
            self.assertEqual(json.loads(rows[0]["unitsJson"])["policyMode"], "unlimited")

    def test_recovery_stale_token_cannot_settle(self):
        lease = self.store.acquire("batch", self.campaign_id, "model-worker", "boot", now=100)
        call = self.store.dispatch(self.campaign_id, lease, 1, "B", "challenge", "a" * 64, uid(), now=101)
        with self.assertRaises(LabError):
            self.store.settle(call, replace(lease, fence=99), "c" * 64, {"inputTokens": 1}, None, now=102)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM budget_ledger").fetchone()[0], 1)

    def test_recovery_missing_usage_pauses_without_zero(self):
        lease = self.store.acquire("batch", self.campaign_id, "model-worker", "boot", now=100)
        call = self.store.dispatch(self.campaign_id, lease, 1, "A", "propose", "a" * 64, uid(), now=101)
        self.store.settle(call, lease, "c" * 64, None, "provider usage lost", now=102)
        self.assertEqual(self.store.status(self.campaign_id)["reason"], "billing_unknown")
        with self.store.connect() as db:
            row = db.execute("SELECT unitsJson FROM budget_ledger WHERE kind='settlement'").fetchone()
            self.assertIsNone(json.loads(row[0])["usage"])

    def test_reject_partial_record_and_write_failure(self):
        submitted(self.store, self.campaign_id)
        lease = self.store.acquire("solver", self.campaign_id, "worker", "boot", now=100)
        attempt = self.store.claim(self.campaign_id, lease, now=101)
        record = record_for(self.store, attempt)
        record["artifacts"][0]["complete"] = False
        with self.assertRaises(LabError):
            self.store.publish(attempt, lease, parse(canonical(record), "record-1"), now=102)
        with self.store.connect() as db:
            db.execute("CREATE TRIGGER reject_publish BEFORE INSERT ON artifacts BEGIN SELECT RAISE(ABORT,'injected disk write failure'); END")
        with self.assertRaises(LabError):
            self.store.publish(attempt, lease, parse(canonical(record_for(self.store, attempt)), "record-1"), now=102)
        self.assertEqual(self.store.status(self.campaign_id)["jobs"][0]["state"], "running")

    def test_reject_unknown_db_version(self):
        with self.store.connect() as db:
            db.execute("PRAGMA user_version=999")
        with self.assertRaises(LabError):
            self.store.status(self.campaign_id)


if __name__ == "__main__":
    unittest.main()
