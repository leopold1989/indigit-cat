import json
import unittest
from unittest.mock import patch

from guard_support import sse
from support import prepared
from test_rejected_capture import capturable_event
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_scan import EarlyScan
from tools.mcp_lab.guard_slot import GuardSlot
from tools.mcp_lab.files import seal, sha256
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.store import uid


class RejectedSlotTests(unittest.TestCase):
    def setUp(self):
        self.root, self.store, self.campaign = prepared(self)
        self.lease = self.store.acquire('batch', self.campaign, uid(), uid())
        self.addCleanup(lambda: release(self.store, self.lease))
        self.intent = uid()
        self.call = self.store.dispatch(self.campaign, self.lease, 1, 'A', 'fixture-reject', 'a' * 64, self.intent)
        self.slot = GuardSlot(self.store, self.lease, self.call)
        with self.store.connect() as db:
            candidate = db.execute('SELECT candidateId FROM campaigns').fetchone()[0]
        self.slot.bind({'candidateId': candidate})
        self.slot.consume('b' * 64)
        self.scanner = EarlyScan(rejected_directory=self.root)
        with self.assertRaises(LabError):
            self.scanner.feed(sse([capturable_event()]))

    def capture(self):
        self.scanner.capture(check=lambda: None, binding=lambda: {'untrusted': True}, eof_observed=False,
                             authority=self.slot.rejected_capture)

    def test_internal_call_intent_owner_and_fence_are_committed_without_caller_claims(self):
        self.capture()
        manifest = json.loads((self.root / 'rejected-capture.json').read_bytes())
        identity = manifest['binding']
        self.assertEqual((identity['callId'], identity['intentId'], identity['ownerId'], identity['fence']),
                         (self.call, self.intent, self.lease.owner_id, self.lease.fence))
        self.assertNotIn('untrusted', identity)
        with self.store.connect() as db:
            event = db.execute("SELECT bodyJson FROM events WHERE type='guard_rejected_capture'").fetchone()
            self.assertEqual(json.loads(event[0]), identity | {
                'prefixSha256': sha256(self.root / 'provider-rejected-prefix.sse'),
                'manifestSha256': sha256(self.root / 'rejected-capture.json')})
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE type='guard_slot_consumed'").fetchone()[0], 1)
        with self.assertRaises(LabError):
            self.slot.consume('b' * 64)

    def test_released_old_fence_cannot_publish_or_reacquire_consumed_call(self):
        release(self.store, self.lease)
        self.lease = self.store.acquire('batch', self.campaign, uid(), uid())
        self.capture()
        self.assertEqual(self.scanner.observations['rejectedCapture']['reason'], 'stale_fence')
        self.assertFalse((self.root / 'rejected-capture.json').exists())

    def test_durable_cancel_cannot_publish_manifest(self):
        self.slot.cancel()
        self.capture()
        self.assertEqual(self.scanner.observations['rejectedCapture']['reason'], 'cancelled')
        self.assertFalse((self.root / 'provider-rejected-prefix.sse').exists())

    def test_manifest_disk_failure_rolls_back_completion_event_leaving_only_safe_orphan(self):
        def fail_manifest(path, raw):
            if path.name == 'rejected-capture.json':
                raise OSError('fixture full disk')
            seal(path, raw)
        with patch('tools.mcp_lab.guard_rejected_capture.seal', side_effect=fail_manifest):
            self.capture()
        self.assertTrue((self.root / 'provider-rejected-prefix.sse').exists())
        self.assertFalse((self.root / 'rejected-capture.json').exists())
        self.assertFalse(self.scanner.observations['rejectedCapture']['completeOriginalPublished'])
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE type='guard_rejected_capture'").fetchone()[0], 0)
