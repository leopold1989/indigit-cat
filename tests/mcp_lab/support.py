import json
import hashlib
import os
import tempfile
from pathlib import Path

from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.examples_build import campaign, scenario
from tools.mcp_lab.store import Store, uid
from tools.mcp_lab.json_types import JsonObject


def workspace(testcase) -> Path:
    if os.environ.get("MCP_LAB_QA"):
        root = Path(os.environ["MCP_LAB_QA"]) / "databases" / hashlib.sha256(testcase.id().encode()).hexdigest()[:12]
        root.mkdir(parents=True, exist_ok=False)
        (root / "test-identity.json").write_bytes(canonical({"test": testcase.id()}))
        return root
    temporary = tempfile.TemporaryDirectory(prefix="mcp-lab-test-")
    testcase.addCleanup(temporary.cleanup)
    return Path(temporary.name)


def prepared(testcase) -> tuple:
    root = workspace(testcase)
    store = Store(root / "state.sqlite")
    store.migrate()
    config = campaign()
    store.create_campaign(parse(canonical(config), "campaign-1"))
    return root, store, config["campaignId"]


def record_for(store: Store, attempt_id: str) -> JsonObject:
    with store.connect() as db:
        attempt = db.execute("SELECT * FROM attempts WHERE attemptId=?", (attempt_id,)).fetchone()
        job = db.execute("SELECT * FROM jobs WHERE jobId=?", (attempt["jobId"],)).fetchone()
        config = db.execute("SELECT * FROM campaigns WHERE campaignId=?", (job["campaignId"],)).fetchone()
    original = json.loads(job["inputJson"])
    record = {"schemaVersion": "record-1", "campaignId": job["campaignId"], "caseId": job["caseId"],
            "jobId": job["jobId"], "attemptId": attempt_id, "candidateId": config["candidateId"],
            "inputHash": job["inputHash"], "binaryHash": "1" * 64, "modelMode": original["modelMode"],
            "powertrain": original["powertrain"], "applicableIdentity": original["applicableIdentity"],
            "executionStatus": "succeeded", "recordingStatus": "complete", "qualityResults": [],
            "scientificStatus": "unvalidated", "sourceBasis": original["sourceBasis"],
            "parameterSnapshot": original["parameters"], "modelCallIds": [],
            "startedAt": "2026-10-20T00:00:00Z", "finishedAt": "2026-10-20T00:00:01Z", "error": None,
            "artifacts": [{"artifactId": uid(), "jobId": job["jobId"], "attemptId": attempt_id,
                "kind": "foundation-test-bytes", "relativeName": "fixture.bin", "bytes": 3,
                "sha256": hashlib.sha256(b"abc").hexdigest(), "complete": True, "mediaType": "application/octet-stream",
                "createdAt": "2026-10-20T00:00:01Z", "computedBy": {"candidateId": config["candidateId"],
                    "inputHash": job["inputHash"], "binaryHash": "1" * 64}}]}
    folder = store.path.parent / "cases" / job["caseId"] / attempt_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "fixture.bin").write_bytes(b"abc")
    (folder / "record.json").write_bytes(canonical(record))
    return record


def submitted(store: Store, campaign_id: str):
    return store.submit(campaign_id, "case-1", parse(canonical(scenario()), "scenario-1"))
