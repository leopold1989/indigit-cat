import unittest
from unittest.mock import patch

import anyio

from support import workspace
from tools.mcp_lab.client import connected
from tools.mcp_lab.errors import LabError


class DescriptorTests(unittest.TestCase):
    def test_rejects_bad_url_before_credential_read_or_http(self):
        root = workspace(self)
        descriptor = {'port': 8765, 'url': 'http://127.0.0.1:8765/mcp',
            '_campaignDirectory': str(root.resolve()), 'credentialFiles': [], 'campaignId': 'unused'}
        invalid = ['https://127.0.0.1:8765/mcp', 'http://localhost:8765/mcp',
            'http://user@127.0.0.1:8765/mcp', 'http://127.0.0.1:8765/other',
            'http://127.0.0.1:8765/mcp?x=1', 'http://127.0.0.1:8765/mcp#fragment']
        async def exercise(data):
            async with connected(data, 'operator'):
                self.fail('invalid descriptor connected')
        with patch('pathlib.Path.read_bytes') as reads, patch('httpx2.AsyncClient') as sends:
            for url in invalid:
                with self.subTest(url=url), self.assertRaises(LabError):
                    anyio.run(exercise, descriptor | {'url': url})
            self.assertEqual(reads.call_count, 0)
            self.assertEqual(sends.call_count, 0)

    def test_rejects_outside_credential_before_read_or_http(self):
        root = workspace(self)
        outside = root / 'outside' / '00000000-0000-4000-8000-000000000029.json'
        descriptor = {'port': 8765, 'url': 'http://127.0.0.1:8765/mcp',
            '_campaignDirectory': str(root.resolve()), 'credentialFiles': [str(outside)], 'campaignId': 'unused'}
        async def exercise():
            async with connected(descriptor, 'operator'):
                self.fail('outside credential was accepted')
        with patch('pathlib.Path.read_bytes') as reads, patch('httpx2.AsyncClient') as sends:
            with self.assertRaises(LabError):
                anyio.run(exercise)
            self.assertEqual(reads.call_count, 0)
            self.assertEqual(sends.call_count, 0)
