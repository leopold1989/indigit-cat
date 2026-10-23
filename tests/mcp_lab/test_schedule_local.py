import json
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from batch_support import create, counts
from cli_support import Commands
from support import workspace
from tools.mcp_lab.batch_state import begin, end
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.store import Store
from dependencies import VEHICLE_CLI, require, requires


class ScheduleLocalTests(unittest.TestCase):
    def setUp(self):
        require(self, VEHICLE_CLI)
        self.commands = Commands(workspace(self))
        self.config, self.store = create(self.commands)
        with self.store.connect() as db:
            self.campaign_id = db.execute('SELECT campaignId FROM campaigns').fetchone()[0]

    def slot_key(self):
        from tools.mcp_lab import schedule_gate as gate
        epoch = gate._latest(self.store, self.campaign_id, 'schedule_epoch')
        return gate._slot_key(epoch)

    @requires(VEHICLE_CLI)
    def test_prepare_query_pause_resume_uninstall_local_gate(self):
        prepared = self.commands.run('schedule', 'prepare', '--campaign', self.config,
            '--interval-minutes', '30', '--json')
        self.assertFalse(prepared['registered'])
        self.assertTrue(prepared['requiresHostAction'])
        self.assertIsNone(prepared['automationId'])
        self.assertEqual(prepared['nativeAction'], 'create')
        self.assertEqual(prepared['desired']['intervalMinutes'], 30)
        query = self.commands.run('schedule', 'query', '--campaign', self.config, '--json')
        self.assertTrue(query['gate']['enabled'])
        self.assertIsNotNone(query['epoch'])
        self.assertFalse(query['nativeEvidence']['available'])
        before = counts(self.store)
        paused = self.commands.run('schedule', 'pause', '--campaign', self.config, '--json', expected=6)
        self.assertEqual(paused['error']['code'], 'requires_host_action')
        self.assertFalse(paused['error']['diagnostic']['gate']['enabled'])
        denied = self.commands.run('schedule', 'tick', '--campaign', self.config,
            '--backend', 'fixture', '--now', 'system', '--json', expected=6)
        self.assertEqual(denied['error']['code'], 'paused')
        self.assertEqual(counts(self.store), before)
        resumed = self.commands.run('schedule', 'resume', '--campaign', self.config, '--json', expected=6)
        self.assertTrue(resumed['error']['diagnostic']['gate']['enabled'])
        uninstalled = self.commands.run('schedule', 'uninstall', '--campaign', self.config, '--json', expected=6)
        self.assertTrue(uninstalled['error']['diagnostic']['gate']['uninstalled'])
        self.assertFalse(uninstalled['error']['diagnostic']['gate']['enabled'])
        self.assertEqual(counts(self.store), before)

    @requires(VEHICLE_CLI)
    def test_tick_skips_already_claimed_slot_without_new_work(self):
        self.commands.run('schedule', 'prepare', '--campaign', self.config, '--json')
        with self.store.connect(transaction=True) as db:
            self.store._event(db, self.campaign_id, 'schedule_slot_claimed',
                {'slotKey': self.slot_key(), 'epochId': 'fixture-epoch', 'runId': 'fixture-run', 'claimedAt': time.time()})
        before = counts(self.store)
        skipped = self.commands.run('schedule', 'tick', '--campaign', self.config,
            '--backend', 'fixture', '--now', 'system', '--json')
        self.assertEqual(skipped['state'], 'skipped_overlap')
        self.assertFalse(skipped['workStarted'])
        self.assertEqual(skipped['reason'], 'schedule_slot_already_claimed')
        self.assertEqual(counts(self.store), before)

    @requires(VEHICLE_CLI)
    def test_tick_competes_with_held_batch_lease_single_winner(self):
        self.commands.run('schedule', 'prepare', '--campaign', self.config, '--json')
        payload = {'backend': 'fixture', 'maxCases': 20, 'maxBatches': 1, 'trigger': 'manual', 'configHash': None}
        batch, lease = begin(self.store, self.campaign_id, payload, 'held-manual-parent')
        before = counts(self.store)
        overlap = self.commands.run('schedule', 'tick', '--campaign', self.config,
            '--backend', 'fixture', '--now', 'system', '--json')
        self.assertEqual(overlap['runId'], batch['runId'])
        self.assertFalse(overlap['workStarted'])
        self.assertEqual(counts(self.store), before)
        end(self.store, lease, 'completed')

    @requires(VEHICLE_CLI)
    def test_stopped_campaign_and_resume_are_not_auto_resumed(self):
        self.commands.run('schedule', 'prepare', '--campaign', self.config, '--json')
        self.commands.run('stop', '--campaign', self.config, '--scope', 'campaign', '--wait-s', '10', '--json')
        before = counts(self.store)
        denied = self.commands.run('schedule', 'tick', '--campaign', self.config,
            '--backend', 'fixture', '--now', 'system', '--json', expected=6)
        self.assertEqual(denied['error']['code'], 'paused')
        self.assertEqual(counts(self.store), before)
        resumed = self.commands.run('schedule', 'resume', '--campaign', self.config, '--json', expected=6)
        self.assertEqual(resumed['error']['code'], 'paused')

    @requires(VEHICLE_CLI)
    def test_third_model_disabled_is_enforced(self):
        self.commands.run('schedule', 'prepare', '--campaign', self.config, '--json')
        altered = json.loads((Path(self.config).parent / 'campaign.json').read_bytes())
        altered['models']['audit']['enabled'] = True
        with patch('tools.mcp_lab.schedule_gate._config', return_value=altered):
            from tools.mcp_lab.errors import LabError
            from tools.mcp_lab import schedule_gate as gate
            with self.assertRaises(LabError) as caught:
                gate.tick(self.store, self.campaign_id, 'fixture')
            self.assertEqual(caught.exception.code, 'isolation_failed')

    @requires(VEHICLE_CLI)
    def test_accept_receipt_rejects_malformed_and_hash_mismatch(self):
        prepared = self.commands.run('schedule', 'prepare', '--campaign', self.config, '--json')
        missing = self.commands.root / 'receipt-missing.json'
        missing.write_bytes(canonical({'automationId': 'x'}))
        bad = self.commands.run('schedule', 'accept-receipt', '--campaign', self.config,
            '--receipt', str(missing), '--json', expected=2)
        self.assertEqual(bad['error']['code'], 'config_invalid')
        mismatched = self.commands.root / 'receipt-mismatch.json'
        mismatched.write_bytes(canonical({'automationId': 'vehicle-mcp-lab-' + self.campaign_id,
            'action': 'create', 'status': 'ACTIVE', 'promptHash': '0' * 64,
            'policyHash': prepared['desired']['policyHash']}))
        clash = self.commands.run('schedule', 'accept-receipt', '--campaign', self.config,
            '--receipt', str(mismatched), '--json', expected=6)
        self.assertEqual(clash['error']['code'], 'identity_mismatch')

    @requires(VEHICLE_CLI)
    def test_accept_receipt_stores_valid_fixture_receipt_as_fixture(self):
        prepared = self.commands.run('schedule', 'prepare', '--campaign', self.config, '--json')
        receipt = self.commands.root / 'receipt-fixture.json'
        receipt.write_bytes(canonical({'automationId': 'vehicle-mcp-lab-' + self.campaign_id,
            'action': 'create', 'status': 'ACTIVE', 'name': prepared['desired']['name'],
            'promptHash': prepared['desired']['promptHash'], 'policyHash': prepared['desired']['policyHash'],
            'targetThreadId': 'fixture-thread', 'hostVersion': 'fixture', 'firstTrigger': time.time(),
            'generationId': prepared['nativeApplication']['generationId'],
            'operationId': prepared['nativeApplication']['operationId'],
            'fixture': True}))
        accepted = self.commands.run('schedule', 'accept-receipt', '--campaign', self.config,
            '--receipt', str(receipt), '--json')
        self.assertFalse(accepted['registered'])
        self.assertFalse(accepted['hostApplied'])
        self.assertEqual(accepted['basisType'], 'fixture_receipt')
        self.assertFalse(accepted['verified'])
        with self.store.connect() as db:
            body = json.loads(db.execute("SELECT bodyJson FROM schedule_receipts").fetchone()[0])
        self.assertTrue(body['fixture'])


if __name__ == '__main__':
    unittest.main()
