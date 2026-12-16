"""Index-only batch list for measurement pairs.

Plans which 1-based positions to submit together so every pair can be
screened by the existing split tool. Does not read records, call split,
scan directories, or prove independence.
"""

from __future__ import annotations

import argparse
import json
import sys

from tools.qa.rd72_measurement_split import MAX_RECORDS

SCHEMA = "rd72-measurement-batches-1"
COUNT_LIMIT = 64
BLOCK_LIMIT = 4
MAX_STDOUT_BYTES = 65536


class _Reject(Exception):
    """CLI token rejected before a plan is built."""


class CoverageError(Exception):
    """Batch list does not cover every pair inside the record cap."""


def _error_payload(code: str) -> dict:
    return {
        "schema": SCHEMA,
        "ok": False,
        "error": code,
        "pilot_write_approved": False,
        "scientific_validation": "unvalidated",
        "not_executed": True,
        "cannot_prove_independence": True,
    }


def _encode(payload: dict) -> str:
    text = json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False) + "\n"
    if len(text.encode("ascii")) > MAX_STDOUT_BYTES:
        raise CoverageError
    return text


def _write_text(stream, text: str) -> bool:
    """Write the whole payload. A device error must not wait for process shutdown."""
    target = stream
    payload: str | bytes = text
    expected = len(text)
    buffer = getattr(stream, "buffer", None)
    raw = getattr(buffer, "raw", None) if buffer is not None else None
    if raw is not None and hasattr(raw, "write"):
        encoding = getattr(stream, "encoding", None) or "utf-8"
        errors = getattr(stream, "errors", None) or "strict"
        try:
            payload = text.encode(encoding, errors)
        except (UnicodeError, LookupError, TypeError):
            return False
        target = raw
        expected = len(payload)
    try:
        written = target.write(payload)
    except (OSError, ValueError, UnicodeError, TypeError):
        return False
    if written is None or written != expected:
        return False
    if target is stream:
        try:
            stream.flush()
        except (OSError, ValueError):
            return False
    return True


def _emit(stream, payload: dict) -> bool:
    try:
        text = _encode(payload)
    except (CoverageError, UnicodeError, ValueError, TypeError):
        return False
    return _write_text(stream, text)


def _emit_error(code: str, exit_code: int) -> int:
    if _emit(sys.stdout, _error_payload(code)):
        return exit_code
    _emit(sys.stderr, _error_payload("output_io"))
    return 1


def _count_token(token: object) -> int:
    """Accept one decimal ASCII integer in 2..64. Reject before int() otherwise."""
    if not isinstance(token, str) or len(token) > 2 or len(token) == 0:
        raise _Reject()
    if not token.isascii() or not token.isdigit() or token[0] == "0":
        raise _Reject()
    value = int(token)
    if value < 2 or value > COUNT_LIMIT:
        raise _Reject()
    return value


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise _Reject()
        setattr(namespace, self.dest, values)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise _Reject()

    def exit(self, status: int = 0, message: str | None = None) -> None:
        raise _Reject()


def _parse_count(argv: list[str] | None) -> int:
    parser = _Parser(
        prog="python -B -m tools.qa.rd72_measurement_batches",
        add_help=False,
        allow_abbrev=False,
    )
    parser.add_argument("--count", action=_Once, required=True)
    args = parser.parse_args(argv)
    return _count_token(args.count)


def _blocks(count: int) -> list[list[int]]:
    if count <= MAX_RECORDS:
        return [list(range(1, count + 1))]
    blocks: list[list[int]] = []
    start = 1
    while start <= count:
        stop = min(start + BLOCK_LIMIT, count + 1)
        blocks.append(list(range(start, stop)))
        start = stop
    return blocks


def _pair_batches(blocks: list[list[int]]) -> list[list[int]]:
    if len(blocks) == 1:
        return [sorted(set(blocks[0]))]
    batches: list[list[int]] = []
    for left in range(len(blocks)):
        for right in range(left + 1, len(blocks)):
            batches.append(sorted(set(blocks[left]).union(blocks[right])))
    return batches


def audit_coverage(count: int, batches: list[list[int]]) -> dict:
    """Rebuild pair coverage from batch indices. Independent of how batches were chosen."""
    if type(count) is not int or count < 2:
        raise CoverageError
    expected = {(i, j) for i in range(1, count + 1) for j in range(i + 1, count + 1)}
    seen: dict[tuple[int, int], int] = {}
    per = [0] * count
    appearances = 0
    for batch in batches:
        if type(batch) is not list or len(batch) < 2 or len(batch) > MAX_RECORDS:
            raise CoverageError
        previous = 0
        for index in batch:
            if type(index) is not int or index <= previous or index > count:
                raise CoverageError
            per[index - 1] += 1
            previous = index
        for left in range(len(batch)):
            for right in range(left + 1, len(batch)):
                pair = (batch[left], batch[right])
                appearances += 1
                seen[pair] = seen.get(pair, 0) + 1
    if set(seen) != expected:
        raise CoverageError
    unique = len(seen)
    if unique != count * (count - 1) // 2:
        raise CoverageError
    if any(item < 1 for item in per):
        raise CoverageError
    return {
        "pair_appearances": appearances,
        "unique_pairs": unique,
        "repeated_coverage": appearances - unique,
        "record_batch_counts": per,
    }


def build_plan(count: int) -> dict:
    if type(count) is not int or count < 2 or count > COUNT_LIMIT:
        raise _Reject()
    batches = _pair_batches(_blocks(count))
    stats = audit_coverage(count, batches)
    return {
        "schema": SCHEMA,
        "ok": True,
        "pilot_write_approved": False,
        "scientific_validation": "unvalidated",
        "not_executed": True,
        "cannot_prove_independence": True,
        "count": count,
        "count_limit": COUNT_LIMIT,
        "max_records": MAX_RECORDS,
        "block_limit": BLOCK_LIMIT,
        "mode": "single_batch" if count <= MAX_RECORDS else "block_pairs",
        "batch_count": len(batches),
        "pair_appearances": stats["pair_appearances"],
        "unique_pairs": stats["unique_pairs"],
        "repeated_coverage": stats["repeated_coverage"],
        "record_batch_counts": stats["record_batch_counts"],
        "batches": [
            {"batch": number, "indices": indices}
            for number, indices in enumerate(batches, start=1)
        ],
    }


def main(argv: list[str] | None = None) -> int:
    try:
        payload = build_plan(_parse_count(argv))
    except _Reject:
        return _emit_error("invalid_arguments", 2)
    except CoverageError:
        return _emit_error("coverage_check_failed", 1)
    if not _emit(sys.stdout, payload):
        _emit(sys.stderr, _error_payload("output_io"))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
