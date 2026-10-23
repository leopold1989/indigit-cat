import json
import unittest

from support import workspace
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.host_verify import arguments
from tools.mcp_lab.live_launch import environment
from tools.mcp_lab.native_rpc import NativeRpc
from dependencies import CODEX_CLI, requires


class HostProbeTests(unittest.TestCase):
    @requires(CODEX_CLI)
    def test_fixed_no_turn_control_probe_retains_safe_rejected_method_diagnostic(self):
        root = workspace(self)
        argv, identity = arguments()
        rpc = NativeRpc(argv + ['app-server'], root / 'stdio', environment(), lambda: None, wall_s=20)
        result = {'fixedCliSha256': identity['sha256'], 'generationRequested': False}
        try:
            with rpc:
                rpc.request('initialize', {'clientInfo': {'name': 'vehicle_lab_req029_host', 'version': '1'},
                    'capabilities': {'experimentalApi': True}})
                rpc.send({'method': 'initialized'})
                result['projectOrigin'] = rpc.request('config/read', {'cwd': str(ROOT), 'includeLayers': True})
        except LabError as error:
            result['errorCode'] = error.code
        result['process'] = rpc.receipt
        (root / 'probe-result.json').write_bytes(canonical(result))
        records = json.loads((root / 'stdio/rpc.json').read_bytes())
        methods = [item['message'] for item in records if item['direction'] == 'received' and 'method' in item['message']]
        self.assertTrue(methods)
        self.assertTrue(all(item['methodSha256'] and item['methodLength'] for item in methods))
        self.assertTrue(rpc.receipt['cleanupConfirmed'])
