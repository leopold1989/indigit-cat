import json
import subprocess
import sys
import unittest
from pathlib import Path

import anyio

from cli_support import Commands, cli_server
from support import workspace
from tcp_wire import Wire, official
from test_runner import change
from test_sources import fixture
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.files import sha256
from tools.mcp_lab.qa import Evidence
from tools.mcp_lab.store import Store
from tools.mcp_lab.store_types import uid
from dependencies import VEHICLE_CLI, requires


class CliTests(unittest.TestCase):
    def create(self, commands):
        return commands.run('campaign', 'create', '--from', str(ROOT / 'tools/mcp_lab/examples/fixture-campaign.json'),
                            '--name', 'isolated CLI software QA, NOT scientific evidence', '--json')

    @requires(VEHICLE_CLI)
    def test_local_approval_run_pending_and_bounded_replay(self):
        root = workspace(self)
        commands = Commands(root)
        created = self.create(commands)
        config = created['campaignFile']
        store = Store(Path(config).parent / 'state.sqlite')
        (root / 'campaign-location.json').write_bytes(canonical(created))
        data, _, catalog, digest = fixture(root / 'isolated-source-fixture')
        data['campaignId'] = created['campaignId']
        change(data, durationS=.02)
        path = root / 'scenario.json'
        path.write_bytes(canonical(data))
        denied = commands.run('submit-case', '--campaign', config, '--input', str(path), '--idempotency-key', 'source', '--json', expected=2)
        self.assertEqual(denied['error']['code'], 'schema_invalid')
        denied = commands.run('source-approve', '--campaign', config, '--catalog', str(catalog), '--sha256', '0' * 64, '--json', expected=7)
        self.assertEqual(denied['error']['code'], 'artifact_corrupt')
        approved = commands.run('source-approve', '--campaign', config, '--catalog', str(catalog), '--sha256', digest, '--json')
        self.assertEqual(approved['sha256'], digest)
        submitted = commands.run('submit-case', '--campaign', config, '--input', str(path), '--idempotency-key', 'source', '--json')
        duplicate = commands.run('submit-case', '--campaign', config, '--input', str(path), '--idempotency-key', 'source', '--json')
        self.assertEqual(submitted['jobId'], duplicate['jobId'])
        self.assertTrue(duplicate['deduplicated'])
        commands.run('run-pending', '--campaign', config, '--json')
        status = commands.run('status', '--campaign', config, '--job-id', submitted['jobId'], '--json')
        self.assertEqual(status['executionStatus'], 'succeeded')
        self.assertEqual(status['recordingStatus'], 'complete')
        self.assertTrue(status['artifactIds'])
        originals = {str(p): sha256(p) for p in store.path.parent.joinpath('cases').rglob('*') if p.is_file()}
        replay = commands.run('replay', '--campaign', config, '--job-id', submitted['jobId'], '--idempotency-key', 'native-new', '--json')
        repeated = commands.run('replay', '--campaign', config, '--job-id', submitted['jobId'], '--idempotency-key', 'native-new', '--json')
        self.assertNotEqual(replay['jobId'], submitted['jobId'])
        self.assertEqual(replay['jobId'], repeated['jobId'])
        self.assertTrue(repeated['deduplicated'])
        self.assertEqual(replay['executionStatus'], 'succeeded')
        self.assertEqual({name: sha256(Path(name)) for name in originals}, originals)
        forged = json.loads(path.read_bytes())
        forged['sourceBasis'][-1]['rawSha256'] = '0' * 64
        forged['caseId'] = uid()
        path = root / 'forged.json'
        path.write_bytes(canonical(forged))
        denied = commands.run('submit-case', '--campaign', config, '--input', str(path), '--idempotency-key', 'forged', '--json', expected=2)
        self.assertEqual(denied['error']['code'], 'schema_invalid')
        self.assert_store_clean(root, store)

    def assert_store_clean(self, root, store):
        with store.connect() as db:
            facts = {'integrity': db.execute('PRAGMA integrity_check').fetchone()[0],
                     'running': db.execute("SELECT count(*) FROM attempts WHERE state='running'").fetchone()[0],
                     'ownedLeases': db.execute('SELECT count(*) FROM leases WHERE ownerId IS NOT NULL').fetchone()[0],
                     'modelCalls': db.execute('SELECT count(*) FROM model_calls').fetchone()[0]}
        self.assertEqual(facts, {'integrity': 'ok', 'running': 0, 'ownedLeases': 0, 'modelCalls': 0})
        (root / 'database-cleanup.json').write_bytes(canonical(facts))

    @requires(VEHICLE_CLI)
    def test_foreground_cli_real_http_and_single_backend(self):
        root = workspace(self)
        commands = Commands(root)
        created = self.create(commands)
        config = created['campaignFile']
        other = self.create(commands)['campaignFile']
        (root / 'campaign-location.json').write_bytes(canonical(created))
        issued = commands.run('issue-token', '--campaign', config, '--role', 'operator', '--json')
        credential = Path(issued['credentialFile'])
        token = json.loads(credential.read_bytes())['token']
        self.assertFalse(issued['tokenPrinted'])
        self.assertNotIn(token, canonical(issued).decode())
        wire = Wire(root / 'cli-http-wire.json')
        store = Store(Path(config).parent / 'state.sqlite')
        try:
            with cli_server(commands, config, str(credential)) as url:
                async def exercise():
                    async with official(wire, url, token) as (client, _):
                        caps = (await client.call_tool('capabilities', {})).structured_content['result']
                        self.assertEqual(caps['activeCampaignId'], created['campaignId'])
                        commands.run('run-pending', '--campaign', config, '--json', expected=5)
                        rejected = commands.run('run-pending', '--campaign', other, '--json', expected=5)
                        self.assertEqual(rejected['error']['code'], 'backend_campaign_mismatch')
                        from tools.mcp_lab.examples_build import scenario
                        data = change(scenario(), durationS=.02)
                        data['campaignId'] = created['campaignId']
                        response = await client.call_tool('submit_case', {'campaignId': created['campaignId'], 'scenario': data, 'idempotencyKey': 'cli-http'})
                        submitted = response.structured_content['result']
                        original = await self.wait_job(client, submitted['jobId'])
                        local = commands.run('status', '--campaign', config, '--job-id', submitted['jobId'], '--json')
                        self.assertEqual({k: v for k, v in local.items() if k != 'ok'}, original)
                        reused = commands.run('replay', '--campaign', config, '--job-id', submitted['jobId'], '--idempotency-key', 'busy', '--json')
                        self.assertEqual(reused['executionStatus'], 'succeeded')
                        self.assertEqual(caps['backendId'], commands.run('status', '--campaign', config, '--json')['service']['backendId'])
                        replayed = (await client.call_tool('replay_case', {'jobId': submitted['jobId'], 'idempotencyKey': 'cli-http-replay'})).structured_content['result']
                        self.assertNotEqual(replayed['jobId'], submitted['jobId'])
                        await self.wait_job(client, replayed['jobId'])
                        (root / 'http-results.json').write_bytes(canonical({'submitted': submitted, 'replay': replayed}))
                anyio.run(exercise)
            commands.run('run-pending', '--campaign', config, '--json')
            denied = commands.run('serve', '--campaign', config, '--host', '0.0.0.0', '--token-file', str(credential), '--json', expected=2)
            self.assertIn('invalid choice', denied['stderr'])
        finally:
            wire.save({'operator': token})
            credential.unlink()
            credential.parent.rmdir()
        self.assert_store_clean(root, store)

    async def wait_job(self, client, job_id):
        with anyio.fail_after(30):
            while True:
                result = (await client.call_tool('get_job', {'jobId': job_id})).structured_content['result']
                if result['stage'] == 'terminal':
                    self.assertEqual(result['executionStatus'], 'succeeded', result)
                    return result
                await anyio.sleep(.05)

    def test_qa_timeout_is_explicit_failure_with_receipt(self):
        root = workspace(self)
        evidence = Evidence(root / 'timeout')
        with self.assertRaises(subprocess.TimeoutExpired):
            evidence.run('bounded', [sys._base_executable, '-c', 'import time;time.sleep(5)'], timeout_s=.1)
        receipt = json.loads((evidence.path / 'bounded.command.json').read_bytes())
        self.assertTrue(receipt['timedOut'])
        self.assertIsNone(receipt['exitCode'])
