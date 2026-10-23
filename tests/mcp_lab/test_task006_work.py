"""R5: synthetic ledger-only admission, with no provider or solver calls."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools.mcp_lab.batch_origins import bind_case
from tools.mcp_lab.batch_state import begin
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import campaign, scenario
from tools.mcp_lab.ledger import dispatch_call, settle_call
from tools.mcp_lab.store import Store, uid


def task006_prepared(testcase, key):
    if os.environ.get("MCP_LAB_QA"):
        root = Path(os.environ["MCP_LAB_QA"]) / "databases" / hashlib.sha256(
            f"{testcase.id()}::{key}".encode()).hexdigest()[:12]
        root.mkdir(parents=True, exist_ok=False)
        (root / "test-identity.json").write_bytes(canonical({"test": testcase.id(), "subScenario": key}))
    else:
        temporary = tempfile.TemporaryDirectory(prefix="mcp-lab-test-")
        testcase.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
    store = Store(root / "state.sqlite")
    store.migrate()
    config = campaign()
    store.create_campaign(parse(canonical(config), "campaign-1"))
    return root, store, config["campaignId"]


class Task006WorkTests(unittest.TestCase):
    def make_intent(self, backend='live', role='A', state='settled', change=None, key='default'):
        root, store, campaign_id = task006_prepared(self, key)
        batch, lease = begin(store, campaign_id, {'backend': backend, 'maxCases': 20, 'maxBatches': 1}, 'r5')
        # dispatch_call only writes a synthetic reservation; no network execution.
        call_id = dispatch_call(store, campaign_id, lease, batch['batchNo'], role,
                                'propose' if role == 'A' else 'challenge', '1' * 64, uid())
        if state == 'settled':
            settle_call(store, call_id, lease, '2' * 64, {'inputTokens': 1, 'outputTokens': 1}, None)
        elif state != 'dispatched':
            with store.connect(transaction=True) as db:
                db.execute('UPDATE model_calls SET state=?,responseHash=? WHERE callId=?', (state, '2' * 64, call_id))
        if change:
            with store.connect(transaction=True) as db:
                change(db, call_id, batch)
        case = scenario()
        case['campaignId'] = campaign_id
        origin = {'role': role, 'modelCallIds': [call_id], 'backend': backend, 'kind': 'generated_input'}
        bind_case(SimpleNamespace(store=store, lease=lease), case, origin)
        return store, campaign_id, batch, case

    def submit(self, values):
        store, campaign_id, batch, case = values
        return store.submit(campaign_id, 'batch:' + batch['runId'] + ':' + case['caseId'],
                            parse(canonical(case), 'scenario-1'))

    def test_r5_settled_live_call_is_admitted_through_real_store_submit(self):
        for role in ('A', 'B'):
            with self.subTest(role=role):
                values = self.make_intent(role=role, key=f'role:{role}')
                result = self.submit(values)
                self.assertEqual(result.state, 'queued')
                with values[0].connect() as db:
                    self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0], 1)

    def test_r5_fixture_still_requires_fixture_sealed(self):
        self.assertEqual(self.submit(self.make_intent('fixture', state='fixture_sealed', key='fixture-sealed')).state, 'queued')
        for backend, state in (('fixture', 'settled'), ('live', 'fixture_sealed'), ('live', 'unknown'),
                               ('live', 'dispatched'), ('fixture', 'unknown'), ('fixture', 'dispatched')):
            with self.subTest(backend=backend, state=state), self.assertRaises(LabError):
                self.submit(self.make_intent(backend, state=state, key=f'{backend}:{state}'))

    def test_r5_wrong_role_batch_campaign_stage_and_missing_settlement_are_denied(self):
        def other_campaign(db, call, batch):
            other = uid()
            db.execute('INSERT INTO campaigns(campaignId,configHash,configJson,candidateId,status) '
                       'SELECT ?,configHash,configJson,candidateId,status FROM campaigns LIMIT 1', (other,))
            db.execute('UPDATE model_calls SET campaignId=? WHERE callId=?', (other, call))

        mutations = {
            'role': lambda db, call, batch: db.execute("UPDATE model_calls SET role='B' WHERE callId=?", (call,)),
            'batch': lambda db, call, batch: db.execute('UPDATE model_calls SET batchNo=999 WHERE callId=?', (call,)),
            'stage': lambda db, call, batch: db.execute("UPDATE model_calls SET stage='assessment' WHERE callId=?", (call,)),
            'settlement': lambda db, call, batch: db.execute("DELETE FROM budget_ledger WHERE kind='settlement' AND callId=?", (call,)),
            'hash': lambda db, call, batch: db.execute("UPDATE model_calls SET responseHash=? WHERE callId=?", ('3' * 64, call)),
            'campaign': other_campaign,
        }
        for name, mutation in mutations.items():
            with self.subTest(change=name), self.assertRaises(LabError):
                self.submit(self.make_intent(change=mutation, key=f'change:{name}'))

    def test_r5_origin_backend_and_empty_calls_cannot_bypass_terminal_binding(self):
        for field, value in (('backend', 'fixture'), ('backend', 'invented'), ('modelCallIds', []), ('role', 'host')):
            values = self.make_intent(key=f'origin:{field}:{value}')
            store, _, _, case = values
            with store.connect(transaction=True) as db:
                row = db.execute("SELECT seq,bodyJson FROM events WHERE entityId=? AND type='case_generation_origin'", (case['caseId'],)).fetchone()
                body = json.loads(row['bodyJson'])
                body[field] = value
                raw = canonical(body)
                db.execute('UPDATE events SET bodyJson=?,bodyHash=? WHERE seq=?', (raw, hashlib.sha256(raw).hexdigest(), row['seq']))
            with self.subTest(field=field, value=value), self.assertRaises(LabError):
                self.submit(values)
