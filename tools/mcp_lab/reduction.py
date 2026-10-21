import copy
import json

from .artifact_access import published
from .contracts import canonical
from .examples_build import scenario
from .store_types import uid
from .runtime_store import job
from .errors import LabError


def signature(store, job_id: str, check_id: str) -> str | None:
    current = job(store, job_id)
    if current["state"] == "failed":
        with store.connect() as db:
            error = db.execute("SELECT errorJson FROM attempts WHERE attemptId=?", (current["activeAttemptId"],)).fetchone()[0]
        return "execution:" + json.loads(error)["code"]
    if current["state"] == "succeeded":
        record = published(store, job_id)[1]
        if any(c["checkId"] == check_id and c["status"] == "failed" for c in record["qualityResults"]):
            return "quality:" + check_id
    return None


def reduce_case(runner, source_job_id: str, check_id: str, *, max_attempts: int = 10):
    if type(max_attempts) is not int or not 0 <= max_attempts <= 10:
        raise ValueError("reduction permits at most ten attempts")
    source = job(runner.store, source_job_id)
    expected = signature(runner.store, source_job_id, check_id)
    if expected is None:
        raise ValueError("reduction requires an actually failed selected check")
    best = json.loads(source["inputJson"])
    default = scenario(best["modelMode"], best["powertrain"], best["templateId"])
    lineage = []
    for field in sorted(best["parameters"]):
        if len(lineage) >= max_attempts or runner.work_limit.remaining() == 0:
            break
        parameter = best["parameters"][field]
        if parameter["provenance"] != "assumed":
            continue
        value = (parameter["value"] + default["parameters"][field]["value"]) / 2
        if value == parameter["value"]:
            continue
        candidate = copy.deepcopy(best)
        candidate.update(caseId=uid(), parentCaseIds=[best["caseId"]])
        target = candidate["parameters"][field]
        target.update(value=value, range=[value, value])
        target["sensitivity"]["levels"] = [value]
        try:
            document = runner.store.parse(canonical(candidate), "scenario-1")
        except LabError:
            continue
        submitted = runner.store.submit(runner.campaign_id, uid(), document)
        while True:
            current = job(runner.store, submitted.job_id)
            if current["state"] != "queued":
                break
            if runner.run_next() is None:
                break
        current = job(runner.store, submitted.job_id)
        kept = False
        if current["state"] in {"succeeded", "failed"}:
            kept = signature(runner.store, submitted.job_id, check_id) == expected
        lineage.append({"parentJobId": source["jobId"], "jobId": submitted.job_id, "field": field, "value": value, "failurePreserved": kept})
        if kept:
            best, source = candidate, current
    with runner.store.connect(transaction=True) as db:
        runner.store._event(db, source_job_id, "reduction_completed", {"attempts": lineage, "limit": max_attempts,
                            "remainingWorkUnits": runner.work_limit.remaining()})
    return lineage
