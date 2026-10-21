import unittest
from unittest.mock import patch

from support import workspace
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.live_meter import AppendWitness, physical_spend, validate
from tools.mcp_lab.model_routes import verify_route


REQUEST = 'ocx-' + '3' * 32


def row(role='A'):
    provider, model, slug = ('openai', 'gpt-6.1-sol', 'gpt-6.1-sol') if role == 'A' else ('deepseek', 'ds-pro', 'deepseek/deepseek-v4-pro')
    effort = {'requestedEffort': 'high', 'effectiveEffort': 'high', 'reasoningWireField': 'reasoning.effort', 'reasoningWireValue': 'high'}
    usage = {'inputTokens': 20000, 'outputTokens': 10, 'totalTokens': 20010}
    return {'requestId': REQUEST, 'logicalRequestId': 'ocx-budget-1', 'provider': provider,
        'requestedModel': slug, 'model': model, 'resolvedModel': model, 'servedModel': model, 'status': 200, **effort,
        'usageStatus': 'reported', 'usage': usage,
        'attempts': [{'ordinal': 1, 'provider': provider, 'model': model, 'adapter': 'openai-responses',
            'status': 200, 'sendCount': 1, 'recoveryKinds': [], **effort}],
        'spend': {'sends': 1, 'settled': 1, 'unresolved': 0, 'reserved': 1, 'policyVersion': 'guarded-v1'}}


class LiveReceiptTests(unittest.TestCase):
    def test_single_canonical_attempt_maps_exact_a_and_alias_b_without_claiming_provider_effort(self):
        for role, model in [('A', 'gpt-6.1-sol'), ('B', 'ds-pro')]:
            result = validate(row(role), role=role, selected_model=model)
            self.assertEqual(result['physicalSends'], 1)
            self.assertIsNone(result['providerReportedEffort'])
            self.assertEqual(result['usage']['totalTokens'], 20010)

    def test_missing_old_or_inconsistent_metering_never_defaults_to_zero(self):
        for missing in ('spend', 'attempts', 'effectiveEffort'):
            value = row()
            value.pop(missing)
            with self.subTest(missing=missing), self.assertRaises(LabError):
                validate(value, role='A', selected_model='gpt-6.1-sol')

    def test_source_optional_budget_fields_and_logical_id_remain_missing_without_fabricated_zero(self):
        value = row()
        value.pop('logicalRequestId')
        value['spend'].pop('reserved')
        value['spend'].pop('policyVersion')
        result = validate(value, role='A', selected_model='gpt-6.1-sol')
        self.assertIsNone(result['logicalRequestId'])
        self.assertNotIn('reserved', result['spend'])
        self.assertNotIn('policyVersion', result['spend'])
        for change in ({'reserved': 1}, {'policyVersion': 'guarded-v1'}, {'reserved': True, 'policyVersion': 'guarded-v1'}):
            invalid = value | {'spend': value['spend'] | change}
            with self.subTest(change=change), self.assertRaises(LabError):
                validate(invalid, role='A', selected_model='gpt-6.1-sol')
        for change in ({'sends': 0}, {'reserved': 2}, {'settled': 0}, {'unresolved': 1}, {'reserved': True}):
            value = row()
            value['spend'].update(change)
            with self.subTest(change=change), self.assertRaises(LabError):
                validate(value, role='A', selected_model='gpt-6.1-sol')

    def test_fallback_additional_send_wrong_effort_and_unreported_usage_fail(self):
        for change in ({'provider': 'other'}, {'model': 'other'}, {'effectiveEffort': 'low'},
                       {'sendCount': 2}, {'locallyAnswered': True}, {'streamAborted': True},
                       {'recoveryKinds': ['retry']}, {'status': 500}):
            value = row()
            value['attempts'][0].update(change)
            with self.subTest(change=change), self.assertRaises(LabError):
                validate(value, role='A', selected_model='gpt-6.1-sol')
        value = row()
        value['usage']['estimated'] = True
        with self.assertRaises(LabError):
            validate(value, role='A', selected_model='gpt-6.1-sol')

    def test_caller_supplied_canonical_looking_json_cannot_grant_trust(self):
        with self.assertRaises(LabError):
            verify_route(row() | {'verified': True, 'source': 'canonical-usage'})

    def test_rejected_extra_send_preserves_known_count_separately_from_admission(self):
        value = row()
        value['attempts'][0]['sendCount'] = 2
        value['spend'].update(sends=2, settled=2, reserved=2)
        self.assertEqual(physical_spend(value)['physicalSends'], 2)
        with self.assertRaises(LabError):
            validate(value, role='A', selected_model='gpt-6.1-sol')

    def test_append_witness_decodes_only_own_new_response_id(self):
        root = workspace(self)
        path = root / 'canonical.jsonl'
        path.write_bytes(canonical({'requestId': REQUEST, 'historical': True}) + b'\n')
        witness = AppendWitness.capture(path)
        raw = canonical(row())
        with path.open('ab') as stream:
            stream.write(b'{"otherSession":"not decoded"}\n' + raw + b'\n')
        from tools.mcp_lab.guard_wire import strict
        with patch('tools.mcp_lab.live_meter.strict', wraps=strict) as decode:
            collected, _ = witness.collect(REQUEST, lambda: None, seconds=0)
            self.assertEqual(decode.call_count, 1)
        self.assertEqual(collected, raw)

    def test_missing_duplicate_rotation_and_incomplete_append_are_unknown(self):
        root = workspace(self)
        for mode in ('missing', 'duplicate', 'rotation', 'partial'):
            path = root / (mode + '.jsonl')
            path.write_bytes(b'')
            witness = AppendWitness.capture(path)
            if mode == 'rotation':
                path.rename(root / 'old.jsonl')
            path.write_bytes((canonical(row()) + b'\n') * 2 if mode == 'duplicate' else b'{' if mode == 'partial' else b'')
            with self.subTest(mode=mode), self.assertRaises(LabError):
                witness.collect(REQUEST, lambda: None, seconds=0)
