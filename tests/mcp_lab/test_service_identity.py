import os
import unittest

from support import prepared
from tools.mcp_lab.batch_state import begin
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.service_identity import active_service, alive, current_identity


class ServiceIdentityTests(unittest.TestCase):
    def test_current_process_identity_is_alive_and_bound_to_start_time(self):
        identity = current_identity()
        self.assertEqual(identity["pid"], os.getpid())
        created = identity["creationFileTime"]
        self.assertIsInstance(created, int)
        assert isinstance(created, int)
        self.assertGreater(created, 0)
        self.assertRegex(str(identity["executableHash"]), r"^[0-9a-f]{64}$")
        self.assertTrue(alive(identity))

        mismatched = {
            **identity,
            "creationFileTime": created + 1,
        }
        self.assertFalse(alive(mismatched))

    def test_missing_process_is_not_reported_alive(self):
        self.assertFalse(alive({
            "pid": 2_147_483_647,
            "creationFileTime": 1,
            "executableHash": "0" * 64,
        }))

    def test_active_service_returns_live_descriptor_until_offline_event(self):
        _, store, campaign_id = prepared(self)
        descriptor = {
            "backendId": "backend-live-1",
            "campaignId": campaign_id,
            "candidateId": "a" * 64,
            "serviceNonce": "nonce-live-1",
            "processIdentity": current_identity(),
            "url": "http://127.0.0.1:8765/mcp",
            "port": 8765,
            "credentialFiles": [],
        }
        with store.connect(transaction=True) as db:
            store._event(db, descriptor["backendId"], "service_online", descriptor)

        active = active_service(store)
        self.assertIsNotNone(active)
        assert active is not None
        self.assertEqual(active["backendId"], descriptor["backendId"])
        self.assertEqual(
            active["_campaignDirectory"],
            str(store.path.parent.resolve()),
        )

        with store.connect(transaction=True) as db:
            store._event(
                db,
                descriptor["backendId"],
                "service_offline",
                {"workerJoined": True},
            )
        self.assertIsNone(active_service(store))

    def test_live_batch_owner_blocks_a_second_batch(self):
        _, store, campaign_id = prepared(self)
        payload = {
            "backend": "fixture",
            "maxCases": 1,
            "maxBatches": 1,
        }
        batch, lease = begin(store, campaign_id, payload, "owner-live-1")
        self.assertEqual(batch["state"], "running")
        self.assertIsNotNone(lease)

        overlapping, overlapping_lease = begin(
            store,
            campaign_id,
            payload,
            "owner-live-2",
        )
        self.assertEqual(overlapping["state"], "skipped_overlap")
        self.assertIsNone(overlapping_lease)


if __name__ == "__main__":
    unittest.main()
