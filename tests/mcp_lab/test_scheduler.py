import json
import hashlib
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from cli_support import Commands
from support import workspace
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.batch_state import load_checkpoint
from batch_support import create, counts, batch_argv, persistent_service
from dependencies import VEHICLE_CLI, requires


class SchedulerTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_complete_batch_cli_fixture_real_cpp(self):
        # Given: a frozen campaign created through the public CLI.
        commands = Commands(workspace(self))
        campaign, store = create(commands)
        # When: a finite offline batch is run through real MCP and C++.
        batch = commands.run('run-batch', '--campaign', campaign, '--backend', 'fixture',
            '--max-cases', '20', '--max-batches', '1', '--trigger', 'manual',
            '--idempotency-key', 'qa-batch-1', '--json')
        # Then: twenty independently recorded cases, never scientific approval.
        status = commands.run('status', '--campaign', campaign, '--json')
        self.assertEqual(len(status['jobs']), 20)
        self.assertEqual({j['state'] for j in status['jobs']}, {'succeeded'})
        self.assertEqual(batch['state'], 'completed')
        self.assertEqual(status['scientificStatus'], 'unvalidated')
        seals = load_checkpoint(store, batch['runId'], 'sealed')
        self.assertEqual(seals['A']['commonInputHash'], seals['B']['commonInputHash'])
        for role in ('A', 'B'):
            with store.connect() as db:
                call = db.execute('SELECT * FROM model_calls WHERE callId=?', (seals[role]['callId'],)).fetchone()
            prompt = store.path.parent / seals[role]['directory'] / 'prompt.txt'
            self.assertEqual(call['promptHash'], hashlib.sha256(prompt.read_bytes()).hexdigest())
        assess_a = load_checkpoint(store, batch['runId'], 'assess-A')
        assess_b = load_checkpoint(store, batch['runId'], 'assess-B')
        self.assertEqual(assess_a['inputBundleHash'], assess_b['inputBundleHash'])
        from tools.mcp_lab.artifact_access import published
        for job in status['jobs']:
            _, record, folder = published(store, job['jobId'])
            origin = json.loads((folder / 'generation-origin.json').read_bytes())
            self.assertEqual(record['modelCallIds'], origin['modelCallIds'])
            self.assertEqual(origin['runId'], batch['runId'])
        self.assertEqual(counts(store)['budget_ledger'], 0)
        with store.connect() as db:
            sealed_seq = db.execute("SELECT seq FROM events WHERE entityId=? AND type='checkpoint' AND json_extract(bodyJson,'$.stage')='sealed'", (batch['runId'],)).fetchone()[0]
            self.assertGreater(db.execute("SELECT min(seq) FROM events WHERE type='claimed'").fetchone()[0], sealed_seq)

    @requires(VEHICLE_CLI)
    def test_two_batches_share_backend_and_distinct_quota(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        with persistent_service(commands, config) as service:
            first = commands.run(*batch_argv(config, 'first'))
            second = commands.run(*batch_argv(config, 'second'))
            current = commands.run('status', '--campaign', config, '--json')
            self.assertEqual(current['service']['backendId'], service['backendId'])
            self.assertNotEqual(first['runId'], second['runId'])
            report = commands.run('report', '--campaign', config, '--rebuild', '--json')
            self.assertTrue(Path(report['reportFile']).is_file())
            with store.connect() as db:
                for run in (first['runId'], second['runId']):
                    self.assertEqual(db.execute("SELECT count(*) FROM events WHERE entityId=? AND type='solver_work_reserved'", (run,)).fetchone()[0], 20)
            replay = commands.run('replay', '--campaign', config, '--job-id', current['jobs'][0]['jobId'],
                '--idempotency-key', 'same-service-native', '--json')
            self.assertEqual(replay['executionStatus'], 'succeeded')
            self.assertEqual(commands.run('status', '--campaign', config, '--json')['service']['backendId'], service['backendId'])
            commands.run('stop', '--campaign', config, '--scope', 'campaign', '--wait-s', '10', '--json')
            stopped = commands.run('status', '--campaign', config, '--json')
            self.assertEqual(stopped['status'], 'stopped')
            before = counts(store)
            commands.run(*batch_argv(config, 'cannot-restart-stopped'), expected=6)
            self.assertEqual(counts(store), before)

    @requires(VEHICLE_CLI)
    def test_restart_full_resume_twice_no_dispatch(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        with patch.dict(os.environ, {'MCP_LAB_FAULT_CHECKPOINT': 'sealed'}):
            commands.run(*batch_argv(config, 'crash-before-execute'), expected=86)
        status = commands.run('status', '--campaign', config, '--json')
        checkpoint_id = status['checkpointId']
        argv = ['resume', '--campaign', config, '--checkpoint', checkpoint_id, '--backend', 'fixture',
            '--max-cases', '20', '--max-batches', '1', '--idempotency-key', 'qa-resume-1', '--json']
        first = commands.run(*argv)
        after = counts(store)
        second = commands.run(*argv)
        self.assertEqual(first['runId'], second['runId'])
        self.assertEqual(counts(store), after)
        self.assertEqual(after['model_calls'], 4)
        self.assertEqual(after['attempts'], 20)

    @requires(VEHICLE_CLI)
    def test_n1_keeps_unexecuted_blind_challenge(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        batch = commands.run(*batch_argv(config, 'n1', 1))
        bundle = load_checkpoint(store, batch['runId'], 'execute')
        self.assertEqual(bundle['executionAllocation'], {'A': 1, 'B': 0})
        self.assertEqual(len(bundle['jobs']), 1)
        self.assertEqual(len(bundle['unexecutedProposals'][0]['proposals']), 1)
        self.assertTrue(bundle['unexecutedProposals'][0]['reason'])


if __name__ == '__main__':
    unittest.main()
