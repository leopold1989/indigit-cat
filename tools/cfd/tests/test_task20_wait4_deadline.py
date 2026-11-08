"""Original wait4 cutoff checks without launching a service."""
from __future__ import annotations

import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.cfd import contracts, task20_wait4
from tools.cfd.task20_protocol import Deadline, TighteningDeadline
from tools.cfd.task20_wait4 import DirectChildWait4


class Wait4DeadlineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 10.0
        self.deadline = TighteningDeadline(Deadline(20.0, 0))
        self.observed = DirectChildWait4.__new__(DirectChildWait4)
        self.observed.deadline = self.deadline
        self.observed.child = SimpleNamespace(args=['fixture'], pid=42, returncode=None)
        self.observed._pidfd = 42
        self.observed._birth = {'pid': 42}
        self.observed._receipt = None
        self.observed._failure = None
        self.clock = patch.object(task20_wait4.time, 'monotonic', side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_expired_deadline_rejects_even_an_already_reaped_child(self) -> None:
        self.deadline.shorten(Deadline(9.0, 0))
        with patch.object(self.observed, 'poll', return_value=0) as poll:
            with self.assertRaises(contracts.ContractError) as caught:
                self.observed.wait(timeout=1)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        poll.assert_not_called()

    def test_wait4_crossing_original_deadline_retains_receipt_but_is_not_success(self) -> None:
        def late_exit():
            self.observed.child.returncode = 0
            self.observed._receipt = {'pid': 42, 'exit': 0}
            self.now = 20.0
            return 0

        with patch.object(self.observed, 'poll', side_effect=late_exit):
            with self.assertRaises(contracts.ContractError) as caught:
                self.observed.wait(timeout=20)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.observed.receipt(), {'pid': 42, 'exit': 0})

    def test_poll_does_not_reap_an_expired_child(self) -> None:
        self.deadline.shorten(Deadline(9.0, 0))
        with patch.object(task20_wait4.os, 'WNOHANG', 1, create=True), \
                patch.object(task20_wait4.os, 'wait4', return_value=(0, 0, None), create=True) as wait4:
            with self.assertRaises(contracts.ContractError) as caught:
                self.observed.poll()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        wait4.assert_not_called()

    def test_poll_crossing_deadline_retains_receipt_but_is_not_success(self) -> None:
        def late_exit(_pid, _flags):
            self.now = 20.0
            return 42, 0, SimpleNamespace(ru_utime=1.0, ru_stime=.25)

        with patch.object(task20_wait4.os, 'WNOHANG', 1, create=True), \
                patch.object(task20_wait4.os, 'wait4', side_effect=late_exit, create=True):
            with self.assertRaises(contracts.ContractError) as caught:
                self.observed.poll()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.observed.receipt()['pid'], 42)
        self.assertEqual(self.observed.receipt()['total_s'], 1.25)
        self.assertEqual(self.observed.child.returncode, 0)

    def test_nonexiting_poll_crossing_deadline_does_not_return_live(self) -> None:
        def late_poll(_pid, _flags):
            self.now = 20.0
            return 0, 0, None

        with patch.object(task20_wait4.os, 'WNOHANG', 1, create=True), \
                patch.object(task20_wait4.os, 'wait4', side_effect=late_poll, create=True):
            with self.assertRaises(contracts.ContractError) as caught:
                self.observed.poll()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertIsNone(self.observed.child.returncode)

    def test_poll_does_not_report_old_receipt_after_deadline(self) -> None:
        self.observed.child.returncode = 0
        self.observed._receipt = {'pid': 42, 'exit': 0}
        self.deadline.shorten(Deadline(9.0, 0))
        with self.assertRaises(contracts.ContractError) as caught:
            self.observed.poll()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.observed.receipt(), {'pid': 42, 'exit': 0})

    def test_shortening_during_wait_is_observed_before_another_wait4_poll(self) -> None:
        def shortened(_read, _write, _error, _timeout):
            self.deadline.shorten(Deadline(10.02, 0))
            self.now = 10.03
            return [], [], []

        with patch.object(self.observed, 'poll', side_effect=[None, 0]) as poll, \
                patch.object(task20_wait4.select, 'select', side_effect=shortened) as select:
            with self.assertRaises(contracts.ContractError) as caught:
                self.observed.wait(timeout=8)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(poll.call_count, 1)
        self.assertLessEqual(select.call_args.args[3], 0.05)

    def test_wait_respects_shorter_timeout_after_a_late_poll(self) -> None:
        def late_exit():
            self.observed.child.returncode = 0
            self.observed._receipt = {'pid': 42, 'exit': 0}
            self.now = 10.2
            return 0

        with patch.object(self.observed, 'poll', side_effect=late_exit):
            with self.assertRaises(subprocess.TimeoutExpired):
                self.observed.wait(timeout=0.1)
        self.assertEqual(self.observed.receipt(), {'pid': 42, 'exit': 0})

    def test_zero_timeout_is_one_nonblocking_poll_inside_original_deadline(self) -> None:
        with patch.object(self.observed, 'poll', return_value=0):
            self.assertEqual(self.observed.wait(timeout=0), 0)
        with patch.object(self.observed, 'poll', return_value=None), \
                patch.object(task20_wait4.select, 'select') as select:
            with self.assertRaises(subprocess.TimeoutExpired):
                self.observed.wait(timeout=0)
        select.assert_not_called()

    def test_future_tightening_bounds_next_wait_and_allows_timely_exit(self) -> None:
        intervals = []

        def shortened(_read, _write, _error, timeout):
            intervals.append(timeout)
            if len(intervals) == 1:
                self.deadline.shorten(Deadline(10.04, 0))
            self.now += .01
            return [], [], []

        with patch.object(self.observed, 'poll', side_effect=[None, None, 0]), \
                patch.object(task20_wait4.select, 'select', side_effect=shortened):
            self.assertEqual(self.observed.wait(timeout=8), 0)
        self.assertEqual(len(intervals), 2)
        self.assertLessEqual(intervals[0], .05)
        self.assertLessEqual(intervals[1], .04)


if __name__ == '__main__':
    unittest.main()
