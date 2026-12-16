"""Check structured answers against the in-process road-load brief. No subprocess."""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path

from tools.design_study.errors import StudyError
from tools.design_study.road_load_brief import print_road_load_brief
from tools.qa.rd72_answer_input import MAX_ANSWER_BYTES, AnswerInputError, parse_answer_text

_ABS = re.compile(r"(?<![A-Za-z0-9_])/(?:[^\"\\\s]+/)+[^\"\\\s]*|[A-Za-z]:\\[^\"\s]+")


def _redact(text: str, study: Path) -> str:
    for token in (str(study.resolve()), str(study), study.as_posix()):
        if token:
            text = text.replace(token, "$study")
    return _ABS.sub("$path", text)


def _load_brief(study: Path) -> dict:
    chunks: list[str] = []
    try:
        print_road_load_brief(study, lambda text, _name: chunks.append(text))
    except StudyError as error:
        where = "$study" if Path(str(error.path)).is_absolute() else str(error.path)
        raise AnswerInputError(f"study evidence rejected: {error.code}: {where}") from error
    except OSError as error:
        raise AnswerInputError("cannot read study evidence") from error
    if len(chunks) != 1:
        raise AnswerInputError("brief did not produce one payload")
    try:
        brief = json.loads(chunks[0])
    except json.JSONDecodeError as error:
        raise AnswerInputError("brief output is not JSON") from error
    if brief.get("schema") != "longitudinal-road-load-brief-1":
        raise AnswerInputError("unexpected brief schema")
    return brief


def _quantize(value: float, places: int) -> Decimal:
    token = json.dumps(value, allow_nan=False)
    return Decimal(token).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)


def _same(left: float, right: float) -> bool:
    return json.dumps(left, allow_nan=False) == json.dumps(right, allow_nan=False)


def _result(assertion: dict, **kwargs) -> dict:
    row = {
        "assertion_id": assertion["id"], "type": assertion["type"], "verdict": "insufficient",
        "scenario_id": assertion.get("scenario_id"), "fields": [], "cases": [], "receipts": [],
        "refs": {}, "reason": "",
    }
    row.update(kwargs)
    return row


def _comparison(brief: dict, scenario_id: str):
    for row in brief.get("comparisons") or []:
        if row.get("scenario_id") == scenario_id:
            return row
    return None


def _cases(row: dict) -> list[str]:
    found = []
    for case_id in (row.get("case_ids") or {}).values():
        if isinstance(case_id, str) and case_id not in found:
            found.append(case_id)
    return found


def _preferred(brief: dict, assertion: dict) -> dict:
    row = _comparison(brief, assertion["scenario_id"])
    if row is None:
        return _result(assertion, fields=["comparisons.preferred"],
                       reason="scenario is not in the brief; refusing to extrapolate a preference")
    actual = row.get("preferred")
    result = _result(
        assertion, fields=["comparisons.preferred", "comparisons.savings_W"], cases=_cases(row),
        refs={"preferred": actual, "savings_W_unrounded": row.get("savings_W")},
    )
    if actual == "unknown":
        if assertion["value"] == "unknown":
            result["verdict"] = "supported"
            result["reason"] = "brief records preferred unknown; no winner is inferred"
        else:
            result["reason"] = "brief preferred is unknown; a winner is not supported"
        return result
    if actual == assertion["value"]:
        result["verdict"] = "supported"
        result["reason"] = "preferred matches the unrounded brief comparison"
    else:
        result["verdict"] = "contradicted"
        result["reason"] = (
            f"brief preferred is {actual!r} from unrounded savings; "
            "display rounding is not used and cannot change the winner"
        )
    return result


def _saving(brief: dict, assertion: dict) -> dict:
    candidate = assertion["candidate_id"]
    row = _comparison(brief, assertion["scenario_id"])
    fields = ["comparisons.savings_W." + candidate, "units.savings_W"]
    if row is None:
        return _result(assertion, fields=fields,
                       reason="scenario is not in the brief; refusing to extrapolate a saving")
    actual = (row.get("savings_W") or {}).get(candidate)
    case_id = (row.get("case_ids") or {}).get(candidate)
    result = _result(
        assertion, fields=fields, cases=[case_id] if isinstance(case_id, str) else [],
        refs={"candidate_id": candidate, "case_id": case_id, "saving_W_unrounded": actual,
              "unit": (brief.get("units") or {}).get("savings_W")},
    )
    if result["refs"]["unit"] != "W":
        result["reason"] = "brief savings unit is not W; refusing unit conversion"
        return result
    if actual is None:
        if assertion["value"] is None:
            result["verdict"] = "supported"
            result["reason"] = "brief saving is null; no wattage is inferred"
        else:
            result["reason"] = "saving_W is null in the brief; a numeric saving is not supported"
        return result
    if assertion["value"] is None:
        result["verdict"] = "contradicted"
        result["reason"] = "brief has a finite saving_W; null is not the recorded value"
        return result
    places = assertion.get("display_decimals")
    if places is None:
        if _same(assertion["value"], actual):
            result["verdict"] = "supported"
            result["reason"] = "unrounded saving_W matches exactly, in W, with no tolerance"
        else:
            result["verdict"] = "contradicted"
            result["reason"] = "unrounded saving_W differs; no tolerance is applied"
        return result
    shown = _quantize(actual, places)
    result["refs"].update(display_decimals=places, rounding="half-even", saving_W_display=format(shown, "f"))
    if _quantize(assertion["value"], places) == shown:
        result["verdict"] = "supported"
        result["reason"] = (
            f"display saving matches at {places} decimal places, ROUND_HALF_EVEN; "
            "unrounded value is unchanged and is not used to reorder winners"
        )
    else:
        result["verdict"] = "contradicted"
        result["reason"] = "display-rounded saving_W differs under ROUND_HALF_EVEN"
    return result


def _index(brief: dict, assertion: dict) -> dict:
    actual = brief.get("index_numerical_reproduction")
    result = _result(
        assertion, fields=["index_numerical_reproduction"],
        refs={"index_numerical_reproduction": actual, "replay_status": (brief.get("replay") or {}).get("status")},
    )
    if not isinstance(actual, str):
        result["reason"] = "brief has no static index status"
    elif actual == assertion["value"]:
        result["verdict"] = "supported"
        result["reason"] = "static index status matches; replay receipts are a separate field"
    else:
        result["verdict"] = "contradicted"
        result["reason"] = f"static index status is {actual!r}; a receipt state is not this field"
    return result


def _select_receipt(replay: dict, assertion: dict) -> tuple[dict | None, str]:
    receipts = list(replay.get("receipts") or [])
    sha, index = assertion.get("receipt_sha256"), assertion.get("receipt_index")
    if sha is not None:
        matches = [item for item in receipts if item.get("sha256") == sha]
        return (matches[0], "") if len(matches) == 1 else (None, "no single receipt has that sha256")
    if index is not None:
        if index >= len(receipts):
            return None, "receipt_index is outside the archived receipts"
        return receipts[index], ""
    if len(receipts) == 1:
        return receipts[0], ""
    if not receipts:
        return None, "no replay receipt is archived; a state is not invented"
    return None, "multiple receipts are not combined into one state"


def _receipt(brief: dict, assertion: dict) -> dict:
    replay = brief.get("replay") or {}
    result = _result(
        assertion, fields=["replay.receipts.state"],
        refs={"replay_status": replay.get("status"), "receipt_count": len(replay.get("receipts") or [])},
    )
    receipt, why = _select_receipt(replay, assertion)
    if receipt is None:
        result["reason"] = why
        return result
    path = receipt.get("path") if isinstance(receipt.get("path"), str) and not str(receipt.get("path")).startswith("/") else None
    result["receipts"] = [path] if path else []
    result["refs"].update(receipt_state=receipt.get("state"), receipt_sha256=receipt.get("sha256"), receipt_path=path)
    if receipt.get("state") == assertion["value"]:
        result["verdict"] = "supported"
        result["reason"] = "one receipt state matches; receipts are not merged and are not the static index"
    else:
        result["verdict"] = "contradicted"
        result["reason"] = f"that receipt state is {receipt.get('state')!r}; partial receipts are not upgraded"
    return result


def check_assertion(brief: dict, assertion: dict) -> dict:
    return {"preferred": _preferred, "saving_W": _saving, "index_numerical_reproduction": _index,
            "replay_receipt_state": _receipt}[assertion["type"]](brief, assertion)


def evaluate(study: Path, answer: dict) -> tuple[dict, int]:
    brief = _load_brief(study)
    if answer["study_identity"] != brief.get("study_identity"):
        raise AnswerInputError("study_identity does not match the checked brief")
    if answer["index_sha256"] != brief.get("index_sha256"):
        raise AnswerInputError("index_sha256 does not match the checked brief")
    results = [check_assertion(brief, item) for item in answer["assertions"]]
    payload = {
        "schema": "rd72-answer-check-result-1", "study_identity": brief.get("study_identity"),
        "index_sha256": brief.get("index_sha256"), "scientific_validation": brief.get("scientific_validation"),
        "results": results,
    }
    code = 0 if results and all(item["verdict"] == "supported" for item in results) else 1
    return payload, code


def _read_answer(raw: str) -> str:
    if not raw.startswith("@"):
        return raw
    with Path(raw[1:]).open("rb") as stream:
        data = stream.read(MAX_ANSWER_BYTES + 1)
    if len(data) > MAX_ANSWER_BYTES:
        raise AnswerInputError("answer exceeds byte budget")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise AnswerInputError("answer must be UTF-8") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -B -m tools.qa.rd72_answer_check")
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--answer", required=True, help="bounded JSON object or @path")
    args = parser.parse_args(argv)
    try:
        payload, code = evaluate(args.study, parse_answer_text(_read_answer(args.answer)))
    except AnswerInputError as error:
        print(_redact(json.dumps({"error": {"code": "input", "reason": str(error)}}, sort_keys=True), args.study),
              file=sys.stderr)
        return 2
    except OSError:
        print(_redact(json.dumps({"error": {"code": "io", "reason": "cannot read answer"}}, sort_keys=True), args.study),
              file=sys.stderr)
        return 2
    print(_redact(json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":")), args.study))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
