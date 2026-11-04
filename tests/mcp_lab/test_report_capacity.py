import errno
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.mcp_lab import report
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError


class ReportCapacityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.campaign = self.root / 'campaign.db'
        self.campaign.write_bytes(b'campaign')
        self.store = SimpleNamespace(path=self.campaign)
        self.body = {
            'asOf': {'eventSeq': 0, 'kind': 'quiescent', 'campaignStatus': 'ready'},
            'campaign': {'reason': None},
            'execution': {'jobs': [], 'bundles': []},
            'models': {'logicalFixtureCalls': 0, 'externalDispatchIntents': 0},
            'stopsAndDiscoveries': [],
        }
        self.report_id = 'capacity-test'
        self.timestamp = '2026-11-04T00:00:00Z'
        self.raw = canonical({'reportId': self.report_id, 'generatedAt': self.timestamp,
                              'factsHash': report.request_hash(self.body), 'facts': self.body})
        self.limit = 2147483648

    def rebuild(self, store=None):
        with patch.object(report, 'facts', return_value=self.body), \
                patch.object(report, 'uid', return_value=self.report_id), \
                patch.object(report, 'utc', return_value=self.timestamp):
            return report.rebuild(store or self.store, 'campaign-id')

    def reported_size(self, size):
        real_stat = os.stat

        def stat(path, *args, **kwargs):
            result = real_stat(path, *args, **kwargs)
            if Path(path) == self.campaign:
                values = list(result)
                values[6] = size
                return os.stat_result(values)
            return result

        return patch('os.stat', side_effect=stat)

    def test_exact_capacity_allows_report_and_preserves_its_evidence(self):
        with self.reported_size(self.limit - 3 * len(self.raw)):
            result = self.rebuild()
        self.assertEqual(Path(result['reportFile']).read_bytes(), self.raw)
        self.assertEqual(result['scientificStatus'], 'unvalidated')
        self.assertEqual(self.campaign.read_bytes(), b'campaign')
        report.verify_report(self.store, result)

    def test_one_byte_over_capacity_rejects_before_publication(self):
        with self.reported_size(self.limit - 3 * len(self.raw) + 1):
            with self.assertRaises(LabError) as caught:
                self.rebuild()
        self.assertEqual(caught.exception.code, 'resource_exhausted')
        self.assertEqual(self.campaign.read_bytes(), b'campaign')
        self.assertFalse((self.root / 'reports').exists())

    def test_missing_campaign_root_cannot_create_a_report(self):
        missing = self.root / 'missing'
        with self.assertRaises(LabError) as caught:
            self.rebuild(SimpleNamespace(path=missing / 'campaign.db'))
        self.assertEqual(caught.exception.code, 'resource_exhausted')
        self.assertFalse(missing.exists())

    def test_unreadable_directory_does_not_publish_a_report(self):
        denied = self.root / 'denied'
        denied.mkdir()
        real_scandir = os.scandir

        def scan(path):
            if Path(path) == denied:
                raise PermissionError(errno.EACCES, 'denied', str(path))
            return real_scandir(path)

        with patch('os.scandir', side_effect=scan):
            with self.assertRaises(PermissionError):
                self.rebuild()
        self.assertFalse((self.root / 'reports').exists())


if __name__ == '__main__':
    unittest.main()
