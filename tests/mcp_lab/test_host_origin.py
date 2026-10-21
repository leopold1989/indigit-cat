import copy
import json
import sys
import unittest

from support import workspace
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.host_config import ENTRY, NAME
from tools.mcp_lab.host_origin import project, require_project
from tools.mcp_lab.live_launch import environment
from tools.mcp_lab.native_rpc import NativeRpc


def response():
    name = {'type': 'project', 'dotCodexFolder': str(ROOT / '.codex')}
    return {'config': {'mcp_servers': {NAME: ENTRY}},
        'layers': [{'name': name, 'version': 'v1', 'config': {'mcp_servers': {NAME: ENTRY}}}],
        'origins': {'mcp_servers.' + NAME: {'name': name, 'version': 'v1'}}}


class HostOriginTests(unittest.TestCase):
    def test_partial_project_origin_does_not_prove_all_target_fields(self):
        value = response()
        origin = value['origins'].pop('mcp_servers.' + NAME)
        value['origins']['mcp_servers.' + NAME + '.url'] = origin
        with self.assertRaises(LabError):
            require_project(project(value))

    def test_missing_effective_mcp_catalog_retains_unknown_external_count(self):
        value = response()
        value['config'].pop('mcp_servers')
        proof = project(value)
        self.assertIsNone(proof['foreignEnabledCount'])
        with self.assertRaises(LabError):
            require_project(proof)

    def test_native_local_environment_default_is_semantic_but_unknown_or_remote_is_denied(self):
        value = response()
        value['config']['mcp_servers'][NAME] = ENTRY | {'environment_id': 'local'}
        require_project(project(value))
        for changed in (ENTRY | {'environment_id': 'remote'}, ENTRY | {'unknown': None}):
            value['config']['mcp_servers'][NAME] = changed
            with self.assertRaises(LabError):
                require_project(project(value))

    def test_project_entry_requires_effective_origin_not_identical_session_override(self):
        value = response()
        require_project(project(value))
        changed = copy.deepcopy(value)
        changed['origins']['mcp_servers.' + NAME]['name'] = {'type': 'sessionFlags'}
        with self.assertRaises(LabError):
            require_project(project(changed))

    def test_disabled_project_or_active_foreign_server_cannot_grant_host_success(self):
        value = response()
        value['layers'][0]['disabledReason'] = 'untrusted'
        with self.assertRaises(LabError):
            require_project(project(value))
        value = response()
        value['config']['mcp_servers']['foreign'] = {'url': 'http://invalid.example'}
        with self.assertRaises(LabError):
            require_project(project(value))

    def test_real_rpc_config_projection_never_archives_unrelated_config_secret(self):
        root = workspace(self)
        marker = 'FAKE-CONFIG-SECRET-7d2f012c'
        value = response()
        value['config']['unrelated_secret'] = marker
        value['layers'].append({'name': {'type': 'user', 'file': 'omitted'},
            'version': 'private', 'config': {'unrelated_secret': marker}})
        fixture = root / 'config-fixture.json'
        fixture.write_text(json.dumps(value), encoding='utf8')
        script = 'import sys,json\nv=json.load(open(sys.argv[1]));q=json.loads(input());print(json.dumps({"id":q["id"],"result":v}),flush=True)'
        rpc = NativeRpc([sys.executable, '-I', '-c', script, str(fixture)], root / 'rpc',
                        environment(), lambda: None, private=(marker.encode(),), wall_s=12)
        with rpc:
            proof = rpc.request('config/read', {'cwd': str(ROOT), 'includeLayers': True})
            require_project(proof)
        self.assertTrue(rpc.receipt['complete'])
        self.assertNotIn(marker.encode(), (root / 'rpc/rpc.json').read_bytes())
