"""R1/R3 use only synthetic imported receipts and a temporary SQLite store."""
import copy
import json
import unittest
from unittest.mock import patch

from support import prepared
from tools.mcp_lab import schedule_gate as gate
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError


class Task006ScheduleTests(unittest.TestCase):
    def setUp(self):
        clock = patch('tools.mcp_lab.schedule_gate._now', return_value=1800.0)
        clock.start()
        self.addCleanup(clock.stop)
        self.root, self.store, self.campaign_id = prepared(self)
        with self.store.connect() as db:
            config = json.loads(db.execute('SELECT configJson FROM campaigns').fetchone()[0])
        (self.root / 'campaign.json').write_bytes(canonical(config))
        self.prepared = gate.prepare(self.store, self.campaign_id, 30)

    def receipt(self, action='create', fixture=False):
        state = gate._gate(self.store, self.campaign_id)
        desired = gate._latest(self.store, self.campaign_id, 'schedule_desired')
        return {'automationId': 'synthetic-imported-host-item', 'action': action,
            'status': {'create': 'ACTIVE', 'resume': 'ACTIVE', 'pause': 'PAUSED', 'uninstall': 'INACTIVE'}[action],
            'name': desired['name'], 'promptHash': desired['promptHash'], 'policyHash': desired['policyHash'],
            'desired': desired, 'generationId': state.get('generationId'), 'operationId': state.get('operationId'),
            'targetThreadId': 'synthetic-target-thread', 'hostVersion': 'synthetic-host-version',
            'hostOperation': {'id': state.get('operationId'), 'action': action,
                              'automationId': 'synthetic-imported-host-item', 'targetThreadId': 'synthetic-target-thread'},
            'firstTrigger': 1800.0, 'fixture': fixture}

    def accept(self, receipt):
        path = self.root / 'receipt.json'
        path.write_bytes(canonical(receipt))
        return gate.accept_receipt(self.store, self.campaign_id, path)

    def snapshot(self):
        with self.store.connect() as db:
            return (db.execute('SELECT count(*) FROM events').fetchone()[0],
                    db.execute('SELECT count(*) FROM schedule_receipts').fetchone()[0],
                    gate._latest_in_db(db, self.campaign_id, 'schedule_gate'),
                    gate._latest_in_db(db, self.campaign_id, 'schedule_epoch'))

    def test_r1_identical_receipt_replay_returns_original_without_epoch_or_slot_changes(self):
        receipt = self.receipt()
        first = self.accept(receipt)
        before = self.snapshot()
        self.assertEqual(first['epochId'], before[3]['epochId'])
        slot = gate._slot_key(before[3])
        self.assertEqual(self.accept(receipt), first)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(gate._slot_key(self.snapshot()[3]), slot)

    def test_r1_old_create_replay_cannot_reopen_pause_or_uninstall(self):
        receipt = self.receipt()
        first = self.accept(receipt)
        for action in ('pause', 'uninstall'):
            getattr(gate, action)(self.store, self.campaign_id)
            before = self.snapshot()
            self.assertEqual(self.accept(receipt), first)
            self.assertEqual(self.snapshot(), before)
            self.assertFalse(gate.query(self.store, self.campaign_id)['gate']['enabled'])

    def test_r1_old_unaccepted_create_and_wrong_generation_are_rejected(self):
        stale = self.receipt()
        gate.pause(self.store, self.campaign_id)
        with self.assertRaises(LabError):
            self.accept(stale)
        gate.prepare(self.store, self.campaign_id, 30)
        with self.assertRaises(LabError):
            self.accept(stale)
        fresh = self.receipt()
        for field in ('operationId', 'generationId'):
            bad = copy.deepcopy(fresh)
            bad[field] = 'different-operation'
            with self.subTest(field=field), self.assertRaises(LabError):
                self.accept(bad)
        self.assertTrue(self.accept(fresh)['hostApplied'])

    def test_r1_receipts_are_bound_to_automation_and_pending_action(self):
        self.accept(self.receipt())
        for action in ('pause', 'resume', 'uninstall'):
            getattr(gate, action)(self.store, self.campaign_id)
            receipt = self.receipt(action)
            wrong = copy.deepcopy(receipt)
            wrong['automationId'] = 'different-automation'
            wrong['hostOperation']['automationId'] = wrong['automationId']
            with self.assertRaises(LabError):
                self.accept(wrong)
            result = self.accept(receipt)
            self.assertEqual(result['action'], action)
            state = gate.query(self.store, self.campaign_id)
            self.assertEqual(state['registered'], action != 'uninstall')
            self.assertEqual(state['gate']['enabled'], action == 'resume')

    def test_r3_fixture_does_not_promote_or_mutate_real_gate(self):
        receipt = self.receipt(fixture=True)
        before = self.snapshot()
        accepted = self.accept(receipt)
        self.assertFalse(accepted['hostApplied'])
        self.assertFalse(accepted['registered'])
        state = gate.query(self.store, self.campaign_id)
        self.assertFalse(state['hostApplied'])
        self.assertFalse(state['registered'])
        self.assertEqual(state['gate'], before[2])
        self.assertEqual(state['epoch'], before[3])
        self.assertEqual(state['nativeEvidence']['basisType'], 'fixture_receipt')
        self.assertFalse(state['nativeEvidence']['verified'])
        self.assertFalse(state['nativeEvidence']['available'])
        replay_before = self.snapshot()
        self.assertEqual(self.accept(receipt), accepted)
        self.assertEqual(self.snapshot(), replay_before)

    def test_r3_import_requires_complete_desired_target_and_host_operation(self):
        receipt = self.receipt()
        for field in ('name', 'promptHash', 'policyHash', 'desired', 'targetThreadId', 'hostVersion', 'hostOperation'):
            bad = copy.deepcopy(receipt)
            del bad[field]
            with self.subTest(field=field), self.assertRaises(LabError):
                self.accept(bad)
        for field in ('targetThreadId', 'id', 'action', 'automationId'):
            bad = copy.deepcopy(receipt)
            bad['hostOperation'][field] = 'mismatch'
            with self.subTest(host_field=field), self.assertRaises(LabError):
                self.accept(bad)
        bad = copy.deepcopy(receipt)
        bad['desired']['cwd'] = 'different-worktree'
        with self.assertRaises(LabError):
            self.accept(bad)

    def test_r3_import_retains_raw_bytes_and_discloses_unverified_provenance(self):
        raw = json.dumps(self.receipt(), indent=2).encode()
        path = self.root / 'original.json'
        path.write_bytes(raw)
        self.assertTrue(gate.accept_receipt(self.store, self.campaign_id, path)['hostApplied'])
        with self.store.connect() as db:
            stored = db.execute('SELECT bodyJson FROM schedule_receipts').fetchone()[0]
        self.assertEqual(bytes(stored), raw)
        state = gate.query(self.store, self.campaign_id)
        self.assertTrue(state['registered'])
        self.assertEqual(state['nativeEvidence']['basisType'], 'imported_host_receipt')
        self.assertFalse(state['nativeEvidence']['verified'])

    def test_r3_malformed_and_nonfinite_receipts_fail_without_state_changes(self):
        for value in ([], None, {'automationId': 'x'}, {**self.receipt(), 'firstTrigger': True},
                      {**self.receipt(), 'fixture': 'false'}):
            before = self.snapshot()
            with self.subTest(value=value), self.assertRaises(LabError):
                self.accept(value)
            self.assertEqual(self.snapshot(), before)
