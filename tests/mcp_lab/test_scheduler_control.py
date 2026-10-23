import json
import unittest
from pathlib import Path

import anyio

from batch_support import create, batch_argv, counts, persistent_service
from cli_support import Commands
from support import workspace
from tcp_wire import observed_native
from test_runner import change
from tools.mcp_lab.batch_state import begin, end
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.examples_build import scenario
from dependencies import VEHICLE_CLI, requires


class ControlTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_status_running_stop_job_confirms_cancelled_then_service_stops(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        with persistent_service(commands, config):
            data = change(scenario('extended', 'combustion'), durationS=60, stepS=.0005)
            with store.connect() as db:
                data['campaignId'] = db.execute('SELECT campaignId FROM campaigns').fetchone()[0]
            path = commands.root / 'long-native-case.json'
            path.write_bytes(canonical(data))
            submitted = commands.run('submit-case', '--campaign', config, '--input', str(path),
                '--idempotency-key', 'cancel-native', '--json')
            anyio.run(observed_native, store, submitted['jobId'])
            running = commands.run('status', '--campaign', config, '--job-id', submitted['jobId'], '--json')
            self.assertEqual(running['executionStatus'], 'running')
            stopped = commands.run('stop', '--campaign', config, '--scope', 'job', '--job-id', submitted['jobId'],
                '--wait-s', '10', '--json')
            self.assertTrue(stopped['terminalConfirmed'])
            final = commands.run('status', '--campaign', config, '--job-id', submitted['jobId'], '--json')
            self.assertEqual(final['executionStatus'], 'cancelled')
            self.assertEqual(final['recordingStatus'], 'partial')

    @requires(VEHICLE_CLI)
    def test_overlap_conflict_and_live_gate_start_no_work(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        with store.connect() as db:
            campaign_id = db.execute('SELECT campaignId FROM campaigns').fetchone()[0]
        payload = {'backend': 'fixture', 'maxCases': 20, 'maxBatches': 1}
        batch, lease = begin(store, campaign_id, payload, 'held-parent')
        before = counts(store)
        overlap = commands.run(*batch_argv(config, 'overlap'))
        self.assertEqual(overlap['runId'], batch['runId'])
        self.assertFalse(overlap['workStarted'])
        self.assertEqual(counts(store), before)
        end(store, lease, 'completed')
        live = batch_argv(config, 'live-denied')
        live[live.index('fixture')] = 'live'
        denied = commands.run(*live, expected=6)
        self.assertEqual(denied['error']['code'], 'isolation_failed')
        self.assertEqual(counts(store), before)

    @requires(VEHICLE_CLI)
    def test_three_no_new_batches_pause_and_tick_cannot_clear(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        for index in range(3):
            commands.run(*batch_argv(config, 'no-new-' + str(index), 1))
        status = commands.run('status', '--campaign', config, '--json')
        self.assertEqual(status['status'], 'paused')
        self.assertEqual(status['reason'], 'no_new_failure')
        before = counts(store)
        denied = commands.run(*batch_argv(config, 'ordinary-does-not-resume', 1), expected=6)
        self.assertEqual(denied['error']['code'], 'paused')
        self.assertEqual(counts(store), before)


if __name__ == '__main__':
    unittest.main()
