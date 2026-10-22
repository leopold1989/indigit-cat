import hashlib
import json
import re
import time

from .artifact_access import published
from .candidate import CLI_SHA256
from .contracts import canonical
from .errors import LabError
from .files import seal, sha256
from .json_types import JsonObject
from .store_types import uid, utc


def submit_replay(store, source_id: str, key: str) -> JsonObject:
    if not re.fullmatch(r"[\x21-\x7e]{1,128}", key):
        raise LabError("config_invalid", "idempotencyKey must be 1..128 printable ASCII")
    source, record, _ = published(store, source_id)
    if source["operation"] != "submit_case":
        raise LabError("domain_invalid", "replay requires an original solver record")
    payload = {"sourceJobId": source_id, "sourceRecordHash": source["recordHash"],
               "sourceArtifactHashes": {a["artifactId"]: a["sha256"] for a in record["artifacts"]}}
    raw = canonical(payload)
    digest = hashlib.sha256(raw).hexdigest()
    with store.connect(transaction=True) as db:
        prior = db.execute("SELECT * FROM operations WHERE campaignId=? AND operation='replay_case' AND idempotencyKey=?",
                           (source["campaignId"], key)).fetchone()
        if prior:
            if prior["payloadHash"] != digest:
                raise LabError("idempotency_conflict", "same replay key differs from original")
            job_id, dedup = prior["resultId"], True
        else:
            campaign = store._campaign(db, source["campaignId"])
            store._runnable(campaign)
            if db.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0] >= 128:
                raise LabError("queue_full", "128")
            op_id, job_id = uid(), uid()
            db.execute("INSERT INTO operations VALUES(?,?,?,?,?,?)", (op_id, source["campaignId"], "replay_case", key, digest, job_id))
            db.execute("INSERT INTO jobs(jobId,campaignId,caseId,operation,opId,inputHash,inputJson,state) VALUES(?,?,?,'replay_case',?,?,?,'queued')",
                       (job_id, source["campaignId"], uid(), op_id, digest, raw))
            from .work_limits import bind_intent
            bind_intent(store, db, job_id, key)
            store._event(db, job_id, "replay_submitted", payload)
            dedup = False
    return {"campaignId": source["campaignId"], "jobId": job_id, "requestHash": digest, "deduplicated": dedup, **payload}


def run_replay(runner, data: JsonObject, folder, attempt: str) -> str:
    payload = json.loads(data["inputJson"])
    source, original, source_folder = published(runner.store, payload["sourceJobId"])
    source_folder = source_folder.resolve()
    if source["recordHash"] != payload["sourceRecordHash"]:
        raise LabError("artifact_corrupt", "replay source record changed")
    for artifact in original["artifacts"]:
        if sha256(source_folder / artifact["relativeName"]) != artifact["sha256"]:
            raise LabError("artifact_corrupt", "replay source artifact changed")
    receipt = runner.execute([str(runner.candidate.cli), "--replay", str(source_folder / "trajectory.csv.manifest.json")],
                             folder, "replay", attempt, data["jobId"])
    if receipt["nativeExitCode"] != 0:
        raise LabError("replay_mismatch", f"native replay exit {receipt['nativeExitCode']}")
    artifacts = [{"artifactId": uid(), "relativeName": p.name, "sha256": sha256(p), "bytes": p.stat().st_size,
                  "kind": p.name, "mediaType": "application/json" if p.suffix == ".json" else "text/plain", "complete": True}
                 for p in sorted(folder.iterdir()) if p.is_file()]
    result = {"schemaVersion": "native-replay-result-1", "jobId": data["jobId"], "attemptId": attempt,
              "sourceJobId": source["jobId"], "sourceRecordHash": source["recordHash"],
              "sourceArtifactHashes": payload["sourceArtifactHashes"], "nativeBinarySha256": CLI_SHA256,
              "nativeExitCode": receipt["nativeExitCode"], "scientificStatus": "unvalidated", "artifacts": artifacts,
              "completedAt": utc()}
    seal(folder / "replay-result.json", canonical(result))
    with runner.store.connect(transaction=True) as db:
        runner.store._fence(db, runner.lease, time.time())
        owned = db.execute("SELECT * FROM attempts WHERE attemptId=?", (attempt,)).fetchone()
        if owned["state"] != "running" or owned["ownerId"] != runner.lease.owner_id or owned["fence"] != runner.lease.fence:
            raise LabError("stale_fence", "replay attempt no longer owned")
        cancel = db.execute("SELECT cancelRequested FROM jobs WHERE jobId=?", (data["jobId"],)).fetchone()[0]
        state = "cancelled" if cancel else "succeeded"
        if not cancel:
            for artifact in artifacts:
                db.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)", (artifact["artifactId"], attempt, artifact["relativeName"],
                           artifact["sha256"], artifact["bytes"], 1, artifact["kind"]))
        db.execute("UPDATE jobs SET state=?,recordHash=? WHERE jobId=?", (state, sha256(folder / "replay-result.json") if not cancel else None, data["jobId"]))
        db.execute("UPDATE attempts SET state=? WHERE attemptId=?", (state, attempt))
        runner.store._event(db, data["jobId"], "replay_completed", {"state": state, "sourceRecordHash": source["recordHash"]})
    return state
