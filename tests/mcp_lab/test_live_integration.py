import json
import unittest
from pathlib import Path
from unittest.mock import patch

from support import workspace
from tools.mcp_lab.batch_models import model_seal, templates, verify_seal
from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import campaign
from tools.mcp_lab.files import seal, sha256
from tools.mcp_lab.guard_forward import validate_headers
from tools.mcp_lab.live_terminal import inventory
from tools.mcp_lab.model_context import generation_context
from tools.mcp_lab.model_contracts import output_schema
from tools.mcp_lab.model_wire import parse_wire, receipt, wire_schema
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.schema_build import PARAMETERS
from tools.mcp_lab.store import Store, uid
from dependencies import VEHICLE_CLI, requires


class LiveIntegrationTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_live_batch_artifacts_bind_wire_schema_and_bytes_separately_from_domain(self):
        root = workspace(self)
        candidate = Candidate.capture()
        config = campaign()
        config.update(candidateId=candidate.digest, liveEnabled=True)
        for role in ('A', 'B'):
            config['models'][role]['adapter'] = 'codex-exec'
        store = Store(root / 'state.sqlite')
        store.migrate()
        store.create_campaign(parse(canonical(config), 'campaign-1'))
        seal(root / 'candidate.json', candidate.identity)
        lease = store.acquire('batch', config['campaignId'], uid(), uid())
        self.addCleanup(release, store, lease)
        common = {'domainVersion': 'lab-domain-1', 'goal': 'artifact binding unit test', 'seed': config['seed'],
                  'templates': templates(), 'completedReports': []}
        context = generation_context(config['campaignId'], 1, 'A', 1, common)
        item = templates()[0]
        item['campaignId'] = config['campaignId']
        for key in PARAMETERS:
            item['parameters'].setdefault(key, None)
        raw = canonical({'schemaVersion': 'proposal-1', 'campaignId': config['campaignId'],
                         'batchNo': 1, 'role': 'A', 'scenarios': [item]})
        converted = parse_wire(raw, campaign_id=config['campaignId'], batch_no=1, role='A', stage='propose', quota=1)
        call_id = uid()
        conversion = receipt(converted, 'propose', 1, call_id=call_id, source_binding=candidate.digest)
        result = {'callId': call_id, 'routeReceipt': None, 'usage': None,
                  'usageReason': 'unit fixture; no provider', 'wireConversion': conversion}
        with patch('tools.mcp_lab.live_adapter.execute', return_value=(converted.document, raw, result)):
            value = model_seal(store, lease, context, 1)
        verify_seal(store, value)
        folder = root / value['directory']
        self.assertEqual((folder / 'wire-response.json').read_bytes(), raw)
        self.assertEqual((folder / 'domain-response.json').read_bytes(), converted.document.canonical)
        self.assertEqual(json.loads((folder / 'wire-schema.json').read_bytes()), wire_schema('propose', 1))
        self.assertEqual(json.loads((folder / 'domain-schema.json').read_bytes()), output_schema('propose', 1))
        self.assertFalse((folder / 'response.json').exists())
        self.assertFalse((folder / 'schema.json').exists())
        mapping = json.loads((folder / 'wire-domain-artifacts.json').read_bytes())
        self.assertEqual(mapping['conversion']['wireOutputRawSha256'], sha256(folder / mapping['wireOutput']))
        self.assertEqual(mapping['conversion']['domainCanonicalSha256'], sha256(folder / mapping['domainOutput']))
        self.assertNotEqual(sha256(folder / mapping['wireOutput']), sha256(folder / mapping['domainOutput']))

    def test_original_auth_and_header_admission_does_not_accept_absent_duplicate_or_unknown(self):
        validate_headers([(b'authorization', b'Bearer fake-only')], require_auth=True)
        for headers in ([], [(b'authorization', b'')], [(b'authorization', b'a'), (b'authorization', b'b')],
                        [(b'authorization', b'a'), (b'x-unregistered', b'deny')]):
            with self.subTest(headers=headers), self.assertRaises(LabError):
                validate_headers(headers, require_auth=True)

    def test_native_terminal_inventory_accepts_observed_text_and_rejects_tools_and_unknown(self):
        root = workspace(self)
        stream = root / 'events.jsonl'
        events = [{'type': 'thread.started', 'thread_id': uid()}, {'type': 'turn.started'},
                  {'type': 'item.completed', 'item': {'type': 'reasoning', 'text': 'data'}},
                  {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': '{}'}},
                  {'type': 'turn.completed', 'usage': {}}]
        seal(stream, b'\n'.join(canonical(event) for event in events))
        self.assertEqual(inventory(stream), ['reasoning', 'agent_message'])
        for item_type in ('command_execution', 'mcp_tool_call', 'unknown'):
            denied = root / (item_type + '.jsonl')
            seal(denied, b'\n'.join(canonical(event) for event in
                events[:-1] + [{'type': 'item.completed', 'item': {'type': item_type}}] + events[-1:]))
            with self.assertRaises(LabError):
                inventory(denied)
