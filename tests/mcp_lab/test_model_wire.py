import copy
import unittest
from unittest.mock import patch
from jsonschema import Draft202012Validator

from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import CAMPAIGN_ID, scenario
from tools.mcp_lab.guard_wire import digest
from tools.mcp_lab.model_contracts import output_schema
from tools.mcp_lab.model_wire import omitted_constraint_paths, parse_wire, wire_schema
from tools.mcp_lab.schema_build import PARAMETERS


def encoded(mode='legacy'):
    value = scenario(mode, 'combustion', 'd1' if mode == 'dynamic' else None)
    for key in PARAMETERS:
        value['parameters'].setdefault(key, None)
    return {'schemaVersion': 'proposal-1', 'campaignId': CAMPAIGN_ID, 'batchNo': 1, 'role': 'A', 'scenarios': [value]}


def convert(value):
    return parse_wire(canonical(value), campaign_id=CAMPAIGN_ID, batch_no=1, role='A', stage='propose', quota=1)


class ModelWireTests(unittest.TestCase):
    def test_every_wire_object_property_is_required_while_domain_parameters_remain_optional(self):
        for stage in ('propose', 'challenge', 'assessment'):
            stack = [wire_schema(stage, 1)]
            while stack:
                item = stack.pop()
                if isinstance(item, dict):
                    if item.get('type') == 'object':
                        self.assertEqual(set(item['properties']), set(item.get('required', [])))
                        self.assertFalse(item['additionalProperties'])
                    stack.extend(item.values())
                elif isinstance(item, list):
                    stack.extend(item)
        original = output_schema('propose', 1)['properties']['scenarios']['items']['properties']['parameters']
        self.assertEqual(original['required'], [])

    def test_nullable_optional_parameter_becomes_absence_with_distinct_original_hash(self):
        wire = encoded()
        result = convert(wire)
        domain = result.document.data()
        self.assertNotIn('ambientTemperatureK', domain['scenarios'][0]['parameters'])
        self.assertNotIn('accessoryPowerW', domain['scenarios'][0]['parameters'])
        self.assertEqual(result.omitted_parameters, ('/scenarios/0/parameters/accessoryPowerW',
            '/scenarios/0/parameters/ambientTemperatureK'))
        self.assertEqual(result.wire_sha256, digest(canonical(wire)))
        self.assertNotEqual(result.wire_sha256, result.domain_sha256)

    def test_parameter_value_zero_is_retained_without_default_injection(self):
        wire = encoded()
        self.assertEqual(wire['scenarios'][0]['parameters']['brake']['value'], 0)
        result = convert(wire)
        self.assertEqual(result.document.data()['scenarios'][0]['parameters']['brake'], wire['scenarios'][0]['parameters']['brake'])

    def test_parameter_inner_null_keeps_the_original_missing_value_semantics(self):
        wire = encoded()
        parameter = wire['scenarios'][0]['parameters']['brake']
        parameter.update(value=None, range=None, missingReason='missing input remains missing')
        parameter['sensitivity']['levels'] = []
        result = convert(wire)
        self.assertEqual(result.document.data()['scenarios'][0]['parameters']['brake'], parameter)
        self.assertNotIn('/scenarios/0/parameters/brake', result.omitted_parameters)

    def test_assessment_is_an_identity_mapping_of_the_original_domain_schema(self):
        value = {'schemaVersion': 'assessment-1', 'campaignId': CAMPAIGN_ID, 'batchNo': 1, 'role': 'A',
            'stage': 'assessment', 'inputBundleHash': 'a' * 64, 'findings': [], 'disagreements': [], 'nextSuggestions': []}
        converted = parse_wire(canonical(value), campaign_id=CAMPAIGN_ID, batch_no=1, role='A', stage='assessment',
                               quota=1, bundle_hash='a' * 64)
        self.assertNotEqual(wire_schema('assessment', 1), output_schema('assessment', 1))
        self.assertEqual(converted.wire_sha256, converted.domain_sha256)
        self.assertEqual(converted.omitted_parameters, ())

    def test_only_registered_3_3_1_unique_constraints_are_omitted_while_domain_stays_strict(self):
        for stage, count in (('propose', 3), ('challenge', 3), ('assessment', 1)):
            original, wire = output_schema(stage, 1), wire_schema(stage, 1)
            self.assertEqual(len(omitted_constraint_paths(stage)), count)
            for pointer in omitted_constraint_paths(stage):
                before, after = original, wire
                for key in pointer.split('/')[1:-1]:
                    before, after = before[key], after[key]
                self.assertIs(before['uniqueItems'], True)
                self.assertNotIn('uniqueItems', after)
            self.assertEqual(original, output_schema(stage, 1))

    def test_wire_arrays_are_not_deduplicated_and_original_domain_rejects_each_duplicate(self):
        for key in ('checks', 'parentCaseIds', 'sourceBasis'):
            value = encoded()
            item = value['scenarios'][0]
            if key == 'sourceBasis':
                item['parameters']['brake'][key] *= 2
            elif key == 'checks':
                item[key] = [item[key][0], item[key][0]]
            else:
                item[key] = [CAMPAIGN_ID, CAMPAIGN_ID]
            self.assertTrue(Draft202012Validator(wire_schema('propose', 1)).is_valid(value))
            original = copy.deepcopy(value)
            with self.subTest(key=key), self.assertRaises(LabError):
                convert(value)
            self.assertEqual(value, original)

    def test_unregistered_uniqueness_keyword_is_rejected_instead_of_cleaned(self):
        schema = output_schema('assessment', 1)
        schema['properties']['findings']['uniqueItems'] = True
        with patch('tools.mcp_lab.model_wire.output_schema', return_value=schema), self.assertRaises(LabError):
            wire_schema('assessment', 1)

    def test_challenge_duplicates_pass_wire_shape_but_fail_unchanged_domain_arrays(self):
        for key in ('checks', 'parentCaseIds', 'sourceBasis'):
            source = encoded()['scenarios'][0]
            item = {name: source[name] for name in ('modelMode', 'powertrain', 'applicableIdentity',
                                                    'parameters', 'checks', 'parentCaseIds')}
            item.update(challengeId=source['caseId'], rationale='bounded duplicate rejection', templateId=None)
            if key == 'sourceBasis':
                item['parameters']['brake'][key] *= 2
            elif key == 'checks':
                item[key] = [item[key][0], item[key][0]]
            else:
                item[key] = [CAMPAIGN_ID, CAMPAIGN_ID]
            value = {'schemaVersion': 'challenge-1', 'campaignId': CAMPAIGN_ID, 'batchNo': 1,
                'role': 'B', 'seed': source['seed'], 'purpose': 'bounded domain rejection',
                'sourceBasis': source['sourceBasis'], 'challenges': [item]}
            self.assertTrue(Draft202012Validator(wire_schema('challenge', 1)).is_valid(value))
            original = copy.deepcopy(value)
            with self.subTest(key=key), self.assertRaises(LabError):
                parse_wire(canonical(value), campaign_id=CAMPAIGN_ID, batch_no=1, role='B', stage='challenge', quota=1)
            self.assertEqual(value, original)

    def test_wrong_null_unknown_parameter_and_type_are_rejected_before_domain_conversion(self):
        mutations = []
        value = encoded()
        value['scenarios'][0]['purpose'] = None
        mutations.append(value)
        value = encoded()
        value['scenarios'][0]['parameters']['unknown'] = None
        mutations.append(value)
        value = encoded()
        value['scenarios'][0]['parameters']['brake'] = 0
        mutations.append(value)
        value = encoded()
        value['scenarios'][0]['parameters']['brake']['unit'] = None
        mutations.append(value)
        for value in mutations:
            with self.subTest(value=value), self.assertRaises(LabError):
                convert(value)

    def test_wire_missing_required_nullable_parameter_is_not_accepted_as_domain_omission(self):
        value = encoded()
        value['scenarios'][0]['parameters'].pop('roadGrade')
        with self.assertRaises(LabError):
            convert(value)

    def test_null_for_mode_required_parameter_still_fails_original_domain_validation(self):
        value = encoded()
        value['scenarios'][0]['parameters']['roadGrade'] = None
        with self.assertRaises(LabError) as caught:
            convert(value)
        self.assertEqual(caught.exception.code, 'domain_invalid')

    def test_dynamic_null_omits_forbidden_field_but_explicit_zero_remains_forbidden(self):
        value = encoded('dynamic')
        result = convert(value)
        self.assertNotIn('roadGrade', result.document.data()['scenarios'][0]['parameters'])
        invalid = copy.deepcopy(value)
        invalid['scenarios'][0]['parameters']['roadGrade'] = scenario()['parameters']['roadGrade']
        with self.assertRaises(LabError):
            convert(invalid)
        parameter = invalid['scenarios'][0]['parameters']['roadGrade']
        parameter.update(value=None, range=None, missingReason='still forbidden in dynamic mode')
        parameter['sensitivity']['levels'] = []
        with self.assertRaises(LabError):
            convert(invalid)
