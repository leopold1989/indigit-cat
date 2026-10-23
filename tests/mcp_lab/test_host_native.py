import json
import unittest
from pathlib import Path

from cli_support import Commands
from support import workspace
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from dependencies import CODEX_CLI, VEHICLE_CLI, requires


class HostNativeTests(unittest.TestCase):
    @requires(CODEX_CLI, VEHICLE_CLI)
    def test_real_fixed_codex_project_config_stdio_tools_cpp_and_replay(self):
        root = workspace(self)
        commands = Commands(root)
        created = commands.run('campaign', 'create', '--from',
            str(ROOT / 'tools/mcp_lab/examples/fixture-campaign.json'),
            '--name', 'G005 direct native MCP control only; real C++ assumed exploration; unvalidated', '--json')
        config = created['campaignFile']
        (root / 'campaign.json').write_bytes(canonical(created))
        configured = commands.run('host', 'configure', '--campaign', config, '--host', 'codex', '--json')
        try:
            result = commands.run('host', 'verify', '--campaign', config, '--host', 'codex', '--json')
            self.assertTrue(result['verified'])
            self.assertEqual(result['completed']['executionStatus'], 'succeeded')
            self.assertEqual(result['replayed']['executionStatus'], 'succeeded')
            self.assertEqual(result['modelTurnsRequested'], 0)
            self.assertIsNone(result['cloudPhysicalSends'])
            self.assertEqual(len(result['exactTools']), 7)
            receipt = json.loads((Path(result['directory']) / 'stdio/app-server.process.json').read_bytes())
            self.assertTrue(receipt['complete'])
            self.assertTrue(receipt['cleanupConfirmed'])
            (root / 'host-proof.json').write_bytes(canonical(result))
        finally:
            restored = commands.run('host', 'restore', '--campaign', config, '--host', 'codex', '--json')
            self.assertTrue(restored['restored'])
            self.assertEqual((ROOT / '.codex/config.toml').exists(), configured['originalExisted'])
