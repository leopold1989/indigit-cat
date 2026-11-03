from __future__ import annotations
from dataclasses import replace
import json
import os
from pathlib import Path
import unittest
from tools.workbench_service.recording_v2.supplement import parse
from tools.workbench_service.recording_v2.wire import PAGE, Rejected, encode, reassemble
from tests.workbench_service.recording_v2.fixtures import BASE, fixture, pages


class WireTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = BASE / 'verification' / os.environ['SUPPLEMENT_ATTEMPT'] / self._testMethodName
        self.directory.mkdir(parents=True)

    def test_bounded_bytes_when_multiple_pages_are_reassembled(self) -> None:
        # Given a bounded multi-page artifact with real serialized page envelopes.
        capture, _, _ = fixture()
        raw = capture.supplement + b' ' * (PAGE * 2)
        wire = pages(raw, capture.scope)
        for index, page in enumerate(wire):
            (self.directory / f'page-{index}.json').write_bytes(page)
        # When ordered pages are checked and reassembled once.
        result = reassemble(wire, capture.scope)
        # Then exact original bytes and terminal total survive.
        self.assertEqual(result, raw)
        (self.directory / 'reassembled.bin').write_bytes(result)

    def test_pages_when_truncation_oversize_identity_or_hash_is_wrong(self) -> None:
        # Given serialized copies, each with a distinct paging defect.
        capture, _, _ = fixture()
        raw = capture.supplement + b' ' * PAGE
        originals = pages(raw, capture.scope)
        cases = {'truncated': originals[:-1], 'extra-page': originals + originals[-1:]}
        changes = {'generation': {'generation': True}, 'scope': {'generation': 2}, 'hash': {'supplementSha256': '0' * 64},
                   'offset': {'offset': 1}, 'total-bool': {'totalBytes': True}, 'zero-progress': {'dataHex': ''},
                   'oversize': {'dataHex': (b'x' * (PAGE + 1)).hex()}, 'unknown': {'complete': True}}
        for name, change in changes.items():
            first = json.loads(originals[0])
            first.update(change)
            cases[name] = [encode(first)] + originals[1:]
        failures = []
        for name, wire in cases.items():
            (self.directory / (name + '.json')).write_bytes(encode([json.loads(x) for x in wire]))
            # When any page violates the closed immutable bounded transport.
            with self.subTest(name=name), self.assertRaises(Rejected) as caught:
                reassemble(wire, capture.scope)
            failures.append({'case': name, 'field': caught.exception.field})
        # Then every defect fails without a retry or a replaced native prefix.
        (self.directory / 'failures.json').write_bytes(encode(failures))

    def test_supplement_when_generation_or_columns_are_tampered(self) -> None:
        # Given a matching P hash and independent full-schema mutations.
        capture, _, _ = fixture()
        mutations = []
        for label in ['generation', 'count', 'drop-column', 'column-bool', 'row-bool', 'row-null', 'row-missing']:
            value = json.loads(capture.supplement)
            if label == 'generation':
                value['generation'] = 2
            elif label == 'count':
                value['sampleCount'] = True
            elif label == 'drop-column':
                value['sides'][0]['columns'].pop()
            elif label == 'column-bool':
                value['sides'][0]['columns'][0]['optional'] = 0
            else:
                fields = value['sides'][0]['rows'][0].rstrip('\n').split(',')
                if label == 'row-missing':
                    fields.pop()
                else:
                    fields[2] = 'false' if label == 'row-bool' else 'null'
                value['sides'][0]['rows'][0] = ','.join(fields) + '\n'
            (self.directory / (label + '.json')).write_bytes(encode(value))
            # When strict parsing receives a same-hash-looking altered supplement.
            with self.subTest(label=label), self.assertRaises(Rejected):
                parse(encode(value), capture.payload, capture.scope)
            mutations.append(label)
        # Then no invented columns or permissive type conversion enter export.
        (self.directory / 'mutations.json').write_bytes(encode(mutations))
