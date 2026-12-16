"""Offline coverage check for split receipts already captured by the operator.

The caller passes a fixed lowercase SHA-256 order and a one-shot iterator of
batch receipts. Each receipt is the batch number, the process exit code, and
the raw stdout bytes. Nothing in this module runs split, opens a path, scans
a directory, or reads a measurement file.

Shared definitions, imported rather than reimplemented:

- ``SCHEMA`` and ``MAX_RECORDS`` from ``rd72_measurement_split``
- ``MAX_RECORD_BYTES`` and ``MAX_STRING`` from ``rd72_measurement_fields``
- ``COUNT_LIMIT`` and ``build_plan`` from ``rd72_measurement_batches``

The split schema literal is checked before any receipt is read. Only
``rd72-measurement-split-1`` is accepted. Plan modes other than
``single_batch`` and ``block_pairs`` are rejected.

The verdict-to-exit table and the finding code/confidence table below are the
literals the existing screen already emits. They are not a second physical
classifier. A result that is internally consistent can still be fabricated;
this checker does not detect that, does not re-execute a screen, and does
not prove the materials are independent.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations

from tools.qa.rd72_measurement_batches import COUNT_LIMIT, build_plan
from tools.qa.rd72_measurement_fields import MAX_RECORD_BYTES, MAX_STRING
from tools.qa.rd72_measurement_split import MAX_RECORDS, SCHEMA as SPLIT_SCHEMA

SCHEMA = "rd72-measurement-receipts-1"
SPLIT_LITERAL = "rd72-measurement-split-1"
# 8 single-record reject-or-pending findings, 4 identical-byte groups,
# 4 record-id groups, 28 source findings, 28 relation findings, and
# 32 per-record gap findings = 104. The longest fixed reason plus eight
# indices is under 320 bytes, so the findings stay under 34 KiB. Eight
# record objects, next_checks, and the wrapper stay under 8 KiB.
# 65536 is above that sum and is the same byte unit as one record budget.
MAX_STDOUT_BYTES = 65536
_HEX = "0123456789abcdef"
_MODES = frozenset({"single_batch", "block_pairs"})
_VERDICT_EXIT = {
    "no_definite_reuse_detected": 0,
    "reuse_or_conflict_for_review": 1,
    "insufficient_to_claim_independence": 3,
}
_SINGLE_VERDICTS = frozenset({
    "reject_structure",
    "gaps_for_review",
    "condition_gaps_for_review",
    "pending_engineer_review",
})
# code -> confidence. Pair codes stay length 2. Group codes stay one group.
_FINDING_CONFIDENCE = {
    "single_record_reject_structure": "definite",
    "single_record_pending_review": "blocking_gap",
    "identical_raw_bytes": "definite",
    "record_id_reuse_calibration_holdout": "definite",
    "within_batch_duplicate_record_id": "definite",
    "same_source_locator": "possible",
    "highly_similar_observation_cross_use": "high",
    "same_observation_values_cross_use": "possible",
    "unsupported_unit_comparison": "possible",
    "missing_record_id": "blocking_gap",
    "missing_source_locator": "blocking_gap",
    "unclear_units_or_conditions": "blocking_gap",
    "missing_or_unknown_intended_use": "blocking_gap",
}
_SINGLE_CODES = frozenset({
    "single_record_reject_structure",
    "single_record_pending_review",
    "missing_record_id",
    "missing_source_locator",
    "unclear_units_or_conditions",
    "missing_or_unknown_intended_use",
})
_PAIR_CODES = frozenset({
    "same_source_locator",
    "highly_similar_observation_cross_use",
    "same_observation_values_cross_use",
    "unsupported_unit_comparison",
})
_GROUP_CODES = frozenset({
    "identical_raw_bytes",
    "record_id_reuse_calibration_holdout",
    "within_batch_duplicate_record_id",
})
_SUCCESS_KEYS = frozenset({
    "schema",
    "ok",
    "pilot_write_approved",
    "scientific_validation",
    "verdict",
    "record_count",
    "records",
    "findings",
    "next_checks",
})
_RECORD_KEYS = frozenset({
    "index",
    "sha256",
    "bytes_read",
    "intended_use",
    "single_verdict",
    "record_id_present",
    "source_locator_present",
})
_FINDING_KEYS = frozenset({"code", "confidence", "indices", "reason"})
_ERROR_KEYS = frozenset({"ok", "error", "pilot_write_approved", "record_index"})
_REUSE_CONFIDENCE = frozenset({"definite", "high"})
_PENDING_CONFIDENCE = frozenset({"blocking_gap", "possible"})
# Distinct from a yielded None. Only StopIteration means the iterator ended.
_NOT_YIELDED = object()


class _Fail(Exception):
    def __init__(self, code: str, batch: int | None = None, index: int | None = None):
        self.code = code
        self.batch = batch
        self.index = index


class _ParseError(Exception):
    def __init__(self, code: str):
        self.code = code


def _error(code: str, batch: int | None = None, index: int | None = None) -> dict:
    payload = {
        "schema": SCHEMA,
        "ok": False,
        "error": code,
        "pilot_write_approved": False,
        "scientific_validation": "unvalidated",
        "not_executed": True,
        "cannot_prove_independence": True,
    }
    if type(batch) is int:
        payload["batch"] = batch
    if type(index) is int:
        payload["index"] = index
    return payload


def _digest_ok(value: object) -> bool:
    return type(value) is str and len(value) == 64 and all(character in _HEX for character in value)


def _object_pairs(pairs: list) -> dict:
    seen: set[str] = set()
    out: dict = {}
    for key, value in pairs:
        if type(key) is not str or key in seen:
            raise _ParseError("duplicate_key" if type(key) is str else "invalid_receipt")
        seen.add(key)
        out[key] = value
    return out


def _parse_constant(_name: str) -> object:
    raise _ParseError("non_finite")


def _parse_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError as error:
        raise _ParseError("non_finite") from error
    if not math.isfinite(value):
        raise _ParseError("non_finite")
    return value


def _loads(data: bytes) -> object:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise _ParseError("truncated") from error
    try:
        return json.loads(
            text,
            object_pairs_hook=_object_pairs,
            parse_constant=_parse_constant,
            parse_float=_parse_float,
        )
    except _ParseError:
        raise
    except RecursionError as error:
        raise _ParseError("invalid_receipt") from error
    except json.JSONDecodeError as error:
        raise _ParseError("truncated") from error
    except ValueError as error:
        raise _ParseError("non_finite") from error


def _need_int(value: object, batch: int, index: int | None = None) -> int:
    if type(value) is bool:
        raise _Fail("bool_as_int", batch, index)
    if type(value) is not int:
        raise _Fail("invalid_receipt", batch, index)
    return value


def _public_index(value: int) -> int | None:
    if 1 <= value <= 100_000:
        return value
    return None


def _require_order(order: object) -> tuple:
    if isinstance(order, (str, bytes, bytearray)) or not isinstance(order, Sequence):
        raise _Fail("invalid_order")
    declared = len(order)
    if type(declared) is not int or declared < 2 or declared > COUNT_LIMIT:
        raise _Fail("invalid_order")
    # The first len() is the whole contract. Read that many items, then at
    # most one more. A shorter or longer sequence is not a 2..64 order.
    stream = iter(order)
    held = []
    for position in range(1, declared + 1):
        try:
            digest = next(stream)
        except StopIteration:
            raise _Fail("invalid_order") from None
        if not _digest_ok(digest):
            raise _Fail("invalid_order", index=position)
        held.append(digest)
    try:
        next(stream)
    except StopIteration:
        pass
    else:
        raise _Fail("invalid_order")
    if len(order) != declared:
        raise _Fail("invalid_order")
    return tuple(held)


def _require_plan(count: int) -> dict:
    if SPLIT_SCHEMA != SPLIT_LITERAL:
        raise _Fail("unsupported_schema")
    plan = build_plan(count)
    mode = plan.get("mode")
    if mode not in _MODES or plan.get("max_records") != MAX_RECORDS:
        raise _Fail("unsupported_mode")
    if count <= MAX_RECORDS and mode != "single_batch":
        raise _Fail("unsupported_mode")
    if count > MAX_RECORDS and mode != "block_pairs":
        raise _Fail("unsupported_mode")
    batches = plan.get("batches")
    if type(batches) is not list or not batches:
        raise _Fail("coverage_incomplete")
    return plan


def _unpack(item: object, expected_batch: int) -> tuple[int, int, bytes]:
    if not isinstance(item, Mapping) or set(item) != {"batch", "exit_code", "stdout"}:
        raise _Fail("invalid_receipt", expected_batch)
    number = item["batch"]
    if type(number) is bool:
        raise _Fail("bool_as_int", expected_batch)
    if type(number) is not int:
        raise _Fail("invalid_receipt", expected_batch)
    if number != expected_batch:
        raise _Fail("batch_out_of_order", expected_batch)
    exit_code = item["exit_code"]
    if type(exit_code) is bool:
        raise _Fail("bool_as_int", expected_batch)
    if type(exit_code) is not int:
        raise _Fail("invalid_receipt", expected_batch)
    stdout = item["stdout"]
    if type(stdout) is not bytes:
        raise _Fail("invalid_receipt", expected_batch)
    if len(stdout) > MAX_STDOUT_BYTES:
        raise _Fail("receipt_too_long", expected_batch)
    return number, exit_code, stdout


def _finding_indices(finding: dict, batch: int, record_count: int, code: str) -> tuple:
    raw = finding.get("indices")
    if type(raw) is not list or not raw:
        raise _Fail("bad_index", batch)
    parsed: list[int] = []
    previous = 0
    for item in raw:
        number = _need_int(item, batch)
        if number < 1 or number > record_count:
            raise _Fail("index_out_of_range", batch, _public_index(number))
        if number <= previous:
            raise _Fail("bad_index", batch, number)
        previous = number
        parsed.append(number)
    width = len(parsed)
    if code in _SINGLE_CODES and width != 1:
        raise _Fail("bad_index", batch)
    if code in _PAIR_CODES and width != 2:
        raise _Fail("bad_index", batch)
    if code in _GROUP_CODES and width < 2:
        raise _Fail("bad_index", batch)
    return tuple(parsed)


def _check_findings(findings: object, batch: int, record_count: int) -> tuple:
    if type(findings) is not list:
        raise _Fail("invalid_receipt", batch)
    counts: dict[str, int] = {}
    groups = 0
    reuse = False
    pending = False
    identical: list[tuple] = []
    confidences: list[str] = []
    for finding in findings:
        if type(finding) is not dict or set(finding) != _FINDING_KEYS:
            raise _Fail("unknown_finding", batch)
        code = finding["code"]
        if type(code) is not str:
            raise _Fail("unknown_finding", batch)
        confidence = _FINDING_CONFIDENCE.get(code)
        if confidence is None or finding["confidence"] != confidence:
            raise _Fail("unknown_finding", batch)
        reason = finding["reason"]
        if type(reason) is not str or not reason or len(reason) > 200:
            raise _Fail("invalid_receipt", batch)
        indices = _finding_indices(finding, batch, record_count, code)
        counts[code] = counts.get(code, 0) + 1
        confidences.append(confidence)
        if confidence in _REUSE_CONFIDENCE:
            reuse = True
        if confidence in _PENDING_CONFIDENCE:
            pending = True
        if len(indices) >= 3:
            groups += 1
        if code == "identical_raw_bytes":
            identical.append(indices)
    return counts, groups, reuse, pending, identical, confidences


def _expected_verdict(confidences: list[str], finding_count: int) -> str:
    if any(item in _REUSE_CONFIDENCE for item in confidences):
        return "reuse_or_conflict_for_review"
    if finding_count:
        return "insufficient_to_claim_independence"
    return "no_definite_reuse_detected"


def _check_records(
    records: object,
    batch: int,
    planned: list,
    order: tuple,
    known: dict,
) -> tuple:
    if type(records) is not list or len(records) != len(planned):
        raise _Fail("record_count_mismatch", batch)
    groups: dict[str, list[int]] = {}
    for position, record in enumerate(records, start=1):
        if type(record) is not dict or set(record) != _RECORD_KEYS:
            raise _Fail("invalid_receipt", batch, position)
        number = _need_int(record["index"], batch, position)
        if number < 1 or number > len(planned):
            raise _Fail("index_out_of_range", batch, _public_index(number))
        if number != position:
            raise _Fail("bad_index", batch, number)
        digest = record["sha256"]
        if not _digest_ok(digest):
            raise _Fail("invalid_receipt", batch, position)
        expected = order[planned[position - 1] - 1]
        if digest != expected:
            raise _Fail("digest_mismatch", batch, position)
        size = _need_int(record["bytes_read"], batch, position)
        if size < 0 or size > MAX_RECORD_BYTES:
            raise _Fail("invalid_receipt", batch, position)
        use = record["intended_use"]
        if use is not None and (type(use) is not str or len(use) > MAX_STRING):
            raise _Fail("invalid_receipt", batch, position)
        verdict = record["single_verdict"]
        if type(verdict) is not str or verdict not in _SINGLE_VERDICTS:
            raise _Fail("invalid_receipt", batch, position)
        if type(record["record_id_present"]) is not bool or type(record["source_locator_present"]) is not bool:
            raise _Fail("invalid_receipt", batch, position)
        signature = (
            size,
            use,
            verdict,
            record["record_id_present"],
            record["source_locator_present"],
        )
        prior = known.get(expected)
        if prior is None:
            known[expected] = signature
        elif prior != signature:
            raise _Fail("metadata_changed", batch, position)
        groups.setdefault(digest, []).append(number)
    expected_groups = [tuple(indices) for indices in groups.values() if len(indices) > 1]
    return expected_groups


def _check_success(
    body: dict,
    batch: int,
    exit_code: int,
    planned: list,
    order: tuple,
    known: dict,
) -> dict:
    if set(body) != _SUCCESS_KEYS:
        raise _Fail("invalid_receipt", batch)
    if body["schema"] != SPLIT_SCHEMA:
        raise _Fail("unsupported_schema", batch)
    if body["ok"] is not True or body["pilot_write_approved"] is not False:
        raise _Fail("marker_rejected", batch)
    if body["scientific_validation"] != "unvalidated":
        raise _Fail("marker_rejected", batch)
    record_count = _need_int(body["record_count"], batch)
    if record_count != len(planned):
        raise _Fail("record_count_mismatch", batch)
    checks = body["next_checks"]
    if type(checks) is not list or not 1 <= len(checks) <= 32:
        raise _Fail("invalid_receipt", batch)
    for item in checks:
        if type(item) is not str or not item or len(item) > 400:
            raise _Fail("invalid_receipt", batch)
    expected_groups = _check_records(body["records"], batch, planned, order, known)
    counts, groups, reuse, pending, identical, confidences = _check_findings(
        body["findings"], batch, record_count,
    )
    if sorted(identical) != sorted(expected_groups):
        raise _Fail("reuse_warning_inconsistent", batch)
    verdict = body["verdict"]
    expected = _expected_verdict(confidences, len(body["findings"]))
    if verdict != expected:
        raise _Fail("verdict_inconsistent", batch)
    if exit_code != _VERDICT_EXIT[expected]:
        raise _Fail("exit_verdict_mismatch", batch)
    return {
        "verdict": expected,
        "finding_counts": counts,
        "groups": groups,
        "reuse": reuse,
        "pending": pending,
    }


def _recognized_input_error(body: object, batch: int) -> bool:
    if type(body) is not dict or body.get("ok") is not False:
        return False
    if set(body) - _ERROR_KEYS:
        return False
    if "error" not in body or "pilot_write_approved" not in body:
        return False
    message = body["error"]
    if type(message) is not str or not message or len(message) > 512:
        return False
    if body["pilot_write_approved"] is not False:
        return False
    if "record_index" in body:
        number = _need_int(body["record_index"], batch)
        if number < 1 or number > MAX_RECORDS:
            raise _Fail("invalid_receipt", batch)
    return True


def _classify_body(stdout: bytes, batch: int, exit_code: int, planned: list, order: tuple, known: dict) -> dict:
    if exit_code == 2:
        raise _Fail("unreadable_not_counted", batch)
    if exit_code not in (0, 1, 3):
        raise _Fail("exit_not_counted", batch)
    try:
        body = _loads(stdout)
    except _ParseError as error:
        raise _Fail(error.code, batch) from None
    if type(body) is not dict or body.get("ok") is not True:
        if exit_code == 1 and _recognized_input_error(body, batch):
            raise _Fail("input_error_not_counted", batch)
        raise _Fail("anonymous_error", batch)
    return _check_success(body, batch, exit_code, planned, order, known)


def _peek_batch(item: object) -> int | None:
    if not isinstance(item, Mapping):
        return None
    number = item.get("batch")
    if type(number) is int and 1 <= number <= 100_000:
        return number
    return None


def _check(order: object, receipts: object) -> dict:
    digests = _require_order(order)
    plan = _require_plan(len(digests))
    if isinstance(receipts, (str, bytes, bytearray, Mapping)) or not isinstance(receipts, Iterable):
        raise _Fail("invalid_receipt")
    stream = iter(receipts)
    known: dict = {}
    verdict_counts = {name: 0 for name in _VERDICT_EXIT}
    finding_counts: dict[str, int] = {}
    reuse_batches: list[int] = []
    pending_batches: list[int] = []
    groups = 0
    seen: set[tuple[int, int]] = set()
    appearances = 0
    for spec in plan["batches"]:
        if type(spec) is not dict:
            raise _Fail("coverage_incomplete")
        expected_batch = spec.get("batch")
        planned = spec.get("indices")
        if type(expected_batch) is not int or type(planned) is not list:
            raise _Fail("coverage_incomplete")
        try:
            item = next(stream)
        except StopIteration:
            raise _Fail("missing_batch", expected_batch) from None
        _number, exit_code, stdout = _unpack(item, expected_batch)
        summary = _classify_body(stdout, expected_batch, exit_code, planned, digests, known)
        verdict_counts[summary["verdict"]] += 1
        for code, count in summary["finding_counts"].items():
            finding_counts[code] = finding_counts.get(code, 0) + count
        groups += summary["groups"]
        if summary["reuse"]:
            reuse_batches.append(expected_batch)
        if summary["pending"]:
            pending_batches.append(expected_batch)
        for left, right in combinations(planned, 2):
            pair = (left, right) if left < right else (right, left)
            if pair[0] == pair[1]:
                raise _Fail("coverage_incomplete")
            appearances += 1
            seen.add(pair)
    try:
        extra = next(stream)
    except StopIteration:
        extra = _NOT_YIELDED
    if extra is not _NOT_YIELDED:
        raise _Fail("extra_batch", _peek_batch(extra))
    unique = len(seen)
    expected_unique = len(digests) * (len(digests) - 1) // 2
    if unique != expected_unique:
        raise _Fail("coverage_incomplete")
    return {
        "schema": SCHEMA,
        "ok": True,
        "pilot_write_approved": False,
        "scientific_validation": "unvalidated",
        "not_executed": True,
        "cannot_prove_independence": True,
        "detects_fabricated_consistent_receipts": False,
        "count": len(digests),
        "coverage_count": len(plan["batches"]),
        "unique_pairs": unique,
        "pair_appearances": appearances,
        "repeated_coverage": appearances - unique,
        "verdict_batch_counts": verdict_counts,
        "reuse_warning_batches": reuse_batches,
        "pending_review_batches": pending_batches,
        "reuse_warning_count": len(reuse_batches),
        "pending_review_count": len(pending_batches),
        "finding_counts": finding_counts,
        "multi_index_group_count": groups,
    }


def check_receipts(order: object, receipts: object) -> dict:
    """Return coverage of ``order`` by ``receipts``, or a fixed error object.

    ``order`` is the operator's original sequence of 2..64 lowercase SHA-256
    digests. Its length is taken once, from the first ``len`` call. Exactly
    that many items are read, plus at most one further item. A shorter or
    longer sequence is ``invalid_order`` and no receipt is read. The same
    digest may appear at more than one index. ``receipts`` is read one item
    at a time in batch-number order. After the plan is consumed, at most one
    further item is read. Any value there, including ``None``, is an extra
    batch. Only ``StopIteration`` ends the receipt iterator. The order
    sequence and the stdout bytes are not modified.
    """
    try:
        return _check(order, receipts)
    except _Fail as failure:
        return _error(failure.code, failure.batch, failure.index)
