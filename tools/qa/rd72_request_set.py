"""Four separate single-scenario requests from one checked read of a frozen pilot study.

The bytes are not a combined prompt. This module does not send, fill, score, write,
cache, or start a process. A later call reads the study again.
"""

from io import StringIO
from pathlib import Path

from tools.design_study.errors import StudyError
from tools.qa.rd72_answer_request import MAX_OUTPUT_BYTES, ROLES, RequestError, _emit, _request_from_evidence
from tools.qa.rd72_request_evidence import _snapshot_evidence

PILOT_STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
PILOT_SCENARIO_IDS = ("v60_rr10", "v60_rr12", "v100_rr10", "v100_rr12")
MAX_SET_BYTES = 4 * MAX_OUTPUT_BYTES


class RequestSetError(ValueError):
    def __init__(self, classification: str):
        self.classification = classification
        super().__init__(classification)


def request_set(study: Path) -> tuple[bytes, bytes, bytes, bytes]:
    """Return the frozen pilot's four request lines, in PILOT_SCENARIO_IDS order.

    Each item is one scenario and is at most MAX_OUTPUT_BYTES. The tuple is at most
    MAX_SET_BYTES. Any rejection raises and returns nothing. The trailing byte stamp
    does not run when projection raises, and a stamp that matches does not prove the
    files were untouched between the two reads.
    """
    try:
        with _snapshot_evidence(study) as (summary, archive):
            _require_pilot(summary)
            encoded = [
                _json_line(_request_from_evidence(summary, archive, scenario_id))
                for scenario_id in PILOT_SCENARIO_IDS
            ]
            if sum(len(item) for item in encoded) > MAX_SET_BYTES:
                raise RequestSetError("output_budget")
            return tuple(encoded)
    except RequestSetError:
        raise
    except RequestError as error:
        raise RequestSetError(error.classification) from error
    except (StudyError, OSError, ValueError, UnicodeError, RecursionError):
        raise RequestSetError("invalid_evidence") from None


def _require_pilot(summary: dict) -> None:
    """Use only the checked summary. The caller cannot supply an identity or brief."""
    if summary["study_identity"] != PILOT_STUDY_IDENTITY:
        raise RequestSetError("identity_mismatch")
    expected = set(PILOT_SCENARIO_IDS)
    seen_cases: set[tuple[str, str]] = set()
    found = {scenario_id: 0 for scenario_id in PILOT_SCENARIO_IDS}
    for row in summary["cases"]:
        scenario_id, role = row["scenario_id"], row["candidate_id"]
        if scenario_id not in expected:
            raise RequestSetError("unknown")
        if role not in ROLES:
            raise RequestSetError("extra")
        key = (scenario_id, role)
        if key in seen_cases:
            raise RequestSetError("duplicate")
        seen_cases.add(key)
        found[scenario_id] += 1
    if any(count != len(ROLES) for count in found.values()):
        raise RequestSetError("incomplete")
    seen_scenarios: set[str] = set()
    for row in summary["comparisons"]:
        scenario_id = row["scenario_id"]
        if scenario_id not in expected:
            raise RequestSetError("unknown")
        if scenario_id in seen_scenarios:
            raise RequestSetError("duplicate")
        seen_scenarios.add(scenario_id)
    if seen_scenarios != expected:
        raise RequestSetError("incomplete")
    seen_savings: set[tuple[str, str]] = set()
    saving_roles = ROLES[1:]
    for row in summary["savings"]:
        scenario_id, role = row["scenario_id"], row["candidate_id"]
        if scenario_id not in expected:
            raise RequestSetError("unknown")
        if role not in saving_roles:
            raise RequestSetError("extra")
        key = (scenario_id, role)
        if key in seen_savings:
            raise RequestSetError("duplicate")
        seen_savings.add(key)
    if len(seen_savings) != len(PILOT_SCENARIO_IDS) * len(saving_roles):
        raise RequestSetError("incomplete")


def _json_line(payload: dict) -> bytes:
    """ASCII bytes of the restricted single-scenario line, including its LF."""
    stream = StringIO()
    _emit(payload, stream)
    return stream.getvalue().encode("ascii")
