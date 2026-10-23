import dataclasses
import json
import sys
import unittest

from support import prepared
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.files import seal
from tools.mcp_lab.guard_evidence import freeze_inputs
from tools.mcp_lab.model_contracts import output_schema
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.store_types import uid
from dependencies import VEHICLE_CLI, requires


class LiveProbeTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_original_native_auth_is_observed_without_generation_or_fake_provider(self):
        root, store, campaign = prepared(self)
        lease = store.acquire('batch', campaign, uid(), uid())
        self.addCleanup(release, store, lease)
        spec = {'store': str(store.path), 'lease': dataclasses.asdict(lease), 'campaign': campaign,
            'probeId': uid(), 'role': 'A', 'stage': 'assessment', 'output': str(root),
            'promptHex': b'Controlled non-generation wire probe. No provider request is authorized.\n'.hex(),
            'schema': output_schema('assessment', 1), 'candidateId': freeze_inputs(root)}
        path = root / 'probe-spec.json'
        seal(path, canonical(spec))
        bootstrap = f"import runpy,sys;sys.path.insert(0,{str(ROOT)!r});runpy.run_module('tools.mcp_lab.live_probe_worker',run_name='__main__')"
        result = run_managed([sys.executable, '-c', bootstrap, str(path)], root, 'probe-root',
                             lambda _: None, lambda: None, wall_s=295)
        self.assertTrue(result['complete'])
        observed = json.loads((root / 'result.json').read_bytes())
        self.assertTrue(observed['probeComplete'])
        self.assertTrue(observed['transport']['authorizationPresent'])
        self.assertEqual(observed['transport']['firstHopDispatches'], 0)
        self.assertEqual(observed['transport']['releasedBodyBytes'], 0)
        self.assertTrue(observed['roleDirectoryRemoved'])
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM model_calls').fetchone()[0], 0)
