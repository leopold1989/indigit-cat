import copy
import json
import os
import shutil
import unittest
from pathlib import Path

from support import workspace
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import sha256
from tools.mcp_lab.guard_capture import CaptureSpec, capture
from tools.mcp_lab.guard_catalog import CATALOG_MODEL_COUNT, REGISTRATIONS, SLUGS, apply, check_ancestors, derive, verify
from tools.mcp_lab.model_isolation import role_directory
from tools.mcp_lab.store import uid
from dependencies import CODEX_CLI, requires


class CatalogTests(unittest.TestCase):
    @requires(CODEX_CLI)
    def create(self, role):
        root = workspace(self)
        campaign, call = uid(), uid()
        directory = role_directory(campaign, call)
        directory.mkdir(parents=True)

        def cleanup():
            shutil.copytree(directory, root / 'policy-originals')
            if directory.resolve().parent.name != campaign or directory.name != call:
                raise LabError('path_forbidden', 'owned role cleanup path changed')
            shutil.rmtree(directory)

        self.addCleanup(cleanup)
        policy = derive(directory, {'campaign': campaign, 'call': call, 'role': role, 'stage': 'assessment'}, launch_config_hash='a' * 64)
        return root, directory, policy

    def test_a_catalog_changes_only_authorized_tool_fields(self):
        self.policy_case('A')

    def test_b_catalog_changes_only_authorized_tool_fields(self):
        self.policy_case('B')

    def policy_case(self, role):
        _, directory, policy = self.create(role)
        source = json.loads((policy.directory / 'catalog.original.json').read_bytes())
        effective = json.loads(policy.effective.read_bytes())
        expected = copy.deepcopy(source)
        index = [item['slug'] for item in source['models']].index(SLUGS[role])
        expected['models'][index].update(tool_mode='direct', experimental_supported_tools=[], apply_patch_tool_type=None, supports_search_tool=False)
        self.assertEqual(effective, expected)
        self.assertEqual(len(effective['models']), CATALOG_MODEL_COUNT)
        actual = sha256(policy.directory / 'catalog.original.json')
        self.assertIn(actual, REGISTRATIONS)
        self.assertEqual(json.loads((policy.directory / 'override.json').read_bytes())['sourceRegistrationVersion'], REGISTRATIONS[actual])
        verify(policy)

    def test_complete_sidecar_is_sealed_against_metadata_tamper(self):
        _, _, policy = self.create('A')
        path = policy.directory / 'override.json'
        body = json.loads(path.read_bytes())
        path.write_bytes(canonical(body | {'call': uid()}))
        with self.assertRaises(LabError) as caught:
            verify(policy)
        self.assertEqual(caught.exception.code, 'artifact_corrupt')

    def test_other_model_semantics_and_source_bytes_cannot_drift(self):
        _, _, policy = self.create('A')
        value = json.loads(policy.effective.read_bytes())
        value['models'][0]['display_name'] = 'tampered'
        policy.effective.write_bytes(canonical(value))
        with self.assertRaises(LabError):
            verify(policy)

    def test_duplicate_override_keys_rejected_before_spawn(self):
        _, _, policy = self.create('A')
        with self.assertRaises(LabError):
            apply(['codex', '-c', 'features.goals=false', '-'], policy.effective)

    def test_real_junction_ancestor_is_denied(self):
        root = workspace(self)
        target, link = root / 'target', root / 'ancestor'
        target.mkdir()
        result = capture(CaptureSpec((os.environ['COMSPEC'], '/d', '/c', 'mklink', '/J', str(link), str(target)), root, 'junction', 5))
        self.assertTrue(result.receipt['complete'])
        try:
            self.assertTrue(link.is_junction())
            with self.assertRaises(LabError):
                check_ancestors(link / 'leaf', root)
        finally:
            link.rmdir()
