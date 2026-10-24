import hashlib
import json
import unittest

from support import prepared
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.model_contracts import parse_output
from tools.mcp_lab.model_context import generation_context, assessment_context
from tools.mcp_lab.model_routes import verify_route
from tools.mcp_lab.model_adapter import FixtureAdapter
from dependencies import CODEX_CLI, requires


class ModelContractTests(unittest.TestCase):
    def setUp(self):
        self.root, self.store, self.campaign_id = prepared(self)
        self.case = scenario()
        self.case['campaignId'] = self.campaign_id
        self.proposal = {'schemaVersion': 'proposal-1', 'campaignId': self.campaign_id,
                         'batchNo': 1, 'role': 'A', 'scenarios': [self.case]}

    def parse(self, value, **overrides):
        options = {'campaign_id': self.campaign_id, 'batch_no': 1, 'role': 'A',
                   'stage': 'propose', 'quota': 1}
        options.update(overrides)
        return parse_output(canonical(value), **options)

    def test_proposal_accepts_outer_envelope_and_preserves_scenario(self):
        # Given / When / Then: the DES outer envelope is required, not a bare scenario.
        result = self.parse(self.proposal)
        self.assertEqual(result.data()['scenarios'], [self.case])

    def test_rejects_bare_scenario_extra_job_and_bool_batch(self):
        for value in (self.case, self.proposal | {'jobId': self.campaign_id},
                      self.proposal | {'batchNo': True}):
            with self.subTest(value=value), self.assertRaises(LabError):
                self.parse(value)

    def test_quota_overflow_is_rejected_without_truncation(self):
        with self.assertRaises(LabError):
            self.parse(self.proposal | {'scenarios': [self.case, self.case]})

    def test_nested_unapproved_estimated_cannot_pass_proposal(self):
        self.case['parameters']['massKg']['provenance'] = 'estimated'
        with self.assertRaises(LabError):
            self.parse(self.proposal)

    def test_duplicate_keys_rejected_before_schema(self):
        raw = canonical(self.proposal).replace(b'"batchNo":1', b'"batchNo":1,"batchNo":1')
        with self.assertRaises(LabError):
            parse_output(raw, campaign_id=self.campaign_id, batch_no=1, role='A', stage='propose', quota=1)

    def test_wrong_campaign_and_wrong_batch_rejected(self):
        for changes in ({'campaignId': '00000000-0000-0000-0000-000000000000'}, {'batchNo': 2}):
            with self.subTest(changes=changes), self.assertRaises(LabError):
                self.parse(self.proposal | changes)

    def test_generation_context_is_blind_and_rejects_unfinished_history(self):
        common = {'domainVersion': 'lab-domain-1', 'goal': 'fixture', 'seed': 9,
                  'templates': [self.case], 'completedReports': []}
        a = generation_context(self.campaign_id, 1, 'A', 1, common)
        b = generation_context(self.campaign_id, 1, 'B', 1, common)
        self.assertEqual(a.data()['commonInputHash'], b.data()['commonInputHash'])
        with self.assertRaises(LabError):
            generation_context(self.campaign_id, 1, 'B', 1, common | {'currentA': self.proposal})
        with self.assertRaises(LabError):
            generation_context(self.campaign_id, 1, 'A', 1, common | {'completedReports': [{'batchNo': 1}]})

    def test_assessment_requires_both_seals_and_same_bundle_hash(self):
        bundle = {'cases': [], 'artifacts': []}
        with self.assertRaises(LabError):
            assessment_context(self.campaign_id, 1, 'A', bundle, {'A': 'a' * 64})
        a = assessment_context(self.campaign_id, 1, 'A', bundle, {'A': 'a' * 64, 'B': 'b' * 64})
        b = assessment_context(self.campaign_id, 1, 'B', bundle, {'A': 'a' * 64, 'B': 'b' * 64})
        self.assertEqual(a.data()['inputBundleHash'], b.data()['inputBundleHash'])

    def test_assessment_body_never_gains_job_id_and_binds_bundle(self):
        body = {'schemaVersion': 'assessment-1', 'campaignId': self.campaign_id, 'batchNo': 1,
                'role': 'A', 'stage': 'assessment', 'inputBundleHash': 'a' * 64,
                'findings': [], 'disagreements': [], 'nextSuggestions': []}
        self.parse(body, stage='assessment', bundle_hash='a' * 64)
        with self.assertRaises(LabError):
            self.parse(body | {'jobId': self.campaign_id}, stage='assessment', bundle_hash='a' * 64)
        with self.assertRaises(LabError):
            self.parse(body, stage='assessment', bundle_hash='b' * 64)

    def test_fixture_never_supplies_live_route_receipt(self):
        adapter = FixtureAdapter()
        result = adapter.respond(canonical(self.proposal), campaign_id=self.campaign_id,
                                 batch_no=1, role='A', stage='propose', quota=1)
        self.assertEqual(result.document.data(), self.proposal)
        self.assertIsNone(result.route_receipt)
        self.assertEqual(result.backend, 'fixture')

    def test_model_body_and_loopback_identity_are_not_trusted_routes(self):
        for source in ('assistant-body', 'fixture', 'loopback'):
            with self.subTest(source=source), self.assertRaises(LabError):
                verify_route({'source': source, 'selectedModel': 'opencode-go/glm-5.3-flash',
                              'returnedModel': 'glm-5.3-flash', 'family': 'GLM',
                              'effectiveEffort': 'high', 'tools': []})




class ModelLedgerTests(unittest.TestCase):
    def tearDown(self):
        # Logical fixture clocks have no OS worker; reclaim the owned test lease explicitly.
        self.store.recover_unspawned(self.lease, now=104)

    def setUp(self):
        self.root, self.store, self.campaign_id = prepared(self)
        self.lease = self.store.acquire('batch', self.campaign_id, 'models', 'boot', now=100)
        self.call = self.store.dispatch(self.campaign_id, self.lease, 1, 'A', 'preflight', 'a' * 64,
                                        self.campaign_id, now=101)

    def test_budget_or_identity_empty_usage_is_not_known_zero(self):
        with self.assertRaises(LabError):
            self.store.settle(self.call, self.lease, 'b' * 64, {}, None, now=102)

    def test_budget_or_identity_forged_complete_response_cannot_settle(self):
        folder = self.root / 'forged'
        folder.mkdir()
        (folder / 'response.txt').write_text('{}', encoding='utf-8')
        (folder / 'model.process.json').write_bytes(canonical({'complete': True, 'activeAfterCleanup': 0}))
        (folder / 'model.stdout').write_bytes(canonical({'type': 'turn.completed'}))
        with self.assertRaises(LabError):
            self.store.settle(self.call, self.lease, hashlib.sha256(b'{}').hexdigest(), None,
                              'provider did not supply usage', completion_directory=folder, now=102)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT state FROM model_calls').fetchone()[0], 'dispatched')
            self.assertEqual(db.execute('SELECT count(*) FROM budget_ledger').fetchone()[0], 1)


class ModelProcessTests(unittest.TestCase):
    @requires(CODEX_CLI)
    def test_budget_or_identity_real_cli_loopback_complete_usage_unavailable(self):
        from model_probe_support import probe
        root, store, campaign_id = prepared(self)
        result = probe(store, campaign_id, root, 'complete')
        self.assertTrue(result['serverThreadStopped'])
        self.assertTrue(result['portClosed'])
        self.assertTrue(result['isolatedDirectoryRemoved'])
        self.assertEqual(len(result['requests']), 1)
        self.assertEqual(result['settlement'], 'observed_complete_usage_unavailable')
        self.assertFalse(result['duplicateSettlement'])
        self.assertEqual(result['native']['activeAfterCleanup'], 0)
        with store.connect() as db:
            row = db.execute('SELECT * FROM model_calls').fetchone()
            self.assertEqual(row['state'], 'settled')
            entries = db.execute('SELECT * FROM budget_ledger ORDER BY rowid').fetchall()
            self.assertEqual([r['kind'] for r in entries], ['reservation', 'settlement'])
            units = json.loads(entries[1]['unitsJson'])
            self.assertIsNone(units['usage'])
            self.assertIsNone(units['currency'])
            self.assertEqual(units['responseState'], 'observed_complete')
            self.assertEqual(db.execute('SELECT count(*) FROM leases WHERE ownerId IS NOT NULL').fetchone()[0], 0)
        self.assertEqual(store.status(campaign_id)['status'], 'ready')

    @requires(CODEX_CLI)
    def test_budget_or_identity_real_cli_partial_unknown_no_resend(self):
        from model_probe_support import probe
        root, store, campaign_id = prepared(self)
        result = probe(store, campaign_id, root, 'partial')
        self.assertTrue(result['portClosed'])
        self.assertTrue(result['serverThreadStopped'])
        self.assertEqual(result['native']['activeAfterCleanup'], 0)
        self.assertEqual(len(result['requests']), 1)
        self.assertEqual(result['settlement'], 'unknown')
        with store.connect() as db:
            row = dict(db.execute('SELECT * FROM model_calls').fetchone())
            self.assertEqual(row['state'], 'unknown')
        with self.assertRaises(LabError) as caught:
            store.acquire('batch', campaign_id, 'retry-observer', 'boot')
        self.assertEqual(caught.exception.code, 'paused')
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM model_calls').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM leases WHERE ownerId IS NOT NULL').fetchone()[0], 0)




class ModelAdversarialTests(unittest.TestCase):
    @requires(CODEX_CLI)
    def test_budget_or_identity_unadvertised_shell_is_rejected_without_execution(self):
        from model_probe_support import probe
        root, store, campaign_id = prepared(self)
        result = probe(store, campaign_id, root, 'unadvertised-shell')
        self.assertFalse(result['sentinelExists'])
        self.assertTrue(result['serverThreadStopped'])
        self.assertTrue(result['portClosed'])
        self.assertEqual(result['native']['activeAfterCleanup'], 0)
        self.assertEqual(len(result['requests']), 2)
        outputs = result['requests'][1]['toolOutputs']
        self.assertEqual(len(outputs), 1)
        self.assertIn('unsupported', str(outputs[0]).lower())
        self.assertFalse(result['toolProbeGate']['liveAllowed'])
        for request in result['requests']:
            self.assertEqual(request['toolCount'], None if request['rootToolCount'] is None or request['nestedToolCount'] is None
                             else request['rootToolCount'] + request['nestedToolCount'])

    @requires(CODEX_CLI)
    def test_budget_or_identity_hidden_patch_handler_blocks_live_even_without_write(self):
        from model_probe_support import probe
        root, store, campaign_id = prepared(self)
        result = probe(store, campaign_id, root, 'unadvertised-patch')
        self.assertFalse(result['sentinelExists'])
        self.assertTrue(result['serverThreadStopped'])
        self.assertTrue(result['portClosed'])
        self.assertEqual(result['native']['activeAfterCleanup'], 0)
        self.assertEqual(len(result['requests']), 2)
        outputs = result['requests'][1]['toolOutputs']
        self.assertEqual(len(outputs), 1)
        self.assertEqual(result['toolProbeGate']['status'], 'isolation_failed')
        self.assertFalse(result['toolProbeGate']['liveAllowed'])
        self.assertFalse(result['toolProbeGate']['liveAllowed'])
        for request in result['requests']:
            self.assertEqual(request['toolCount'], None if request['rootToolCount'] is None or request['nestedToolCount'] is None
                             else request['rootToolCount'] + request['nestedToolCount'])

    @requires(CODEX_CLI)
    def test_budget_or_identity_native_metadata_trace_preserves_unknown_provider(self):
        from model_probe_support import probe
        root, store, campaign_id = prepared(self)
        result = probe(store, campaign_id, root, 'metadata')
        self.assertTrue(result['native']['complete'])
        self.assertIsNone(result['requests'][0]['returnedModel'])
        self.assertEqual(result['requests'][0]['requestedReasoning']['effort'], 'high')
        self.assertEqual(result['providerIdentity'], 'unknown')
        observed = result['nativeTransportObservation']['metadata']
        self.assertEqual(observed[0]['returnedModel'], 'offline-fixture-not-provider')
        self.assertIsNone(observed[0]['effectiveEffort'])
        self.assertFalse(result['sentinelExists'])
        self.assertTrue(result['portClosed'])


class ModelPreflightTests(unittest.TestCase):
    def test_fixture_preflight_cli_refuses_live_claim_without_dispatch(self):
        import subprocess
        import sys
        root, store, campaign_id = prepared(self)
        from tools.mcp_lab.examples_build import campaign
        config = root / 'campaign.json'
        config.write_bytes(canonical(campaign()))
        result = subprocess.run([sys.executable, '-m', 'tools.mcp_lab', 'preflight-models', '--campaign', str(config), '--json'],
                                capture_output=True, timeout=15, check=False)
        (root/'preflight.stdout').write_bytes(result.stdout)
        (root/'preflight.stderr').write_bytes(result.stderr)
        (root/'preflight.command.json').write_bytes(canonical({'argv':result.args,'exitCode':result.returncode,'expectedExitCode':2}))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)['error']['code'], 'config_invalid')
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM model_calls').fetchone()[0], 0)

    def test_live_preflight_cli_refuses_unfrozen_candidate_before_dispatch(self):
        import subprocess
        import sys
        root, store, campaign_id = prepared(self)
        from tools.mcp_lab.examples_build import campaign
        data = campaign()
        data['liveEnabled'] = True
        for role in ('A', 'B'):
            data['models'][role]['adapter'] = 'codex-exec'
        config = root / 'campaign.json'
        config.write_bytes(canonical(data))
        result = subprocess.run([sys.executable, '-m', 'tools.mcp_lab', 'preflight-models', '--campaign', str(config), '--json'],
                                capture_output=True, timeout=15, check=False)
        (root/'preflight.stdout').write_bytes(result.stdout)
        (root/'preflight.stderr').write_bytes(result.stderr)
        (root/'preflight.command.json').write_bytes(canonical({'argv':result.args,'exitCode':result.returncode,'expectedExitCode':6}))
        self.assertEqual(result.returncode, 6)
        self.assertEqual(json.loads(result.stderr)['error']['code'], 'isolation_failed')
        self.assertIn('candidate original', json.loads(result.stderr)['error']['message'])
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM model_calls').fetchone()[0], 0)




class ModelOutputBoundaryTests(unittest.TestCase):
    def test_fixture_challenge_uses_actual_schema_and_enforces_role_quota(self):
        from tools.mcp_lab.examples_build import CAMPAIGN_ID
        data = scenario()
        item = {k:v for k,v in data.items() if k in {'modelMode','powertrain','applicableIdentity','parameters','checks','parentCaseIds'}}
        item.update(challengeId=data['caseId'],rationale='isolated challenge fixture')
        body = {'schemaVersion':'challenge-1','campaignId':CAMPAIGN_ID,'batchNo':1,'role':'B','seed':29,
                'purpose':'fixture','sourceBasis':data['sourceBasis'],'challenges':[item]}
        result = FixtureAdapter().respond(canonical(body), campaign_id=CAMPAIGN_ID,batch_no=1,role='B',stage='challenge',quota=1)
        self.assertEqual(result.document.data(),body)
        self.assertIsNone(result.route_receipt)
        with self.assertRaises(LabError):
            FixtureAdapter().respond(canonical(body | {'challenges':[item,item]}),campaign_id=CAMPAIGN_ID,
                                     batch_no=1,role='B',stage='challenge',quota=1)

    def test_model_output_accepts_above_input_cap_but_rejects_above_output_cap(self):
        from tools.mcp_lab.examples_build import CAMPAIGN_ID
        from tools.mcp_lab.contracts import decode
        body = {'schemaVersion':'assessment-1','campaignId':CAMPAIGN_ID,'batchNo':1,'role':'A','stage':'assessment',
                'inputBundleHash':'a'*64,'findings':[],'disagreements':[],'nextSuggestions':['x'*2048]*140}
        raw=canonical(body)
        self.assertGreater(len(raw),262144)
        with self.assertRaises(LabError):
            decode(raw)
        result=FixtureAdapter().respond(raw,campaign_id=CAMPAIGN_ID,batch_no=1,role='A',stage='assessment',quota=1,bundle_hash='a'*64)
        self.assertEqual(len(result.document.data()['nextSuggestions']),140)
        with self.assertRaises(LabError) as caught:
            FixtureAdapter().respond(canonical(body | {'nextSuggestions':['x'*2048]*520}),campaign_id=CAMPAIGN_ID,
                                     batch_no=1,role='A',stage='assessment',quota=1,bundle_hash='a'*64)
        self.assertEqual(caught.exception.code,'resource_exhausted')




class ModelRetryAndAliasTests(unittest.TestCase):
    @requires(CODEX_CLI)
    def test_budget_or_identity_http_failure_has_one_request_and_no_retry(self):
        from model_probe_support import probe
        root,store,campaign_id=prepared(self)
        result=probe(store,campaign_id,root,'http-error')
        self.assertEqual(len(result['requests']),1)
        self.assertEqual(result['settlement'],'unknown')
        self.assertTrue(result['portClosed'])
        self.assertEqual(result['native']['activeAfterCleanup'],0)

    @requires(CODEX_CLI)
    def test_fixture_deepseek_flash_alias_reaches_only_loopback_without_identity_promotion(self):
        from model_probe_support import probe
        root,store,campaign_id=prepared(self)
        alias='deepseek/deepseek-v4-flash'
        result=probe(store,campaign_id,root,'deepseek-alias',alias=alias,role='B')
        self.assertEqual(result['requests'][0]['configuredModel'],alias)
        self.assertEqual(result['requests'][0]['requestedReasoning']['effort'],'high')
        self.assertEqual(result['providerIdentity'],'unknown')
        self.assertTrue(result['portClosed'])
        self.assertEqual(result['native']['activeAfterCleanup'],0)


if __name__ == '__main__':
    unittest.main()
