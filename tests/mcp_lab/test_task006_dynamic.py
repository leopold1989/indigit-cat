"""R6 exercises the real domain/wire parsers, sealed files and expansion."""
import copy
import hashlib
import unittest
from uuid import uuid4

from support import prepared
from tools.mcp_lab.batch_execution import expanded
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import SOURCE, scenario
from tools.mcp_lab.model_wire import parse_wire
from tools.mcp_lab.schema_build import PARAMETERS


class Task006DynamicTests(unittest.TestCase):
    def setUp(self):
        self.root, self.store, self.campaign_id = prepared(self)
        self.batch = {'runId': str(uuid4()), 'campaignId': self.campaign_id, 'batchNo': 1, 'maxCases': 2}

    def challenge(self, template='d1'):
        source = scenario('dynamic', 'combustion', template)
        item = {key: copy.deepcopy(source[key]) for key in (
            'templateId', 'modelMode', 'powertrain', 'applicableIdentity', 'parameters', 'checks', 'parentCaseIds')}
        item.update(challengeId=str(uuid4()), rationale='synthetic dynamic challenge, unvalidated')
        return {'schemaVersion': 'challenge-1', 'campaignId': self.campaign_id, 'batchNo': 1, 'role': 'B',
                'seed': 29, 'purpose': 'R6 test only', 'sourceBasis': [SOURCE], 'challenges': [item]}

    def seal(self, role, response):
        folder = self.root / 'batches' / self.batch['runId'] / role
        folder.mkdir(parents=True, exist_ok=True)
        raw = canonical(response)
        (folder / 'parsed.json').write_bytes(raw)
        return {'directory': folder.relative_to(self.root).as_posix(),
                'hashes': {'parsed.json': hashlib.sha256(raw).hexdigest()}, 'response': response}

    def test_r6_dynamic_challenges_preserve_both_frozen_template_choices(self):
        for template in ('d1', 'd2'):
            challenge = self.challenge(template)
            parse(canonical(challenge), 'challenge-1')
            cases = expanded(self.store, self.batch, {
                'A': self.seal('A', {'scenarios': [scenario()]}), 'B': self.seal('B', challenge)})
            self.assertEqual(cases[1]['templateId'], template)
            self.assertEqual(cases[1]['parameters'], challenge['challenges'][0]['parameters'])
            self.assertEqual(cases[1]['modelMode'], 'dynamic')

    def test_r6_dynamic_requires_explicit_template_and_mode_binding(self):
        for change in ({'templateId': None}, {'templateId': 'legacy-combustion'}, {'powertrain': 'electric'}):
            challenge = self.challenge()
            challenge['challenges'][0].update(change)
            with self.subTest(change=change), self.assertRaises(LabError):
                parse(canonical(challenge), 'challenge-1')
        challenge = self.challenge()
        del challenge['challenges'][0]['templateId']
        with self.assertRaises(LabError):
            parse(canonical(challenge), 'challenge-1')

    def test_r6_wire_dynamic_selects_d2_and_legacy_can_omit_selection(self):
        for dynamic in (True, False):
            challenge = self.challenge('d2')
            if not dynamic:
                source = scenario()
                challenge['challenges'][0].update({key: source[key] for key in (
                    'modelMode', 'powertrain', 'applicableIdentity', 'parameters')})
                challenge['challenges'][0]['templateId'] = None
            for name in PARAMETERS:
                challenge['challenges'][0]['parameters'].setdefault(name, None)
            converted = parse_wire(canonical(challenge), campaign_id=self.campaign_id,
                                   batch_no=1, role='B', stage='challenge', quota=1)
            item = converted.document.data()['challenges'][0]
            if dynamic:
                self.assertEqual(item['templateId'], 'd2')
            else:
                self.assertNotIn('templateId', item)

    def test_r6_existing_non_dynamic_challenges_keep_their_template_mapping(self):
        for mode in ('legacy', 'extended'):
            for power in ('electric', 'combustion'):
                challenge = self.challenge()
                source = scenario(mode, power)
                item = challenge['challenges'][0]
                del item['templateId']
                item.update({key: source[key] for key in ('modelMode', 'powertrain', 'applicableIdentity', 'parameters')})
                parse(canonical(challenge), 'challenge-1')
                cases = expanded(self.store, self.batch, {
                    'A': self.seal('A', {'scenarios': [scenario()]}), 'B': self.seal('B', challenge)})
                self.assertEqual(cases[1]['templateId'], mode + '-' + power)
