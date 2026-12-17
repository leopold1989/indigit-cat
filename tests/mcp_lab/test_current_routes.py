import json
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch
from tools.mcp_lab.current_routes import CURRENT_ROUTES, is_retired, route, require_live_routes
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_wire import parsed_request

class CurrentRoutesTests(unittest.TestCase):
    def test_glm_and_pro_are_retired_across_alias_forms(self):
        for name in ('GLM', 'glm-5.3-flash', 'opencode-go/glm-5.3-flash', 'provider/GLM_4', 'vendor/glmflash', 'deepseek-v4-pro', 'deepseek/deepseek-v4-pro'):
            with self.subTest(name=name): self.assertTrue(is_retired(name))
        for name in ('gpt-6.1-sol', 'gpt-6-astra', 'deepseek/deepseek-v4-flash'):
            with self.subTest(name=name): self.assertFalse(is_retired(name))

    def test_disabled_a_has_no_default_or_fallback(self):
        self.assertIsNone(CURRENT_ROUTES['A']['slug'])
        self.assertTrue(CURRENT_ROUTES['A']['disabled'])
        with self.assertRaisesRegex(LabError, 'disabled'): route('A')
        with self.assertRaisesRegex(LabError, 'zero external dispatch'): require_live_routes()

    def test_retired_explicit_route_rejected_even_if_reintroduced_in_config(self):
        with patch.dict(CURRENT_ROUTES['A'], {'disabled': False, 'slug': 'opencode-go/glm-5.3-flash'}):
            with self.assertRaisesRegex(LabError, 'retired'):
                route('A')
            with self.assertRaisesRegex(LabError, 'retired live model'):
                require_live_routes()

    def test_missing_route_never_falls_back(self):
        with patch.dict(CURRENT_ROUTES['A'], {'disabled': False, 'slug': None}):
            with self.assertRaisesRegex(LabError, 'missing'):
                route('A')
            with self.assertRaisesRegex(LabError, 'missing'):
                require_live_routes()

    def test_b_requested_route_preserved_without_claiming_availability(self):
        b = route('B')
        self.assertEqual(b['slug'], 'deepseek/deepseek-v4-flash')
        self.assertEqual(b['effortContract'], 'requested-only')
        self.assertEqual(b['resolvedModels'], ('deepseek-v4-flash', 'deepseek-flash'))

    def test_agent_roles_leave_model_selection_to_the_runtime(self):
        root = Path(__file__).resolve().parents[2]
        settings = json.loads((root / '.github/copilot/settings.json').read_text(encoding='utf-8'))
        self.assertFalse({'model', 'modelPolicy', 'effortLevel'} & settings.keys())

        roles = set()
        for path in (root / '.codex/agents').glob('*.toml'):
            with self.subTest(profile=path.name):
                profile = tomllib.loads(path.read_text(encoding='utf-8'))
                self.assertEqual(profile['name'], path.stem)
                self.assertFalse({'model', 'model_provider', 'model_reasoning_effort'} & profile.keys())
                roles.add(path.stem)

        self.assertIn('vehicle-lead', roles)
        self.assertIn('twin-validation-pm', roles)
        cards = list((root / '.github/agents').glob('*.agent.md'))
        self.assertEqual(roles, {p.name.removesuffix('.agent.md') for p in cards})
        for path in cards:
            with self.subTest(profile=path.name):
                text = path.read_text(encoding='utf-8')
                self.assertTrue(text.startswith('---\n'))
                header, end, _ = text[4:].partition('\n---\n')
                self.assertTrue(end)
                self.assertNotRegex(
                    header, r"""(?mi)^\s*["']?(model|modelPolicy|reasoningEffort)["']?\s*:"""
                )

    def test_lab_routes_are_confined_to_experiment_roles(self):
        self.assertEqual(set(CURRENT_ROUTES), {'A', 'B'})
        with self.assertRaises(KeyError):
            route('vehicle-lead')

    def test_wire_rejects_explicit_retired_model_before_schema_or_forward(self):
        for name in ('opencode-go/glm-5.3-flash', 'GLM-4', 'deepseek-v4-pro', 'deepseek/deepseek-v4-pro'):
            with self.subTest(name=name), self.assertRaisesRegex(LabError, 'retired model'):
                parsed_request(b'{}', name)
        with self.assertRaisesRegex(LabError, 'retired model'):
            parsed_request(b'{"model":"glm-5.3-flash"}', 'deepseek/deepseek-v4-flash')

    def test_direct_live_adapter_stops_before_store_or_network(self):
        from tools.mcp_lab.live_adapter import execute
        with patch('tools.mcp_lab.live_adapter.run_managed', side_effect=AssertionError('must not launch')):
            with self.assertRaisesRegex(LabError, 'zero external dispatch'):
                execute(None, None, None, 0, None, b'', intent_id='test', tick=lambda: None)

    def test_real_forward_stops_before_socket_or_headers(self):
        from tools.mcp_lab.guard_forward import forward
        with patch('tools.mcp_lab.guard_forward.socket.create_connection', side_effect=AssertionError('must not connect')):
            with self.assertRaisesRegex(LabError, 'zero external dispatch'):
                forward(object(), None, None, observations={})

    def test_live_preflight_stops_before_campaign_or_credentials(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from tools.mcp_lab.model_preflight import local_admission
        with TemporaryDirectory() as temp:
            candidate = Path(temp) / 'candidate.json'
            candidate.write_bytes(b'fixture')
            campaign = SimpleNamespace(data=lambda: {'liveEnabled': True, 'candidateId': 'frozen',
                'models': {'A': {'adapter': 'codex-exec'}, 'B': {'adapter': 'codex-exec'}}})
            with patch('tools.mcp_lab.model_preflight.sha256', return_value='frozen'):
                with self.assertRaisesRegex(LabError, 'zero external dispatch'):
                    local_admission(campaign, SimpleNamespace(path=Path(temp) / 'store.db'))

    def test_direct_worker_and_probe_reject_before_any_store_access(self):
        from tools.mcp_lab import live_worker, live_probe_worker
        for worker in (live_worker, live_probe_worker):
            with self.subTest(worker=worker.__name__), patch.object(worker, 'Store', side_effect=AssertionError('must not access store')):
                with self.assertRaisesRegex(LabError, 'zero external dispatch'):
                    worker.run({})

    def test_diagnostic_argv_rejects_retired_model_without_launch(self):
        from tools.mcp_lab.model_isolation import exec_argv
        with self.assertRaisesRegex(LabError, 'retired model'):
            exec_argv(None, 'opencode-go/glm-5.3-flash', None, None, None, loopback_port=1)

    def test_catalog_derivation_rejects_before_reading_environment(self):
        from tools.mcp_lab.guard_catalog import derive
        with self.assertRaisesRegex(LabError, 'zero external dispatch'):
            derive(None, None, launch_config_hash='')

    def test_native_launch_stops_before_cli_discovery(self):
        from tools.mcp_lab.live_launch import arguments
        with patch('tools.mcp_lab.live_launch.fixed_cli', side_effect=AssertionError('must not inspect CLI')):
            with self.assertRaisesRegex(LabError, 'zero external dispatch'):
                arguments('A', None, '')

if __name__ == '__main__': unittest.main()
