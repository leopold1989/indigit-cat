import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from batch_support import create, batch_argv, counts
from cli_support import Commands
from support import workspace
from tools.mcp_lab.contracts import canonical
from dependencies import VEHICLE_CLI, requires


class BatchRequestTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_same_key_rejects_changed_limits_and_frozen_content(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        commands.run(*batch_argv(config, 'fixed', 1))
        before = counts(store)
        for n in (2, 3):
            denied = commands.run(*batch_argv(config, 'fixed', n), expected=5)
            self.assertEqual(denied['error']['code'], 'idempotency_conflict')
        changed = batch_argv(config, 'fixed', 1)
        changed[changed.index('--max-batches') + 1] = '2'
        commands.run(*changed, expected=5)
        path = Path(config)
        original = path.read_bytes()
        mutated = json.loads(original)
        mutated['purpose'] = 'changed frozen input must not deduplicate as success'
        try:
            path.write_bytes(canonical(mutated))
            (commands.root / 'mutated-campaign.json').write_bytes(path.read_bytes())
            denied = commands.run(*batch_argv(config, 'fixed', 1), expected=5)
            self.assertEqual(denied['error']['code'], 'idempotency_conflict')
        finally:
            path.write_bytes(original)
        self.assertEqual(counts(store), before)
        two = batch_argv(config, 'finite-two', 1)
        two[two.index('--max-batches') + 1] = '2'
        result = commands.run(*two)
        self.assertEqual(len(result['batches']), 2)
        after = counts(store)
        repeated = commands.run(*two)
        self.assertEqual([item['runId'] for item in result['batches']], [item['runId'] for item in repeated['batches']])
        self.assertEqual(counts(store), after)

    @requires(VEHICLE_CLI)
    def test_restart_latest_is_selected_once_for_repeated_resume_key(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        with patch.dict(os.environ, {'MCP_LAB_FAULT_CHECKPOINT': 'propose-A'}):
            commands.run(*batch_argv(config, 'latest-fault', 1), expected=86)
        argv = ['resume', '--campaign', config, '--checkpoint', 'latest', '--backend', 'fixture',
            '--max-cases', '1', '--max-batches', '1', '--idempotency-key', 'fixed-latest', '--json']
        first = commands.run(*argv)
        before = counts(store)
        second = commands.run(*argv)
        self.assertEqual(first['runId'], second['runId'])
        self.assertEqual(counts(store), before)
