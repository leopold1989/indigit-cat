import unittest

from control_support import prelude
from guard_support import events, shell, sse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.guard_scan import EarlyScan
from tools.mcp_lab.guard_schema import EVENT_TYPES, event_schema
from tools.mcp_lab.guard_sse import parse_sse
from tools.mcp_lab.guard_wire import digest


class ControlMetadataTests(unittest.TestCase):
    def test_all_registered_event_types_have_schema_and_diagnostics_share_the_same_registry(self):
        from tools.mcp_lab.guard_scan import DIAGNOSTIC_TYPES
        self.assertEqual(len(EVENT_TYPES), 16)
        self.assertTrue(EVENT_TYPES <= DIAGNOSTIC_TYPES)
        for kind in EVENT_TYPES:
            self.assertEqual(event_schema(kind)['properties']['type']['const'], kind)

    def test_closed_source_and_observed_preludes_keep_complete_response_original_unchanged(self):
        raw = sse(prelude() + events())
        EarlyScan().feed(raw)
        value = parse_sse(raw)
        self.assertEqual(value.events, 10)
        self.assertEqual(value.raw_hash, digest(raw))
        self.assertEqual(value.inventory, ('message',))

    def test_prelude_without_complete_response_never_passes(self):
        with self.assertRaises(LabError):
            parse_sse(sse(prelude()))

    def test_unknown_root_nested_headers_and_nonnull_unregistered_extensions_are_denied(self):
        for location in ('root', 'limits', 'window', 'credits', 'headers', 'review', 'additional', 'promo'):
            frames = prelude()
            if location in {'review', 'additional', 'promo'}:
                frames[0][{'review': 'code_review_rate_limits', 'additional': 'additional_rate_limits', 'promo': 'promo'}[location]] = {}
            else:
                target = {'root': frames[0], 'limits': frames[0]['rate_limits'],
                    'window': frames[0]['rate_limits']['primary'], 'credits': frames[0]['credits'],
                    'headers': frames[1]['headers']}[location]
                target['unknown'] = 'deny'
            with self.subTest(location=location), self.assertRaises(LabError):
                parse_sse(sse(frames + events()))

    def test_metadata_cannot_hide_a_tool_item_or_terminal_suffix(self):
        frames = events()
        frames[1]['item'] = shell()
        for value in (prelude() + frames, events() + prelude()):
            with self.assertRaises(LabError):
                parse_sse(sse(value))

    def test_metadata_json_escaped_private_value_remains_denied(self):
        frames = prelude()
        frames[1]['headers']['x-codex-turn-state'] = 'sensitive-marker'
        raw = sse(frames + events()).replace(b'-', b'\\u002d')
        with self.assertRaises(LabError):
            parse_sse(raw, private=(b'sensitive-marker',))

    def test_metadata_boolean_and_counter_types_are_exact(self):
        for key, value in (('allowed', 1), ('limit_reached', 'false')):
            frames = prelude()
            frames[0]['rate_limits'][key] = value
            with self.assertRaises(LabError):
                parse_sse(sse(frames + events()))
        frames = prelude()
        frames[0]['rate_limits']['primary']['reset_after_seconds'] = -1
        with self.assertRaises(LabError):
            parse_sse(sse(frames + events()))

    def test_created_safety_buffering_false_is_data_while_enabled_or_wrong_types_are_denied(self):
        for value in (False, None):
            frames = events()
            frames[0]['safety_buffering'] = value
            parse_sse(sse(prelude() + frames))
        for value in (True, 0, 'false', {'retry_model': 'other'}):
            frames = events()
            frames[0]['safety_buffering'] = value
            with self.assertRaises(LabError):
                parse_sse(sse(frames))
