import json
import unittest
from pathlib import Path

from tools.mcp_lab import host_list
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.host_config import ENTRY, NAME


FIXTURE = Path(__file__).with_name('host_mcp_list_user_level.json')


class UserLevelListGuardTests(unittest.TestCase):
    def test_user_level_enumeration_rejected_with_pinned_text(self):
        listing = json.loads(FIXTURE.read_bytes())
        self.assertEqual(len(listing), 7)
        enabled = sorted(entry['name'] for entry in listing if entry['enabled'])
        self.assertEqual(enabled, ['context7', 'cua_repl', 'git_bash', 'grep_app', 'lsp', 'node_repl'])
        self.assertEqual([entry['name'] for entry in listing if not entry['enabled']], ['codex_app'])
        proof = host_list.evaluate_listing(listing)
        self.assertEqual(proof['targetCount'], 0)
        self.assertEqual(proof['foreignEnabledCount'], 6)
        with self.assertRaises(LabError) as caught:
            host_list.require_isolated(proof)
        self.assertEqual(caught.exception.code, 'host_incompatible')
        self.assertEqual(caught.exception.message, 'native MCP list did not expose registered project target')

    def test_external_transport_categories_are_pinned(self):
        listing = json.loads(FIXTURE.read_bytes())
        external = sorted(entry['name'] for entry in listing
                          if entry.get('transport', {}).get('type') == 'streamable_http'
                          and str(entry.get('transport', {}).get('url', '')).startswith('https://'))
        self.assertEqual(external, ['context7', 'grep_app'])

    def test_project_target_only_listing_passes(self):
        listing = [{'name': NAME, 'enabled': True,
                    'transport': {'type': 'streamable_http', 'url': ENTRY['url'],
                                  'bearer_token_env_var': ENTRY['bearer_token_env_var']}}]
        proof = host_list.evaluate_listing(listing)
        self.assertEqual(proof['targetCount'], 1)
        self.assertEqual(proof['foreignEnabledCount'], 0)
        host_list.require_isolated(proof)

    def test_foreign_enabled_any_name_is_still_rejected(self):
        listing = [
            {'name': NAME, 'enabled': True,
             'transport': {'type': 'streamable_http', 'url': ENTRY['url'],
                           'bearer_token_env_var': ENTRY['bearer_token_env_var']}},
            {'name': 'unregistered_external', 'enabled': True, 'transport': {'type': 'stdio'}},
        ]
        proof = host_list.evaluate_listing(listing)
        self.assertEqual(proof['targetCount'], 1)
        self.assertEqual(proof['foreignEnabledCount'], 1)
        with self.assertRaises(LabError) as caught:
            host_list.require_isolated(proof)
        self.assertEqual(caught.exception.code, 'host_incompatible')
        self.assertEqual(caught.exception.message, 'native MCP list did not expose registered project target')


if __name__ == '__main__':
    unittest.main()
