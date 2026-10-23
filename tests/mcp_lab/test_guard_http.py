import dataclasses
import json
import sys
import unittest
from types import SimpleNamespace

from support import prepared
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.files import seal
from tools.mcp_lab.guard_evidence import freeze_inputs
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.store import uid
from dependencies import VEHICLE_CLI, requires


class GuardHttpTests(unittest.TestCase):
    def test_non200_json_archives_safe_original_but_never_decoded_secret(self):
        safe = self.run_case('provider-json-safe')
        self.assertEqual(safe['transport']['upstreamStatus'], 400)
        self.assertEqual(safe['transport']['error']['message'], 'upstream HTTP status denied')
        self.assertEqual(safe['transport']['releasedBodyBytes'], 0)
        self.assertTrue(safe['rejectedBodyArchived'])
        secret = self.run_case('provider-json-secret')
        self.assertEqual(secret['transport']['error']['message'], 'secret_reflection')
        self.assertEqual(secret['transport']['releasedBodyBytes'], 0)
        self.assertFalse(secret['rejectedBodyArchived'])

    @requires(VEHICLE_CLI)
    def run_case(self, mode):
        root, store, campaign = prepared(SimpleNamespace(id=lambda: self.id() + '.' + mode, addCleanup=self.addCleanup))
        lease = store.acquire('batch', campaign, uid(), uid())
        try:
            path = root / 'spec.json'
            spec = {'store': str(store.path), 'lease': dataclasses.asdict(lease), 'campaign': campaign,
                    'output': str(root), 'mode': mode, 'candidateId': freeze_inputs(root)}
            code = f"import sys;sys.path[:0]=[{str(ROOT)!r},{str(ROOT / 'tests/mcp_lab')!r}];from guard_http_support import main;main()"
            run_managed([sys.executable, '-c', code, str(path)], root, 'wire-root',
                lambda identity: seal(path, canonical(spec | {'identity': identity})), lambda: None, wall_s=20)
            process = json.loads((root / 'wire-root.process.json').read_bytes())
            self.assertTrue(process['complete'])
            result = json.loads((root / 'result.json').read_bytes())
            self.assertTrue(result['fixtureThreadStopped'])
            self.assertTrue(result['fixturePortClosed'])
            self.assertTrue(result['transport']['threadStopped'])
            self.assertTrue(result['transport']['portClosed'])
            self.assertFalse(result['secretInArtifacts'])
            return result
        finally:
            release(store, lease)

    def test_safe_auth_forwarded_unchanged_and_body_released_after_eof(self):
        result = self.run_case('safe-auth')
        self.assertEqual(result['transport']['firstHopDispatches'], 1)
        self.assertTrue(result['upstream'][0]['authorizationUnchanged'])
        self.assertTrue(result['upstream'][0]['routingHintUnchanged'])
        self.assertEqual(result['transport']['encodedRawSha256'], result['transport']['releasedSha256'])

    def test_escaped_secret_rejected_before_any_artifact_or_body_release(self):
        result = self.run_case('secret-escaped')
        self.assertEqual(len(result['upstream']), 1)
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)

    def test_split_secret_rejected_before_any_artifact_or_body_release(self):
        result = self.run_case('secret-split')
        self.assertEqual(len(result['upstream']), 1)
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)

    def test_duplicate_length_rejected_before_upstream(self):
        self.assertEqual(self.run_case('duplicate-length')['upstream'], [])

    def test_te_cl_rejected_before_upstream(self):
        self.assertEqual(self.run_case('te-cl')['upstream'], [])

    def test_wrong_owner_rejected_before_upstream(self):
        self.assertEqual(self.run_case('owner')['upstream'], [])

    def test_wrong_origin_rejected_before_upstream(self):
        self.assertEqual(self.run_case('origin')['upstream'], [])

    def test_unknown_header_has_consumed_slot_but_zero_send(self):
        result = self.run_case('unknown-header')
        self.assertTrue(result['transport']['slotConsumed'])
        self.assertEqual(result['transport']['firstHopDispatches'], 0)
        self.assertEqual(result['upstream'], [])

    def test_redirect_never_followed(self):
        result = self.run_case('redirect')
        self.assertEqual(len(result['upstream']), 1)
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)

    def test_unknown_compression_never_released(self):
        result = self.run_case('encoding')
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)

    def test_request_compression_denied_before_upstream(self):
        self.assertEqual(self.run_case('request-encoding')['upstream'], [])

    def test_cancel_denied_before_upstream(self):
        self.assertEqual(self.run_case('cancel')['upstream'], [])

    def test_request_over_limit_denied_before_upstream(self):
        self.assertEqual(self.run_case('oversized')['upstream'], [])

    def test_upstream_failure_status_and_json200_remain_unreleased(self):
        for mode in ('status-401', 'status-429', 'status-500', 'json200', 'truncated'):
            with self.subTest(mode=mode):
                result = self.run_case(mode)
                self.assertEqual(len(result['upstream']), 1)
                self.assertEqual(result['transport']['releasedBodyBytes'], 0)

    def test_route_and_websocket_rejection_make_no_upstream(self):
        for mode in ('host', 'nonce', 'absolute', 'connect', 'websocket'):
            with self.subTest(mode=mode):
                result = self.run_case(mode)
                self.assertEqual(result['upstream'], [])
                self.assertEqual(result['transport']['releasedBodyBytes'], 0)

    def test_cancel_during_upstream_buffering_releases_nothing(self):
        result = self.run_case('cancel-upstream')
        self.assertEqual(len(result['upstream']), 1)
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)
        self.assertEqual(result['transport']['error']['code'], 'cancelled')

    def test_deadline_during_upstream_buffering_releases_nothing(self):
        result = self.run_case('deadline-upstream')
        self.assertEqual(len(result['upstream']), 1)
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)
        self.assertEqual(result['transport']['error']['code'], 'deadline_exceeded')

    def test_disconnected_native_never_receives_buffered_body(self):
        self.assertEqual(self.run_case('disconnect')['transport']['releasedBodyBytes'], 0)

    def test_retry_uses_consumed_slot_and_never_second_upstream(self):
        result = self.run_case('retry')
        self.assertEqual(len(result['upstream']), 1)
        self.assertEqual(result['transport']['firstHopDispatches'], 1)
        self.assertEqual(result['clientStatuses'], ['HTTP/1.1 200 ', 'HTTP/1.1 502 Guard Rejected'])

    def test_concurrent_posts_have_one_transport_winner(self):
        result = self.run_case('concurrent')
        self.assertEqual(len(result['upstream']), 1)
        self.assertEqual(result['transport']['firstHopDispatches'], 1)
        self.assertEqual(result['clientStatuses'], ['HTTP/1.1 200 ', 'HTTP/1.1 502 Guard Rejected'])

    def test_two_catalog_gets_stay_local_without_generation(self):
        result = self.run_case('catalog')
        self.assertEqual(result['upstream'], [])
        self.assertEqual(result['transport']['catalogLocalReplays'], 2)
        self.assertEqual(result['transport']['upstreamCatalogDispatches'], 0)
