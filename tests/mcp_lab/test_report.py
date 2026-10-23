import json
import unittest
from pathlib import Path

from batch_support import create, batch_argv
from cli_support import Commands
from support import workspace
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.files import sha256
from dependencies import VEHICLE_CLI, requires


class ReportTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_rebuild_equivalent_facts_and_rejects_missing_or_forged(self):
        commands = Commands(workspace(self))
        config, store = create(commands)
        commands.run(*batch_argv(config, 'report-fixture', 2))
        first = commands.run('report', '--campaign', config, '--rebuild', '--json')
        second = commands.run('report', '--campaign', config, '--rebuild', '--json')
        a = json.loads(Path(first['reportFile']).read_bytes())
        b = json.loads(Path(second['reportFile']).read_bytes())
        self.assertEqual(a['facts'], b['facts'])
        self.assertEqual(a['facts']['models']['logicalFixtureCalls'], 4)
        self.assertEqual(a['facts']['models']['externalProviderCalls'], 0)
        self.assertIsNone(a['facts']['models']['usage'])
        jobs = a['facts']['execution']['jobs']
        not_applicable = [check for job in jobs for check in job['qualityResults'] if check['status'] == 'not_applicable']
        self.assertTrue(not_applicable)
        self.assertTrue(all(check['normalizedError'] is None for check in not_applicable))
        root = store.path.parent / 'cases' / jobs[0]['caseId'] / jobs[0]['attempts'][0]['attemptId']
        csv = root / 'trajectory.csv'
        original = csv.read_bytes()
        csv.write_bytes(original + b'forged')
        (commands.root / 'corrupt-trajectory.csv').write_bytes(csv.read_bytes())
        rejected = commands.run('report', '--campaign', config, '--rebuild', '--json', expected=7)
        self.assertEqual(rejected['error']['code'], 'artifact_corrupt')
        csv.write_bytes(original)
        record_file = root / 'record.json'
        original = record_file.read_bytes()
        record = json.loads(original)
        record['scientificStatus'] = 'pass'
        record_file.write_bytes(canonical(record))
        with store.connect(transaction=True) as db:
            db.execute('UPDATE jobs SET recordHash=? WHERE jobId=?', (sha256(record_file), jobs[0]['jobId']))
        rejected = commands.run('report', '--campaign', config, '--rebuild', '--json', expected=7)
        self.assertEqual(rejected['error']['code'], 'artifact_corrupt')


if __name__ == '__main__':
    unittest.main()
