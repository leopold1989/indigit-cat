import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from batch_support import batch_argv, counts, create
from cli_support import Commands
from support import workspace
from tools.mcp_lab.batch_state import begin, load_checkpoint
from tools.mcp_lab.errors import LabError
from dependencies import VEHICLE_CLI, requires


class PublicationTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_completed_cli_exposes_as_of_report_and_terminal_rebuild(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        batch = commands.run(*batch_argv(config, 'publication', 2))
        self.assertEqual(batch['state'], 'completed')
        self.assertIn('report', batch)
        receipt = batch['report']
        snapshot = json.loads(Path(receipt['reportFile']).read_bytes())['facts']
        self.assertEqual(receipt['asOf'], snapshot['asOf'])
        self.assertEqual(snapshot['asOf']['kind'], 'in_progress')
        self.assertEqual(snapshot['asOf']['campaignStatus'], 'running')
        self.assertEqual(snapshot['asOf']['batchStates'][batch['runId']], 'running')
        self.assertFalse(any(item['entityId'] == batch['runId'] and item['type'] == 'batch_completed'
            for item in snapshot['stopsAndDiscoveries']))
        self.assertIn('in_progress', Path(receipt['markdownFile']).read_text())
        rebuilt = commands.run(*receipt['rebuildArgv'][3:])
        terminal = json.loads(Path(rebuilt['reportFile']).read_bytes())['facts']
        self.assertEqual(terminal['asOf']['kind'], 'quiescent')
        self.assertEqual(terminal['asOf']['campaignStatus'], 'ready')
        self.assertEqual(terminal['asOf']['batchStates'][batch['runId']], 'completed')
        self.assertGreater(terminal['asOf']['eventSeq'], snapshot['asOf']['eventSeq'])
        duplicate = commands.run(*batch_argv(config, 'publication', 2))
        self.assertEqual(duplicate['report'], receipt)

    @requires(VEHICLE_CLI)
    def test_resume_cannot_change_frozen_fixture_backend(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        with patch.dict(os.environ, {'MCP_LAB_FAULT_CHECKPOINT': 'sealed'}):
            commands.run(*batch_argv(config, 'backend-freeze', 1), expected=86)
        status = commands.run('status', '--campaign', config, '--json')
        before = counts(store)
        with self.assertRaises(LabError) as denied:
            begin(store, status['campaignId'], {'backend': 'live', 'maxCases': 1, 'maxBatches': 1},
                'changed-backend', status['checkpointId'])
        self.assertEqual(denied.exception.code, 'idempotency_conflict')
        self.assertEqual(counts(store), before)
        with store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM operations WHERE idempotencyKey='changed-backend'").fetchone()[0], 0)
        argv = ['resume', '--campaign', config, '--checkpoint', status['checkpointId'],
            '--backend', 'fixture', '--max-cases', '1', '--max-batches', '1',
            '--idempotency-key', 'original-backend', '--json']
        recovered = commands.run(*argv)
        self.assertEqual(recovered['state'], 'completed')
        receipt = load_checkpoint(store, recovered['runId'], 'propose-A')
        prompt = store.path.parent / receipt['directory'] / 'prompt.txt'
        original = prompt.read_bytes()
        before = counts(store)
        try:
            prompt.write_bytes(original + b'changed original')
            (commands.root / 'tampered-prompt.txt').write_bytes(prompt.read_bytes())
            corrupt = commands.run(*argv, expected=7)
            self.assertEqual(corrupt['error']['code'], 'artifact_corrupt')
        finally:
            prompt.write_bytes(original)
        self.assertEqual(counts(store), before)


if __name__ == '__main__':
    unittest.main()
