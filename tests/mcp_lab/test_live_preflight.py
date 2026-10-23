import dataclasses
import json
import unittest
from unittest.mock import patch

from support import workspace
from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import campaign
from tools.mcp_lab.files import seal
from tools.mcp_lab.guard_wire import digest
from tools.mcp_lab.live_worker import run
from tools.mcp_lab.model_preflight import local_admission, require_preflight_ready
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.store import Store, uid
from dependencies import VEHICLE_CLI, requires


class LivePreflightTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def prepared(self):
        root = workspace(self)
        candidate = Candidate.capture()
        config = campaign()
        config.update(liveEnabled=True, candidateId=candidate.digest)
        for role in ('A', 'B'):
            config['models'][role].update(adapter='codex-exec', routeReceiptId=uid())
        document = parse(canonical(config), 'campaign-1')
        store = Store(root / 'state.sqlite')
        store.migrate()
        store.create_campaign(document)
        seal(root / 'candidate.json', candidate.identity)
        seal(root / 'campaign.json', document.canonical)
        return root, store, document

    def test_caller_route_ids_and_valid_local_registration_do_not_replace_actual_preflight(self):
        _, store, config = self.prepared()
        local_admission(config, store)
        with self.assertRaises(LabError) as caught:
            require_preflight_ready(config, store)
        self.assertEqual(caught.exception.code, 'isolation_failed')
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM model_calls').fetchone()[0], 0)

    def test_source_change_invalidates_readiness_before_any_dispatch(self):
        _, store, config = self.prepared()
        changed = dataclasses.replace(Candidate.capture(), digest='f' * 64)
        with patch('tools.mcp_lab.model_preflight.Candidate.capture', return_value=changed), self.assertRaises(LabError) as caught:
            local_admission(config, store)
        self.assertEqual(caught.exception.code, 'identity_mismatch')

    def test_production_setup_failure_closes_both_guard_ports_and_preserves_unknown_intent_without_native(self):
        root, store, config = self.prepared()
        data = config.data()
        lease = store.acquire('batch', data['campaignId'], uid(), uid())
        self.addCleanup(release, store, lease)
        prompt = b'No provider generation is authorized by this setup-failure test.\n'
        call = store.dispatch(data['campaignId'], lease, 1, 'A', 'propose', digest(prompt), uid())
        spec = {'store': str(store.path), 'lease': dataclasses.asdict(lease), 'callId': call,
            'campaign': data['campaignId'], 'role': 'A', 'stage': 'propose', 'ledgerStage': 'propose',
            'batchNo': 1, 'quota': 1, 'promptHex': prompt.hex(), 'candidateId': data['candidateId'], 'output': str(root)}
        with patch('tools.mcp_lab.live_worker.derive', side_effect=LabError('artifact_corrupt', 'injected catalog setup failure')):
            run(spec)
        result = json.loads((root / 'call-result.json').read_bytes())
        self.assertFalse(result['success'])
        self.assertTrue(result['roleDirectoryRemoved'])
        for transport in (result['probeTransport'], result['transport']):
            self.assertTrue(transport['portClosed'])
            self.assertTrue(transport['threadStopped'])
            self.assertEqual(transport['firstHopDispatches'], 0)
            self.assertEqual(transport['releasedBodyBytes'], 0)
        self.assertEqual(list((root / 'native').glob('*.process.json')), [])
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT state FROM model_calls').fetchone()[0], 'unknown')
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE type='generation_process'").fetchone()[0], 0)
