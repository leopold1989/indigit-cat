"""Offline structured-answer checker against a road-load brief (RD72-G14)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path

from tools.design_study.errors import StudyError
from tools.design_study.road_load_brief import print_road_load_brief
from tools.qa.rd72_answer_input import AnswerInputError, parse_answer_bytes, parse_answer_text


def _safe_diag(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return "$study"
    return value.replace("\\", "/")[:240]


def _load_brief(study: Path) -> dict:
    chunks: list[str] = []

    def capture(text: str, _name: str) -> None:
        chunks.append(text)

    try:
        print_road_load_brief(study, capture)
    except StudyError as error:
        raise AnswerInputError(f"study brief error: {error.code}: {_safe_diag(error.path)}: {error.reason}") from error
    except OSError as error:
        raise AnswerInputError(f"cannot read study: {_safe_diag(str(error.filename or study))}") from error
    if not chunks:
        raise AnswerInputError("brief produced no stdout payload")
    return json.loads(chunks[0])


def _round_display(value: float, decimals: int) -> Decimal:
    quant = Decimal(1).scaleb(-decimals)
    return Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_EVEN)


def _comparison(brief: dict, scenario_id: str) -> dict | None:
    for row in brief["comparisons"]:
        if row["scenario_id"] == scenario_id:
            return row
    return None


def check_assertion(brief: dict, assertion: dict) -> dict:
    kind = assertion["type"]
    result = {
        "assertion_id": assertion["id"],
        "type": kind,
        "verdict": "insufficient",
        "scenario_id": assertion.get("scenario_id"),
        "refs": {},
        "reason": "",
    }
    if kind == "preferred":
        row = _comparison(brief, assertion["scenario_id"])
        if row is None:
            result["reason"] = "scenario_id not present in brief comparisons"
            return result
        result["refs"] = {"preferred": row["preferred"], "case_ids": row["case_ids"]}
        if row["preferred"] == "unknown":
            result["verdict"] = "insufficient"
            result["reason"] = "brief preferred is unknown; evidence incomplete"
        elif row["preferred"] == assertion["value"]:
            result["verdict"] = "supported"
            result["reason"] = "preferred matches brief comparison"
        else:
            result["verdict"] = "contradicted"
            result["reason"] = f"brief preferred is {row['preferred']!r}"
        return result

    if kind == "saving_W":
        row = _comparison(brief, assertion["scenario_id"])
        if row is None:
            result["reason"] = "scenario_id not present in brief comparisons"
            return result
        candidate = assertion["candidate_id"]
        actual = row["savings_W"].get(candidate)
        result["refs"] = {
            "candidate_id": candidate,
            "case_id": row["case_ids"].get(candidate),
            "saving_W_unrounded": actual,
            "unit": brief["units"]["savings_W"],
        }
        if actual is None:
            result["verdict"] = "insufficient"
            result["reason"] = "saving_W unavailable in brief"
            return result
        if brief["units"]["savings_W"] != "W":
            result["verdict"] = "insufficient"
            result["reason"] = "brief units.savings_W is not W; refusing unit conversion"
            return result
        claimed = assertion["value"]
        decimals = assertion.get("display_decimals")
        if decimals is None:
            match = math.isclose(actual, claimed, rel_tol=0.0, abs_tol=0.0) or actual == claimed
            if match:
                result["verdict"] = "supported"
                result["reason"] = "unrounded saving_W equals claimed value exactly"
            else:
                result["verdict"] = "contradicted"
                result["reason"] = "unrounded saving_W differs from claimed value"
            return result
        # Round evidence only; claimed must equal that display Decimal (no second rounding).
        try:
            actual_d = _round_display(actual, decimals)
            claimed_d = Decimal(str(claimed))
        except Exception:
            result["verdict"] = "insufficient"
            result["reason"] = "saving_W display comparison failed"
            return result
        result["refs"]["display_decimals"] = decimals
        result["refs"]["saving_W_display"] = format(actual_d, "f")
        if claimed_d == actual_d:
            result["verdict"] = "supported"
            result["reason"] = (
                f"claimed saving_W equals evidence display at {decimals} decimal place(s) "
                "(ROUND_HALF_EVEN on evidence only)"
            )
        else:
            result["verdict"] = "contradicted"
            result["reason"] = "claimed saving_W is not equal to evidence display value"
        return result

    if kind == "index_numerical_reproduction":
        actual = brief.get("index_numerical_reproduction")
        result["refs"] = {"index_numerical_reproduction": actual}
        if actual is None:
            result["reason"] = "brief missing index_numerical_reproduction"
            return result
        if actual == assertion["value"]:
            result["verdict"] = "supported"
            result["reason"] = "static index status matches"
        else:
            result["verdict"] = "contradicted"
            result["reason"] = f"brief index status is {actual!r}"
        return result

    # replay_receipt_state
    replay = brief.get("replay") or {}
    receipts = replay.get("receipts") or []
    index = assertion["receipt_index"]
    result["refs"] = {
        "replay_status": replay.get("status"),
        "receipt_count": len(receipts),
        "receipt_index": index,
    }
    if not receipts:
        result["verdict"] = "insufficient"
        result["reason"] = "no replay receipts in brief"
        return result
    if index >= len(receipts):
        result["verdict"] = "insufficient"
        result["reason"] = "receipt_index out of range"
        return result
    receipt = receipts[index]
    result["refs"]["receipt_path"] = receipt.get("path")
    result["refs"]["receipt_state"] = receipt.get("state")
    result["refs"]["receipt_sha256"] = receipt.get("sha256")
    if receipt.get("state") == assertion["value"]:
        result["verdict"] = "supported"
        result["reason"] = "receipt state matches; receipt_verified ≠ full index reproduction"
    else:
        result["verdict"] = "contradicted"
        result["reason"] = f"receipt state is {receipt.get('state')!r}"
    return result


def evaluate(study: Path, answer: dict) -> tuple[dict, int]:
    brief = _load_brief(study)
    if brief.get("study_identity") != answer["study_identity"]:
        raise AnswerInputError("study_identity does not match brief")
    if answer["index_sha256"] != brief.get("index_sha256"):
        raise AnswerInputError("index_sha256 does not match brief")
    if brief.get("schema") != "longitudinal-road-load-brief-1":
        raise AnswerInputError("unsupported or missing brief schema version")
    results = [check_assertion(brief, item) for item in answer["assertions"]]
    payload = {
        "schema": "rd72-answer-check-result-1",
        "study_identity": brief["study_identity"],
        "index_sha256": brief["index_sha256"],
        "scientific_validation": brief.get("scientific_validation"),
        "results": results,
    }
    verdicts = {item["verdict"] for item in results}
    if verdicts == {"supported"}:
        return payload, 0
    if "contradicted" in verdicts or "insufficient" in verdicts:
        return payload, 1
    return payload, 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -B -m tools.qa.rd72_answer_check")
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--answer", required=True, help="bounded JSON object or @path")
    args = parser.parse_args(argv)
    try:
        raw = args.answer
        if raw.startswith("@"):
            path = Path(raw[1:])
            data = path.read_bytes()
            answer = parse_answer_bytes(data)
        else:
            answer = parse_answer_text(raw)
        payload, code = evaluate(args.study, answer)
    except AnswerInputError as error:
        print(json.dumps({"error": {"code": "input", "reason": str(error)}}, sort_keys=True), file=sys.stderr)
        return 2
    except (OSError, OverflowError, ValueError, RecursionError) as error:
        print(
            json.dumps(
                {"error": {"code": "input", "reason": _safe_diag(getattr(error, "filename", None) or type(error).__name__)}},
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 2
    print(json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
