"""Offline structured-answer checker against a road-load brief (RD72-G14)."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_EVEN
from pathlib import Path

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.record_io import MAX_METADATA_BYTES
from tools.design_study.road_load_brief import print_road_load_brief
from tools.qa.rd72_answer_input import AnswerInputError, parse_answer_file, parse_answer_text
from tools.qa.rd72_output import write_complete


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, _message: str) -> None:
        raise AnswerInputError("expected --study PATH and --answer JSON or @FILE")


def _load_brief(study: Path) -> dict:
    chunks: list[str] = []

    def capture(text: str, _name: str) -> None:
        if len(text.encode("utf-8")) > MAX_METADATA_BYTES:
            raise AnswerInputError("study brief exceeds the metadata output budget")
        chunks.append(text)

    try:
        print_road_load_brief(study, capture)
    except StudyError as error:
        if error.code == ErrorCode.IO:
            raise AnswerInputError("cannot read study evidence; check the path and permissions") from error
        raise AnswerInputError(f"study brief error ({error.code}); check the archived evidence") from error
    except OSError as error:
        raise AnswerInputError("cannot read study evidence; check the path and permissions") from error
    if not chunks:
        raise AnswerInputError("brief produced no stdout payload")
    return _parse_brief(chunks[0])


def _parse_brief(text: str) -> dict:
    if len(text.encode("utf-8")) > MAX_METADATA_BYTES:
        raise AnswerInputError("study brief exceeds the metadata output budget")
    return json.loads(text, parse_float=Decimal)


def _round_display(value: Decimal, decimals: int) -> Decimal:
    # Leave room for a carry into a new integer digit after rounding.
    precision = max(1, value.adjusted() + decimals + 2)
    context = Context(prec=precision, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation])
    return value.quantize(Decimal(f"1e-{decimals}"), context=context)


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
            "saving_W_unrounded": float(actual) if isinstance(actual, Decimal) else actual,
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
        evidence = Decimal(str(actual))
        claimed = Decimal(str(assertion["value"]))
        decimals = assertion.get("display_decimals")
        if decimals is None:
            if evidence == claimed:
                result["verdict"] = "supported"
                result["reason"] = "unrounded saving_W equals claimed value exactly"
            else:
                result["verdict"] = "contradicted"
                result["reason"] = "unrounded saving_W differs from claimed value"
            return result
        displayed = _round_display(evidence, decimals)
        result["refs"]["display_decimals"] = decimals
        result["refs"]["saving_W_display"] = format(displayed, "f")
        if claimed == displayed:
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

    # replay_receipt_state — optional receipt_sha256 XOR receipt_index (default 0)
    replay = brief.get("replay") or {}
    receipts = list(replay.get("receipts") or [])
    cited = assertion.get("receipt_sha256")
    result["refs"] = {
        "replay_status": replay.get("status"),
        "receipt_count": len(receipts),
    }
    if not receipts:
        result["verdict"] = "insufficient"
        result["reason"] = "no replay receipts in brief"
        return result
    if cited is not None:
        result["refs"]["receipt_sha256"] = cited
        hits = [(i, row) for i, row in enumerate(receipts) if row.get("sha256") == cited]
        if len(hits) != 1:
            result["verdict"] = "insufficient"
            result["reason"] = (
                "receipt_sha256 matches multiple receipts; refusing to guess"
                if hits else "receipt_sha256 not found among brief receipts"
            )
            return result
        index, receipt = hits[0]
    else:
        index = assertion["receipt_index"]
        if index >= len(receipts):
            result["refs"]["receipt_index"] = index
            result["verdict"] = "insufficient"
            result["reason"] = "receipt_index out of range"
            return result
        receipt = receipts[index]
    result["refs"]["receipt_index"] = index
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
    return _evaluate_brief(_load_brief(study), answer)


def _evaluate_brief(brief: dict, answer: dict) -> tuple[dict, int]:
    """Apply the original assertion checks to an internally verified projection."""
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
    parser = _ArgumentParser(prog="python -B -m tools.qa.rd72_answer_check")
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--answer", required=True, help="bounded JSON object or @path")
    try:
        args = parser.parse_args(argv)
        raw = args.answer
        if raw.startswith("@"):
            answer = parse_answer_file(Path(raw[1:]))
        else:
            answer = parse_answer_text(raw)
        payload, code = evaluate(args.study, answer)
    except AnswerInputError as error:
        text = json.dumps({"error": {"code": "input", "reason": str(error)}}, sort_keys=True) + "\n"
        return 2 if write_complete(sys.stderr, text) else 1
    text = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    return code if write_complete(sys.stdout, text) else 1


if __name__ == "__main__":
    raise SystemExit(main())
