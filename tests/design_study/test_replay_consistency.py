from copy import deepcopy
from dataclasses import asdict, replace
import hashlib
import json
from threading import Event
from unittest.mock import patch

from tests.design_study.test_bundle_replay import ReplayBundleFixture
from tests.design_study.test_replay import REPRODUCED
from tools.design_study import bundle_replay
from tools.design_study.bundle_inventory import inventory
from tools.design_study.errors import StudyError
from tools.design_study.result_types import ExecutionStatus


class ReplayConsistencyTests(ReplayBundleFixture):
    def publish_receipt(self, record):
        data = json.dumps(record, sort_keys=True).encode()
        target = self.study / "replays" / f"receipt-{hashlib.sha256(data).hexdigest()}.json"
        target.write_bytes(data)
        return target

    def new_replay(self, action=None):
        self.replay_with(action or self.fake_process)
        source = next((self.study / "replays").glob("receipt-*.json"))
        return source, json.loads(source.read_bytes())

    def test_inventory_rejects_five_contradictory_receipts(self):
        source, receipt = self.new_replay()
        source.unlink()
        first, second, *rest = receipt["attempts"]
        for name, change, reason in (
            ("empty reproduced", {"attempts": []}, "empty replay request had no eligible unconsumed cases"),
            ("duplicate one case", {"attempts": [first] * 4}, "ordered contiguous suffix"),
            ("reordered", {"attempts": [second, first, *rest]}, "ordered contiguous suffix"),
            ("omitted first", {"attempts": [second, *rest]}, "expected unknown"),
            ("false mismatch", {"state": "mismatch"}, "expected reproduced"),
        ):
            with self.subTest(name=name):
                target = self.publish_receipt(receipt | change)
                try:
                    with self.assertRaisesRegex(StudyError, reason):
                        inventory(self.study)
                finally:
                    target.unlink()

    def test_rejects_missing_result_and_attempt_different_from_result(self):
        source, receipt = self.new_replay()
        result = self.study / "replays/attempts/0001/result.json"
        saved = result.read_bytes()
        result.unlink()
        with self.assertRaisesRegex(StudyError, "attempt 0001 has no retained result"):
            inventory(self.study)
        result.write_bytes(saved)
        source.unlink()
        receipt["attempts"][0]["process"]["elapsed_s"] = 0.2
        self.publish_receipt(receipt)
        with self.assertRaisesRegex(StudyError, "attempt 0001 differs from retained result"):
            inventory(self.study)

    def test_rejects_even_if_altered_result_and_receipt_agree(self):
        source, receipt = self.new_replay()
        source.unlink()
        result = self.study / "replays/attempts/0001/result.json"
        for section, key, value, reason in (
            ("process", "exit_code", 1, "status conflicts with exit code"),
            ("process", "reaped", False, "status conflicts with exit code"),
            ("process", "cwd", "Z:/historical/unrelated/replays/attempts/0001", "cwd differs from durable marker"),
            ("outcome", "rows", 3, "outcome differs from process, stdout"),
            ("csv", "sha256", "0" * 64, "association differs from durable marker or original inputs"),
        ):
            with self.subTest(section=section, key=key):
                changed = deepcopy(receipt)
                item = changed["attempts"][0]
                item[section][key] = value
                result.write_text(json.dumps(item), encoding="utf-8")
                target = self.publish_receipt(changed)
                try:
                    with self.assertRaisesRegex(StudyError, reason):
                        inventory(self.study)
                finally:
                    target.unlink()
        item = receipt["attempts"][0]
        item["inputs_unchanged"] = False
        result.write_text(json.dumps(item), encoding="utf-8")
        self.publish_receipt(receipt)
        with self.assertRaisesRegex(StudyError, "outcome differs from process, stdout"):
            inventory(self.study)

    def test_rejects_conflicting_or_absent_stdout_for_positive_outcome(self):
        self.new_replay()
        stdout = self.study / "replays/attempts/0001/stdout.log"
        stdout.write_text(REPRODUCED + REPRODUCED, encoding="utf-8")
        with self.assertRaisesRegex(StudyError, "outcome differs from process, stdout"):
            bundle_replay.validate_replay_archive(self.study)
        stdout.unlink()
        with self.assertRaisesRegex(StudyError, "outcome differs from process, stdout"):
            bundle_replay.validate_replay_archive(self.study)

    def test_archive_change_during_validation_is_diagnosed(self):
        self.new_replay()
        stdout = self.study / "replays/attempts/0001/stdout.log"
        original_parser = bundle_replay.parse_replay_output

        def changed_after_read(*args):
            outcome = original_parser(*args)
            stdout.write_text(REPRODUCED.replace("difference=0", "difference=1"), encoding="utf-8")
            return outcome

        with (patch.object(bundle_replay, "parse_replay_output", side_effect=changed_after_read),
              self.assertRaisesRegex(StudyError, "study or replay archive changed during verification")):
            bundle_replay.validate_replay_archive(self.study)

    def test_rejects_duplicate_case_marker_and_overlapping_receipts(self):
        source, receipt = self.new_replay()
        target = self.publish_receipt(receipt | {"attempts": receipt["attempts"][1:], "state": "unknown"})
        with self.assertRaisesRegex(StudyError, "different replay receipts overlap"):
            inventory(self.study)
        target.unlink()
        source.unlink()
        first, second = (self.study / f"replays/attempts/{number:04d}/attempt.json" for number in (1, 2))
        marker = json.loads(first.read_bytes()) | {"sequence": 2}
        second.write_text(json.dumps(marker), encoding="utf-8")
        with self.assertRaisesRegex(StudyError, "untrusted/incomplete attempt accounting"):
            inventory(self.study)

    def test_empty_partial_earlier_and_resumed_requests_remain_unknown(self):
        cancel = Event()
        cancel.set()
        empty = self.replay_with(self.fake_process, cancel=cancel)
        self.assertEqual(empty.attempts, ())
        cancel.clear()

        def stop_after_one(*args, **kwargs):
            cancel.set()
            return self.fake_process(*args, **kwargs)

        partial = self.replay_with(stop_after_one, cancel=cancel)
        resumed = self.replay_with(self.fake_process)
        self.assertEqual(tuple(receipt.state for receipt in (empty, partial, resumed)), ("unknown",) * 3)
        self.assertEqual((len(partial.attempts), len(resumed.attempts)), (1, 3))
        archive = bundle_replay.validate_replay_archive(self.study)
        self.assertEqual(set((item.state, item.sequences, item.invocations_consumed) for item in archive.receipts),
                         {("unknown", (), 0), ("unknown", (1,), 1), ("unknown", (2, 3, 4), 4)})
        self.assertEqual(asdict(archive.accounting), {"consumed": 4, "remaining": 0, "lock_present": False})
        self.assertEqual((archive.unreceipted_sequences, archive.missing_result_sequences), ((), ()))
        self.assertEqual(inventory(self.study).snapshot.records.numerical_reproduction, "not_checked")

    def test_no_replay_and_locked_marker_without_result_stay_unknown(self):
        before = bundle_replay.validate_replay_archive(self.study)
        self.assertEqual(asdict(before.accounting), {"consumed": 0, "remaining": 4, "lock_present": False})
        self.assertEqual(before.receipts, ())
        with self.assertRaises(KeyboardInterrupt):
            self.replay_with(KeyboardInterrupt)
        interrupted = bundle_replay.validate_replay_archive(self.study)
        self.assertEqual(asdict(interrupted.accounting), {"consumed": 1, "remaining": 3, "lock_present": True})
        self.assertEqual((interrupted.receipts, interrupted.unreceipted_sequences, interrupted.missing_result_sequences),
                         ((), (1,), (1,)))
        (self.study / "replays/lock").rmdir()
        resumed = self.replay_with(self.fake_process)
        self.assertEqual(resumed.state, "unknown")
        supplied = bundle_replay.validate_replay_archive(self.study)
        self.assertEqual(supplied.receipts[0].sequences, (2, 3, 4))
        self.assertEqual((supplied.unreceipted_sequences, supplied.missing_result_sequences), ((1,), (1,)))

    def test_lock_path_cannot_be_misread_as_unlocked(self):
        lock = self.study / "replays/lock"
        lock.parent.mkdir()
        lock.write_bytes(b"unexpected lock file")
        with self.assertRaisesRegex(StudyError, "replay lock must be a directory"):
            bundle_replay.validate_replay_archive(self.study)

    def test_later_missing_receipt_does_not_turn_earlier_result_into_success(self):
        cancel = Event()

        def stop_after_one(*args, **kwargs):
            cancel.set()
            return self.fake_process(*args, **kwargs)

        self.replay_with(stop_after_one, cancel=cancel)
        earlier = next((self.study / "replays").glob("receipt-*.json"))
        self.replay_with(self.fake_process)
        next(path for path in (self.study / "replays").glob("receipt-*.json") if path != earlier).unlink()
        archive = bundle_replay.validate_replay_archive(self.study)
        self.assertEqual([(receipt.state, receipt.sequences) for receipt in archive.receipts], [("unknown", (1,))])
        self.assertEqual((archive.unreceipted_sequences, archive.missing_result_sequences), ((2, 3, 4), ()))

    def assert_archive_state(self, expected, process=None):
        source, _ = self.new_replay(process)
        archive = bundle_replay.validate_replay_archive(self.study)
        self.assertEqual(archive.receipts[0].artifact.sha256, hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual((archive.receipts[0].state, archive.receipts[0].sequences), (expected, (1, 2, 3, 4)))
        self.assertEqual(inventory(self.study).snapshot.records.numerical_reproduction, "not_checked")

    def test_reproduced_full_request_from_native_stdout(self):
        self.assert_archive_state("reproduced")

    def test_native_mismatch_from_stdout_and_exit_code(self):
        def mismatch(*args, **kwargs):
            receipt = self.fake_process(*args, **kwargs)
            output = REPRODUCED.replace("difference=0 ", "difference=0.5 (speed_x_m_s) ").replace("REPRODUCED", "MISMATCH")
            (args[1] / "stdout.log").write_text(output, encoding="utf-8")
            return replace(receipt, status=ExecutionStatus.FAILED, exit_code=1, reason="native process exited nonzero")

        self.assert_archive_state("mismatch", mismatch)

    def test_timeout_cannot_be_overridden_by_positive_stdout(self):
        def timeout(*args, **kwargs):
            return replace(self.fake_process(*args, **kwargs), status=ExecutionStatus.TIMEOUT,
                           reason="invocation wall budget exhausted")

        self.assert_archive_state("unknown", timeout)
