import os
import unittest
from unittest.mock import patch

from batch_support import batch_argv, counts, create
from cli_support import Commands
from support import workspace
from tools.mcp_lab.batch_state import begin, checkpoint, end
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.store_types import uid
from dependencies import VEHICLE_CLI, requires


class RestartTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_restart_each_checkpoint_preserves_completed_work(self):
        root = workspace(self)
        for index, stage in enumerate(('freeze', 'propose-A', 'challenge-B', 'sealed',
                'execute-1-completed', 'execute', 'assess-A', 'assess-A-submit-0',
                'assess-B', 'reduce', 'report', 'end')):
            with self.subTest(stage=stage):
                folder = root / str(index)
                folder.mkdir()
                commands = Commands(folder)
                config, store = create(commands)
                with patch.dict(os.environ, {'MCP_LAB_FAULT_CHECKPOINT': stage}):
                    commands.run(*batch_argv(config, 'fault-' + stage, 2), expected=86)
                status = commands.run('status', '--campaign', config, '--json')
                before = counts(store)
                result = commands.run('resume', '--campaign', config, '--checkpoint', status['checkpointId'],
                    '--backend', 'fixture', '--max-cases', '2', '--max-batches', '1',
                    '--idempotency-key', 'recover-' + stage, '--json')
                self.assertEqual(result['state'], 'completed')
                after = counts(store)
                self.assertEqual(after['model_calls'], 4)
                self.assertEqual(after['attempts'], 2)
                if before['attempts'] == 2:
                    self.assertEqual(before['attempts'], after['attempts'])

    @requires(VEHICLE_CLI)
    def test_unknown_call_and_stale_fence_do_not_reissue(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        with store.connect() as db:
            campaign_id = db.execute('SELECT campaignId FROM campaigns').fetchone()[0]
        payload = {'backend': 'fixture', 'maxCases': 20, 'maxBatches': 1}
        batch, lease = begin(store, campaign_id, payload, 'held')
        checkpoint(store, lease, 'freeze', {'test': 'unknown dispatch negative fixture'})
        store.dispatch(campaign_id, lease, batch['batchNo'], 'A', 'propose', '1' * 64, uid())
        before = counts(store)
        blocked = commands.run(*batch_argv(config, 'unknown'), expected=6)
        self.assertEqual(blocked['error']['code'], 'billing_unknown')
        self.assertEqual(counts(store), before)
        with store.connect(transaction=True) as db:
            db.execute("UPDATE leases SET fence=fence+1 WHERE resource='batch'")
        with self.assertRaises(LabError) as rejected:
            checkpoint(store, lease, 'old-owner', {'must': 'fail'})
        self.assertEqual(rejected.exception.code, 'stale_fence')


if __name__ == '__main__':
    unittest.main()
