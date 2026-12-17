"""One absolute design target on stdin; the local planner computes impact and does not write or solve."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from tools.design_study.errors import StudyError
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_screen import _project

_OUT = "rd72-design-intent-review-1"
_IN = "rd72-design-intent-1"
_SCREEN = "rd72-design-intent-screen-1"
_SCREEN_SCHEMA = "rd72-proposal-screen-1"
_PAIRS = {"mass-kg": "kg", "drag-area-m2": "m^2"}
_TARGET = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z")
_FIELDS = frozenset({"schema", "parameter", "target", "unit"})
_PROJECTED = (
    "original", "study_identity", "parameter", "affected_cases", "affected_case_count",
    "unchanged_case_count", "case_count", "estimated_rows", "estimated_runs", "estimated_replays",
    "estimated_invocations", "invocations_started", "newly_started", "old_batch_remainder",
    "further_runs_authorized", "results", "scientific_validation", "pilot_write_approved",
)
_ERRORS = frozenset({"invalid_arguments", "invalid_intent", "rejected_proposal", "input_io"})
_STDIN_MAX = 4096
_STDOUT_MAX = 8192
_SCREEN_MAX = 16384


class _Args(Exception): pass


class _Intent(Exception): pass


class _Stdin(Exception): pass


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise _Args()
        setattr(namespace, self.dest, values)


class _Switch(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, False) is True or values not in (None, []):
            raise _Args()
        setattr(namespace, self.dest, True)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise _Args()


def _arguments(argv: list[str]) -> tuple[Path, bool]:
    parser = _Parser(prog="python -B -m tools.qa.rd72_design_intent", add_help=False, allow_abbrev=False)
    parser.add_argument("--input", required=True, type=Path, action=_Once)
    parser.add_argument("--include-screen", nargs=0, default=False, action=_Switch)
    parsed = parser.parse_args(argv)
    source = parsed.input
    if not isinstance(source, Path) or parsed.include_screen not in (False, True):
        raise _Args()
    return source, parsed.include_screen is True


def _read_once() -> bytes:
    try:
        stream = sys.stdin.buffer
    except (AttributeError, OSError, ValueError):
        raise _Stdin() from None
    try:
        check = getattr(stream, "isatty", None)
        if callable(check) and check():
            raise _Intent()
        data = stream.read(_STDIN_MAX + 1)
    except _Intent:
        raise
    except (OSError, ValueError, AttributeError):
        raise _Stdin() from None
    if not isinstance(data, (bytes, bytearray)):
        raise _Stdin()
    return bytes(data)


def _pairs(items: list[tuple[Any, Any]]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for key, value in items:
        if not isinstance(key, str) or key in found:
            raise ValueError("duplicate")
        found[key] = value
    return found


def _intent(raw: bytes) -> tuple[str, str]:
    if type(raw) is not bytes or not raw or len(raw) > _STDIN_MAX:
        raise _Intent()
    if raw.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")):
        raise _Intent()
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
    except _Intent:
        raise
    except (UnicodeError, json.JSONDecodeError, ValueError, RecursionError, TypeError):
        raise _Intent() from None
    if not isinstance(document, dict) or set(document) != _FIELDS:
        raise _Intent()
    schema, parameter, target, unit = (document[name] for name in ("schema", "parameter", "target", "unit"))
    if not all(isinstance(item, str) for item in (schema, parameter, target, unit)):
        raise _Intent()
    if schema != _IN or unit != _PAIRS.get(parameter):
        raise _Intent()
    if not target.isascii() or not 1 <= len(target) <= 64 or _TARGET.fullmatch(target) is None:
        raise _Intent()
    return parameter, target


def _plan(source: Path, parameter: str, target: str) -> dict[str, Any]:
    if parameter == "mass-kg":
        proposal = propose(source, mass_kg=target)
    else:
        proposal = propose(source, drag_area_m2=target)
    if not isinstance(proposal, dict):
        raise ValueError("planner")
    return proposal


def _review(raw: bytes, proposal: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "schema": _OUT,
        "status": "proposed",
        "intent_sha256": hashlib.sha256(raw).hexdigest(),
    }
    for key in _PROJECTED:
        body[key] = proposal[key]
    return body


def _success_text(body: dict[str, Any], limit: int = _STDOUT_MAX) -> str:
    line = json.dumps(body, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    if len(line.encode("ascii")) > limit:
        raise OSError("bounded output")
    return line


def _same(review: dict[str, Any], screen: object) -> None:
    original = review.get("original") if isinstance(review, dict) else None
    rows = screen.get("scenarios") if isinstance(screen, dict) else None
    cases = review.get("affected_cases") if isinstance(review, dict) else None
    fresh = review.get("study_identity")
    agreed = (
        isinstance(screen, dict) and isinstance(original, dict) and isinstance(rows, list) and isinstance(cases, list)
        and len(rows) == len(cases) == 4 and fresh not in (None, original.get("study_identity"))
        and screen.get("schema") == _SCREEN_SCHEMA and screen.get("scope") == "analytical_initial_road_load_only"
        and original.get("study_identity") == screen.get("original_study_identity")
        and original.get("source_sha256") == screen.get("source_sha256") and fresh == screen.get("proposal_study_identity")
        and screen.get("parameter") == review.get("parameter") and screen.get("source") == "assumed"
        and screen.get("results") == review.get("results") == "unknown"
        and screen.get("scientific_validation") == review.get("scientific_validation") == "unvalidated"
        and screen.get("invocations_started") == review.get("invocations_started") == review.get("newly_started") == 0
        and screen.get("further_runs_authorized") is review.get("further_runs_authorized") is False
        and screen.get("pilot_write_approved") is review.get("pilot_write_approved") is False
    )
    if not agreed:
        raise ValueError("screen")
    try:
        left = {(row["scenario_id"], row["before_case_id"], row["after_case_id"], row["candidate_id"]) for row in rows}
        right = {(case["scenario_id"], case["before_case_id"], case["after_case_id"], case["candidate_id"]) for case in cases}
    except (TypeError, KeyError, AttributeError):
        raise ValueError("screen") from None
    if left != right or len(left) != 4:
        raise ValueError("screen")


def _bundle(raw: bytes, proposal: dict[str, Any], *, keep_faults: bool = False) -> dict[str, Any]:
    review = _review(raw, proposal)
    try:
        screen = _project(proposal)
    except StudyError:
        raise
    except (Exception, SystemExit) as error:
        # Command output stays a fixed rejection. review_pair keeps the original fault.
        if keep_faults and isinstance(error, (RuntimeError, SystemExit)):
            raise
        raise ValueError("screen") from None
    _same(review, screen)
    return {"schema": _SCREEN, "review": review, "screen": screen}


def _error_text(code: str) -> str:
    if code not in _ERRORS:
        code = "rejected_proposal"
    line = json.dumps(
        {"schema": _OUT, "status": "rejected", "error": code},
        ensure_ascii=True,
        separators=(",", ":"),
    )
    return line + "\n"


def _write(stream, text: str) -> None:
    data = text.encode("ascii")
    buffer = stream.buffer
    written = buffer.write(data)
    # None means a non-blocking device accepted no bytes. A short count is not success.
    if written != len(data):
        raise OSError("short write")
    buffer.flush()


def _sink_failed_stdio() -> None:
    # python -m only. Shutdown flushes the failed buffer, ignores OSError, and exits 120.
    try:
        null = os.open(os.devnull, os.O_WRONLY)
        try:
            if null < 3:
                spare = os.dup(null)
                os.close(null)
                null = spare
            for number in (1, 2):
                try:
                    os.dup2(null, number)
                except OSError:
                    pass
        finally:
            os.close(null)
    except OSError:
        return


def _fail(code: str) -> int:
    try:
        _write(sys.stderr, _error_text(code))
    except (OSError, ValueError, AttributeError):
        return 1
    return 2


def main(argv: list[str] | None = None) -> int:
    try:
        source, include = _arguments(list(sys.argv[1:] if argv is None else argv))
        raw = _read_once()
        parameter, target = _intent(raw)
        proposal = _plan(source, parameter, target)
        if include:
            text = _success_text(_bundle(raw, proposal), _SCREEN_MAX)
        else:
            text = _success_text(_review(raw, proposal))
    except _Args:
        return _fail("invalid_arguments")
    except _Stdin:
        return _fail("input_io")
    except _Intent:
        return _fail("invalid_intent")
    except StudyError:
        return _fail("rejected_proposal")
    except (KeyError, TypeError, ValueError):
        return _fail("rejected_proposal")
    except OSError:
        return 1
    try:
        _write(sys.stdout, text)
    except (OSError, ValueError, AttributeError):
        return 1
    return 0


def review_pair(source: Path, raw: bytes) -> tuple[bytes, bytes]:
    """Return one proposal's include-screen JSON bytes and that screen's UTF-8 HTML."""
    # main() never calls this, so a JSON-only review does not render HTML.
    if not isinstance(source, Path) or type(raw) is not bytes:
        raise _Args()
    try:
        parameter, target = _intent(raw)
        proposal = _plan(source, parameter, target)
        body = _bundle(raw, proposal, keep_faults=True)
        text = _success_text(body, _SCREEN_MAX)
        from tools.qa.rd72_proposal_screen_report import render_html
        page = render_html(body["screen"])
        review, html = text.encode("ascii"), page.encode("utf-8") if type(page) is str else b""
        if not review or not html:
            raise ValueError("screen")
    except StudyError:
        raise ValueError("rejected_proposal") from None
    except (KeyError, TypeError, ValueError):
        raise ValueError("rejected_proposal") from None
    return review, html


if __name__ == "__main__":
    status = main()
    if status == 1:
        _sink_failed_stdio()
    raise SystemExit(status)
