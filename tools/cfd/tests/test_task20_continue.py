"""Actual single-ledger history and explicit continuation, software only."""
from __future__ import annotations

import time
import unittest
import uuid

from tools.cfd import contracts, job
from tools.cfd.task20_ledger import inspect_journal
from tools.cfd.task20_protocol import Deadline, Owner
from tools.cfd.tests.test_job_contract import preserved_root


class ReadonlyHistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = preserved_root('readonly-history')
        self.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.writer = job.LogicalWriter(self.root / 'run', 200000, 1000,
            self.owner.run_id, 0, self.owner.nonce)
        self.deadline = Deadline(time.monotonic() + 15, 0)

    def test_readonly_parser_checks_actual_growth_and_does_not_write(self) -> None:
        # Given: actual create/append/copy overlap in the single original WAL.
        self.writer.write('source', b'abc')
        self.writer.write('source', b'def', append=True)
        self.writer.write('copy', b'abcdef')
        before = {p.name: p.read_bytes() for p in self.writer.root.iterdir()}
        # When: an observer only reads original bytes/identities/history.
        result = inspect_journal(self.writer.root, self.owner, self.deadline, 200000, 1000)
        # Then: exact growth includes data and WAL; originals are byte-identical.
        self.assertEqual(result['positiveGrowth_bytes'], 12 + len(before['journal.jsonl']))
        self.assertEqual(result['ledgerSeq'], self.writer.seq)
        self.assertEqual(result['ledgerHash'], self.writer.last_hash)
        self.assertEqual(result['pending_bytes'], 0)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.writer.root.iterdir()})
        (self.root / 'readonly-result.json').write_bytes(contracts.encoded(result))

    def test_unknown_tail_or_changed_original_refuses_without_refund(self) -> None:
        # Given: a real charged original, then an incomplete persisted tail.
        self.writer.write('raw', b'keep original')
        journal = self.writer.root / 'journal.jsonl'
        journal.write_bytes(journal.read_bytes() + b'{')
        before = journal.read_bytes()
        # When / Then: byte integrity cannot become final usage/continue authority.
        with self.assertRaises(contracts.ContractError):
            inspect_journal(self.writer.root, self.owner, self.deadline, 200000, 1000)
        self.assertEqual(journal.read_bytes(), before)
        self.assertEqual((self.writer.root / 'raw').read_bytes(), b'keep original')

    def test_wrong_parent_tuple_cannot_adopt_the_original_history(self) -> None:
        # Given / When / Then: another nonce cannot inherit a checked WAL.
        other = Owner(self.owner.job_id, self.owner.run_id, 0, str(uuid.uuid4()))
        with self.assertRaises(contracts.ContractError):
            inspect_journal(self.writer.root, other, self.deadline, 200000, 1000)


if __name__ == '__main__':
    unittest.main()
