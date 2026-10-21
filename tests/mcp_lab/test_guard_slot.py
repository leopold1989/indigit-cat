import concurrent.futures
import threading
import unittest
import dataclasses
import sys

from support import prepared
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_slot import GuardSlot
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.store import Store, uid
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.native_process import run_managed


class GuardSlotTests(unittest.TestCase):
    def test_consumed_slot_survives_real_os_crash_without_resend(self):
        self.slot.bind({'binding': 'sealed'})
        code = (f"import sys,os,json;sys.path.insert(0,{str(ROOT)!r});"
                "from tools.mcp_lab.store import Store,Lease;from tools.mcp_lab.guard_slot import GuardSlot;"
                "from pathlib import Path;s=GuardSlot(Store(Path(sys.argv[1])),Lease(**json.loads(sys.argv[2])),sys.argv[3]);"
                "s.consume('a'*64);os._exit(23)")
        result = run_managed([sys.executable, '-c', code, str(self.store.path), canonical(dataclasses.asdict(self.lease)).decode(), self.slot.call_id],
                             self.root, 'slot-crash', lambda _: None, lambda: self.store.heartbeat(self.lease), wall_s=10)
        self.assertEqual(result['nativeExitCode'], 23)
        self.assertEqual(result['activeAfterCleanup'], 0)
        with self.assertRaises(LabError):
            GuardSlot(Store(self.store.path), self.lease, self.slot.call_id).consume('a' * 64)
        self.store.settle(self.slot.call_id, self.lease, 'b' * 64, None, 'offline crash after consumed; send outcome unknown')
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT state FROM model_calls').fetchone()[0], 'unknown')
            self.assertEqual(db.execute("SELECT count(*) FROM budget_ledger WHERE kind='reservation'").fetchone()[0], 1)
        with self.assertRaises(LabError):
            self.store.acquire('batch', self.campaign, uid(), uid())

    def setUp(self):
        self.root, self.store, self.campaign = prepared(self)
        self.lease = self.store.acquire('batch', self.campaign, uid(), uid())
        call = self.store.dispatch(self.campaign, self.lease, 1, 'A', 'guard-test', 'a' * 64, uid())
        self.slot = GuardSlot(self.store, self.lease, call)
        self.addCleanup(lambda: release(self.store, self.lease))

    def test_concurrent_consumption_and_reopened_store_have_only_one_winner(self):
        self.slot.bind({'candidateId': 'b' * 64, 'routeHash': 'c' * 64})
        barrier = threading.Barrier(2)

        def consume():
            barrier.wait(5)
            try:
                self.slot.consume('d' * 64)
                return True
            except LabError as error:
                self.assertEqual(error.code, 'billing_unknown')
                return False

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: consume(), range(2)))
        self.assertEqual(sum(results), 1)
        restarted = GuardSlot(Store(self.store.path), self.lease, self.slot.call_id)
        with self.assertRaises(LabError):
            restarted.consume('d' * 64)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE type='guard_slot_consumed'").fetchone()[0], 1)

    def test_unbound_cancelled_and_changed_binding_cannot_dispatch(self):
        with self.assertRaises(LabError):
            self.slot.consume('a' * 64)
        self.slot.bind({'binding': 'sealed'})
        with self.assertRaises(LabError):
            self.slot.bind({'binding': 'tampered'})
        self.slot.cancel()
        with self.assertRaises(LabError):
            self.slot.consume('a' * 64)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE type='guard_slot_consumed'").fetchone()[0], 0)

    def test_old_slot_fence_after_release_and_reacquire_is_rejected(self):
        self.slot.bind({'binding': 'sealed'})
        release(self.store, self.lease)
        newer = self.store.acquire('batch', self.campaign, uid(), uid())
        self.lease = newer
        with self.assertRaises(LabError) as caught:
            self.slot.consume('a' * 64)
        self.assertEqual(caught.exception.code, 'stale_fence')
