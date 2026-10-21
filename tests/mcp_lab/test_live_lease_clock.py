import unittest
from contextlib import contextmanager
from unittest.mock import patch

from support import prepared
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.store import uid


class LiveLeaseClockTests(unittest.TestCase):
    def test_heartbeat_samples_current_time_after_pending_transaction_acquires_write_lock(self):
        _, store, campaign = prepared(self)
        lease = store.acquire('batch', campaign, uid(), uid(), now=100)
        original = store.connect
        clock = [100]

        @contextmanager
        def queued_transaction(*, transaction=False):
            with original(transaction=transaction) as db:
                db.execute('UPDATE leases SET heartbeatAt=105,leaseUntil=135 WHERE resource=?', ('batch',))
                clock[0] = 110
                yield db

        with patch.object(store, 'connect', side_effect=queued_transaction), patch('tools.mcp_lab.store.time.time', side_effect=lambda: clock[0]):
            store.heartbeat(lease)
        with original() as db:
            self.assertEqual(db.execute('SELECT heartbeatAt FROM leases').fetchone()[0], 110)
        with self.assertRaises(LabError) as caught:
            store.heartbeat(lease, now=109)
        self.assertEqual(caught.exception.code, 'stale_fence')
        with self.assertRaises(LabError):
            store.heartbeat(lease, now=141)
        with patch('tools.mcp_lab.runtime_store.time.time', return_value=120):
            release(store, lease)
