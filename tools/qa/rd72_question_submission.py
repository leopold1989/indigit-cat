"""Convert card-oriented slot/locator sheets into rd72-question-answer-1 for the existing scorer."""

from __future__ import annotations

import argparse
import errno
import json
import os
import sys
from pathlib import Path
from typing import Any

from tools.qa.rd72_question_check import _exit_code, score_sheet
from tools.qa.rd72_question_facts import FIXED_FIXTURE_SHA256, load_questions
from tools.qa.rd72_question_input import (
    FACT_KEYS,
    MAX_ANSWERS,
    MAX_BYTES,
    MAX_STRING,
    RESPONSE_MODES,
    Num,
    QuestionInputError,
    _depth_ok,
    _pairs,
    _parse_fact,
    _req_str,
    parse_answer_bytes,
    read_bounded,
)
from tools.qa.rd72_question_slots import SubmissionMapError, convert_sheet

DEFAULT_FIXTURE = Path("tests/design_study/fixtures/rd72_agent/questions.jsonl")
SUBMISSION_SCHEMA = "rd72-question-submission-1"
ANSWER_SCHEMA = "rd72-question-answer-1"
SUBMISSION_FACT_KEYS = FACT_KEYS | frozenset({"slot"})


def _emit(payload: dict) -> None:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    try:
        text.encode(sys.stdout.encoding or "utf-8")
    except UnicodeEncodeError:
        text = json.dumps(payload, ensure_ascii=True, sort_keys=True)
    print(text)


def _fail(error: str, code: int, **extra: Any) -> int:
    body: dict[str, Any] = {"ok": False, "error": error}
    body.update(extra)
    _emit(body)
    return code


def _answer_sheet_text(converted: dict) -> str:
    """Pure rd72-question-answer-1 JSON for graders; no wrapper keys."""
    sheet = {
        "schema": ANSWER_SCHEMA,
        "answers": converted["answers"],
    }
    return json.dumps(sheet, ensure_ascii=False, sort_keys=True) + "\n"


def _write_exclusive(path: Path, text: str) -> None:
    """Create path only when absent. Never truncate or clobber existing/linked paths."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = None
    try:
        fd = os.open(os.fspath(path), flags, 0o644)
    except FileExistsError:
        raise QuestionInputError("output_exists") from None
    except OSError as error:
        # Some platforms surface EEXIST as OSError; never fall through to overwrite.
        if getattr(error, "errno", None) == errno.EEXIST:
            raise QuestionInputError("output_exists") from None
        raise QuestionInputError("cannot_write_output") from None
    try:
        with os.fdopen(fd, "w", encoding="utf-8", closefd=True) as handle:
            fd = None
            handle.write(text)
    except Exception:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.unlink(os.fspath(path))
        except OSError:
            pass
        raise QuestionInputError("cannot_write_output") from None


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        _emit({
            "ok": False,
            "error": "invalid_arguments",
            "hint": "Run python -B -m tools.qa.rd72_question_submission --help; "
                    "use convert --sheet FILE [--out FILE] or check --sheet FILE.",
        })
        self.exit(2)


def _parse_submission_fact(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise QuestionInputError("fact must be an object")
    if set(raw) - SUBMISSION_FACT_KEYS:
        raise QuestionInputError("unknown field")
    # Presence is raw key existence, including null, "", and non-strings.
    # Do not drop those keys and then treat the locator as absent.
    has_slot = "slot" in raw
    has_fact_id = "fact_id" in raw
    if not has_slot and not has_fact_id and "kind" not in raw:
        raise QuestionInputError("invalid fact value")
    payload = {key: value for key, value in raw.items() if key != "slot"}
    fact_id = raw.get("fact_id") if has_fact_id else None
    fact_id_parsable = (
        type(fact_id) is str
        and fact_id != ""
        and "\x00" not in fact_id
        and len(fact_id) <= 128
    )
    if not fact_id_parsable:
        # Shared fact parser requires a string id. The placeholder is removed
        # or replaced by the original value so a blank locator cannot disappear.
        payload["fact_id"] = "slot-pending"
    if "kind" not in raw or type(raw.get("kind")) is not str:
        raise QuestionInputError("invalid string")
    parsed = _parse_fact(payload)
    if has_fact_id:
        parsed["fact_id"] = fact_id
    else:
        parsed.pop("fact_id", None)
    if has_slot:
        parsed["slot"] = raw.get("slot")
    return parsed


def parse_submission_bytes(data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        raise QuestionInputError("input exceeds byte budget")
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError:
        raise QuestionInputError("invalid text") from None
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise QuestionInputError("input exceeds byte budget")
    if not _depth_ok(raw):
        raise QuestionInputError("answer structure too deep")
    try:
        payload = json.loads(raw, parse_float=Num, parse_int=Num, object_pairs_hook=_pairs)
    except QuestionInputError:
        raise
    except RecursionError:
        raise QuestionInputError("answer structure too deep") from None
    except OverflowError:
        raise QuestionInputError("number out of range") from None
    except json.JSONDecodeError:
        raise QuestionInputError("invalid JSON") from None
    if not isinstance(payload, dict):
        raise QuestionInputError("invalid answer sheet")
    schema = payload.get("schema")
    if schema == ANSWER_SCHEMA:
        return parse_answer_bytes(data)
    if schema != SUBMISSION_SCHEMA:
        raise QuestionInputError("unsupported answer schema")
    if set(payload) - frozenset({"schema", "answers"}) or {"schema", "answers"} - set(payload):
        raise QuestionInputError("unknown field")
    answers = payload.get("answers")
    if not isinstance(answers, list) or not answers or len(answers) > MAX_ANSWERS:
        raise QuestionInputError("invalid answer sheet")
    parsed = []
    seen: set[str] = set()
    for item in answers:
        if not isinstance(item, dict):
            raise QuestionInputError("unknown field")
        allowed = frozenset({
            "question_id", "response_mode", "facts", "evidence_ref_ids", "refusal",
        })
        if set(item) - allowed:
            raise QuestionInputError("unknown field")
        qid = _req_str(item, "question_id", limit=128)
        if qid in seen:
            raise QuestionInputError("duplicate question_id")
        seen.add(qid)
        mode = _req_str(item, "response_mode", limit=64)
        if mode not in RESPONSE_MODES:
            raise QuestionInputError("unknown response_mode")
        facts_raw = item.get("facts", [])
        if facts_raw is None:
            facts_raw = []
        if not isinstance(facts_raw, list) or len(facts_raw) > 32:
            raise QuestionInputError("invalid answer sheet")
        facts = [_parse_submission_fact(fact) for fact in facts_raw]
        refs_raw = item.get("evidence_ref_ids", [])
        if refs_raw is None:
            refs_raw = []
        if not isinstance(refs_raw, list) or len(refs_raw) > 32:
            raise QuestionInputError("invalid answer sheet")
        refs = []
        for ref in refs_raw:
            if type(ref) is not str or not ref or len(ref) > 128:
                raise QuestionInputError("invalid answer sheet")
            refs.append(ref)
        refusal = None
        if "refusal" in item and item.get("refusal") is not None:
            refusal = _req_str(item, "refusal", limit=MAX_STRING)
        parsed.append({
            "question_id": qid,
            "response_mode": mode,
            "facts": facts,
            "evidence_ref_ids": refs,
            "refusal": refusal,
        })
    return {"schema": SUBMISSION_SCHEMA, "answers": parsed}


def load_sheet(path: Path) -> dict:
    data = read_bounded(path, MAX_BYTES)
    return parse_submission_bytes(data)


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except QuestionInputError as error:
        return _fail(str(error), 1)
    except SubmissionMapError as error:
        return _fail("unmapped_or_ambiguous", 1, detail=str(error))
    except RecursionError:
        return _fail("answer structure too deep", 1)
    except OverflowError:
        return _fail("number out of range", 1)


def _main(argv: list[str] | None = None) -> int:
    parser = _ArgumentParser(description="RD72 card-slot submission converter")
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE))
    sub = parser.add_subparsers(dest="cmd", required=True)
    convert_p = sub.add_parser("convert")
    convert_p.add_argument("--sheet", required=True)
    convert_p.add_argument("--out")
    check_p = sub.add_parser("check")
    check_p.add_argument("--sheet", required=True)
    args = parser.parse_args(argv)
    try:
        questions = load_questions(Path(args.fixture))
    except QuestionInputError as error:
        return _fail(str(error), 2)
    try:
        sheet = load_sheet(Path(args.sheet))
    except QuestionInputError as error:
        code = 2 if str(error) == "cannot_read_input" else 1
        return _fail(str(error), code)
    try:
        converted = convert_sheet(questions, sheet)
    except SubmissionMapError as error:
        return _fail("unmapped_or_ambiguous", 1, detail=str(error))
    if args.cmd == "convert":
        text = _answer_sheet_text(converted)
        if args.out:
            try:
                _write_exclusive(Path(args.out), text)
            except QuestionInputError as error:
                return _fail(str(error), 1)
        # Successful convert stdout is grader-ready answer JSON only (no wrapper keys).
        try:
            text.encode(sys.stdout.encoding or "utf-8")
            out_text = text
        except UnicodeEncodeError:
            sheet = {
                "schema": ANSWER_SCHEMA,
                "answers": converted["answers"],
            }
            out_text = json.dumps(sheet, ensure_ascii=True, sort_keys=True) + "\n"
        sys.stdout.write(out_text)
        return 0
    report = score_sheet(questions, converted)
    report["fixture_sha256"] = FIXED_FIXTURE_SHA256
    report["fixed_set"] = True
    report["converted_from"] = sheet.get("schema")
    code = _exit_code(report)
    _emit({"ok": code == 0, "report": report})
    return code

if __name__ == "__main__":
    sys.exit(main())
