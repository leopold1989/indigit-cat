import copy
import unittest

from control_support import prelude, zero_tool_metadata
from guard_support import events, shell, sse
from support import workspace
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import seal
from tools.mcp_lab.guard_scan import EarlyScan
from tools.mcp_lab.guard_schema import event_schema, validate
from tools.mcp_lab.guard_sse import parse_sse
from tools.mcp_lab.guard_wire import digest, strict
from dependencies import requires_archive


ORIGINAL = ROOT / 'experiments/mcp-lab/33408d89-3312-4340-b351-f8edefdb7af8/batches/preflight/8a85e831fe4d8539734a806c7ec2a348bfc8de8d9e6d51b3b4710ecb63b91989/A/native/provider-rejected-event-00003.sse'
ORIGINAL_HASH = '6f0efcfceeddbec6415b797a74ad97c7c37694331e8a4967525b087817121e77'
LEAVES = [('image_gen', name) for name in ('input_tokens', 'output_tokens', 'total_tokens')]
LEAVES += [('image_gen', side, name) for side in ('input_tokens_details', 'output_tokens_details')
           for name in ('text_tokens', 'image_tokens')]
LEAVES += [('web_search', 'num_requests')]


def lifecycle():
    frames = events()
    frames.insert(1, {'type': 'response.in_progress', 'response': copy.deepcopy(frames[0]['response'])})
    for frame in frames:
        if 'response' in frame:
            frame['response'].update(zero_tool_metadata())
    return frames


class ResponseE01Tests(unittest.TestCase):
    @requires_archive('experiments/mcp-lab/33408d89-3312-4340-b351-f8edefdb7af8/batches/preflight/8a85e831fe4d8539734a806c7ec2a348bfc8de8d9e6d51b3b4710ecb63b91989/A/native/provider-rejected-event-00003.sse')
    def test_actual_created_original_passes_shape_without_changing_bytes_or_claiming_completion(self):
        # Given the exact retained rejected event, not a reconstructed provider response.
        root = workspace(self)
        raw = ORIGINAL.read_bytes()
        self.assertEqual((len(raw), digest(raw)), (10909, ORIGINAL_HASH))
        event = strict(b'\n'.join(line[6:] for line in raw.splitlines() if line.startswith(b'data: ')))
        self.assertEqual(event['type'], 'response.created')
        # When the new closed schema sees all four observed fields together.
        validate(event, event_schema(event['type']))
        # Then the event passes shape, while an incomplete transcript still fails.
        with self.assertRaises(LabError):
            parse_sse(raw)
        self.assertEqual(digest(ORIGINAL.read_bytes()), ORIGINAL_HASH)
        seal(root / 'actual-original-shape.json', canonical({'original': str(ORIGINAL),
            'sha256': digest(raw), 'bytes': len(raw), 'shapeAccepted': True, 'completeAccepted': False,
            'fourFields': sorted(zero_tool_metadata()), 'providerCalls': 0,
            'guardSchemaSha256': digest((ROOT / 'tools/mcp_lab/guard_schema.py').read_bytes())}))

    def test_complete_lifecycle_accepts_zero_metadata_without_altering_raw_transcript(self):
        # Given all three lifecycle event kinds carry the observed metadata.
        raw = sse(prelude() + lifecycle())
        # When the original stream crosses both boundary validators.
        EarlyScan().feed(raw)
        parsed = parse_sse(raw)
        # Then it is a complete text response with the original hash.
        self.assertEqual(parsed.raw_hash, digest(raw))
        self.assertEqual(parsed.inventory, ('message',))
        self.assertEqual(parsed.events, 11)

    def test_each_usage_leaf_rejects_nonzero_wrong_type_missing_and_unknown_siblings(self):
        # Given all eight observed leaves, with each invalid category tested separately.
        self.assertEqual(len(LEAVES), 8)
        for path in LEAVES:
            for value in (1, -1, True, False, None, '0', 0.5, 'missing', 'extra'):
                frames = lifecycle()
                node = frames[0]['response']['tool_usage']
                for key in path[:-1]:
                    node = node[key]
                if value == 'missing':
                    del node[path[-1]]
                elif value == 'extra':
                    node['unregistered'] = 0
                else:
                    node[path[-1]] = value
                # When one leaf or its closed parent is invalid, then admission fails.
                with self.subTest(path=path, value=value), self.assertRaises(LabError):
                    parse_sse(sse(frames))

    def test_penalty_store_and_usage_shapes_are_exact_and_fields_remain_optional(self):
        # Given absent fields retain the old successful behavior.
        parse_sse(sse(events()))
        cases = [(key, value) for key in ('frequency_penalty', 'presence_penalty')
                 for value in (1, -1, True, False, None, '0')]
        cases += [('store', value) for value in (True, 0, None, 'false')]
        cases += [('tool_usage', value) for value in (None, {}, [], {'shell': 0})]
        for key, value in cases:
            frames = lifecycle()
            frames[-1]['response'][key] = value
            # When an optional field is present with an unobserved shape, then reject.
            with self.subTest(key=key, value=value), self.assertRaises(LabError):
                parse_sse(sse(frames))

    def test_tool_positions_unknown_events_and_suffix_keep_early_rejection(self):
        # Given a complete zero-usage lifecycle, metadata cannot authorize a tool.
        for position in ('early', 'done', 'terminal', 'metadata', 'unknown', 'suffix'):
            frames = lifecycle()
            if position in ('early', 'done'):
                next(frame for frame in frames if frame['type'] ==
                     ('response.output_item.added' if position == 'early' else 'response.output_item.done'))['item'] = shell()
            elif position == 'terminal':
                frames[-1]['response']['output'] = [shell()]
            elif position == 'metadata':
                frames[0]['response']['tool_usage']['shell'] = shell()
            elif position == 'unknown':
                frames.insert(2, {'type': 'unknown.control'})
            else:
                frames.append({'type': 'response.output_text.delta', 'delta': 'tail'})
            # When the same response is validated, then no complete admission occurs.
            with self.subTest(position=position), self.assertRaises(LabError):
                EarlyScan().feed(sse(frames)) if position != 'suffix' else parse_sse(sse(frames))

    def test_all_error_diagnostic_is_bounded_branch_complete_and_value_free(self):
        # Given independent errors, branch errors, and an unknown sensitive key/value.
        value = {'type': 'response.created', 'response': {'id': 1, 'status': 'bad', 'output': [
            {'type': 'unknown-item', 'sensitive-marker': 'sensitive-marker'}]}}
        # When the boundary rejects the event.
        with self.assertRaises(LabError) as caught:
            validate(value, event_schema('response.created'))
        # Then diagnostics preserve first-error fields and summarize branches without values.
        diagnostic = caught.exception.diagnostic
        self.assertGreaterEqual(len(diagnostic['errors']), 5)
        self.assertFalse(diagnostic['errorsTruncated'])
        self.assertTrue(any(error['branchDepth'] > 0 for error in diagnostic['errors']))
        self.assertEqual(diagnostic['schemaPath'], diagnostic['errors'][0]['schemaPath'])
        self.assertNotIn(b'sensitive-marker', canonical(diagnostic))
        large = {'type': 'response.completed', 'response': {'id': 1, 'status': 'bad', 'output': [{}] * 100}}
        with self.assertRaises(LabError) as bounded:
            validate(large, event_schema('response.completed'))
        self.assertTrue(bounded.exception.diagnostic['errorsTruncated'])
        self.assertEqual(len(bounded.exception.diagnostic['errors']), 32)
