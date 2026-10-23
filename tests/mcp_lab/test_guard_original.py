import json
import sys
import unittest

from support import workspace
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.guard_evidence import freeze_inputs
from tools.mcp_lab.native_process import run_managed
from dependencies import VEHICLE_CLI, requires


class OriginalMetadataTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_original_gateway_health_and_login_metadata_without_generation(self):
        root = workspace(self)
        freeze_inputs(root)
        code = f"import sys;sys.path.insert(0,{str(ROOT)!r});from pathlib import Path;from tools.mcp_lab.guard_original import observe;observe(Path(sys.argv[1]))"
        receipt = run_managed([sys.executable, '-c', code, str(root)], root, 'metadata-root', lambda _: None, lambda: None, wall_s=45)
        self.assertTrue(receipt['complete'])
        data = json.loads((root / 'original-metadata.json').read_bytes())
        self.assertEqual(data['healthStatus'], 200)
        self.assertEqual(data['generationDispatches'], 0)
        self.assertEqual(data['listenerBefore'], data['listenerAfter'])
        self.assertTrue(data['login']['chatgpt'])
