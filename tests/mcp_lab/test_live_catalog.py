import dataclasses
import json
import os
import shutil
import unittest
from unittest.mock import patch

from support import workspace
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import sha256
from tools.mcp_lab.guard_catalog import REGISTRATIONS, derive, verify
from tools.mcp_lab.model_isolation import role_directory
from tools.mcp_lab.store_types import uid
from dependencies import requires_archive


class LiveCatalogTests(unittest.TestCase):
    @requires_archive('experiments/mcp-lab-qa/g004-c2/writer01a15909-01/catalog-drift-01/catalog.current.json')
    @requires_archive('experiments/mcp-lab-qa/g004-c2/writer01a15909-01/catalog-drift-01/catalog.previous.json')
    def test_finite_registrations_bind_actual_original_and_reject_cross_call_switch_and_forgery(self):
        root = workspace(self)
        archived = ROOT / 'experiments/mcp-lab-qa/g004-c2/writer01a15909-01/catalog-drift-01'
        originals = [(archived / name).read_bytes() for name in ('catalog.previous.json', 'catalog.current.json')]
        home = root / 'catalog-home'
        home.mkdir()
        source = home / 'models.json'
        for index, raw in enumerate(originals):
            for role in ('A', 'B'):
                campaign, call = uid(), uid()
                directory = role_directory(campaign, call)
                directory.mkdir(parents=True)
                try:
                    source.write_bytes(raw)
                    with patch.dict(os.environ, {'CODEX_HOME': str(home)}):
                        policy = derive(directory, {'campaign': campaign, 'call': call, 'role': role,
                            'stage': 'assessment'}, launch_config_hash='b' * 64)
                        verify(policy)
                        sidecar = policy.directory / 'override.json'
                        value = json.loads(sidecar.read_bytes())
                        self.assertEqual(value['sourceRawHash'], sha256(source))
                        self.assertEqual(value['sourceRegistrationVersion'], REGISTRATIONS[sha256(source)])
                        source.write_bytes(originals[1 - index])
                        with self.assertRaises(LabError):
                            verify(policy)
                        source.write_bytes(raw)
                        sidecar.write_bytes(canonical(value | {'sourceRegistrationVersion': 'forged'}))
                        resealed = dataclasses.replace(policy, hashes=tuple(sha256(policy.directory / name) for name in
                            ('catalog.original.json', 'catalog.effective.json', 'override.json')))
                        with self.assertRaises(LabError):
                            verify(resealed)
                finally:
                    shutil.copytree(directory, root / (str(index) + '-' + role))
                    shutil.rmtree(directory)
        source.write_bytes(originals[0] + b' ')
        campaign, call = uid(), uid()
        directory = role_directory(campaign, call)
        directory.mkdir(parents=True)
        try:
            with patch.dict(os.environ, {'CODEX_HOME': str(home)}), self.assertRaises(LabError):
                derive(directory, {'campaign': campaign, 'call': call, 'role': 'A', 'stage': 'assessment'}, launch_config_hash='b' * 64)
        finally:
            directory.rmdir()
