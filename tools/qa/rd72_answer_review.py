"""Review exactly one caller-selected RD72 request, without running a solver."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from tools.design_study.errors import StudyError
from tools.design_study.road_load_brief import _brief_text
from tools.qa.rd72_answer_check import _evaluate_brief, _parse_brief
from tools.qa.rd72_answer_input import AnswerInputError, MAX_ANSWER_BYTES, parse_answer_bytes
from tools.qa.rd72_answer_request import RequestError, _check_scenario_id, _request_from_evidence
from tools.qa.rd72_output import write_complete
from tools.qa.rd72_request_evidence import _review_evidence

SCHEMA = "rd72-answer-review-1"
MAX_OUTPUT_BYTES = 16384


class ReviewError(ValueError):
    def __init__(self, classification, code=2):
        self.classification, self.code = classification, code


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        raise ReviewError("invalid_arguments")


def _read_answer(path):
    try:
        with path.open("rb", buffering=0) as stream:
            data = stream.read(MAX_ANSWER_BYTES + 1)
    except (OSError, ValueError) as error:
        raise ReviewError("answer_io") from error
    try:
        answer = parse_answer_bytes(data)
    except (AnswerInputError, ValueError, RecursionError) as error:
        raise ReviewError("invalid_structure") from error
    # Inspect the same bounded bytes: future parser normalization must not hide
    # extra scope fields or explicit display rounding. No second file read.
    raw = json.loads(data.decode("utf-8"))
    return answer, raw, hashlib.sha256(data).hexdigest()


def _bind(answer, raw, template):
    for key in ("study_identity", "index_sha256"):
        if answer[key] != template[key]:
            raise ReviewError("identity_mismatch", 3)
    if set(raw) != set(template) or any(raw[key] != template[key] for key in template if key != "assertions"):
        raise ReviewError("scope_mismatch", 4)
    expected = {item["id"]: item for item in template["assertions"]}
    for payload in (raw, answer):
        items = payload["assertions"]
        if len(items) != 3 or {item["id"] for item in items} != set(expected):
            raise ReviewError("scope_mismatch", 4)
        for item in items:
            target = expected[item["id"]]
            if set(item) != set(target) or any(item[key] != target[key] for key in target if key != "value"):
                raise ReviewError("scope_mismatch", 4)


def review(study, scenario_id, answer_path):
    try:
        _check_scenario_id(scenario_id)
        with _review_evidence(study, answer_path) as (summary, archive):
            request = _request_from_evidence(summary, archive, scenario_id)
            brief = _parse_brief(_brief_text(summary, archive))
            return _review_answer(request, brief, answer_path)
    except RequestError as error:
        if error.classification in {"invalid_scenario_id", "unknown_scenario"}:
            raise ReviewError("invalid_scenario", 4) from error
        raise ReviewError("insufficient_evidence", 5) from error
    except ReviewError:
        raise
    except (StudyError, OSError, ValueError, UnicodeError, RecursionError) as error:
        raise ReviewError("invalid_evidence", 5) from error


def _review_answer(request, brief, answer_path):
    answer, raw, answer_sha256 = _read_answer(answer_path)
    _bind(answer, raw, request["answer_template"])
    try:
        checked, _code = _evaluate_brief(brief, answer)
    except AnswerInputError as error:
        if str(error) in {"study_identity does not match brief", "index_sha256 does not match brief"}:
            raise ReviewError("identity_mismatch", 3) from error
        raise ReviewError("invalid_evidence", 5) from error
    except (StudyError, OSError, ValueError, UnicodeError, RecursionError) as error:
        raise ReviewError("invalid_evidence", 5) from error
    if any(checked.get(key) != request[key] for key in ("study_identity", "index_sha256")):
        raise ReviewError("identity_mismatch", 3)
    results = [{"assertion_id": item["assertion_id"], "verdict": item["verdict"]} for item in checked["results"]]
    verdicts = {item["verdict"] for item in results}
    if "insufficient" in verdicts:
        status, code = "insufficient_evidence", 5
    elif verdicts == {"supported"} and len(results) == 3:
        status, code = "supported", 0
    else:
        status, code = "content_mismatch", 1
    return {
        "schema": SCHEMA, "status": status, "scenario_id": request["scenario_id"],
        "study_identity": request["study_identity"], "index_sha256": request["index_sha256"],
        "answer_sha256": answer_sha256, "execution_sha256": request["execution"]["sha256"],
        "scientific_validation": "unvalidated", "results": results,
        "cases": {role: {key: row[key] for key in ("case_id", "csv_sha256", "manifest_sha256", "row_index")}
                  for role, row in request["cases"].items()},
    }, code


def _emit(payload, stream):
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n"
    if len(text.encode("ascii")) > MAX_OUTPUT_BYTES:
        raise ReviewError("output_budget")
    if not write_complete(stream, text):
        raise OSError("output write failed")


def main(argv=None):
    parser = _Parser(prog="python -B -m tools.qa.rd72_answer_review", allow_abbrev=False)
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--answer", required=True, type=Path)
    try:
        args = parser.parse_args(argv)
        payload, code = review(args.study, args.scenario_id, args.answer)
        _emit(payload, sys.stdout)
        return code
    except ReviewError as error:
        classification, code = error.classification, error.code
    except (OSError, UnicodeError):
        classification, code = "output_io", 1
    try:
        _emit({"schema": SCHEMA, "status": "rejected", "error": {"classification": classification}}, sys.stderr)
    except (OSError, UnicodeError):
        return 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
