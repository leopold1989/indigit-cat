"""Bounded parser for RD72-G19 structured answer sheets. Stdlib only."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

SCHEMA = "rd72-question-answer-1"
MAX_ANSWER_BYTES = 65_536
MAX_ANSWERS = 18
MAX_FACTS = 16
MAX_DEPTH = 8
MAX_STRING = 400
DECIMAL_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_ID_RE = re.compile(r"^rd72-g9-q[0-9]{2}$")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_]{1,80}$")
_REF_RE = re.compile(r"^E-[A-Z0-9-]{1,40}$")
_FACT_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_MODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
_UNIT_RE = re.compile(r"^[A-Za-z0-9_./-]{1,16}$")
_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
ROOT_KEYS = frozenset({"schema", "study_identity", "answers"})
ANSWER_KEYS = frozenset({"id", "mode", "evidence", "facts", "inferences"})
FACT_KEYS = frozenset({
    "fact_id", "value", "unit", "low", "high", "relation",
    "candidate", "scenario", "field", "speed_label", "requires", "role",
})


class Lit(str):
    """JSON number kept as its original literal."""


class CheckError(ValueError):
    """Safe, path-free rejection of an answer sheet or question corpus."""


def _pairs(pairs: list[tuple[str, Any]]) -> dict:
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise CheckError("duplicate_key")
        seen.add(key)
        out[key] = value
    return out


def _parse_number(text: str) -> Lit:
    if not DECIMAL_RE.fullmatch(text) or len(text) > 40:
        raise CheckError("non_finite")
    try:
        number = Decimal(text)
    except InvalidOperation as error:
        raise CheckError("non_finite") from error
    if not number.is_finite() or abs(number) >= Decimal("1e12"):
        raise CheckError("non_finite")
    return Lit(text)


def _parse_constant(_name: str) -> Any:
    raise CheckError("non_finite")


def _reject_depth(text: str) -> None:
    depth = 0
    in_str = False
    escape = False
    for char in text:
        if in_str:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_str = False
            continue
        if char == '"':
            in_str = True
        elif char in "{[":
            depth += 1
            if depth > MAX_DEPTH:
                raise CheckError("excessive_input")
        elif char in "}]":
            depth -= 1


def loads(text: str) -> Any:
    if len(text.encode("utf-8")) > MAX_ANSWER_BYTES:
        raise CheckError("excessive_input")
    _reject_depth(text)
    try:
        return json.loads(
            text,
            parse_float=_parse_number,
            parse_int=_parse_number,
            parse_constant=_parse_constant,
            object_pairs_hook=_pairs,
        )
    except CheckError:
        raise
    except json.JSONDecodeError as error:
        raise CheckError("invalid_json") from error
    except RecursionError as error:
        raise CheckError("excessive_input") from error


def _surrogates(node: Any) -> None:
    if isinstance(node, str) and any(0xD800 <= ord(char) <= 0xDFFF for char in node):
        raise CheckError("illegal_encoding")
    if isinstance(node, list):
        for item in node:
            _surrogates(item)
    elif isinstance(node, dict):
        for key, value in node.items():
            _surrogates(key)
            _surrogates(value)


def _string(value: Any, pattern: re.Pattern[str] | None = None, *, limit: int = MAX_STRING) -> str:
    if not isinstance(value, str) or isinstance(value, Lit):
        raise CheckError("wrong_type")
    if not value or len(value) > limit or any(ord(char) < 32 for char in value):
        raise CheckError("excessive_input" if value and len(value) > limit else "wrong_type")
    if pattern is not None and pattern.fullmatch(value) is None:
        raise CheckError("wrong_type")
    return value


def _number_text(value: Any) -> str:
    if isinstance(value, Lit):
        return str(value)
    text = _string(value, DECIMAL_RE, limit=40)
    _parse_number(text)
    return text


def _parse_fact(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise CheckError("wrong_type")
    if set(raw) - FACT_KEYS:
        raise CheckError("unknown_field")
    fact_id = _string(raw.get("fact_id"), _FACT_RE, limit=64)
    entry: dict[str, Any] = {"fact_id": fact_id}
    if "value" in raw and raw["value"] is not None:
        value = raw["value"]
        if isinstance(value, list):
            if len(value) > 8:
                raise CheckError("excessive_input")
            entry["value"] = [_string(item, _TOKEN_RE, limit=64) for item in value]
        elif isinstance(value, Lit) or (isinstance(value, str) and DECIMAL_RE.fullmatch(value)):
            entry["value"] = _number_text(value)
        else:
            entry["value"] = _string(value)
    if "unit" in raw:
        unit = raw["unit"]
        if unit is not None:
            unit = _string(unit, _UNIT_RE, limit=16)
        entry["unit"] = unit
    for key in ("low", "high"):
        if key in raw and raw[key] is not None:
            entry[key] = _number_text(raw[key])
    for key in ("relation", "candidate", "scenario", "field", "speed_label", "requires", "role"):
        if key in raw and raw[key] is not None:
            entry[key] = _string(raw[key], _TOKEN_RE if key != "scenario" else _FACT_RE, limit=64)
    return entry


def parse_answer_text(raw: str, *, known_ids: set[str], study_identity: str) -> dict:
    payload = loads(raw)
    _surrogates(payload)
    if not isinstance(payload, dict):
        raise CheckError("wrong_type")
    if set(payload) - ROOT_KEYS:
        raise CheckError("unknown_field")
    if ROOT_KEYS - set(payload):
        raise CheckError("missing_field")
    if payload["schema"] != SCHEMA:
        raise CheckError("unsupported_schema")
    if payload["study_identity"] != study_identity or _HEX_RE.fullmatch(study_identity) is None:
        raise CheckError("study_identity")
    answers = payload["answers"]
    if not isinstance(answers, list):
        raise CheckError("wrong_type")
    if len(answers) > MAX_ANSWERS:
        raise CheckError("too_many_answers")
    parsed = []
    seen: set[str] = set()
    for item in answers:
        if not isinstance(item, dict):
            raise CheckError("wrong_type")
        if set(item) - ANSWER_KEYS:
            raise CheckError("unknown_field")
        if {"id", "mode", "evidence", "facts"} - set(item):
            raise CheckError("missing_field")
        qid = _string(item["id"], _ID_RE, limit=32)
        if qid in seen:
            raise CheckError("duplicate_id")
        seen.add(qid)
        if qid not in known_ids:
            raise CheckError("unknown_question")
        facts = item["facts"]
        evidence = item["evidence"]
        inferences = item.get("inferences", [])
        if not isinstance(facts, list) or not isinstance(evidence, list) or not isinstance(inferences, list):
            raise CheckError("wrong_type")
        if len(facts) > MAX_FACTS or len(evidence) > 8 or len(inferences) > 8:
            raise CheckError("excessive_input")
        fact_rows = [_parse_fact(fact) for fact in facts]
        fact_ids = [fact["fact_id"] for fact in fact_rows]
        if len(fact_ids) != len(set(fact_ids)):
            raise CheckError("duplicate_id")
        refs = [_string(ref, _REF_RE, limit=40) for ref in evidence]
        if len(refs) != len(set(refs)):
            raise CheckError("duplicate_id")
        parsed.append({
            "id": qid,
            "mode": _string(item["mode"], _MODE_RE, limit=64),
            "evidence": refs,
            "facts": fact_rows,
            "inferences": [_string(tok, _TOKEN_RE) for tok in inferences],
        })
    return {"schema": SCHEMA, "study_identity": study_identity, "answers": parsed}


def parse_answer_bytes(data: bytes, **kwargs: Any) -> dict:
    if data.startswith(b"\xef\xbb\xbf") or b"\x00" in data:
        raise CheckError("illegal_encoding")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CheckError("illegal_encoding") from error
    return parse_answer_text(text, **kwargs)


def read_bounded(path: Path, limit: int) -> bytes:
    try:
        with path.open("rb") as handle:
            blob = handle.read(limit + 1)
    except OSError as error:
        raise CheckError("unreadable") from error
    if len(blob) > limit:
        raise CheckError("excessive_input")
    return blob
